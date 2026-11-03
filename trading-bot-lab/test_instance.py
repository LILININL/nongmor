import tempfile
import unittest
from pathlib import Path

from demo_session import SingleInstance


class SingleInstanceTests(unittest.TestCase):
    def test_second_window_is_blocked_and_lock_is_released_on_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.lock"
            with SingleInstance(path):
                with self.assertRaisesRegex(RuntimeError, "ทำงานอยู่แล้ว"):
                    with SingleInstance(path):
                        self.fail("duplicate trader acquired the lock")
            with SingleInstance(path):
                pass
