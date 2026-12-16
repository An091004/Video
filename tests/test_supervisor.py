"""Exercise real child processes without a network connection or model weights."""
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import launcher
from app import run_batch
from pipeline import Cancelled, Config, PHASES, python_cli
from supervisor import VideoJob, _events, _tool_progress

CHILD = """
import json, os, sys, time, subprocess
from pathlib import Path
assert sys.stdin.buffer.read(1) == b"1"
data = json.loads(os.environ['DORA_VIDEO_CONFIG'])
dest = Path(data['dest'])
phase = data['phase']
journal = (dest / 'progress.jsonl').open('a', encoding='utf-8')
def emit(key, value):
    print(json.dumps([key, value]), file=journal, flush=True)
print(os.getpid(), phase, flush=True)
"""


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='DoRa tiếng Việt ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stop = Event()
        self.messages = []
        self.ticks = []
        self.job = VideoJob(Config('测试.mp4', self.root), self.messages.append, Mock(),
                            self.stop, self.ticks.append)
        env = patch.dict(os.environ, DORA_IDLE_TIMEOUT='8', LOCALAPPDATA=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    def child(self, script):
        return patch('supervisor._command', return_value=[python_cli(), '-u', '-c', CHILD + script])

    def test_worker_exits_without_done_even_with_zero_status(self):
        with self.child("emit('stage', 'Whisper')\n"), self.assertRaisesRegex(RuntimeError, 'Whisper.*mã 0'):
            self.job.run()
        self.assertTrue((self.job.dest / 'worker.log').is_file())

    def test_crash_in_second_process_does_not_kill_batch_or_lose_subtitles(self):
        events = []
        with self.child("""
if phase == 'recognize':
    (dest / 'subtitle_zh.srt').write_text('first stage')
if phase == 'translate' and data['source'] == 'broken':
    emit('stage', 'MarianMT')
    os._exit(73)
emit('done', phase)
"""), patch('app.record') as record:
            run_batch(['broken', 'ok'], {'output': self.root}, self.stop, events.append)
        self.assertEqual([call.args[1] for call in record.call_args_list], ['Lỗi', 'Hoàn tất'])
        failed, completed = [call.args[2] for call in record.call_args_list]
        error = (failed / 'error.log').read_text(encoding='utf-8')
        self.assertIn('MarianMT', error)
        self.assertIn('0x00000049', error)
        self.assertTrue((failed / 'subtitle_zh.srt').is_file())
        self.assertIn(('path', str(completed)), events)
        self.assertEqual([v for k, v in events if k == 'done'], ['Kết thúc: 1 thành công, 1 lỗi / 2 video.'])
        pids = [line.split()[0] for line in (completed / 'worker.log').read_text().splitlines()
                if line and line[0].isdigit()]
        self.assertEqual(len(pids), len(PHASES))
        self.assertGreater(len(set(pids)), 1)

    def test_stop_interrupts_blocked_native_call(self):
        def stop_on_stage(text):
            if text.startswith('Whisper'):
                self.stop.set()
        self.job.status = stop_on_stage
        with self.child("emit('stage', 'Whisper')\ntime.sleep(20)"), self.assertRaisesRegex(Cancelled, 'Whisper'):
            self.job.run()

    def test_stop_also_terminates_child_of_worker(self):
        def stop_on_stage(text):
            if text.startswith('Demucs'):
                self.stop.set()
        self.job.status = stop_on_stage
        with self.child("""
script = "import time,sys,pathlib;time.sleep(1.5);pathlib.Path(sys.argv[1]).touch()"
child = subprocess.Popen([sys.executable, '-c', script, str(dest / 'orphan')])
emit('stage', 'Demucs')
child.wait(timeout=6)
"""), self.assertRaisesRegex(Cancelled, 'Demucs'):
            self.job.run()
        time.sleep(1.9)
        self.assertFalse((self.job.dest / 'orphan').exists())

    def test_timeout_ignores_repeated_messages_and_clock_updates(self):
        os.environ['DORA_IDLE_TIMEOUT'] = '1.6'
        with self.child("""
emit('stage', 'Piper')
for i in range(80):
    emit('log', 'still waiting')
    print('retry', flush=True)
    time.sleep(0.1)
"""), self.assertRaisesRegex(TimeoutError, 'Piper'):
            self.job.run()
        self.assertGreaterEqual(len(self.ticks), 2)
        self.assertIn('still waiting', self.messages)

    def test_real_worker_reports_initialization_failure(self):
        self.job.cfg.source = str(self.root / 'missing.mp4')
        with self.assertRaisesRegex(RuntimeError, 'worker.log'):
            self.job.run()
        self.assertIn('Traceback', (self.job.dest / 'worker.log').read_text(encoding='utf-8'))
        self.assertIn('"error"', (self.job.dest / 'progress.jsonl').read_text(encoding='utf-8'))

    def test_partial_event_is_retried_once_completed(self):
        record = json.dumps(['stage', 'dịch'], ensure_ascii=False).encode()
        stream = io.BytesIO(record[:-3])
        self.assertEqual(list(_events(stream)), [])
        self.assertEqual(stream.tell(), 0)
        stream.seek(0, 2)
        stream.write(record[-3:] + b'\n')
        stream.seek(0)
        self.assertEqual(list(_events(stream)), [['stage', 'dịch']])

    def test_tool_counter_does_not_follow_clock_or_log_noise(self):
        log = self.root / 'process.log'
        log.write_bytes(b'10%|#| 2.5/25.0 [00:02]\r10%|#| 2.5/25.0 [00:05]\nretry')
        self.assertEqual(_tool_progress(log), b'2.5')

    def test_invalid_timeout_cannot_disable_supervision(self):
        for value in ('0', 'nan', 'inf', '-1'):
            with self.subTest(value=value), patch.dict(os.environ, DORA_IDLE_TIMEOUT=value), self.assertRaises(ValueError):
                self.job.run()
        self.assertIsNone(self.job.dest)


class LauncherTests(unittest.TestCase):
    def test_fatal_gui_exit_shows_diagnostic_path(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, LOCALAPPDATA=root), \
                patch('launcher.Path.is_file', return_value=True), patch('launcher.Tk'), \
                patch('launcher.subprocess.run', return_value=Mock(returncode=-1073741819)), \
                patch('launcher.messagebox.showerror') as show:
            launcher.main()
            show.assert_called_once()
            self.assertIn('0xC0000005', show.call_args.args[1])
            path = Path(root) / 'DoRaStudio' / 'startup.log'
            self.assertIn(str(path), show.call_args.args[1])
            self.assertIn('0xC0000005', path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
