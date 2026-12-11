import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from threading import Event

from pipeline import Cancelled, Config, Pipeline, Segment, atempo_filters, normalize_segments, timestamp, write_srt, RATE

class Helpers(unittest.TestCase):
    def test_timestamp(self):
        self.assertEqual(timestamp(3661.234), '01:01:01,234')
        self.assertEqual(timestamp(59.9999), '00:01:00,000')
    def test_normalize(self):
        rows = normalize_segments([Segment(1,2,'二'),Segment(-1,1.2,'一'),Segment(2,4,'三')],2.5)
        self.assertEqual([(s.start,s.end) for s in rows],[(0,1.2),(1.2,2),(2,2.5)])
    def test_atempo(self):
        self.assertEqual(atempo_filters(4), 'atempo=2.0,atempo=2.00000000')
    def test_srt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.srt'; write_srt(p,[Segment(0,1,'你好','Xin chào')],'vi')
            self.assertIn('00:00:00,000 --> 00:00:01,000\nXin chào',p.read_text(encoding='utf-8-sig'))

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Need FFmpeg on PATH')
class RenderSmoke(unittest.TestCase):
    def test_landscape_mask_and_music(self):
        self.render_case('160x90', (1920,1080), True, 10)
    def test_portrait_no_music(self):
        self.render_case('90x160', (1080,1920), False, 0)
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            stop=Event(); stop.set()
            pipe=Pipeline(Config('unused',Path(d)),lambda s:None,lambda p:None,stop)
            with self.assertRaises(Cancelled): pipe.check()
    def render_case(self, size, expected, keep_music, mask_percent):
        ffmpeg=shutil.which('ffmpeg')
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); source=base/'video.mp4'
            subprocess.run([ffmpeg,'-v','error','-y','-f','lavfi','-i',f'color=c=blue:s={size}:r=10:d=2','-f','lavfi','-i','sine=frequency=330:duration=2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(source)],check=True)
            class MockPipeline(Pipeline):
                def transcribe(self,audio,duration): return [Segment(0.2,0.9,'你好'),Segment(1.2,1.7,'谢谢')]
                def translate(self,rows):
                    rows[0].vi='Xin chào'; rows[1].vi='Cảm ơn'
                def separate(self,audio): return audio  # synthetic tone as a background stem
                def voice_model(self): return None
                def synthesize(self,voice,text,path):
                    subprocess.run([ffmpeg,'-v','error','-y','-f','lavfi','-i','sine=frequency=600:duration=0.95','-c:a','pcm_s16le',str(path)],check=True)
            pipeline=MockPipeline(Config(str(source),base/'out',keep_music=keep_music,mask_percent=mask_percent),lambda s:None,lambda p:None,Event())
            dest=pipeline.run()
            for filename in ('video_vi_clean.mp4','video_vi_sub.mp4','subtitle_vi.srt','voice_vi.wav','audio_mix.wav','transcript.json'):
                self.assertGreater((dest/filename).stat().st_size,0)
            for filename in ('video_vi_clean.mp4','video_vi_sub.mp4'):
                info=pipeline.probe(dest/filename); video=next(s for s in info['streams'] if s['codec_type']=='video')
                self.assertEqual((video['width'],video['height']),expected)
                self.assertTrue(any(s['codec_type']=='audio' for s in info['streams']))
            self.assertEqual((dest/'background.wav').exists(),keep_music)
            with wave.open(str(dest/'voice_vi.wav'),'rb') as f:
                self.assertEqual(f.getnframes(),2*RATE)
                self.assertEqual(f.readframes(int(.2*RATE)),b'\0'*(int(.2*RATE)*2))
            self.assertFalse((dest/'_work').exists())
            self.assertEqual(json.loads((dest/'transcript.json').read_text(encoding='utf-8'))[0]['vi'],'Xin chào')

if __name__=='__main__': unittest.main()
