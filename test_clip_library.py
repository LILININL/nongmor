import os
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import clip_library
import recap


class ClipLibraryTests(unittest.TestCase):
    def test_new_non_cat_clip_renders_from_current_disk_and_can_be_selected(self):
        from gradio.state_holder import SessionState
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'FINAL', Path(d)):
            state = SessionState(app.ui)
            clip_library.start_batch()
            clip = Path(d) / 'เรื่องใหม่ (nongmor-newstory).mp4'
            clip.write_bytes(b'video')
            clip_library.record_clip(clip)
            async def render_new_clip():
                refresh = next(i for i, fn in app.ui.fns.items() if fn.fn and fn.fn.__name__ == 'refresh_library')
                await app.ui.process_api(refresh, [None], state=state, session_hash='test-library')
                render = app.ui.renderables[0]
                index = next(i for i, fn in app.ui.fns.items() if getattr(fn.fn, '__self__', None) is render)
                self.assertFalse(app.ui.fns[index].queue)
                return await app.ui.process_api(index, [None], state=state, session_hash='test-library')
            with patch.object(clip_library, 'thumbnail', return_value=None):
                result = asyncio.run(render_new_clip())
            components = result['render_config']['components']
            self.assertTrue(any(c['type'] == 'checkbox' and c['props'].get('label') == 'เรื่องใหม่' for c in components))
            self.assertIn(clip.name, clip_library.read_batch()['files'])
            selected, _ = app.select_clip(clip.name, True, [])
            self.assertEqual(selected, [clip.name])

    def test_batch_is_separate_from_dates_and_survives_reload(self):
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'FINAL', Path(d)):
            older = Path(d) / 'เก่า.mp4'
            older.write_bytes(b'video')
            os.utime(older, (1000, 1000))
            clip_library.start_batch()
            for name in ['หนึ่ง.mp4', 'สอง.mp4']:
                path = Path(d) / name
                path.write_bytes(b'video')
                clip_library.record_clip(path)
                clip_library.record_clip(path)
            groups = clip_library.groups(clip_library.catalog())
            self.assertEqual(len(groups[0][1]), 2)
            self.assertEqual(len(groups[1][1]), 1)
            self.assertEqual(clip_library.read_batch()['files'], ['หนึ่ง.mp4', 'สอง.mp4'])
            names = [item['name'] for _, items in groups for item in items]
            self.assertEqual(len(names), len(set(names)))
            clip_library.start_batch()
            self.assertEqual(clip_library.groups(clip_library.catalog())[0][1], [])
            self.assertEqual(len(clip_library.catalog()['files']), 3)

    def test_selection_and_preview_validation(self):
        selected, _ = app.select_clip('หนึ่ง.mp4', True, [])
        selected, _ = app.select_clip('หนึ่ง.mp4', True, selected)
        self.assertEqual(selected, ['หนึ่ง.mp4'])
        selected, text = app.select_clip('หนึ่ง.mp4', False, selected)
        self.assertEqual(selected, [])
        self.assertIn('0', text)
        with self.assertRaises(app.gr.Error):
            app.preview_clip('../app.py')

    def test_dates_are_newest_first_and_missing_batch_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'FINAL', Path(d)):
            for stamp, name in [(1000, 'old.mp4'), (100000, 'new.mp4')]:
                path = Path(d) / name
                path.write_bytes(b'video')
                os.utime(path, (stamp, stamp))
            groups = clip_library.groups(clip_library.catalog())
            self.assertEqual(groups[0][1], [])
            self.assertEqual(groups[1][1][0]['name'], 'new.mp4')

