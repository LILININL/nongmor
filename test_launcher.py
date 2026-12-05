"""ตัวเปิดโปรแกรม: เห็นงานที่กำลังทำ (โปรแกรมย่อยที่ไม่ใช่ python/uv) และปิดทั้งต้นไม้โปรเซสได้ โดยไม่เปิดหน้าเว็บจริง"""
import subprocess
import sys
import time
import unittest

import psutil

import launcher


class Launcher(unittest.TestCase):
    def test_busy_lists_job_programs_and_stop_kills_tree(self):
        # python แม่ (เหมือน app.py) มีลูกเป็น ping (เหมือน ffmpeg/node ระหว่างทำคลิป)
        code = "import subprocess,time; subprocess.Popen(['ping','-n','30','127.0.0.1'],stdout=subprocess.DEVNULL); time.sleep(30)"
        proc = subprocess.Popen([sys.executable, "-c", code])
        try:
            for _ in range(50):
                if launcher.busy(proc):
                    break
                time.sleep(0.1)
            self.assertEqual([n.lower() for n in launcher.busy(proc)], ["ping.exe"])
            kids = psutil.Process(proc.pid).children(recursive=True)
        finally:
            launcher.stop(proc)
        self.assertFalse(psutil.pid_exists(proc.pid) and psutil.Process(proc.pid).status() != psutil.STATUS_ZOMBIE)
        self.assertFalse(any(k.is_running() for k in kids))
        self.assertEqual(launcher.busy(proc), [])

    def test_idle_app_is_not_busy(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            time.sleep(0.3)
            self.assertEqual(launcher.busy(proc), [])
        finally:
            launcher.stop(proc)


if __name__ == "__main__":
    unittest.main()
