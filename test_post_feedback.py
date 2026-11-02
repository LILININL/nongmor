import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app

app.RUN_LOG_DIR = Path(tempfile.mkdtemp(prefix='alumilite-test-logs-'))  # 2026-11-01: เทสต์ห้ามเขียนบันทึกลง logs/ จริงของผู้ใช้


class PostFeedbackTests(unittest.TestCase):
    def test_acknowledgement_disables_both_post_buttons(self):
        message, chosen, all_clips, logs = app.posting_ack()
        self.assertIn('รับคำสั่งแล้ว', message)
        self.assertFalse(chosen.interactive)
        self.assertFalse(all_clips.interactive)
        self.assertIn('รับคำสั่งแล้ว', logs)

    def test_no_selection_is_visible_inline_and_buttons_recover(self):
        frames = list(app.publish_feedback(False, next(iter(app.POST_MODES)), 15, []))
        self.assertIn('เลือกคลิปจากรายการก่อน', frames[-1][0])
        self.assertIn('role="alert"', frames[-1][0])
        self.assertTrue(frames[-1][1].interactive)
        self.assertTrue(frames[-1][2].interactive)

    def test_no_destination_is_visible_and_recovers_buttons(self):
        frames = list(app.publish_feedback(False, next(iter(app.POST_MODES)), 15, ['clip.mp4'], [], 'shorts'))
        self.assertIn('เลือกปลายทาง', frames[-1][0])
        self.assertTrue(frames[-1][1].interactive)

    def test_selected_destination_and_youtube_type_reach_the_worker(self):
        with patch.object(app, '_run', return_value=iter([])) as worker:
            list(app.go_publish(next(iter(app.POST_MODES)), 15, ['youtube'], 'regular'))
        self.assertEqual(worker.call_args.kwargs['services'], ['youtube'])
        self.assertEqual(worker.call_args.kwargs['youtube_kind'], 'regular')

    def test_progress_is_streamed_and_buttons_recover_after_failure(self):
        def stream(*args):
            yield 'กำลังอัปโหลด'
            raise RuntimeError('<error>')
        with patch.object(app, 'go_publish_selected', side_effect=stream):
            frames = list(app.publish_feedback(False, next(iter(app.POST_MODES)), 15, ['clip.mp4']))
        self.assertEqual(frames[0][0], 'กำลังอัปโหลด')
        self.assertFalse(frames[0][1].interactive)
        self.assertIn('&lt;error&gt;', frames[-1][0])
        self.assertTrue(frames[-1][1].interactive)

    def test_post_completion_has_summary_and_full_progress_without_video_path(self):
        def publish(*args, progress, **kwargs):
            progress('คลิปหนึ่ง', 100, 'ตั้งโพสต์แล้ว', posted=True)
            return [{'key': 'one'}]
        with patch.object(app, 'publish_pending', publish):
            frames = list(app._run(publish, 'instant', 45, next(iter(app.VOICES)), next(iter(app.AIS))))
        self.assertIn('ตั้งโพสต์สำเร็จ 1 คลิป', frames[-1])
        self.assertIn('value="100"', frames[-1])

