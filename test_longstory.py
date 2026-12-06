"""เทสต์โหมดเรื่องยาว สติ๊กแมน ส่วนที่ไม่ใช้เครดิต (บท ช่วงเพลง ตัดต่อ+ผสมเสียงจริงด้วยภาพสี/เสียงทดสอบ)"""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import longstory
from recap import FFMPEG, duration, run


def scene(lines, mood="warm", cast=("uncle",), fx=""):
    return {"image": "uncle by the cart", "cast": list(cast), "mood": mood, "fx": fx, "lines": list(lines)}


class CleanPlan(unittest.TestCase):
    def test_cleans_and_adds_outro(self):
        plan = longstory.clean_plan({"title": "ลุงกับแมว", "hashtags": "#แมว #ซึ้ง",
                                     "characters": [{"id": "Uncle!", "look": "old man"}, {"id": "ghost", "look": ""}],
                                     "scenes": [scene(["หนึ่ง"]), scene(["สอง"], mood="weird", cast=["uncle", "ghost"]),
                                                scene([], mood="sad"), scene(["สาม"], fx="boom"), scene(["สี่"], mood="sad", fx="meow")]})
        self.assertEqual([c["id"] for c in plan["characters"]], ["uncle"])  # ไม่มี look = ตัดทิ้ง
        self.assertEqual(len(plan["scenes"]), 4)  # ฉากไม่มีบทถูกตัด
        self.assertEqual(plan["scenes"][1]["mood"], "touching")  # อารมณ์ไม่รู้จัก = ตามฉากก่อน (warm ชื่อเก่า = touching)
        self.assertEqual(plan["scenes"][1]["cast"], ["uncle"])
        self.assertEqual(plan["scenes"][2]["fx"], "")
        self.assertIn("ค่าอาหารแมว", plan["scenes"][-1]["lines"][-1])
        self.assertEqual(plan["hashtags"], ["#แมว", "#ซึ้ง"])
        self.assertNotIn("image", plan["segments"][0])  # finalize ของ recap ใช้คีย์ image กับรูปแบบอื่น

    def test_rejects_short(self):
        with self.assertRaises(RuntimeError):
            longstory.clean_plan({"title": "x", "scenes": [scene(["a"])]})


class Styles(unittest.TestCase):
    def test_both_styles_have_small_reference(self):
        for key, (name, ref, prompt) in longstory.STYLES.items():
            if key == "live":  # สติ๊กแมนวาดสด: โปรแกรมวาดเอง ไม่ส่งภาพต้นแบบให้ Codex
                continue
            self.assertTrue(ref.is_file(), key)
            self.assertLess(ref.stat().st_size, 200_000)  # ไฟล์ใหญ่ทำ Codex เชื่อมต่อหลุดค้าง
            self.assertIn("style-ref.jpg", prompt)


class Brainrot(unittest.TestCase):
    def test_prompt_formats_with_every_joke_format(self):
        for name, what, how in longstory.JOKE_FORMATS.values():
            text = longstory.BRAIN_PROMPT.format(seconds=45, chars=540, idea="- มุก: ตบ", used="-", scenes=6, outro="o", flavor=how,
                                                 moods="m", look="สติ๊กแมน", cast="-")
            self.assertIn(how, text)
            self.assertIn("- มุก: ตบ", text)
            self.assertIn('"characters"', text)  # ใช้ส่วนท้ายเดียวกับเรื่องยาว clean_plan อ่านได้
            longstory.JOKE_HUNT_PROMPT.format(what=what, used="-", idea="-")

    def test_write_plan_hunts_jokes_on_web_first(self):
        hunt = {"items": [{"title": "ห่าน", "content": "ห่านเดินเข้าธนาคาร...", "source": "https://example.com/a", "score": 9},
                          {"title": "ว่าง", "content": " "}]}
        reply = {"title": "ไข่เจียวอยากเป็นดารา", "scenes": [scene(["หนึ่ง"])] * 5}
        with tempfile.TemporaryDirectory() as d, patch.object(longstory, "ask_ai", side_effect=[hunt, reply]) as ask, \
             patch.object(longstory.random, "choice", return_value="news"):
            plan = longstory.write_plan(Path(d), "", 45, "auto", print, kind="brainrot")
        self.assertTrue(plan["vertical"])
        self.assertTrue(ask.call_args_list[0].kwargs["web"])  # ขั้นแรกค้นเว็บ
        self.assertIn("ห่านเดินเข้าธนาคาร", ask.call_args_list[1][0][0])  # มุกจริงเข้าไปในคำสั่งเขียนบท
        self.assertEqual(plan["sources"], ["https://example.com/a"])
        self.assertEqual(ask.call_count, 2)  # ไม่มีบรรณาธิการเขียนทับ

    def test_no_jokes_found_stops(self):
        with patch.object(longstory, "ask_ai", return_value={"items": []}), self.assertRaises(RuntimeError):
            longstory.hunt_jokes("", "-", "auto", print)


