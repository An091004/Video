import sqlite3
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from app import App, connect_history, record, run_batch
from pipeline import Cancelled


class JobHistory(unittest.TestCase):
    def test_record_is_committed_and_connection_is_closed(self):
        with tempfile.TemporaryDirectory() as workspace, patch('app.DATA', Path(workspace)):
            record('video.mp4', 'Hoàn tất', 'ket-qua')
            with connect_history() as db:
                rows = db.execute('SELECT source, status, output FROM jobs').fetchall()
            self.assertEqual(rows, [('video.mp4', 'Hoàn tất', 'ket-qua')])
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute('SELECT 1')

    def test_history_read_error_shows_an_actionable_message(self):
        window = Mock()
        with patch('app.connect_history', side_effect=sqlite3.OperationalError('database is locked')), \
             patch('app.messagebox.showerror') as show_error:
            App.history(window)
        show_error.assert_called_once()
        self.assertIn('database is locked', show_error.call_args.args[1])

    def test_failed_history_write_does_not_stop_batch_or_change_counts(self):
        events = []
        with tempfile.TemporaryDirectory() as workspace:
            dest = Path(workspace)
            broken = Mock(dest=dest)
            broken.run.side_effect = RuntimeError('video is unreadable')
            completed = Mock(dest=dest)
            completed.run.return_value = dest
            with patch('app.VideoJob', side_effect=[broken, completed]) as pipeline, \
                 patch('app.record', side_effect=sqlite3.OperationalError('database is locked')) as history:
                run_batch(['bad.mp4', 'good.mp4'], {'output': dest}, Event(), events.append)

            self.assertEqual(pipeline.call_count, 2)
            self.assertEqual(history.call_count, 2)
            self.assertIn(('path', str(dest)), events)
            self.assertIn('video is unreadable', (dest / 'error.log').read_text(encoding='utf-8'))
        self.assertTrue(any(kind == 'log' and 'database is locked' in text for kind, text in events))
        self.assertEqual(events[-1], ('done', 'Kết thúc: 1 thành công, 1 lỗi / 2 video.'))

    def test_cancellation_stops_remaining_videos_without_counting_a_failure(self):
        events = []
        stop = Event()

        def cancel():
            stop.set()
            raise Cancelled('Đã yêu cầu dừng.')

        with tempfile.TemporaryDirectory() as workspace:
            pipe = Mock(dest=Path(workspace))
            pipe.run.side_effect = cancel
            with patch('app.VideoJob', return_value=pipe) as pipeline, patch('app.record') as history:
                run_batch(['first.mp4', 'second.mp4'], {'output': Path(workspace)}, stop, events.append)
            pipeline.assert_called_once()
            history.assert_called_once_with('first.mp4', 'Đã dừng', pipe.dest, 'Đã yêu cầu dừng.')
            self.assertFalse((pipe.dest / 'error.log').exists())
        self.assertEqual(events[-1], ('done', 'Đã dừng: 0 thành công, 0 lỗi / 2 video.'))

    def test_empty_quoted_source_is_rejected_before_launch(self):
        window = Mock(worker=None)
        window.sources.get.return_value = '  ""  \n'
        window.output.get.return_value = 'ket-qua'
        with patch('app.tool') as tool, patch('app.messagebox.showerror') as show_error:
            App.start(window)
        tool.assert_not_called()
        show_error.assert_called_once_with('Cấu hình', 'Nhập ít nhất một nguồn và thư mục kết quả.')


if __name__ == '__main__':
    unittest.main()
