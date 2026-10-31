import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import app
from live_command import stream_command, transfer_status


class LiveCommandTests(unittest.TestCase):
    def test_real_command_streams_stats_and_failure_detail(self):
        messages, progress = [], []
        code = "import json,sys; print(json.dumps({'stats':{'bytes':50,'totalBytes':100,'speed':25,'eta':2}}),flush=True); print(json.dumps({'msg':'Drive: permission denied'}),flush=True); sys.exit(1)"
        with self.assertRaises(subprocess.CalledProcessError) as error:
            stream_command([sys.executable, '-c', code], messages.append, lambda p, m: progress.append(p), timeout=5)
        self.assertEqual(progress, [50])
        self.assertIn('permission denied', error.exception.stderr)
        self.assertTrue(any('permission denied' in message for message in messages))

    def test_stalled_command_is_stopped_at_timeout(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            stream_command([sys.executable, '-c', 'import time; time.sleep(10)'], log=lambda _: None, timeout=0.1)

    def test_transfer_waiting_does_not_invent_progress(self):
        percent, message = transfer_status({'bytes': 0, 'speed': 0}, 1000000)
        self.assertIsNone(percent)
        self.assertIn('รอ Google Drive', message)

    def test_ui_keeps_updating_during_silence_and_records_errors_without_keys(self):
        release = Event()
        def work(*args, progress, log, **kwargs):
            progress('คลิป', None, 'รอ Google Drive', indeterminate=True)
            log('เชื่อมต่อแล้ว secret-value')
            release.wait(4)
            raise RuntimeError('Drive: permission denied')
        with tempfile.TemporaryDirectory() as d, patch.object(app, 'RUN_LOG_DIR', Path(d)), \
                patch.object(app.buffer_publisher, 'read_json', return_value={'token': 'secret-value'}):
            frames = app._run(work, '', 45, next(iter(app.VOICES)), next(iter(app.AIS)), with_logs=True)
            try:
                next(frames)
                next(frames)
                live = next(frames)
                heartbeat = next(frames)
                self.assertIn('[ซ่อนคีย์]', live[1])
                self.assertNotIn('secret-value', live[1])
                self.assertIn('กำลังทำงาน', heartbeat[0])
                self.assertNotEqual(live[0], heartbeat[0])
                self.assertNotIn('value="0"', heartbeat[0])
            finally:
                release.set()
            remaining = list(frames)
            self.assertIn('permission denied', remaining[-1][1])
            saved = next(Path(d).glob('*.log')).read_text(encoding='utf-8')
            self.assertIn('permission denied', saved)
            self.assertNotIn('secret-value', saved)

    def test_bearer_and_token_fields_are_redacted(self):
        text = app.clean_log('Authorization: Bearer abc123 access_token=xyz')
        self.assertNotIn('abc123', text)
        self.assertNotIn('xyz', text)
