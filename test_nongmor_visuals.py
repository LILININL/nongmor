import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import app
import nongmor
import recap

recap.STATE_WRITES = False  # 2026-10-31f: unit tests ห้ามเขียน ai-rotation.json จริง


def _jpeg(color='blue'):
    raw = io.BytesIO()
    Image.new('RGB', (20, 20), color).save(raw, format='JPEG')
    return raw.getvalue()


def _timed(rows):
    """ฉากพร้อมเวลา (แต่ละฉาก 3 วิ ห่างกัน 0.15 วิ) แบบที่ produce() ส่งให้ load_photos หลังพากย์เสียง"""
    t, out = nongmor.LEAD, []
    for r in rows:
        out.append({'text': r.get('text', 'ประโยคทดสอบ'), 'lines': [r.get('text', 'ประโยคทดสอบ')], **r, 't': round(t, 2), 'end': round(t + 3, 2)})
        t += 3.15
    return out


class DoctorVisualTests(unittest.TestCase):
    def setUp(self):
        # 2026-11-03: ขั้นภาพข่าว (เรียก AI ค้นเว็บ) มีเทสต์แยกใน test_news_photos.py ชุดนี้ทดสอบคลังฟรีเดิม
        news = patch.object(nongmor, 'news_pool', return_value=({}, []))
        news.start()
        self.addCleanup(news.stop)

    # 2026-11-01a: กฎเปิดคลิป ตัวเลข hook และผู้ตัดสินชื่อคลิป
    def test_angle_and_title_pick_survive_cleaning(self):
        record = {'chosen': None, 'rounds': 2}
        plan = nongmor.clean_plan({'title': 'ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?',
                                   'angle': {'belief': 'ก' * 150, 'contradiction': 42}, 'title_pick': record,
                                   'segments': [{'lines': ['บทพูด']} for _ in range(4)]})
        self.assertEqual(plan['angle'], {'belief': 'ก' * 120, 'contradiction': '42', 'thai_link': '', 'question': ''})
        self.assertEqual(plan['title_pick'], record)
        plan['angle'] = 'invalid'
        self.assertIsNone(nongmor.clean_meta(plan)['angle'])

    def test_opening_numbers_and_hook_rules(self):
        lines = ['ปลาตัวนี้อ้าปาก…ตรงลิ้นดันมีตาจ้องมา!',
                 'แต่มันไม่ใช่ลิ้นเลย แล้วมันคืออะไร?', 'เดี๋ยวเฉลยครับ', 'รายละเอียด']
        plan = {'title': 'ฝน 90 มม. ทำไมทั้งเมืองจมน้ำ?', 'hook': 'ลิ้นปลาหายไปไหน!?',
                'segments': [{'lines': [l]} for l in lines]}
        self.assertEqual(nongmor.opening_issues(plan), [])
        plan['segments'][0]['lines'] = ['เมื่อปี 2010 ที่รัสเซีย...']
        self.assertTrue(any('ประโยคแรก' in x for x in nongmor.opening_issues(plan)))
        plan['segments'][0]['lines'] = [lines[0]]
        plan['segments'][1]['lines'] = ['แต่ในปี 2010 เกิดอะไรขึ้น?']
        self.assertTrue(any('ประโยคที่ 2 มีรายละเอียดข่าว' in x for x in nongmor.opening_issues(plan)))
        self.assertTrue(nongmor.number_issues(plan))
        plan['segments'][3]['lines'] = ['ฝนตก 90 มม.']
        self.assertEqual(nongmor.number_issues(plan), [])
        self.assertFalse(nongmor.hook_ok('ลิ้นปลาหายไปไหน'))
        self.assertFalse(nongmor.hook_ok('ลิ้นปลาหายไปไหน!?', 'ลิ้นปลาหายไปไหน!?'))
        self.assertFalse(nongmor.hook_ok('ลิ้นปลาหายไปไหน!?', 'ลิ้นปลาหายไปไหน!? แล้วเกิดอะไร'))
        self.assertTrue(nongmor.hook_ok('ลิ้นปลาหายไปไหน!?'))
        for prompt in (nongmor.DOCTOR_PROMPT, nongmor.REVIEW_PROMPT, nongmor.CRITIC_PROMPT):
            self.assertIn('ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?', prompt)
            self.assertIn('ชัดเจน', prompt)

    def test_pick_title_filters_spoilers_and_uses_second_ai(self):
        titles = ['ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?',
                  'ฟ้าผ่าครั้งเดียว ทำไมยาวได้หลายร้อยกิโล?',
                  'ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?',
                  'แมลงบินเข้าโคมไฟแล้วหายไป มันไปไหน?',
                  'สายฟ้าครั้งเดียวพาดไกล 829 กิโลเมตร']
        plan = {'title': titles[0], 'hook': 'นึกว่าแก๊สรั่ว!?',
                'reveal': {'answer': '829 กิโลเมตร', 'scene': 5},
                'segments': [{'lines': ['บทพูด']} for _ in range(8)]}
        gen = {'candidates': [{'formula': f, 'title': t, 'hook': 'ลิ้นปลาหายไปไหน!?'}
                              for f, t in zip(('contrast', 'scene', 'compare', 'myth', 'mystery'), titles)]}
        scores = {'candidates': [{'i': i, 'stop': 5 if i == 2 else 4, 'relatable': 5, 'natural': 5,
                                  'clarity': 2 if i == 1 else 5, 'spoils': False, 'grammar_ok': True, 'what_happened': 'ยานญี่ปุ่นลงดวงจันทร์ได้แต่ล้มหัวทิ่ม'} for i in range(6)]}
        with patch.object(nongmor, 'ask_ai', side_effect=[gen, scores]) as ask, \
                patch.object(recap, 'ai_ready', return_value=True), patch.object(recap, 'LAST_AI', 'claude'):
            out = nongmor.pick_title(plan, 'auto', lambda _: None)
        self.assertEqual(out['title'], titles[2])
        self.assertEqual(out['title_pick']['writer'], 'claude')
        self.assertNotEqual(out['title_pick']['judge'], 'claude')
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(out['title_pick']['candidates'][4]['rejected'], 'spoiler')
        self.assertEqual(out['title_pick']['candidates'][1]['rejected'], 'clarity < 4')

    def test_pick_title_skips_bad_candidates_and_survives_judge_failure(self):
        plan = {'title': 'ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?', 'hook': 'นึกว่าแก๊สรั่ว!?',
                'segments': [{'lines': ['บทพูด']} for _ in range(4)]}
        title = 'ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?'
        gen = {'candidates': ['พัง', {'title': ''}, {'formula': 'scene', 'title': title, 'hook': 'ยานหัวทิ่ม!?'}]}
        high = {'candidates': [{'i': i, 'stop': 5, 'relatable': 4, 'natural': 4, 'clarity': 5, 'spoils': False, 'grammar_ok': True, 'what_happened': 'ยานญี่ปุ่นลงดวงจันทร์ได้แต่ล้มหัวทิ่ม'} for i in range(2)]}
        with patch.object(nongmor, 'ask_ai', side_effect=[gen, RuntimeError('judge offline'), high]) as ask, \
                patch.object(recap, 'ai_ready', return_value=True):
            out = nongmor.pick_title(plan, 'claude', lambda _: None)
        self.assertEqual(ask.call_count, 3)
        self.assertEqual(ask.call_args_list[2].args[1], 'auto')
        self.assertIn(out['title'], (title, plan['title']))
        self.assertTrue(all(nongmor.hook_ok(nongmor.short_hook(h)) and '…' not in nongmor.short_hook(h)
                            for h in ('ฝนกว่า 90 มม. ถล่มเมือง', 'พืชผลพังยับเยิน ฝนช่วยทันไหมนะ!?', 'ฟ้าผ่ายาวมาก')))

    def test_vague_or_awkward_titles_and_generic_line2_are_rejected(self):
        for bad in ('ฝนยุคโบราณ มีใครจดตัวเลขไว้ก่อนใคร?', 'ถ้าคุณจ่ายค่ากับข้าว ได้แบงก์ปีแรกปลอม?'):
            self.assertTrue(nongmor.title_clarity_issues(bad), bad)
        for good in ('ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?', 'ฟ้าผ่าครั้งเดียว ทำไมยาวได้หลายร้อยกิโล?', 'ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?',
                     'แมลงบินเข้าโคมไฟแล้วหายไป มันไปไหน?', 'สัตว์ในทะเลสาบนี้ตายแล้วแข็งเป็นหิน ทำไม?'):
            self.assertEqual(nongmor.title_clarity_issues(good), [], good)
        self.assertTrue(nongmor.vague_paraphrase('มีคนจดอะไรบางอย่าง'))
        self.assertFalse(nongmor.vague_paraphrase('ฝนตก 4 ชั่วโมงแล้วน้ำท่วมทั้งเมือง'))
        segs = lambda l2, l1='ปลาอ้าปากมา ดันมีตาจ้องกลับมา!': {'segments': [{'lines': [l1]}, {'lines': [l2]}, {'lines': ['เดี๋ยวเฉลยครับ']}, {'lines': ['ก']}]}
        self.assertTrue(any('ลอย' in x for x in nongmor.opening_issues(segs('แต่มันไม่ได้ธรรมดาอย่างที่เห็นเลยนะ?'))))
        self.assertEqual(nongmor.opening_issues(segs('แต่มันไม่ใช่ลิ้นเลย แล้วมันคืออะไร?')), [])
        self.assertTrue(any('เกิน 40' in x for x in nongmor.opening_issues(segs('แต่มันไม่ใช่ลิ้น?', 'ดินกองหนึ่งถูกเขี่ยออก แล้วเหรียญหน้าคนแปลกๆ ก็โผล่มา!'))))

    def test_judge_rejects_ungrammatical_or_vague_paraphrase(self):
        titles = ['ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?', 'ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?', 'แมลงบินเข้าโคมไฟแล้วหายไป มันไปไหน?']
        plan = {'title': 'สัตว์ในทะเลสาบนี้ตายแล้วแข็งเป็นหิน ทำไม?', 'hook': 'นึกว่าแก๊สรั่ว!?', 'segments': [{'lines': ['บทพูด']} for _ in range(4)]}
        gen = {'candidates': [{'formula': 'scene', 'title': t, 'hook': 'ยานหัวทิ่ม!?'} for t in titles]}
        good = 'ยานญี่ปุ่นลงดวงจันทร์ได้แต่ล้มหัวทิ่ม'
        sc = [dict(i=0, stop=5, relatable=5, natural=5, clarity=5, spoils=False, grammar_ok=False, what_happened=good),
              dict(i=1, stop=4, relatable=4, natural=4, clarity=4, spoils=False, grammar_ok=True, what_happened=good),
              dict(i=2, stop=5, relatable=5, natural=5, clarity=5, spoils=False, grammar_ok=True, what_happened='มีอะไรบางอย่างหายไป'),
              dict(i=3, stop=5, relatable=5, natural=3, clarity=5, spoils=False, grammar_ok=True, what_happened=good)]
        with patch.object(nongmor, 'ask_ai', side_effect=[gen, {'candidates': sc}]), patch.object(recap, 'ai_ready', return_value=True):
            out = nongmor.pick_title(plan, 'claude', lambda _: None)
        rej = [c['rejected'] for c in out['title_pick']['candidates']]
        self.assertEqual(out['title'], titles[1])
        self.assertEqual(rej, ['ungrammatical', None, 'vague paraphrase', 'natural < 4'])

    def test_genre_mismatch_repicks_with_same_writer(self):
        a = {'title': 'เหรียญทองโรมันมาโผล่ใต้ดินอินเดียได้ยังไง?', 'segments': [{'lines': ['ก']}]}
        b = {'title': 'ดาวเคราะห์นี้ฝนตกเป็นเหล็ก ทำไม?', 'segments': [{'lines': ['ข']}]}
        with patch.object(nongmor, 'ask_ai', side_effect=[{'match': False, 'why': 'โบราณคดี'}, b, {'match': True, 'why': 'อวกาศ'}]) as ask, \
                patch.object(nongmor, 'clean_plan', side_effect=lambda p: p), patch.object(recap, 'ai_ready', return_value=True):
            out = nongmor.ensure_genre(dict(a), 'อวกาศ/ดาราศาสตร์', 'PROMPT', 'codex', True, lambda _: None)
        self.assertEqual(out['title'], b['title'])
        self.assertTrue(out['genre_check']['match'])
        self.assertEqual(len(out['genre_check']['tries']), 2)
        self.assertEqual(ask.call_args_list[1].args[1], 'codex')
        self.assertNotEqual(ask.call_args_list[0].args[1], 'codex')

    def test_fix_opening_rewrites_long_or_generic_first_lines_only(self):
        plan = {'title': 'ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?', 'segments': [{'lines': ['ดินกองหนึ่งถูกเขี่ยออก แล้วเหรียญหน้าคนแปลกๆ ก็โผล่มา!']},
                {'lines': ['แต่มันไม่ได้ธรรมดาอย่างที่เห็นเลยนะ?']}, {'lines': ['เดี๋ยวเฉลยครับ']}, {'lines': ['ฉากสี่']}]}
        new = {'lines': ['ยานลงจอดได้ แต่ดันหัวทิ่มดิน!', 'แต่ทำไมเครื่องยนต์หลักถึงดับ?', 'เดี๋ยวเฉลยครับ']}
        with patch.object(nongmor, 'ask_ai', return_value=new), patch.object(nongmor, 'check_plan', side_effect=lambda p: nongmor.opening_issues(p)):
            out = nongmor.fix_opening(plan, 'claude', lambda _: None)
        self.assertEqual([s['lines'][0] for s in out['segments'][:3]], new['lines'])
        self.assertEqual(out['segments'][3]['lines'], ['ฉากสี่'])
        self.assertEqual(out['opening_fix']['after'], [])
        with patch.object(nongmor, 'ask_ai', return_value={'lines': ['ยาว' * 30, 'ก?', 'ข']}), patch.object(nongmor, 'check_plan', side_effect=lambda p: nongmor.opening_issues(p)):
            self.assertIs(nongmor.fix_opening(plan, 'claude', lambda _: None), plan)

    def test_pick_title_retries_once_and_preserves_plan_on_error(self):
        plan = {'title': 'ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?', 'hook': 'นึกว่าแก๊สรั่ว!?',
                'segments': [{'lines': ['บทพูด']} for _ in range(4)]}
        title = 'ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?'
        gen = {'candidates': [{'formula': 'scene', 'title': title, 'hook': 'ลิ้นปลาหายไปไหน!?'}]}
        low = {'candidates': [{'i': i, 'stop': 3, 'relatable': 3, 'natural': 4, 'clarity': 4, 'spoils': False, 'grammar_ok': True, 'what_happened': 'ยานญี่ปุ่นลงดวงจันทร์ได้แต่ล้มหัวทิ่ม'} for i in range(2)]}
        high = {'candidates': [{'i': 0, 'stop': 5, 'relatable': 5, 'natural': 5, 'clarity': 5, 'spoils': False, 'grammar_ok': True, 'what_happened': 'ยานญี่ปุ่นลงดวงจันทร์ได้แต่ล้มหัวทิ่ม'}]}
        with patch.object(nongmor, 'ask_ai', side_effect=[gen, low, gen, high]) as ask, patch.object(recap, 'ai_ready', return_value=True):
            out = nongmor.pick_title(plan, 'claude', lambda _: None)
        self.assertEqual(ask.call_count, 4)
        self.assertEqual(out['title'], title)
        self.assertEqual(out['title_pick']['rounds'], 2)
        snapshot = json.loads(json.dumps(plan))
        for result in (RuntimeError('offline'), {}, {'candidates': None}):
            with patch.object(nongmor, 'ask_ai', side_effect=result if isinstance(result, Exception) else None,
                              return_value=result):
                self.assertIs(nongmor.pick_title(plan, 'claude', lambda _: None), plan)
                self.assertEqual(plan, snapshot)

    def test_minutes_update_and_create_library_are_separate_tabs(self):
        self.assertEqual(app.duration_hint(150), '**ความยาวประมาณ 2 นาที 30 วินาที**')
        self.assertEqual(app.duration_hint(600), '**ความยาวประมาณ 10 นาที 0 วินาที**')
        self.assertIn('ระบุ', app.duration_hint(None))
        children = next(item for item in app.ui.config['layout']['children'] if item['id'] == app.main_tabs._id)['children']
        components = {c['id']: c for c in app.ui.config['components']}
        self.assertEqual([components[t['id']]['props']['label'] for t in children], ['สร้างคลิป', 'คลังคลิป'])

    def test_duration_has_no_upper_bound_and_long_plans_are_accepted(self):
        self.assertTrue(app.clip_hours.allow_custom_value, 'ชั่วโมงพิมพ์เกินรายการได้ = ไม่มีเพดาน')
        self.assertEqual(app.total_seconds(2, 0, 0), 7200)
        self.assertEqual(app.total_seconds('25', 0, 0), 90000)

    def test_clock_picker_sends_total_seconds_and_short_values_round_up_without_error(self):
        # 2026-11-01: ผู้ใช้ใส่ 1 ในช่องวินาทีเดิมแล้วเจอ error อังกฤษ "Value 1 is less than minimum value 15"
        self.assertEqual(app.total_seconds(1, 2, 3), 3723)
        self.assertEqual(app.total_seconds(0, 0, 0), 0)
        self.assertEqual(app.total_seconds(None, '', 'x'), 0)
        self.assertEqual(app.clip_seconds(app.make_doctor, app.total_seconds(0, 0, 1)), 15)
        self.assertEqual(app.clip_seconds(app.make_doctor, 0), 0, '00:00:00 = อัตโนมัติ')
        self.assertIn('ปัดขึ้น', app.duration_hint(1))
        self.assertEqual(app.duration_hint(3723), '**ความยาวประมาณ 1 ชั่วโมง 2 นาที 3 วินาที**')
        for picker in (app.clip_hours, app.clip_minutes, app.clip_secs):
            self.assertEqual(picker.preprocess(1), 1, 'ค่าเลขน้อยต้องไม่ถูกหน้าเว็บปฏิเสธ')
        got = []
        run = app.timed(lambda topic, seconds, voice, ai: iter([got.append((topic, seconds, voice, ai))]), 1)
        list(run('หัวข้อ', 0, 1, 30, 'เสียง', 'ai'))
        self.assertEqual(got, [('หัวข้อ', 90, 'เสียง', 'ai')])

    def test_long_plans_are_accepted(self):
        plan = {'title': 'เรื่องยาว', 'segments': [{'lines': ['บทพูด'], 'pose': 'base'} for _ in range(300)]}
        self.assertIs(nongmor.clean_plan(plan), plan)

    def test_long_script_prompt_scales_and_requests_photos_for_news_and_stories(self):
        # ความยาวที่ผู้ใช้ตั้งเอง (1200 วิ) ต้องไปถึง prompt เขียนบท: จำนวนฉากตามความยาว + ภาพจริง 45-60% + คำค้นสำรอง + cold open
        # (prompt เขียนบท = คำขอแรก · หลังจากนั้นมีรอบเติมบท/ตรวจ hook/เช็กความยาว ±5% ซึ่งใช้ ask_ai ตัวเดียวกัน)
        rot = recap.AI_ROTATION.read_bytes() if recap.AI_ROTATION.is_file() else None
        for task in (nongmor.TOPIC_TASK.format(topic='ข่าว', genre='ข่าว', angle='x'),
                     nongmor.STORY_TASK.format(text='เรื่องเล่า')):
            with tempfile.TemporaryDirectory() as d, patch.object(nongmor, 'history_titles', return_value=[]), \
                    patch.object(nongmor, 'ask_ai', side_effect=lambda *a, **k: {'title': 't', 'segments': [{'lines': ['x']} for _ in range(3)]}) as ai, \
                    patch.object(nongmor, 'fit_length', side_effect=lambda plan, *args: plan):
                plan = nongmor.write_plan(Path(d), task, 1200, 'auto', lambda _: None, web=False)
                prompt = ai.call_args_list[0].args[0]
                self.assertIn('300-400 ฉาก', prompt)
                self.assertIn('45-60%', prompt)
                self.assertIn('photo_alt', prompt)
                self.assertIn('cold open', prompt)
                self.assertIn('ผู้ใช้กำหนดเอง 1200 วินาที', prompt)
                self.assertTrue(any('1200 วินาที (ผู้ใช้กำหนดเอง)' in c.args[0] for c in ai.call_args_list))  # บทสั้นกว่า ±5% = ขอเติมบทอีกรอบ
                self.assertEqual(plan['length']['mode'], 'explicit')
                self.assertEqual(plan['length_check']['pass'], 'expand-rejected')  # AI ไม่ได้เติมจริง = คงบทเดิม และจดไว้ให้เห็น
        self.assertEqual(recap.AI_ROTATION.read_bytes() if recap.AI_ROTATION.is_file() else None, rot)  # tests ไม่แตะคิว AI จริง

    def test_fallback_photo_is_cached_and_keeps_its_credit(self):
        # คำค้นหลักไม่เจอ -> คำค้นสำรองเจอ · ฉากติดกันที่ AI เลือกรูปเดียวกัน = โหลดครั้งเดียว ใช้ไฟล์เดียว เครดิตครบและบันทึกไว้
        photo = {'url': 'https://example.test/photo.jpg', 'title': 'Dead Sea shore', 'page': 'https://example.test/credit',
                 'author': 'Jane', 'license': 'CC BY 4.0', 'source': 'Wikimedia Commons'}
        segs = _timed([{'photo': 'Dead Sea sinkhole', 'photo_alt': ['Dead Sea shore']}, {'photo': 'Dead Sea shore'},
                       {'photo': ''}, {'photo': ''}, {'photo': ''}])
        found = lambda q, **k: [dict(photo, query=q)] if q == 'Dead Sea shore' else []
        picks = {'picks': [{'scene': 0, 'pick': 0, 'sure': 3}, {'scene': 1, 'pick': 0, 'sure': 3}], 'retry': []}
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'photo_candidates', side_effect=found) as find, \
                patch.object(nongmor, 'ask_ai', return_value=picks), \
                patch.object(recap, 'fetch_bytes', return_value=_jpeg()) as download:
            credits = nongmor.load_photos(Path(d), segs, log=lambda _: None)
            self.assertEqual([c.args[0] for c in find.call_args_list], ['Dead Sea sinkhole', 'Dead Sea shore'])  # คำค้นซ้ำไม่ค้นใหม่
            self.assertEqual(download.call_count, 1)
            self.assertTrue(segs[0]['image'])
            self.assertEqual(segs[0]['image'], segs[1]['image'])
            self.assertEqual([s['image'] for s in segs[2:]], ['', '', ''])
            self.assertEqual(credits[segs[0]['image']], {k: photo[k] for k in ('url', 'title', 'author', 'license', 'page', 'source')})
            self.assertEqual(json.loads((Path(d) / 'photo-credits.json').read_text()), credits)
            self.assertEqual(segs[0]['photo_info']['sure'], 3)

    def test_failed_download_or_search_is_visible_and_does_not_stop_other_scenes(self):
        # รูปฉากแรกโหลดได้แต่ไม่ใช่ไฟล์รูป -> แจ้งให้เห็น ไม่ทิ้งไฟล์เสีย ฉากอื่นยังได้รูป · AI ตรวจรูปพัง -> ใช้เฉพาะรูปที่ชื่อตรงคำค้น และแจ้งให้เห็น
        good = {'url': 'https://example.test/two.jpg', 'title': 'Salt crystal', 'page': 'https://example.test/two', 'author': 'A', 'license': 'CC0'}
        bad = {'url': 'https://example.test/bad', 'title': 'Dead Sea', 'page': 'https://example.test/bad-page', 'author': 'B', 'license': 'CC0'}
        segs = _timed([{'photo': 'Dead Sea'}, {'photo': 'Salt crystal'}, {'photo': ''}, {'photo': ''}])
        found = lambda q, **k: [dict(bad if q == 'Dead Sea' else good, query=q)]
        messages = []
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'photo_candidates', side_effect=found), \
                patch.object(nongmor, 'ask_ai', side_effect=RuntimeError('usage limit')), \
                patch.object(recap, 'fetch_bytes', side_effect=lambda url, *a: b'not an image' if url == bad['url'] else _jpeg('red')):
            credits = nongmor.load_photos(Path(d), segs, log=messages.append)
            self.assertEqual(segs[0]['image'], '')
            self.assertTrue(segs[1]['image'])
            self.assertEqual(list(credits), [segs[1]['image']])
            self.assertEqual(len(list(Path(d).glob('photo-*.jpg'))), 1)
        self.assertTrue(any('AI ตรวจรูปไม่ได้' in m for m in messages))
        self.assertTrue(any('ภาพฉาก 1: โหลดรูปไม่สำเร็จ' in m for m in messages))
        self.assertTrue(any('1/4 ฉาก' in m and 'ต่ำกว่าเป้า 40%' in m for m in messages))

    def test_photo_share_reaches_40_percent_after_reuse_cap(self):
        # รอบแรก AI เลือกรูปเดียวกันทุกฉาก -> ตัดเหลือ 2 ฉาก (รูปซ้ำไม่เกิน 2) -> ต่ำกว่า 40% -> รอบสามขอคำค้นใหม่ให้ฉากที่ยังไม่มีรูป
        segs = _timed([{'photo': 'lightning'} for _ in range(10)])
        page = lambda q: {'url': f'https://example.test/{q}.jpg', 'title': q, 'page': f'https://example.test/wiki/{q}', 'author': 'A', 'license': 'CC0'}
        def ai(prompt, *a, **k):
            if 'คลิปต้องมีภาพจริงเพิ่ม' in prompt:  # รอบสาม: คำค้นใหม่
                return {'retry': [{'scene': i, 'queries': [f'q{i}']} for i in (3, 6, 8)]}
            return {'picks': [{'scene': i, 'pick': 0, 'sure': 3} for i in range(10)], 'retry': []}
        messages = []
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'photo_candidates', side_effect=lambda q, **k: [dict(page(q), query=q)]), \
                patch.object(nongmor, 'ask_ai', side_effect=ai), patch.object(recap, 'fetch_bytes', return_value=_jpeg()):
            nongmor.load_photos(Path(d), segs, log=messages.append)
        self.assertTrue(any('ค้นภาพรอบสาม 3 ฉาก' in m for m in messages), messages)
        shown = [i for i, s in enumerate(segs) if s['image']]
        self.assertGreaterEqual(len(shown), 4, (shown, messages))  # 10 ฉาก = อย่างน้อย 4 ภาพ (40%)
        self.assertLessEqual(len(shown), 5)  # ไม่เกิน 55%
        self.assertTrue(all(h[2] <= nongmor.MAX_HOLD for h in nongmor.visual_holds(segs) if segs[h[0]]['image']))

    def test_title_hook_and_opening_tease_instead_of_spoiling(self):
        # 2026-10-31g: สไตล์ที่เจ้าของช่องเลือก = แซว ไม่เฉลยคำตอบ/ตัวเลขเด็ดในชื่อ hook และ 2 ประโยคแรก · ไม่มี "ช็อก!" นำหน้า
        for text in (nongmor.DOCTOR_PROMPT, nongmor.REVIEW_PROMPT, nongmor.CRITIC_PROMPT):
            self.assertIn('ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?', text)  # 2026-11-01a
            self.assertIn('ช็อก! สายฟ้าครั้งเดียวพาดไกล 829 กิโลเมตร', text)  # ตัวอย่างแย่
        segs = [{'lines': ['ถ้าฟ้าผ่าที่กรุงเทพ มันอาจไปโผล่ถึงเชียงใหม่…'], 'pose': 'base', 'photo': 'megaflash'},
                {'lines': ['แต่มันไม่ได้ผ่าลงพื้นแบบที่เราคิดนะ'], 'pose': 'think'}, {'lines': ['เดี๋ยวเฉลยครับ'], 'pose': 'count'}, {'lines': ['นักวิทย์วัดได้ยาวถึง 829 กิโลเมตร'], 'pose': 'count'}] + \
               [{'lines': ['เรื่องจริงครับ'], 'pose': 'base'} for _ in range(5)] + [{'lines': ['คุณกล้ายืนดูไหม?', 'กดติดตามเป็นค่าอาหารแมวนะครับ'], 'pose': 'base'}]
        good = nongmor.clean_plan({'title': 'ฟ้าผ่าครั้งเดียว ทำไมยาวได้หลายร้อยกิโล?', 'hook': 'ลิ้นปลาหายไปไหน!?', 'reveal': {'answer': '829 กิโลเมตร', 'scene': 4},
                                   'structure': {'twist': 5}, 'segments': segs})
        self.assertEqual([x for x in nongmor.check_plan(good) if 'เฉลย' in x or 'reveal' in x], [])
        bad = nongmor.clean_plan({**good, 'title': 'ช็อก! สายฟ้าครั้งเดียวพาดไกล 829 กิโลเมตร', 'hook': 'สายฟ้ายาว 829 กิโลเมตร'})
        self.assertEqual(bad['title'], 'สายฟ้าครั้งเดียวพาดไกล 829 กิโลเมตร')
        issues = nongmor.check_plan(bad)
        self.assertTrue(any(x.startswith('ชื่อคลิปเฉลย') for x in issues) and any(x.startswith('hookเฉลย') for x in issues), issues)

    def test_hook_is_rewritten_by_ai_never_cut_mid_word_and_review_ai_is_recorded(self):
        # 2026-10-31h: hook เกิน 22 ตัว = AI เขียนใหม่ได้ 2 รอบ · ไม่ได้ = ตัดที่ขอบคำ (ไม่ตัดกลางคำ) · เว้นวรรคแปลกถูกจัด · บันทึก AI ที่ตรวจ
        self.assertEqual(nongmor.norm_hook('ห้าง นึกว่า แก๊สรั่ว!?'), 'ห้างนึกว่าแก๊สรั่ว!?')
        plan = {'hook': 'พืชผลพังยับเยิน ฝนช่วยทันไหมนะ!?', 'title': 't', 'segments': [{'lines': ['ฝน']}]}
        calls = []
        with patch.object(nongmor, 'ask_ai', side_effect=lambda p, *a, **k: calls.append(p) or {'hooks': ['ยาวเกินไปมากเลยนะครับแบบนี้ไม่ผ่านเลย']}):
            out = nongmor.fix_hook(dict(plan), 'auto', lambda m: None)['hook']
        self.assertEqual(len(calls), 2)
        self.assertLessEqual(len(out), nongmor.HOOK_MAX)
        toks, how = nongmor._thai_tokens(plan['hook'])
        bounds = {''.join(toks[:i]).rstrip() for i in range(1, len(toks) + 1)}
        self.assertTrue(nongmor.hook_ok(out) and out.rstrip('!?…') in bounds, (out, how))  # 2026-11-01a  # ตัดตรงขอบคำพอดี
        segs = [{'lines': ['ถ้าคุณเดินในห้าง แล้วได้กลิ่นแก๊ส…'], 'pose': 'base', 'photo': 'x'}] + [{'lines': ['ก'], 'pose': 'base'}] * 8
        p2 = nongmor.clean_plan({'title': 'ในห้างเมืองนอก นึกว่าแก๊สรั่วจริงๆ!?', 'hook': 'นึกว่าแก๊สรั่ว!?', 'reveal': {'answer': 'ทุเรียน', 'scene': 6}, 'segments': segs})
        recap.LAST_AI = 'codex'
        with patch.object(nongmor, 'ask_ai', return_value={'honest': True, 'notes': 'ok', 'stiff': ['ส่งผลให้'], 'relatable': True}):
            p2, _ = nongmor.review_plan(p2, 'auto', lambda m: None)
        self.assertEqual(p2['review']['ai'], 'codex')
        self.assertEqual(p2['review']['stiff'], ['ส่งผลให้'])
        self.assertTrue(nongmor.stiff_issues({'title': 'ส่งผลให้เมืองจม', 'hook': '', 'segments': []}))
        self.assertIn('ร้านเซเว่น', nongmor.DOCTOR_PROMPT)
        self.assertIn('(6) ภาษาแข็ง', nongmor.CRITIC_PROMPT)

    def test_same_photo_never_holds_the_screen_over_8_seconds(self):
        segs = _timed([{'photo': 'a'}, {'photo': 'a'}, {'photo': 'a'}, {'photo': ''}, {'photo': ''}, {'photo': ''}])
        chosen = {0: {'page': 'p'}, 1: {'page': 'p'}, 2: {'page': 'p'}}
        nongmor._cap_photo_holds(chosen, segs, log=lambda _: None)
        self.assertEqual(sorted(chosen), [0, 1])
        self.assertTrue(all(h[2] <= nongmor.MAX_HOLD for h in nongmor.visual_holds([{**s, 'image': 'x' if i in chosen else ''} for i, s in enumerate(segs)])
                            if h[0] in chosen))

    def test_question_anywhere_in_last_two_lines_counts(self):
        segs = [{'lines': ['ประโยคหนึ่ง']}, {'lines': ['ถ้าเป็นคุณจะเลือกแบบไหนครับ']}, {'lines': ['กดติดตามเป็นค่าอาหารแมวนะครับ']}]
        self.assertEqual(nongmor.spoken_question(segs), 'ถ้าเป็นคุณจะเลือกแบบไหนครับ')
        segs[1]['lines'] = ['เรื่องนี้จบแล้วครับ']
        self.assertEqual(nongmor.spoken_question(segs), '')

    def test_running_commands_show_live_child_processes_without_secrets(self):
        # 2026-11-01: ผู้ใช้อยากเห็นว่างานยังเดินอยู่ = แสดงคำสั่งที่โปรแกรมเปิดอยู่ + เวลา + CPU บนการ์ดความคืบหน้า
        import subprocess, sys
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', 'token=abc123secret'])
        try:
            commands = app.running_commands(['abc123secret'])
            mine = [c for c in commands if 'time.sleep(30)' in c['command']]
            self.assertEqual(len(mine), 1)
            self.assertNotIn('abc123secret', mine[0]['command'])
            page = app.commands_html(commands)
            self.assertIn('คำสั่งที่กำลังรันอยู่', page)
            self.assertIn('ใช้ CPU ไป', page)
        finally:
            child.kill()
            child.wait()
        self.assertIn('ไม่มีคำสั่งภายนอก', app.commands_html([]))
        self.assertEqual(app.TOOL_NAMES[0][0], 'grok')


if __name__ == '__main__':
    unittest.main()
