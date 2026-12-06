import tempfile
import unittest
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

import app
import recap

app.RUN_LOG_DIR = Path(tempfile.mkdtemp(prefix='alumilite-test-logs-'))  # 2026-11-01: เทสต์ห้ามเขียนบันทึกลง logs/ จริงของผู้ใช้


class ProgressTests(unittest.TestCase):
    def test_reloading_a_running_job_cannot_start_overlapping_workers(self):
        first_started, second_started, release = Event(), Event(), Event()

        def work(source, seconds, voice, log, ai, progress):
            progress(source, 10, 'ทำงาน')
            if source == 'first':
                first_started.set()
                release.wait(3)
            else:
                second_started.set()

        args = (75, next(iter(app.VOICES)), next(iter(app.AIS)))
        first = app._run(work, 'first', *args)
        next(first)
        next(first)
        self.assertTrue(first_started.wait(1))
        first.close()
        second = app._run(work, 'second', *args)
        reader = Thread(target=lambda: list(second), daemon=True)
        reader.start()
        try:
            self.assertFalse(second_started.wait(0.15), 'งานใหม่ต้องรอให้งานเก่าจบ แม้หน้าเดิมปิดไปแล้ว')
        finally:
            release.set()
            reader.join(3)
        self.assertTrue(second_started.is_set())

    def test_open_button_only_appears_for_a_completed_final_clip(self):
        with tempfile.TemporaryDirectory() as d, patch.object(app, "FINAL", Path(d)):
            clip = Path(d) / 'ชื่อเรื่อง #1.mp4'
            clip.write_bytes(b"video")
            job = {"title": "เรื่อง", "percent": 75, "stage": "ตัดต่อ", "path": clip}
            self.assertNotIn('href=', app.status_cards({1: job}))
            job["percent"] = 100
            result = app.status_cards({1: job})
            self.assertIn('เปิดคลิป', result)
            self.assertIn('value="100"', result)
            self.assertIn('%231.mp4', result)
            job["path"] = Path(d).parent / 'outside.mp4'
            self.assertNotIn('href=', app.status_cards({1: job}))

    def test_story_title_and_error_cannot_inject_html(self):
        result = app.status_cards({1: {"title": '<script>bad()</script>', "percent": 20,
                                      "stage": '<img src=x onerror=bad()>', "error": True}})
        self.assertNotIn('<script>', result)
        self.assertNotIn('<img ', result)
        self.assertIn('&lt;script&gt;', result)

    def test_stream_updates_before_completion_and_keeps_failure_below_100(self):
        def work(source, seconds, voice, log, ai, progress):
            progress('เรื่องที่กำลังทำ', 25, 'เขียนบทเสร็จ')
            progress('เรื่องที่กำลังทำ', 60, 'พากย์สำเร็จ')
            raise recap.NarrationPaused('โมเดลเสียงขัดข้อง')

        frames = list(app._run(work, 'เรื่อง', 75, next(iter(app.VOICES)), next(iter(app.AIS))))
        self.assertTrue(any('value="25"' in frame for frame in frames))
        self.assertTrue(any('value="60"' in frame for frame in frames))
        self.assertIn('โมเดลเสียงขัดข้อง', frames[-1])
        self.assertNotIn('value="100"', frames[-1])
        self.assertNotIn('href=', frames[-1])

    def test_batch_keeps_each_completed_story_and_its_own_open_button(self):
        with tempfile.TemporaryDirectory() as d, patch.object(app, "FINAL", Path(d)):
            first, second = Path(d) / 'one.mp4', Path(d) / 'two.mp4'
            first.write_bytes(b'one')
            second.write_bytes(b'two')

            def work(*args, progress, **kwargs):
                progress('เรื่องแรก', 100, 'เสร็จแล้ว', index=1, total=2, path=first)
                progress('เรื่องสอง', 35, 'กำลังพากย์', index=2, total=2)
                progress('เรื่องสอง', 100, 'เสร็จแล้ว', index=2, total=2, path=second)
                return [(first, {'title': 'เรื่องแรก'}), (second, {'title': 'เรื่องสอง'})], []

            frames = list(app._run(work, 2, 75, next(iter(app.VOICES)), next(iter(app.AIS))))
            self.assertIn('เรื่องแรก', frames[-1])
            self.assertIn('เรื่องสอง', frames[-1])
            self.assertEqual(frames[-1].count('เปิดคลิป'), 2)

    def test_repeat_makes_clips_one_by_one_and_skips_a_failed_one(self):
        calls = []

        def work(source, seconds, voice, log, ai, progress):
            calls.append(source)
            if len(calls) == 2:
                raise RuntimeError('บทพัง')
            progress(f'เรื่อง {len(calls)}', 100, 'เสร็จแล้ว')

        frames = list(app._run(work, 'ไอเดีย', 75, next(iter(app.VOICES)), next(iter(app.AIS)), repeat=3))
        self.assertEqual(calls, ['ไอเดีย'] * 3)  # คลิปที่ 2 พังแล้วยังทำคลิปที่ 3 ต่อ
        self.assertIn('เรื่อง 3', frames[-1])
        self.assertIn('บทพัง', frames[-1])

        calls.clear()

        def quota(source, seconds, voice, log, ai, progress):
            calls.append(source)
            raise RuntimeError('โควตา Codex หมด')

        list(app._run(quota, '', 75, next(iter(app.VOICES)), next(iter(app.AIS)), repeat=3))
        self.assertEqual(len(calls), 1)  # โควตาหมด = หยุดเลย ไม่เปลืองเครดิตคลิปถัดไป

    def test_story_only_reports_100_after_final_file_exists(self):
        plan = {'title': 'ชื่อคลิปจริง', 'segments': [{'lines': ['บทพูด'], 'image': 'scene'}]}
        events = []
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out, final = root / 'out', root / 'final'
            out.mkdir()

            def synthesize(work, plan, voice, log=print, progress=None):
                progress(1, 1)

            def images(work, plan, log, progress=None):
                progress(1, 1)

            def video(work, plan, voice, story=False, progress=None):
                progress(1, 2)
                path = work / 'recap.mp4'
                path.write_bytes(b'video')
                progress(2, 2)
                return path

            def update(title, percent, stage, **info):
                if percent == 100:
                    self.assertTrue(Path(info['path']).is_file())
                    self.assertEqual(Path(info['path']).parent, final)
                events.append((title, percent, stage))

            with patch.object(recap, 'OUT', out), patch.object(recap, 'FINAL', final), \
                    patch.object(recap, 'HISTORY', root / 'history.txt'), patch.object(recap, 'ask_ai', return_value=plan), \
                    patch.object(recap, 'prepare_audio', synthesize), patch.object(recap, 'draw', images), \
                    patch.object(recap, 'render', video):
                recap.make_story('เนื้อเรื่อง', voice='local-male', log=lambda m: None, progress=update)
        percentages = [event[1] for event in events]
        self.assertEqual(percentages, sorted(percentages))
        self.assertEqual(percentages[-1], 100)
        self.assertEqual(events[-1][0], 'ชื่อคลิปจริง')


if __name__ == '__main__':
    unittest.main()
