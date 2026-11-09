"""เทสต์โหมดเรื่องยาว สติ๊กแมน ส่วนที่ไม่ใช้เครดิต (บท ช่วงเพลง ตัดต่อ+ผสมเสียงจริงด้วยภาพสี/เสียงทดสอบ)"""
import tempfile
import unittest
from pathlib import Path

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
        self.assertEqual(plan["scenes"][1]["mood"], "warm")  # อารมณ์ไม่รู้จัก = ตามฉากก่อน
        self.assertEqual(plan["scenes"][1]["cast"], ["uncle"])
        self.assertEqual(plan["scenes"][2]["fx"], "")
        self.assertIn("ค่าอาหารแมว", plan["scenes"][-1]["lines"][-1])
        self.assertEqual(plan["hashtags"], ["#แมว", "#ซึ้ง"])
        self.assertNotIn("image", plan["segments"][0])  # finalize ของ recap ใช้คีย์ image กับรูปแบบอื่น

    def test_rejects_short(self):
        with self.assertRaises(RuntimeError):
            longstory.clean_plan({"title": "x", "scenes": [scene(["a"])]})


class Acts(unittest.TestCase):
    def test_groups_moods(self):
        scenes = [{"mood": m} for m in ("warm", "warm", "tense", "sad", "sad", "hopeful")]
        out = longstory.acts(scenes, [0, 10, 20, 30, 40, 50], [10] * 6, 60)
        self.assertEqual([(a[0], a[2], a[3]) for a in out],
                         [("m1-warm", 0, 20), ("m2-worry", 20, 10), ("m3-sad", 30, 20), ("m4-end", 50, 10)])


class CutRender(unittest.TestCase):
    def test_cut_and_mix(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            (work / "img").mkdir()
            (work / "voice").mkdir()
            for i, color in enumerate(("red", "blue", "green"), 1):
                run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s=600x400", "-frames:v", "1", str(work / "img" / f"{i:02d}.png")])
            run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=1.2", str(work / "voice" / "a.mp3")])
            plan = {"title": "ทดสอบ", "scenes": [
                {"voices": ["a.mp3"], "mood": "warm", "fx": ""},
                {"voices": ["a.mp3", "a.mp3"], "mood": "sad", "fx": "meow"},
                {"voices": ["a.mp3"], "mood": "sad", "fx": "knock"}]}
            (work / "img" / "02.png").unlink()  # ภาพขาด = ใช้ภาพฉากก่อนหน้า
            clip, used = longstory.cut(work, plan, print, None)
            self.assertTrue(clip.is_file())
            self.assertGreater(duration(clip), 7)
            self.assertEqual(used, {"m1-warm", "m3-sad", "fx-meow", "fx-knock"})
            self.assertEqual(len(longstory.credits(used)), 4)


if __name__ == "__main__":
    unittest.main()