class Repeats(unittest.TestCase):
    OLD = "พวงมาลัยพวงสุดท้ายหน้าโรงพยาบาล ยายยังจำหลานได้ไหมนะ"

    def test_similar_title(self):
        self.assertEqual(longstory.similar_title("พวงมาลัยพวงสุดท้าย หน้าโรงพยาบาล ยายยังจำหลานได้ไหม", [self.OLD]), self.OLD)
        self.assertEqual(longstory.similar_title("จดหมายฉบับสุดท้ายของพ่อ", [self.OLD, "ขอแบบ ดราม่า อารมย์ ความสงสาร"]), "")

    def test_story_repeating_old_title_is_rewritten_once(self):
        old = {"title": self.OLD, "scenes": [scene(["หนึ่ง"])] * 5}
        new = {"title": "จดหมายฉบับสุดท้ายของพ่อ", "scenes": [scene(["หนึ่ง"])] * 5}
        with tempfile.TemporaryDirectory() as d, patch.object(longstory, "ask_ai", side_effect=[old, new]) as ask, \
                patch.object(longstory.nongmor, "history_titles", return_value=[self.OLD]):
            plan = longstory.write_plan(Path(d), "แนวซึ้ง ครอบครัว คนแก่", 300, "auto", print)
        self.assertEqual(plan["title"], "จดหมายฉบับสุดท้ายของพ่อ")
        self.assertIn(self.OLD, ask.call_args_list[1][0][0])  # บอก AI ว่าเรื่องไหนซ้ำ
        self.assertIn("หัวใจของเรื่อง", ask.call_args_list[0][0][0])

    def test_flat_opening_is_rewritten_once(self):
        flat = {"title": "จดหมายของพ่อ", "scenes": [scene(["ทุกเช้าหน้าโรงพยาบาลแห่งหนึ่ง จะมีแผงเล็กๆ วางพวงมาลัยขายค่ะ"])] + [scene(["สอง"])] * 4}
        hook = {"title": "จดหมายของพ่อ", "scenes": [scene(["พวงนี้ ยายไม่ขายใครทั้งนั้น"])] + [scene(["สอง"])] * 4}
        self.assertTrue(longstory.weak_opening(longstory.clean_plan(flat)))
        self.assertFalse(longstory.weak_opening(longstory.clean_plan(hook)))
        with tempfile.TemporaryDirectory() as d, patch.object(longstory, "ask_ai", side_effect=[flat, hook]) as ask, \
                patch.object(longstory.nongmor, "history_titles", return_value=[]):
            plan = longstory.write_plan(Path(d), "แนวซึ้ง", 300, "auto", print)
        self.assertEqual(plan["scenes"][0]["lines"][0], "พวงนี้ ยายไม่ขายใครทั้งนั้น")
        self.assertIn("ต้นเรื่อง (สามวินาทีแรก", ask.call_args_list[0][0][0])
        self.assertIn("ทุกเช้าหน้าโรงพยาบาล", ask.call_args_list[1][0][0])  # บอก AI ว่าต้นเรื่องเดิมไม่ดึง

    def test_user_asking_for_remake_is_not_blocked(self):
        old = {"title": self.OLD, "scenes": [scene(["หนึ่ง"])] * 5}
        with tempfile.TemporaryDirectory() as d, patch.object(longstory, "ask_ai", side_effect=[old]) as ask, \
                patch.object(longstory.nongmor, "history_titles", return_value=[self.OLD]):
            longstory.write_plan(Path(d), self.OLD + " เอาเรื่องนี้มาทำใหม่เป็นสติ๊กแมน", 300, "auto", print)
        self.assertEqual(ask.call_count, 2)  # เขียนบท + ตรวจบท ไม่มีรอบขอแต่งใหม่

    def test_outline_is_followed_without_web_hunt(self):
        reply = {"title": "จดหมายของพ่อ", "scenes": [scene(["หนึ่ง"])] * 5}
        with patch.object(longstory, "ask_ai", return_value={"title": "จดหมายของพ่อ", "outline": "ชื่อเรื่อง: จดหมายของพ่อ\nแก่นเรื่อง: รัก"}), \
                patch.object(longstory.nongmor, "history_titles", return_value=[self.OLD]):
            text = longstory.draft_outline("พ่อที่ไม่เคยพูดว่ารัก")
        self.assertTrue(text.startswith(longstory.OUTLINE_MARK))
        self.assertIn("แนวที่ผู้ใช้ขอ: พ่อที่ไม่เคยพูดว่ารัก", text)
        with tempfile.TemporaryDirectory() as d, patch.object(longstory, "ask_ai", return_value=reply) as ask, \
                patch.object(longstory.nongmor, "history_titles", return_value=[self.OLD]):
            longstory.write_plan(Path(d), text, 300, "auto", print, style="watercolor", kind="drama")
        self.assertEqual(ask.call_count, 2)  # เขียนบท + ตรวจบท ไม่ค้นเรื่องไวรัลทับโครงเรื่องที่ผู้ใช้อ่านแล้ว
        write, check = ask.call_args_list
        self.assertFalse(write.kwargs["web"])
        self.assertEqual((write.kwargs["model"], write.kwargs["effort"]), ("sonnet", "medium"))
        self.assertEqual(check.kwargs["effort"], "low")
        self.assertIn("แก่นเรื่อง: รัก", write[0][0])
        self.assertNotIn(longstory.OUTLINE_MARK, write[0][0])
        self.assertIn("ตัวเอกของเรื่องเล่าเรื่องของตัวเอง", write[0][0])
        self.assertIn("จังหวะการเล่า", write[0][0])
        self.assertIn("เล่าให้สุดทาง", write[0][0])

    def test_check_fixes_only_broken_scene_lines(self):
        plan = longstory.clean_plan({"title": "ก", "scenes": [scene(["หนึ่ง"]), scene(["สอง"]), scene(["สาม"]), scene(["สี่"])]})
        fix = {"problems": ["ลุงป่วยแล้วหายไป"], "fixes": [{"scene": 2, "lines": ["ผมพาลุงไปโรงพยาบาล"]}, {"scene": 99, "lines": ["x"]}]}
        with patch.object(longstory, "ask_ai", return_value=fix):
            got = longstory.check_story(plan, "auto", print)
        self.assertEqual(got["scenes"][2]["lines"], ["ผมพาลุงไปโรงพยาบาล"])
        self.assertEqual(got["scenes"][2]["picture"], plan["scenes"][2]["picture"])  # ภาพฉากเดิม
        self.assertEqual(got["scenes"][1]["lines"], plan["scenes"][1]["lines"])
        with patch.object(longstory, "ask_ai", side_effect=RuntimeError("quota")):
            self.assertIs(longstory.check_story(plan, "auto", print), plan)  # ตรวจพัง = ใช้บทเดิม

    def test_voice_samples_skip_comment_lines(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.txt"
            with patch.object(longstory, "VOICE_SAMPLES", f):
                self.assertEqual(longstory.voice_samples(), "")
                f.write_text("# คำอธิบาย\n", encoding="utf-8")
                self.assertEqual(longstory.voice_samples(), "")
                f.write_text("# คำอธิบาย\nเช้านั้นฝนตกปรอยๆ\n", encoding="utf-8")
                self.assertIn("เช้านั้นฝนตกปรอยๆ", longstory.voice_samples())
                self.assertNotIn("คำอธิบาย", longstory.voice_samples())

    def test_nongmor_removed_from_story_cast(self):
        reply = {"title": "จดหมายของพ่อ", "characters": [{"id": "dad", "look": "man"}],
                 "scenes": [scene(["หนึ่ง"], cast=["nongmor", "dad"])] * 5}
        with tempfile.TemporaryDirectory() as d, patch.object(longstory, "ask_ai", return_value=reply), \
                patch.object(longstory.nongmor, "history_titles", return_value=[]):
            plan = longstory.write_plan(Path(d), "พ่อ", 300, "auto", print)
        self.assertEqual({tuple(s["cast"]) for s in plan["scenes"]}, {("dad",)})


class Comedy(unittest.TestCase):
    def test_caption_chunks_short_and_complete(self):
        line = "มะนาวสวมนวมจากถุงพลาสติก แล้วท้าชกตู้เย็นกลางดึกเลยค่ะ"
        chunks = longstory.caption_chunks(line)
        self.assertEqual("".join(chunks).replace(" ", ""), line.replace(" ", ""))
        self.assertGreater(len(chunks), 1)
        long = "เป็ดบุ๊คร้องคาราโอเกะจบเพลงทั้งที่ไม่มีปากค่ะ"  # ไม่มีเว้นวรรค (คลิปรีโมต: ซับล้นจอ)
        parts = longstory.caption_chunks(long)
        self.assertEqual("".join(parts), long)
        self.assertTrue(all(len(p) <= longstory.CAPTION_MAX + 3 for p in parts), parts)
        self.assertFalse(any(p[0] in "ัิีึืุู็่้๊๋์" for p in parts))

    def test_captions_punch_line_yellow_and_timed(self):
        ass = longstory.captions([(0, 2, "หนึ่ง สอง", False), (3, 5, "มุกตบ", True)])
        rows = [r for r in ass.splitlines() if r.startswith("Dialogue")]
        self.assertTrue(rows[0].startswith("Dialogue: 0,0:00:00.00,"))
        self.assertIn("E5FF", rows[-1])  # ประโยคมุกสีเหลือง
        self.assertNotIn("E5FF", rows[0])

    def test_punch_up_falls_back_and_keeps_images(self):
        plan = longstory.clean_plan({"title": "x", "characters": [{"id": "lemon", "look": "a lemon"}],
                                     "scenes": [scene(["มุก"], cast=["lemon"])] * 4})
        with patch.object(longstory, "ask_ai", side_effect=RuntimeError("quota")):
            self.assertIs(longstory.punch_up(plan, "auto", print), plan)
        better = {"scores": [5, 8, 4, 9], "scenes": [{**scene(["ฮาขึ้น"], cast=["lemon"]), "punch": "badum"}] * 4}
        with patch.object(longstory, "ask_ai", return_value=better):
            got = longstory.punch_up(plan, "auto", print)
        self.assertEqual(got["scenes"][0]["lines"], ["ฮาขึ้น"])
        self.assertEqual(got["scenes"][0]["punch"], "badum")
        self.assertEqual(got["characters"], plan["characters"])
        with patch.object(longstory, "ask_ai", return_value=better):  # เกลาแล้วยาวเกิน = ใช้บทเดิม
            self.assertIs(longstory.punch_up(plan, "auto", print, limit=5), plan)

    def test_codex_quota_message(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            fake = type("P", (), {"poll": lambda self: 0})()
            with patch.object(longstory.subprocess, "Popen", return_value=fake):
                (folder / "codex-0.log").write_text("x", encoding="utf-8")
                orig = Path.open
                def opener(self, mode="r", *a, **k):  # Popen ไม่ได้รันจริง: เขียน log แบบโควตาหมดไว้ก่อน
                    f = orig(self, mode, *a, **k)
                    if "w" in mode and self.name == "codex-0.log":
                        f.write("ERROR: You've hit your usage limit. try again at 11:32 PM.\n")
                    return f
                with patch.object(Path, "open", opener), self.assertRaisesRegex(RuntimeError, "11:32 PM"):
                    longstory.codex_batches(folder, [("01.png", "x")], [], "intro", print, workers=1, timeout=1)


class Acts(unittest.TestCase):
    def test_groups_moods_and_merges_short(self):
        moods = ("everyday", "everyday", "tense", "sad", "sad", "sad", "touching", "tense", "tense", "hopeful", "hopeful")
        starts = [0, 15, 30, 40, 55, 70, 85, 95, 110, 125, 140]
        out = longstory.acts([{"mood": m} for m in moods], starts, 160)
        song = lambda m, k=0: longstory.MOODS[m][1][k]
        # tense แรก (10 วิ) และ touching (10 วิ) สั้นเกิน รวมกับช่วงก่อนหน้า · tense ช่วงที่สองได้เพลงที่สองของอารมณ์นั้น
        self.assertEqual(out, [(song("everyday"), 0, 40), (song("sad"), 40, 55), (song("tense"), 95, 30), (song("hopeful"), 125, 35)])

    def test_short_first_act_joins_next(self):
        out = longstory.acts([{"mood": "funny"}, {"mood": "sad"}], [0, 5], 60)
        self.assertEqual(out, [(longstory.MOODS["sad"][1][0], 0, 60)])

    def test_seed_rotates_tracks(self):
        a = longstory.acts([{"mood": "sad"}], [0], 60, seed=0)[0][0]
        b = longstory.acts([{"mood": "sad"}], [0], 60, seed=1)[0][0]
        self.assertNotEqual(a, b)

    def test_old_mood_names_still_load(self):
        plan = longstory.clean_plan({"title": "x", "scenes": [scene(["a"], mood="warm")] * 4})
        self.assertEqual(plan["scenes"][0]["mood"], "touching")

    def test_every_track_exists_on_incompetech_list(self):
        names = {t for _, titles in longstory.MOODS.values() for t in titles}
        self.assertEqual(len(names), 3 * len(longstory.MOODS))


class Piano(unittest.TestCase):
    def test_sections_follow_each_scene_and_api_limits(self):
        scenes = [dict(scene(["ก"], mood="everyday"), music="warm flowing medium tempo"), dict(scene(["ข"], mood="everyday"), music="warm flowing medium tempo"),
                  dict(scene(["ค"], mood="sad"), music="sparse hesitant single notes"), dict(scene(["ง"], mood="sad"), music="building fuller chords"),
                  dict(scene(["จ"], mood="hopeful"), music="")]
        secs = longstory.piano_sections(scenes, [0, 20, 40, 42, 240], 301)
        self.assertEqual([(n, round(l)) for n, _, l in secs], [("everyday", 42), ("sad", 198), ("hopeful", 61)])  # ฉากสไตล์ซ้ำ/สั้นกว่า 4 วิ รวมกับฉากก่อน
        self.assertIn("building fuller chords", secs[1][1])
        plan, scale = longstory.piano_plan(secs, 301)
        parts = plan["sections"]
        self.assertLess(scale, 1)  # เกิน 300 วิ แต่งสั้นลงตามสัดส่วน
        self.assertTrue(all(3000 <= p["duration_ms"] <= 120_000 for p in parts))
        self.assertLessEqual(sum(p["duration_ms"] for p in parts), 300_000)
        self.assertEqual([p["section_name"].split()[0] for p in parts], ["everyday", "sad", "sad", "hopeful"])  # ท่อนยาวแบ่งเป็นสองท่อน
        self.assertIn("slow sad piano", parts[1]["positive_local_styles"])
        self.assertIn("solo piano", plan["positive_global_styles"])
        self.assertIn("drums", plan["negative_global_styles"])
        self.assertEqual(longstory.tempo_filter(1), "")
        self.assertEqual(longstory.tempo_filter(0.6), "atempo=0.6000,")
        self.assertEqual(longstory.tempo_filter(0.4789), "atempo=0.6920," * 2)  # เรื่องเกิน 10 นาที: atempo ตัวเดียวต่ำกว่า 0.5 ไม่ได้ ffmpeg พัง

    def test_voice_matches_narrator(self):
        voice = longstory.narrator_voice
        self.assertEqual(voice({"narrator_gender": "male", "narrator_age": "old"}), longstory.MALE_VOICE)
        self.assertEqual(voice({"narrator_gender": "female", "narrator_age": "old"}), longstory.FEMALE_VOICE)
        self.assertEqual(voice({}), longstory.nongmor.VOICE_ID)  # บทเก่าไม่มีผู้เล่า = เสียงเดิม (ใช้ไฟล์เสียงที่ทำไว้แล้ว)
        self.assertEqual(voice({"narrator_gender": "male", "vertical": True}), longstory.nongmor.VOICE_ID)  # ถอดสมองยังเป็นน้องหมอ
        self.assertIn("นะครับ", longstory.clean_plan({"title": "ก", "narrator_gender": "male",
                                                         "scenes": [scene(["หนึ่ง"])] * 4})["scenes"][-1]["lines"][-1])


class Drawn(unittest.TestCase):
    def test_empty_or_half_written_image_is_not_done_and_is_redrawn(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            Image.new("RGB", (64, 64), "red").save(d / "ok.png")
            (d / "empty.png").write_bytes(b"")
            (d / "half.png").write_bytes((d / "ok.png").read_bytes()[:60])
            self.assertTrue(longstory.drawn(d / "ok.png"))
            self.assertFalse(longstory.drawn(d / "empty.png"))
            self.assertFalse(longstory.drawn(d / "half.png"))

            class Done:  # Codex ที่จบไปแล้วโดยไม่ได้วาดอะไร
                def __init__(self, *a, **k): pass
                def poll(self): return 0
            with patch.object(longstory.subprocess, "Popen", Done):
                missing = longstory.codex_batches(d, [("ok.png", "x"), ("empty.png", "y")], [], "", print, workers=1)
            self.assertEqual(missing, ["empty.png"])
            self.assertFalse((d / "empty.png").exists())  # ลบไฟล์เสียก่อนสั่งวาดใหม่ (Codex ไม่เขียนทับ)


class CutRender(unittest.TestCase):
    def test_cut_and_mix(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            (work / "img").mkdir()
            (work / "voice").mkdir()
            for i, color in enumerate(("red", "blue", "green"), 1):
                run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s=600x400", "-frames:v", "1", str(work / "img" / f"{i:02d}.png")])
            run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=1.2", str(work / "voice" / "a.mp3")])
            song = work / "song.m4a"  # แทนเพลงจริง ไม่ต้องโหลดจากเน็ตตอนเทสต์
            run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=3", "-c:a", "aac", str(song)])
            plan = {"title": "ทดสอบ", "scenes": [
                {"voices": ["a.mp3"], "mood": "everyday", "fx": "", "lines": ["หนึ่ง"]},
                {"voices": ["a.mp3", "a.mp3"], "mood": "sad", "fx": "meow", "lines": ["สอง", "สาม"]},
                {"voices": ["a.mp3"], "mood": "sad", "fx": "knock", "lines": ["สี่"]}]}
            (work / "img" / "02.png").unlink()  # ภาพขาด = ใช้ภาพฉากก่อนหน้า
            # แต่งเปียโนไม่ได้ (เทสต์ไม่ยิง ElevenLabs จริง) = ใช้เปียโนสำรอง
            with patch.object(longstory, "track", side_effect=AssertionError("แนวนอนไม่ใช้เพลงตามอารมณ์")), patch.object(longstory, "PIANO", song), \
                    patch.object(longstory.urllib.request, "urlopen", side_effect=OSError("offline")), \
                    patch.object(longstory.nongmor, "api_key", return_value="sk_test"):
                clip, used = longstory.cut(work, plan, print, None)
            self.assertTrue(clip.is_file())
            self.assertGreater(duration(clip), 7)
            self.assertEqual(used, (["piano"], []))  # เรื่องยาว/ซึ้ง: เปียโนเพลงเดียวทั้งเรื่อง ไม่มีเสียงประกอบ (ผู้ใช้ 2026-12-03)
            self.assertEqual(longstory.credits(used), [])  # เปียโน ElevenLabs ไม่ใส่เครดิตในโพสต์
            mood = (["Easy Lemon", "Sad Trio"], ["fx-knock", "fx-meow"])
            self.assertEqual(len(longstory.credits(mood)), 2)  # เพลงบรรทัดเดียว + เสียงประกอบบรรทัดเดียว (แคปชัน TikTok จำกัดความยาว)
            self.assertIn("Kevin MacLeod", longstory.credits(mood)[0])
            self.assertTrue(longstory.PIANO.is_file())  # ไฟล์เปียโนของโมจิที่ใช้จริง
            plan["vertical"] = True  # ถอดสมอง = แนวตั้ง + ซูมกระแทก + เสียงหลังมุก + ซับ
            plan["scenes"][1]["punch"] = "badum"
            (work / "cut").rename(work / "cut-old")
            with patch.object(longstory, "track", return_value=(song, -3.0)):
                clip, used = longstory.cut(work, plan, print, None)
            info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                   "-of", "csv=p=0", str(clip)], capture_output=True, text=True).stdout.strip()
            self.assertEqual(info, "1080,1920")
            self.assertIn("fx-badum", used[1])
            self.assertIn("สาม", (work / "cut" / "subs.ass").read_text(encoding="utf-8"))
            self.assertIn("Bah-dum", longstory.credits(used)[1])


if __name__ == "__main__":
    unittest.main()
