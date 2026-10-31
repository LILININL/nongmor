import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import youtube_publisher as y


class YoutubeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name, path in [('SETTINGS', self.root / 'youtube.json'), ('CLIENT', self.root / 'client.json')]:
            p = patch.object(y, name, path)
            p.start()
            self.addCleanup(p.stop)
        self.clip = {'title': 'ชื่อเรื่อง #shorts', 'text': 'รายละเอียด\n#แมว #shorts', 'tags': ['แมว', 'shorts'], 'path': self.root / 'video.mp4'}
        self.now = datetime.now(timezone.utc)

    def test_metadata_preserves_description_and_schedules_private_until_due(self):
        instant = y.metadata(self.clip, self.now, 'instant')
        self.assertEqual(instant['snippet']['title'], 'ชื่อเรื่อง')
        self.assertIn('#แมว', instant['snippet']['description'])
        self.assertNotIn('#shorts', instant['snippet']['description'])
        self.assertEqual(instant['snippet']['tags'], ['แมว'])
        self.assertEqual(instant['status']['privacyStatus'], 'public')
        self.assertFalse(instant['status']['containsSyntheticMedia'])
        future = self.now + timedelta(hours=1)
        scheduled = y.metadata(self.clip, future, 'daily')
        self.assertEqual(scheduled['status']['privacyStatus'], 'private')
        self.assertEqual(datetime.fromisoformat(scheduled['status']['publishAt']), future)

    def test_oauth_uses_pkce_loopback_and_saves_the_chosen_channel(self):
        y.CLIENT.write_text('{}')
        flow = MagicMock()
        flow.run_local_server.return_value.to_json.return_value = json.dumps({'refresh_token': 'secret'})
        service = MagicMock()
        service.channels.return_value.list.return_value.execute.return_value = {'items': [{'id': 'chosen', 'snippet': {'title': 'ช่องที่เลือก'}}]}
        with patch('google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file', return_value=flow) as factory, \
                patch('googleapiclient.discovery.build') as build:
            build.return_value.__enter__.return_value = service
            messages = list(y.connect())
        self.assertTrue(factory.call_args.kwargs['autogenerate_code_verifier'])
        self.assertEqual(flow.run_local_server.call_args.kwargs['host'], '127.0.0.1')
        self.assertEqual(flow.run_local_server.call_args.kwargs['timeout_seconds'], 180)
        self.assertEqual(y.target()['channel_id'], 'chosen')
        self.assertNotIn('secret', ' '.join(messages))
        self.assertIn('ช่องที่เลือก', messages[-1])

    def test_chunked_upload_reports_progress_and_only_returns_real_id(self):
        self.clip['path'].write_bytes(b'video')
        credentials = MagicMock(valid=True)
        request = MagicMock()
        request.next_chunk.side_effect = [(MagicMock(progress=lambda: 0.5), None),
                                           (None, {'id': 'real-id', 'status': {'privacyStatus': 'public'}})]
        service = MagicMock()
        service.videos.return_value.insert.return_value = request
        messages = []
        with patch.object(y, 'settings', return_value={'credentials': {}, 'channel': {'id': 'yt'}}), \
                patch('google.oauth2.credentials.Credentials.from_authorized_user_info', return_value=credentials), \
                patch('googleapiclient.discovery.build') as build, patch.object(y, 'regular_video', return_value=self.clip['path']):
            build.return_value.__enter__.return_value = service
            result = y.upload(self.clip, {'channel_id': 'yt'}, self.now, 'instant', messages.append)
        self.assertEqual(result['id'], 'real-id')
        self.assertEqual(result['status'], 'published')
        self.assertTrue(any('50%' in m for m in messages))
        self.assertTrue(all(c.kwargs['num_retries'] == 2 for c in request.next_chunk.call_args_list))

    def test_regular_video_converts_short_vertical_copy_and_preserves_original(self):
        y.run([y.FFMPEG, '-y', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=blue:s=180x320:d=1',
               '-c:v', 'libx264', str(self.clip['path'])])
        original = hashlib.sha256(self.clip['path'].read_bytes()).digest()
        out = y.regular_video(self.clip['path'])
        self.assertNotEqual(out, self.clip['path'])
        length, width, height = y.video_info(out)
        self.assertGreaterEqual(length, 0.9)
        self.assertEqual((width, height), (1280, 720))
        self.assertEqual(hashlib.sha256(self.clip['path'].read_bytes()).digest(), original)
        with patch.object(y, 'run', side_effect=AssertionError('must reuse prepared copy')), \
                patch.object(y, 'video_info', return_value=(1, 180, 320)):
            self.assertEqual(y.regular_video(self.clip['path']), out)

    def test_long_or_landscape_video_needs_no_conversion(self):
        for info in [(181, 1080, 1920), (45, 1920, 1080)]:
            with patch.object(y, 'video_info', return_value=info), patch.object(y, 'run') as run:
                self.assertEqual(y.regular_video(self.clip['path']), self.clip['path'])
                run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
