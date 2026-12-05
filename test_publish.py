import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import nongmor
import recap
import youtube_publisher


class PublishTests(unittest.TestCase):
    def test_upload_explains_missing_drive_configuration(self):
        error = subprocess.CalledProcessError(1, ['rclone'], stderr='didn\'t find section in config file ("gdrive")')
        clip = self.root / 'clip.mp4'
        clip.write_bytes(b'video')
        with patch.object(nongmor, 'rclone', return_value='rclone'), patch.object(nongmor, 'stream_command', side_effect=error):
            with self.assertRaisesRegex(RuntimeError, 'ยังไม่ได้เชื่อมต่อ Google Drive'):
                nongmor.upload_clip(clip, 'nongmor-test')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.channels = [{'id': s, 'service': s, 'organizationId': 'org'} for s in nongmor.buffer_publisher.SERVICES]
        for name, value in [('targets', self.channels), ('queued_counts', {c['id']: 0 for c in self.channels}), ('media_url', None)]:
            p = patch.object(nongmor.buffer_publisher, name, side_effect=(lambda link: link) if name == 'media_url' else None, return_value=value)
            p.start()
            self.addCleanup(p.stop)

        for target, name, value in [(nongmor.buffer_publisher, 'STATE', self.root / 'jobs.json'),
                                    (nongmor.buffer_publisher, 'duration', 45), (youtube_publisher, 'video_info', (45, 1080, 1920))]:
            p = patch.object(target, name, return_value=value) if name in {'duration', 'video_info'} else patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(nongmor.buffer_publisher, 'api', side_effect=lambda query, variables: {'createPost': {
            '__typename': 'PostActionSuccess', 'post': {'id': variables['input']['channelId'] + '-post',
                                                      'status': 'scheduled', 'schedulingType': 'automatic'}}})
        p.start()
        self.addCleanup(p.stop)

        for target, name, value in ((recap, 'FINAL', self.root), (nongmor, 'POSTED', self.root / 'posted.txt')):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def clip(self, key, link=''):
        path = self.root / f'คลิป ({key}).mp4'
        path.write_bytes(b'video')
        path.with_suffix('.txt').write_text('ชื่อ\n\nคำอธิบาย\n\n#แมว\n\n----- เครดิต -----\n' +
                                          (nongmor.LINK_MARK + link if link else ''), encoding='utf-8')
        return path

    def schedule_success(self, *args, **kwargs):
        nongmor.buffer_publisher.enqueue(*args[:4])
        return nongmor.buffer_publisher.submit(args[0]['key'], args[4], kwargs.get('progress'))

    def test_long_facebook_video_gets_highlight_reel_linking_full_post(self):
        self.clip('long-abc', 'https://example.com/full')
        sent, external = [], {'link': None}

        def api(query, variables):
            if 'externalLink' in query:
                return {'post': {'externalLink': external['link']}}
            sent.append(variables['input'])
            return {'createPost': {'__typename': 'PostActionSuccess', 'post': {
                'id': variables['input']['channelId'] + f'-{len(sent)}', 'status': 'scheduled', 'schedulingType': 'automatic'}}}
        facebook = [c for c in self.channels if c['service'] == 'facebook']
        with patch.object(nongmor.buffer_publisher, 'api', side_effect=api), patch.object(nongmor, 'duration', return_value=300),                 patch.object(nongmor.buffer_publisher, 'targets', return_value=facebook), \
                patch.object(nongmor.buffer_publisher, 'duration', side_effect=lambda p: 80 if 'reel' in str(p) else 300), \
                patch.object(nongmor, 'highlight_video') as cut, \
                patch.object(nongmor, 'upload_clip', return_value='https://example.com/reel') as upload, \
                patch.object(nongmor, 'schedule', side_effect=self.schedule_success):
            self.assertEqual(len(nongmor.publish_pending(services=['facebook'], log=lambda _: None)), 1)
            self.assertEqual([s['metadata']['facebook']['type'] for s in sent], ['post'])  # ยังไม่มีลิงก์คลิปเต็ม Reel รอ
            self.assertEqual(nongmor.buffer_publisher.backlog_keys(), ['long-abc-reel'])
            external['link'] = 'https://www.facebook.com/page/videos/1'
            nongmor.buffer_publisher.submit('long-abc-reel', {})
            nongmor.buffer_publisher.submit('long-abc-reel', {})  # ซ้ำไม่ส่งซ้ำ
            cut.assert_called_once()
            self.assertEqual(upload.call_args.args[1], 'long-abc-reel')
        reel = sent[1]
        self.assertEqual(len(sent), 2)
        self.assertEqual(reel['metadata']['facebook'], {'type': 'reel', 'firstComment': 'ดูคลิปเต็มได้ที่นี่ https://www.facebook.com/page/videos/1'})
        self.assertEqual(reel['assets'][0]['video']['url'], 'https://example.com/reel')
        self.assertEqual(nongmor.buffer_publisher.backlog_keys(), [])

    def test_post_has_only_title_description_and_tags(self):
        path = self.clip('long-old')  # ไฟล์เก่าที่มีเครดิตต่อท้ายแฮชแท็ก
        path.with_suffix('.txt').write_text('ชื่อ\n\nคำอธิบาย\n\n#แมว\n\nเพลงและเสียงประกอบ:\nเพลง: ใครสักคน\n\n----- เครดิต -----\n', encoding='utf-8')
        clip = nongmor.pending_clips()[0]
        self.assertEqual((clip['title'], clip['text']), ('ชื่อ', 'คำอธิบาย\n\n#แมว'))

    def test_missing_link_is_pending_but_posted_and_missing_video_are_excluded(self):
        self.clip('nongmor-new')
        self.clip('nongmor-posted', 'https://example.com/posted')
        self.clip('nongmor-missing').unlink()
        nongmor.POSTED.write_text('nongmor-posted\n', encoding='utf-8')
        self.assertEqual([c['key'] for c in nongmor.pending_clips()], ['nongmor-new'])

    def test_retry_upload_is_saved_before_scheduling_and_not_repeated(self):
        path = self.clip('nongmor-new')
        with patch.object(nongmor, 'upload_clip', return_value='https://example.com/video') as upload, \
                patch.object(nongmor, 'schedule', side_effect=RuntimeError('ลองใหม่')):
            self.assertEqual(nongmor.publish_pending(log=lambda _: None), [])
            self.assertEqual(upload.call_count, 1)
            self.assertEqual(upload.call_args.args, (path, 'nongmor-new'))
        self.assertEqual(nongmor.pending_clips()[0]['link'], 'https://example.com/video')
        with patch.object(nongmor, 'upload_clip') as upload, patch.object(nongmor, 'schedule', side_effect=self.schedule_success) as schedule:
            self.assertEqual(len(nongmor.publish_pending()), 1)
            upload.assert_not_called()
            schedule.assert_called_once()
        self.assertEqual(nongmor.pending_clips(), [])

    def test_failed_upload_stays_pending_and_never_schedules(self):
        self.clip('nongmor-new')
        with patch.object(nongmor, 'upload_clip', side_effect=RuntimeError('เน็ตหลุด')), \
                patch.object(nongmor, 'schedule') as schedule:
            self.assertEqual(nongmor.publish_pending(log=lambda _: None), [])
            schedule.assert_not_called()
        self.assertEqual(len(nongmor.pending_clips()), 1)

    def test_custom_intervals_and_daily_schedule(self):
        self.clip('nongmor-first', 'https://example.com/first')
        self.clip('nongmor-second', 'https://example.com/second')
        for mode, minutes in [('now', 5), ('now', 15), ('now', 30), ('daily', 24 * 60)]:
            with self.subTest(mode=mode), patch.object(nongmor, 'schedule', side_effect=self.schedule_success) as schedule:
                nongmor.POSTED.unlink(missing_ok=True)
                nongmor.buffer_publisher.STATE.unlink(missing_ok=True)
                nongmor.publish_pending(mode, interval_minutes=minutes)
                times = [call.args[1] for call in schedule.call_args_list]
                self.assertEqual(len(times), 2)
                self.assertEqual((times[1] - times[0]).total_seconds(), minutes * 60)

    def test_prime_window_is_1930_to_2130_with_at_most_two_a_day_on_all_platforms(self):
        from datetime import timedelta
        from zoneinfo import ZoneInfo
        for k in range(3):
            self.clip(f'nongmor-p{k}', f'https://example.com/{k}')
        with patch.object(nongmor, 'schedule', side_effect=self.schedule_success) as schedule:
            nongmor.publish_pending('prime')
        calls = schedule.call_args_list
        times = [c.args[1].astimezone(ZoneInfo('Asia/Bangkok')) for c in calls]
        self.assertEqual(len(times), 3)
        for when, call in zip(times, calls):
            self.assertTrue(19 * 60 + 30 <= when.hour * 60 + when.minute <= 21 * 60 + 30, when)
            self.assertEqual(call.args[2], 'prime')
            self.assertEqual({c['service'] for c in call.args[3]}, set(nongmor.buffer_publisher.SERVICES))
        days = [w.date() for w in times]
        self.assertTrue(all(days.count(d) <= 2 for d in days))
        self.assertEqual(len(set(times)), 3)
        self.clip('nongmor-p3', 'https://example.com/3')  # รอบถัดไปนับงานที่ตั้งไว้แล้ว ไม่ชนช่องเวลาเดิม
        with patch.object(nongmor, 'schedule', side_effect=self.schedule_success) as schedule:
            nongmor.publish_pending('prime')
        later = schedule.call_args_list[-1].args[1].astimezone(ZoneInfo('Asia/Bangkok'))
        self.assertNotIn(later, times)
        self.assertTrue(all(abs((later - w).total_seconds()) >= 3600 for w in times))

    def test_batch_auto_queues_each_finished_clip_to_all_platforms(self):
        made = [(self.root / 'ก (nongmor-a).mp4', {'length': {'max': 75}}), (self.root / 'ข (nongmor-b).mp4', {'length': {'max': 170}})]
        with patch.object(nongmor, 'make_doctor', side_effect=list(made)), patch.object(nongmor, 'publish_pending', return_value=[{}]) as pub:
            got, errors = nongmor.make_doctor_auto(2, log=lambda _: None)
        self.assertEqual((len(got), errors), (2, []))
        self.assertEqual([c.args[0] for c in pub.call_args_list], ['prime', 'prime'])
        self.assertEqual([c.kwargs['selected_paths'] for c in pub.call_args_list], [[made[0][0].name], [made[1][0].name]])
        self.assertTrue(all(c.kwargs['services'] is None for c in pub.call_args_list))
        with patch.object(nongmor, 'make_doctor', side_effect=list(made)), patch.object(nongmor, 'publish_pending') as pub:
            nongmor.make_doctor_auto(2, log=lambda _: None, auto_post=False)
        pub.assert_not_called()

    def test_default_sends_all_without_spacing_and_rejects_short_interval(self):
        self.clip('nongmor-first', 'https://example.com/first')
        self.clip('nongmor-second', 'https://example.com/second')
        with patch.object(nongmor, 'schedule', side_effect=self.schedule_success) as schedule:
            nongmor.publish_pending()
            times = [call.args[1] for call in schedule.call_args_list]
            self.assertLess(abs((times[1] - times[0]).total_seconds()), 10)
        for value in [0, 4, None, float('nan'), float('inf')]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                nongmor.publish_pending('now', interval_minutes=value)

    def test_selected_posts_never_include_unselected_clips(self):
        chosen = self.clip('nongmor-first', 'https://example.com/first')
        self.clip('nongmor-second', 'https://example.com/second')
        with patch.object(nongmor, 'schedule', side_effect=self.schedule_success) as schedule:
            nongmor.publish_pending(selected_paths=[chosen.name])
            self.assertEqual(schedule.call_count, 1)
            self.assertEqual(schedule.call_args.args[0]['key'], 'nongmor-first')
            nongmor.publish_pending(selected_paths=[])
            self.assertEqual(schedule.call_count, 1)
        self.assertEqual([c['key'] for c in nongmor.pending_clips()], ['nongmor-second'])

    def test_posting_only_one_platform_keeps_other_platforms_available(self):
        self.clip('nongmor-new', 'https://example.com/video')
        for service in ['tiktok', 'facebook', 'youtube']:
            channels = [c for c in self.channels if c['service'] == service]
            with patch.object(nongmor.buffer_publisher, 'targets', return_value=channels):
                self.assertEqual(len(nongmor.publish_pending(services=[service], log=lambda _: None)), 1)
            self.assertEqual(nongmor.pending_clips([service]), [])
            self.assertEqual(nongmor.buffer_publisher.accepted_services('nongmor-new'),
                             set(['tiktok', 'facebook', 'youtube'][:['tiktok', 'facebook', 'youtube'].index(service) + 1]))
        self.assertEqual(nongmor.pending_clips(), [])

    def test_regular_youtube_only_does_not_upload_or_check_google_drive_link(self):
        self.clip('nongmor-regular')
        channel = {'id': 'direct', 'service': 'youtube', 'provider': 'youtube-direct', 'channel_id': 'channel'}
        with patch.object(nongmor.buffer_publisher, 'targets', return_value=[channel]), \
                patch.object(youtube_publisher, 'upload', return_value={'id': 'yt-video', 'status': 'published', 'schedulingType': 'automatic'}), \
                patch.object(nongmor, 'upload_clip') as drive, patch.object(nongmor.buffer_publisher, 'media_url') as link:
            self.assertEqual(len(nongmor.publish_pending(services=['youtube'], youtube_kind='regular', log=lambda _: None)), 1)
            drive.assert_not_called()
            link.assert_not_called()
        self.assertEqual(nongmor.pending_clips(['youtube']), [])
        self.assertEqual(len(nongmor.pending_clips(['tiktok'])), 1)

    def test_long_short_is_skipped_but_other_selected_platforms_are_sent(self):
        self.clip('nongmor-long', 'https://example.com/video')
        events = []
        with patch.object(youtube_publisher, 'video_info', return_value=(300, 1080, 1920)), \
                patch.object(nongmor.buffer_publisher, 'targets', return_value=[c for c in self.channels if c['service'] in {'youtube', 'facebook'}]):
            self.assertEqual(len(nongmor.publish_pending(services=['youtube', 'facebook'], log=lambda _: None,
                             progress=lambda *args, **kwargs: events.append(args))), 1)
        self.assertEqual(nongmor.buffer_publisher.accepted_services('nongmor-long'), {'facebook'})
        self.assertTrue(any('ข้าม YouTube Shorts' in args[2] for args in events))

    def test_empty_destinations_are_rejected_before_upload(self):
        with patch.object(nongmor, 'upload_clip') as upload, self.assertRaisesRegex(ValueError, 'เลือกปลายทาง'):
            nongmor.publish_pending(services=[])
        upload.assert_not_called()


if __name__ == '__main__':
    unittest.main()
