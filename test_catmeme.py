import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import catmeme as c


class CatMemeTests(unittest.TestCase):
    def make_fixture(self, root, source_length=60, seconds=45, usable=True):
        ids = [f'cat{i:08d}' for i in range(8)]
        plan = {'title': 'แมวกับเครื่องใช้', 'description': 'คำอธิบาย', 'picks': [{'id': v, 'pose': 'base'} for v in ids]}
        cuts = []
        def fetch(vid, work):
            (work / (vid + '.mp4')).write_bytes(b'video')
            return {'title': vid, 'channel': 'owner'}
        def cut(src, start, length, pose, out):
            cuts.append(length)
            out.write_bytes(b'part')
        def finalize(path, plan, key, *args):
            out = root / (key + '.mp4')
            out.write_bytes(b'video')
            return out
        with patch.object(c, 'OUT', root), patch.object(c, 'USED', root / 'used.txt'), \
                patch.object(c, 'POSES', ['base']), patch.object(c, 'candidates', return_value=[(v, 60, 'cat', 'owner') for v in ids]), \
                patch.object(c, 'ask_ai', return_value=plan), patch.object(c, 'history_titles', return_value=[]), \
                patch.object(c, 'fetch', side_effect=fetch), patch.object(c, 'review_window', side_effect=lambda path, length, **kwargs: (0, min(source_length, length)) if usable else None), \
                patch.object(c, 'cut', side_effect=cut), patch.object(c, 'run'), patch.object(c, 'finalize', side_effect=finalize), \
                patch.object(c, 'upload_clip', return_value='https://example.com/video.mp4'):
            c.make_meme(seconds=seconds, log=lambda _: None)
        return cuts

    def test_default_has_four_longer_events_without_extending_whole_video(self):
        with tempfile.TemporaryDirectory() as d:
            cuts = self.make_fixture(Path(d))
        self.assertEqual(len(cuts), 4)
        self.assertTrue(all(10 <= length <= 15 for length in cuts))
        self.assertEqual(sum(cuts), 45)

    def test_short_originals_use_backup_events_without_tiny_tail_fragment(self):
        with tempfile.TemporaryDirectory() as d:
            cuts = self.make_fixture(Path(d), source_length=8)
        self.assertEqual(cuts, [8] * 5)
        self.assertLessEqual(sum(cuts), 45)

    def test_fifteen_second_video_can_have_one_complete_event(self):
        with tempfile.TemporaryDirectory() as d:
            cuts = self.make_fixture(Path(d), seconds=15)
        self.assertEqual(cuts, [15])

    def test_rejected_visual_reviews_do_not_fall_back_to_random_movement(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(RuntimeError, 'ดูรู้เรื่อง'):
            self.make_fixture(Path(d), usable=False)

    def test_visual_review_must_contain_whole_event_and_reject_invalid_times(self):
        review = {'usable': True, 'has_payoff': True, 'setup': 20, 'payoff': 24, 'reaction': 29}
        start, length = c.reviewed_window(review, 12, 60)
        self.assertLessEqual(start, 20)
        self.assertGreaterEqual(start + length, 29)
        for invalid in [dict(review, usable=False), dict(review, has_payoff=False), dict(review, setup=30), dict(review, reaction=50),
                        dict(review, payoff=float('nan')), {'usable': True}]:
            self.assertIsNone(c.reviewed_window(invalid, 12, 60))
