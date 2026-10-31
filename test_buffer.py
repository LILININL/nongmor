import io
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import buffer_publisher as b


class BufferTests(unittest.TestCase):
    def setUp(self):
        length = patch.object(b, 'duration', return_value=45)
        length.start()
        self.addCleanup(length.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ['STATE', 'SETTINGS']:
            p = patch.object(b, name, self.root / (name + '.json'))
            p.start()
            self.addCleanup(p.stop)
        self.channels = [{'id': str(i), 'service': s, 'organizationId': 'org', 'name': s,
                          'displayName': s, 'type': 'page' if s == 'facebook' else 'profile',
                          'isDisconnected': False, 'isLocked': False, 'isQueuePaused': False}
                         for i, s in enumerate(b.SERVICES)]
        self.clip = {'key': 'nongmor-test', 'title': 'ทดสอบ', 'text': 'คำอธิบาย #แมว',
                     'link': 'https://example.com/video.mp4', 'path': self.root / 'video.mp4'}
        self.when = datetime.now(timezone.utc)
        self.counts = {c['id']: 0 for c in self.channels}

    def success(self, *args, **kwargs):
        channel_id = args[1]['input']['channelId']
        return {'createPost': {'__typename': 'PostActionSuccess', 'post': {
            'id': 'post-' + channel_id, 'status': 'scheduled', 'schedulingType': 'automatic'}}}

    def enqueue(self):
        b.enqueue(self.clip, self.when, 'now', self.channels)

    def test_unselected_disconnected_channels_do_not_block_selected_platform(self):
        self.channels[0]['isDisconnected'] = True
        b.save_json(b.SETTINGS, {'token': 'test', 'selected': {c['service']: c['id'] for c in self.channels}, 'channels': self.channels})
        self.assertEqual(b.targets(['tiktok']), [self.channels[1]])
        with self.assertRaises(b.BufferError):
            b.targets(['youtube'])
        with self.assertRaises(b.BufferError):
            b.targets([])

    def test_new_platform_is_added_without_resending_accepted_platform(self):
        b.enqueue(self.clip, self.when, 'instant', [self.channels[1]])
        with patch.object(b, 'api', side_effect=self.success) as api:
            b.submit(self.clip['key'], self.counts)
            b.enqueue(self.clip, self.when, 'instant', [self.channels[1], self.channels[2]])
            b.submit(self.clip['key'], self.counts)
        self.assertEqual([call.args[1]['input']['channelId'] for call in api.call_args_list], ['1', '2'])
        self.assertEqual(b.accepted_services(self.clip['key']), {'tiktok', 'facebook'})

    def test_unselected_pending_destinations_are_disabled_for_background_worker(self):
        self.enqueue()
        b.enqueue(self.clip, self.when, 'instant', [self.channels[1]])
        with patch.object(b, 'api', side_effect=self.success) as api:
            b.submit(self.clip['key'], self.counts)
            api.assert_called_once()
            self.assertEqual(api.call_args.args[1]['input']['channelId'], '1')
        self.assertEqual(b.backlog_keys(), [])
        self.assertEqual(b.accepted_services(self.clip['key']), {'tiktok'})

    def test_direct_youtube_needs_no_buffer_connection_or_queue(self):
        import youtube_publisher
        channel = {'id': 'direct', 'service': 'youtube', 'provider': 'youtube-direct', 'channel_id': 'yt'}
        with patch.object(youtube_publisher, 'target', return_value=channel), patch.object(b, 'api') as api:
            self.assertEqual(b.targets(['youtube'], 'regular'), [channel])
            self.assertEqual(b.queued_counts([channel]), {})
            api.assert_not_called()
        b.enqueue(self.clip, self.when, 'instant', [channel])
        with patch.object(youtube_publisher, 'upload', return_value={'id': 'video-id', 'status': 'published', 'schedulingType': 'automatic'}) as upload, \
                patch.object(b, 'api') as api:
            self.assertEqual(b.submit(self.clip['key'], {}), ['video-id'])
            b.submit(self.clip['key'], {})
            upload.assert_called_once()
            api.assert_not_called()

    def test_direct_youtube_uncertainty_and_private_upload_never_retry(self):
        import youtube_publisher
        channel = {'id': 'direct', 'service': 'youtube', 'provider': 'youtube-direct', 'channel_id': 'yt'}
        for response in [TimeoutError('network'), {'id': 'private-video', 'status': 'error', 'schedulingType': 'automatic'}]:
            b.STATE.unlink(missing_ok=True)
            b.enqueue(self.clip, self.when, 'instant', [channel])
            with patch.object(youtube_publisher, 'upload', side_effect=response if isinstance(response, Exception) else None,
                              return_value=response) as upload:
                with self.assertRaises(b.BufferError):
                    b.submit(self.clip['key'], {})
                with self.assertRaises(b.BufferError):
                    b.submit(self.clip['key'], {})
                upload.assert_called_once()
            self.assertEqual(b.accepted_services(self.clip['key']), set())

    def test_explicit_youtube_rejection_is_shown_and_can_be_retried(self):
        import youtube_publisher
        channel = {'id': 'direct', 'service': 'youtube', 'provider': 'youtube-direct', 'channel_id': 'yt'}
        b.enqueue(self.clip, self.when, 'instant', [channel])
        with patch.object(youtube_publisher, 'upload', side_effect=youtube_publisher.UploadRejected('YouTube Data API ยังไม่เปิด')):
            with self.assertRaisesRegex(b.BufferError, 'YouTube Data API'):
                b.submit(self.clip['key'], {})
        self.assertEqual(b.read_json(b.STATE, {})['jobs'][self.clip['key']]['channels'][0]['state'], 'pending')

    def test_facebook_chooses_reels_or_regular_video_using_actual_length(self):
        facebook = next(c for c in self.channels if c['service'] == 'facebook')
        for seconds, kind in [(45, 'reel'), (90, 'reel'), (90.01, 'post'), (150, 'post'), (600, 'post')]:
            with self.subTest(seconds=seconds), patch.object(b, 'duration', return_value=seconds):
                value = b.post_input(self.clip, facebook, self.when, 'instant')
                self.assertEqual(value['metadata']['facebook']['type'], kind)
                self.assertEqual(value['assets'][0]['video']['url'], self.clip['link'])
                self.assertTrue(value['text'].startswith('ทดสอบ\n\n'))

    def test_unreadable_video_stays_pending_before_any_facebook_request(self):
        facebook = next(c for c in self.channels if c['service'] == 'facebook')
        b.enqueue(self.clip, self.when, 'now', [facebook])
        with patch.object(b, 'duration', side_effect=RuntimeError('bad file')), patch.object(b, 'api') as api:
            with self.assertRaisesRegex(b.BufferError, 'อ่านความยาวคลิปไม่ได้'):
                b.submit(self.clip['key'], self.counts)
            api.assert_not_called()
        self.assertEqual(b.read_json(b.STATE, {})['jobs'][self.clip['key']]['channels'][0]['state'], 'pending')

    def test_metadata_uses_correct_platform_fields_and_instant_is_share_now(self):
        for channel in self.channels:
            value = b.post_input(self.clip, channel, self.when, 'instant')
            self.assertEqual(value['mode'], 'shareNow')
            self.assertNotIn('dueAt', value)
            self.assertFalse(value['needsApproval'])
            self.assertEqual(value['schedulingType'], 'automatic')
            self.assertIn(channel['service'], value['metadata'])
            self.assertIn('คำอธิบาย #แมว', value['text'])
            if channel['service'] != 'youtube':
                self.assertTrue(value['text'].startswith('ทดสอบ\n\n'))
            else:
                self.assertTrue(value['metadata']['youtube']['title'].startswith('ทดสอบ'))
        value = b.post_input(self.clip, self.channels[0], self.when, 'daily')
        self.assertEqual(value['mode'], 'customScheduled')
        self.assertEqual(value['metadata']['youtube']['categoryId'], '27')
        self.assertFalse(value['metadata']['youtube']['madeForKids'])
        self.assertFalse(value['metadata']['youtube']['isAiGenerated'])
        self.assertGreater(datetime.fromisoformat(value['dueAt']), self.when)

    def test_title_has_no_shorts_suffix_and_ai_flags_are_off(self):
        clip = {**self.clip, 'title': 'ชื่อเรื่อง #shorts', 'text': 'คำอธิบาย\n\n#แมว #shorts #น้องหมอ'}
        for channel in self.channels:
            value = b.post_input(clip, channel, self.when, 'instant')
            self.assertFalse(value['aiAssisted'])
            if channel['service'] == 'youtube':
                self.assertEqual(value['metadata']['youtube']['title'], 'ชื่อเรื่อง')
                self.assertNotIn('#shorts', value['text'])
                self.assertIn('#แมว', value['text'])
                self.assertFalse(value['metadata']['youtube']['isAiGenerated'])
            elif channel['service'] == 'tiktok':
                self.assertFalse(value['metadata']['tiktok']['isAiGenerated'])

    def test_partial_success_is_saved_and_retry_sends_only_remaining_channels(self):
        self.enqueue()
        def partial(query, variables):
            if variables['input']['channelId'] == '1':
                return {'createPost': {'__typename': 'InvalidInputError', 'message': 'invalid'}}
            return self.success(query, variables)
        with patch.object(b, 'api', side_effect=partial):
            with self.assertRaises(b.BufferError):
                b.submit(self.clip['key'], self.counts)
        self.assertEqual(b.read_json(b.STATE, {})['jobs'][self.clip['key']]['channels'][0]['post_id'], 'post-0')
        with patch.object(b, 'api', side_effect=self.success) as api:
            ids = b.submit(self.clip['key'], self.counts)
            self.assertEqual(ids, ['post-0', 'post-1', 'post-2'])
            self.assertEqual(api.call_count, 2)
            b.submit(self.clip['key'], self.counts)
            self.assertEqual(api.call_count, 2)

    def test_full_queue_stays_on_disk_until_space_is_available(self):
        self.enqueue()
        with patch.object(b, 'api', side_effect=self.success) as api:
            with self.assertRaises(b.BufferWaiting):
                b.submit(self.clip['key'], {c['id']: 10 for c in self.channels})
            api.assert_not_called()
            self.assertEqual(b.backlog_keys(), [self.clip['key']])
            b.submit(self.clip['key'], self.counts)
            self.assertEqual(api.call_count, 3)
            self.assertEqual(b.backlog_keys(), [])

    def test_uncertain_result_is_never_automatically_retried(self):
        self.enqueue()
        with patch.object(b, 'api', side_effect=b.BufferUncertain('timeout')) as api:
            with self.assertRaises(b.BufferUncertain):
                b.submit(self.clip['key'], self.counts)
            with self.assertRaises(b.BufferUncertain):
                b.submit(self.clip['key'], self.counts)
            self.assertEqual(api.call_count, 1)

    def test_share_now_does_not_wait_for_scheduled_queue_slots(self):
        b.enqueue(self.clip, self.when, 'instant', self.channels)
        with patch.object(b, 'api', side_effect=self.success) as api:
            b.submit(self.clip['key'], {c['id']: 10 for c in self.channels})
            self.assertEqual(api.call_count, 3)
            self.assertTrue(all(call.args[1]['input']['mode'] == 'shareNow' for call in api.call_args_list))

    def test_saved_sending_state_after_crash_is_not_retried(self):
        self.enqueue()
        state = b.read_json(b.STATE, {})
        state['jobs'][self.clip['key']]['channels'][0]['state'] = 'sending'
        b.save_json(b.STATE, state)
        with patch.object(b, 'api') as api, self.assertRaises(b.BufferUncertain):
            b.submit(self.clip['key'], self.counts)
        api.assert_not_called()

    def test_incomplete_success_response_is_not_retried(self):
        self.enqueue()
        with patch.object(b, 'api', return_value={'createPost': {'__typename': 'PostActionSuccess', 'post': {}}}) as api:
            with self.assertRaises(b.BufferUncertain):
                b.submit(self.clip['key'], self.counts)
            with self.assertRaises(b.BufferUncertain):
                b.submit(self.clip['key'], self.counts)
            self.assertEqual(api.call_count, 1)

    def test_buffer_notification_or_remote_error_does_not_report_success(self):
        self.enqueue()
        value = self.success('', {'input': {'channelId': '0'}})
        value['createPost']['post']['schedulingType'] = 'notification'
        with patch.object(b, 'api', return_value=value) as api:
            with self.assertRaises(b.BufferError):
                b.submit(self.clip['key'], self.counts)
            with self.assertRaises(b.BufferError):
                b.submit(self.clip['key'], self.counts)
            self.assertEqual(api.call_count, 1)

    def test_google_drive_links_are_converted_and_checked_as_mp4(self):
        response = io.BytesIO(b'\x00\x00\x00\x20ftypisom' + b'0' * 64)
        response.headers = {'Content-Type': 'video/mp4'}
        with patch.object(b.urllib.request, 'urlopen', return_value=response):
            link = b.media_url('https://drive.google.com/file/d/abc-123/view')
        self.assertIn('drive.usercontent.google.com/download?', link)
        self.assertIn('id=abc-123', link)
        response = io.BytesIO(b'<html>sign in</html>')
        response.headers = {'Content-Type': 'text/html'}
        with patch.object(b.urllib.request, 'urlopen', return_value=response), self.assertRaises(b.BufferError):
            b.media_url('https://example.com/video')

    def test_queue_counts_paginate_using_only_pending_posts(self):
        page1 = {'posts': {'edges': [{'node': {'channelId': '0'}}], 'pageInfo': {'hasNextPage': True, 'endCursor': 'next'}}}
        page2 = {'posts': {'edges': [{'node': {'channelId': '1'}}], 'pageInfo': {'hasNextPage': False}}}
        with patch.object(b, 'api', side_effect=[page1, page2]) as api:
            self.assertEqual(b.queued_counts(self.channels), {'0': 1, '1': 1, '2': 0})
            self.assertEqual(api.call_args.args[1]['after'], 'next')
            self.assertEqual(api.call_args.args[1]['input']['filter']['status'], ['scheduled', 'sending'])

    def test_connection_selects_only_unambiguous_channels_and_never_exposes_key_in_result(self):
        with patch.object(b, 'discover', return_value=self.channels):
            channels, selected = b.save_connection('secret-key')
        self.assertEqual(len(selected), 3)
        self.assertNotIn('secret-key', str(channels))
        self.assertNotIn('secret-key', str(selected))

