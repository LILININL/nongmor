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
            with patch.object(longstory, "track", return_value=(song, -3.0)), patch.object(longstory, "MIN_ACT", 1):
                clip, used = longstory.cut(work, plan, print, None)
            self.assertTrue(clip.is_file())
            self.assertGreater(duration(clip), 7)
            self.assertEqual(len(used[0]), 2)  # 2 อารมณ์ = 2 เพลง
            self.assertEqual(used[1], ["fx-knock", "fx-meow"])
            self.assertEqual(len(longstory.credits(used)), 2)  # เพลงบรรทัดเดียว + เสียงประกอบบรรทัดเดียว (แคปชัน TikTok จำกัดความยาว)
            self.assertIn("Kevin MacLeod", longstory.credits(used)[0])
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
