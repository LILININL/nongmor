import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import app_startup as startup


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).parent.resolve()

    def test_identifies_only_this_projects_app_entrypoints(self):
        self.assertTrue(startup.is_project_app(['python.exe', 'app.py'], self.root, self.root))
        self.assertTrue(startup.is_project_app(['uv.exe', 'run', str(self.root / 'app.py')], self.root.parent, self.root))
        self.assertTrue(startup.is_project_app(['python.exe', '-c', 'import app; app.launch(7862)'], self.root, self.root))
        self.assertTrue(startup.is_project_app(['python.exe', '-c', 'import app; app.ui.launch(server_port=7860)'], self.root, self.root))
        self.assertFalse(startup.is_project_app(['python.exe', 'app.py'], self.root.parent, self.root))
        self.assertFalse(startup.is_project_app(['python.exe', '-c', 'import app; app.launch()'], self.root.parent, self.root))
        self.assertFalse(startup.is_project_app(['python.exe', 'test_app_startup.py'], self.root, self.root))
        self.assertFalse(startup.is_project_app(['node.exe', 'app.py'], self.root, self.root))

    def process(self, pid, command, cwd=None):
        process = Mock(pid=pid)
        process.cmdline.return_value = command
        process.cwd.return_value = str(cwd or self.root)
        process.children.return_value = []
        return process

    def test_stops_all_old_instances_and_children_but_protects_current_and_parent(self):
        current = self.process(1, ['python.exe', 'app.py'])
        parent = self.process(2, ['uv.exe', 'run', 'app.py'])
        current.parents.return_value = [parent]
        old = self.process(3, ['python.exe', 'app.py'])
        child = self.process(4, ['rclone.exe', 'copyto'])
        old.children.return_value = [child]
        another = self.process(5, ['python.exe', '-c', 'import app; app.launch(7861)'])
        unrelated = self.process(6, ['python.exe', 'app.py'], self.root.parent)
        with patch.object(startup, 'PREPARED', False), patch.object(startup.psutil, 'Process', return_value=current), \
                patch.object(startup.psutil, 'process_iter', return_value=[current, parent, old, another, unrelated]), \
                patch.object(startup.psutil, 'wait_procs', return_value=([], [])):
            self.assertEqual(set(startup.restart_previous_instances(self.root)), {3, 4, 5})
            self.assertEqual(startup.restart_previous_instances(self.root), [])
        old.terminate.assert_called_once()
        child.terminate.assert_called_once()
        another.terminate.assert_called_once()
        current.terminate.assert_not_called()
        parent.terminate.assert_not_called()
        unrelated.terminate.assert_not_called()

    def test_does_not_open_a_duplicate_when_old_process_wont_exit(self):
        current = self.process(1, ['python.exe', 'app.py'])
        current.parents.return_value = []
        old = self.process(3, ['python.exe', 'app.py'])
        with patch.object(startup, 'PREPARED', False), patch.object(startup.psutil, 'Process', return_value=current), \
                patch.object(startup.psutil, 'process_iter', return_value=[old]), \
                patch.object(startup.psutil, 'wait_procs', return_value=([], [old])):
            with self.assertRaisesRegex(RuntimeError, 'ตัวเก่ายังปิดไม่เสร็จ'):
                startup.restart_previous_instances(self.root)
            self.assertFalse(startup.PREPARED)
