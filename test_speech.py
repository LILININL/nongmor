import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import recap


def wav_bytes():
    out = io.BytesIO()
    with wave.open(out, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(b"\0\0" * 2400)
    return out.getvalue()


class SpeechTests(unittest.TestCase):

    def test_completed_audio_is_reused(self):
        calls = []

        def speak(text, voice, style, path):
            calls.append(text)
            Path(path).write_bytes(wav_bytes())

        with tempfile.TemporaryDirectory() as d, patch.object(recap.local_voice, "synthesize", speak):
            path = Path(d) / "voice.mp3"
            recap.tts("ทดสอบ", "local-male", path)
            recap.tts("ทดสอบ", "local-male", path)
            self.assertEqual(len(calls), 1, "เสียงที่สำเร็จแล้วต้องไม่สร้างซ้ำ")

    def test_numbers_are_spoken_as_thai_words(self):
        self.assertEqual(recap.speakable("ปี 1932"), "ปี หนึ่งพันเก้าร้อยสามสิบสอง")
        self.assertEqual(recap.speakable("11 21 100 2,500,000"), "สิบเอ็ด ยี่สิบเอ็ด หนึ่งร้อย สองล้านห้าแสน")
        self.assertEqual(recap.speakable("โต 3.5 เท่า 40% และ 0"), "โต สามจุดห้า เท่า สี่สิบเปอร์เซ็นต์ และ ศูนย์")
        self.assertEqual(recap.speakable("ได้ 1, 2 ครั้ง"), "ได้ หนึ่ง, สอง ครั้ง")

    def test_each_voice_model_gets_its_own_license_credit(self):
        self.assertEqual(recap.local_voice.credit("omni-male"), recap.local_voice.OMNI_CREDIT)
        self.assertEqual(recap.local_voice.credit("local-female"), recap.local_voice.CREDIT)
        self.assertNotEqual(recap.local_voice.cache_tag("omni-female"), recap.local_voice.cache_tag("local-female"),
                            "เสียงอ้างอิงไฟล์เดียวกันแต่คนละโมเดล ต้องไม่ใช้ไฟล์เสียงที่ทำไว้ปนกัน")

    def test_anime_search_picks_an_unused_original_clip(self):
        results = [("short1", 40, "Luffy and Nami"), ("amv00000001", 600, "One Piece AMV"), ("usedusedus1", 600, "Luffy scene"),
                   ("rev00000001", 600, "Luffy explained"), ("liveact0001", 181, "Nami asks Luffy for help - One Piece Live Action Netflix"),
                   ("good0000001", 131, "One Piece: Nami asks Luffy's help at Cocoyashi Village")]
        self.assertEqual(recap.pick_video(results, used="...watch?v=usedusedus1..."), "good0000001")
        self.assertIsNone(recap.pick_video(results[:4], used="usedusedus1"))

    def test_anime_batch_makes_each_clip_and_continues_after_a_failure(self):
        picks = iter([{"anime": "วันพีช", "topic": "ทำไมลูฟี่...", "queries": ["เจาะจง", "กว้าง"]}, {"queries": []}])
        found = {"เจาะจง": [("tiny0000001", 15, "Luffy")], "กว้าง": [("good0000001", 900, "One Piece full scene")]}
        with tempfile.TemporaryDirectory() as d, patch.object(recap, "HISTORY", Path(d) / "history.txt"), \
                patch.object(recap, "ask_ai", side_effect=lambda *a, **k: next(picks)), \
                patch.object(recap, "search_youtube", side_effect=lambda q: found[q]), \
                patch.object(recap, "make", return_value=("final.mp4", {"title": "ทำไมลูฟี่..."})) as make:
            made, errors = recap.make_anime(2, log=lambda m: None)
        make.assert_called_once()  # คำค้นแรกเจอแต่คลิปสั้น ต้องไปลองคำค้นถัดไป
        self.assertEqual(make.call_args.args[0], "https://www.youtube.com/watch?v=good0000001")
        self.assertEqual(len(made), 1)
        self.assertEqual(len(errors), 1, "คลิปที่ AI ไม่ส่งคำค้น ต้องข้ามไปโดยไม่หยุดทั้งชุด")

    def test_too_long_script_is_sent_back_once_to_be_shortened(self):
        long = {"title": "ยาว", "segments": [{"start": 0, "lines": ["ก" * 400]}, {"start": 9, "lines": ["ข" * 400]}]}
        short = {"segments": [{"start": 0, "lines": ["ก" * 300]}, {"start": 9, "lines": ["ข" * 250]}]}
        with patch.object(recap, "ask_ai", return_value=short) as ask:
            fitted = recap.fit_length(long, 45, log=lambda m: None)
        ask.assert_called_once()
        self.assertEqual(recap.script_chars(fitted), 550)
        self.assertEqual(fitted["title"], "ยาว", "ย่อแล้วชื่อคลิปต้องอยู่ครบ")
        with patch.object(recap, "ask_ai", side_effect=AssertionError("บทพอดีแล้ว ห้ามเรียก AI")):
            self.assertIs(recap.fit_length(short, 45, log=lambda m: None), short)
        with patch.object(recap, "ask_ai", side_effect=RuntimeError("โควตาหมด")):
            self.assertIs(recap.fit_length(long, 45, log=lambda m: None), long, "ย่อไม่ได้ ใช้บทเดิม")

    def test_edge_voices_are_gone(self):
        with self.assertRaises(ValueError):
            recap.narrator_voice({"segments": []}, "th-TH-NiwatNeural")

    @patch.object(recap, "MAC", True)
    def test_auto_voice_follows_story_and_stays_fixed(self):
        female = {"narrator": {"gender": "female", "style": "warm"}, "segments": [{"lines": ["ฉันเปิดประตู"]}]}
        male = {"narrator": {"gender": "male", "style": "excited"}, "segments": [{"lines": ["เขาเปิดประตู"]}]}
        self.assertEqual(recap.narrator_voice(female, "auto"), "local-female")
        self.assertEqual(recap.narrator_voice(male, "auto"), "local-male")
        self.assertEqual(recap.narrator_voice(female, "auto"), "local-female")
        self.assertEqual(recap.narrator_voice(female, "local-male"), "local-male")
        with patch.object(recap, "MAC", False):  # Windows: OmniVoice เป็นเสียงหลัก แต่ยังเลือก Higgs เองได้
            self.assertEqual(recap.narrator_voice(male, "auto"), "omni-male")
            self.assertEqual(recap.narrator_voice(male, "local-female"), "local-female")

    def test_old_plan_has_a_stable_voice_without_another_ai_call(self):
        plan = {"title": "เรื่องเก่า", "segments": [{"lines": ["เริ่มเรื่อง"]}]}
        voice = recap.narrator_voice(plan, "auto")
        self.assertIn(voice, ("local-male", "local-female", "omni-male", "omni-female"))
        self.assertEqual(voice, recap.narrator_voice(json.loads(json.dumps(plan)), "auto"))

    def test_audio_cache_changes_with_text_voice_or_style(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            paths = {recap.speech_path(work, text, voice, style) for text, voice, style in (
                ("หนึ่ง", "local-male", "warm"), ("สอง", "local-male", "warm"),
                ("หนึ่ง", "local-female", "warm"), ("หนึ่ง", "local-male", "serious"))}
            self.assertEqual(len(paths), 4)


    def test_damaged_pending_story_does_not_block_other_genres(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "story-broken"
            work.mkdir()
            (work / "auto-source.json").write_text('{"story":')
            messages = []
            with patch.object(recap, "OUT", Path(d)), patch.object(recap, "ask_ai", side_effect=RuntimeError("offline")):
                made, errors = recap.make_auto(1, "ประวัติศาสตร์", voice="local-male", log=messages.append)
            self.assertEqual(made, [])
            self.assertEqual(len(errors), 1)
            self.assertTrue((work / "auto-source.json").exists())
            self.assertTrue(any("auto-source.json" in m for m in messages))

    def test_auto_batch_resumes_source_and_preserves_assets_on_voice_failure(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "story-old"
            work.mkdir()
            (work / "auto-source.json").write_text(json.dumps({"genre": "ผี", "story": {
                "title": "เรื่องค้าง", "text": "เนื้อเรื่องเดิม", "sources": ["https://example.com"]}}))
            (work / "scene.png").write_bytes(b"keep")
            with patch.object(recap, "OUT", Path(d)), \
                    patch.object(recap, "ask_ai", side_effect=AssertionError("ต้องใช้เรื่องค้างก่อน")), \
                    patch.object(recap, "make_story", side_effect=recap.NarrationPaused("เสียงขัดข้อง")):
                made, errors = recap.make_auto(3, "ผี", log=lambda m: None)
            self.assertEqual(made, [])
            self.assertEqual(len(errors), 1, "เสียงขัดข้องต้องหยุดทั้งชุด")
            self.assertTrue((work / "scene.png").exists())
            self.assertTrue((work / "auto-source.json").exists())

    def test_resume_finishes_pending_story_without_starting_extra_stories(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "story-pending"
            work.mkdir()
            (work / "auto-source.json").write_text(json.dumps({"genre": "ผี", "story": {
                "title": "เรื่องค้าง", "text": "เนื้อเรื่องเดิม", "sources": []}}))
            with patch.object(recap, "OUT", Path(d)), \
                    patch.object(recap, "ask_ai", side_effect=AssertionError("ห้ามเริ่มเรื่องเพิ่มระหว่างทำงานค้าง")), \
                    patch.object(recap, "make_story", return_value=(Path(d) / "final.mp4", {"title": "เรื่องค้าง"})):
                made, errors = recap.make_auto(3, "ผี", voice="local-male", log=lambda m: None)
            self.assertEqual(len(made), 1)
            self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
