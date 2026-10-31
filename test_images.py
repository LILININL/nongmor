import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import recap


def commons(*pages):
    """Wikimedia search reply: pages = (index, license, width[, mime[, restrictions]])"""
    def page(i, license, width, mime="image/jpeg", restrictions=""):
        return {"index": i, "title": f"File:photo{i}.jpg", "imageinfo": [{
            "url": f"https://upload/{i}.jpg", "thumburl": f"https://thumb/{i}.jpg", "width": width, "mime": mime,
            "descriptionurl": f"https://commons/{i}", "extmetadata": {
                "LicenseShortName": {"value": license}, "LicenseUrl": {"value": "https://cc/by"},
                "Restrictions": {"value": restrictions},
                "Artist": {"value": "<a href='x'>Jane &amp; Co</a><span style=\"display: none;\">Jane &amp; Co</span>"}}}]}
    body = {"query": {"pages": {str(p[0]): page(*p) for p in pages}}}
    return io.BytesIO(json.dumps(body).encode())


class Model:
    def __init__(self):
        self.prompts = []

    def generate_image(self, **kwargs):
        self.prompts.append(kwargs["prompt"])
        return type("Image", (), {"save": lambda _, path: Path(path).write_bytes(b"drawn")})()


PLAN = {"title": "เรื่อง", "style": "sepia", "segments": [
    {"lines": ["ฉากหนึ่ง"], "image": "an emu close-up", "photo": "Dromaius novaehollandiae"},
    {"lines": ["ฉากสอง"], "image": "a ghost by a canal", "photo": ""}]}


class ImageTests(unittest.TestCase):
    def test_first_relevant_photo_with_a_monetizable_license_is_chosen(self):
        reply = commons((1, "CC BY-NC-SA 2.0", 3000), (2, "CC BY-SA 4.0", 300), (3, "GFDL 1.2", 3000),
                        (4, "Public domain", 3000, "image/png"), (5, "Public domain", 3000, "image/jpeg", "ai"),
                        (6, "CC BY 4.0", 3000, "image/jpeg", "trademarked"), (7, "CC BY-SA 4.0", 2000), (8, "Public domain", 4000))
        with patch("urllib.request.urlopen", return_value=reply):
            photo = recap.find_photo("emu")
        self.assertEqual(photo["title"], "photo7.jpg",
                         "ข้าม NC, รูปเล็ก, GFDL, PNG (แผนที่/โลโก้) และไฟล์ที่ติดป้าย AI/เครื่องหมายการค้า แล้วเอาอันแรกที่ใช้ได้")
        self.assertEqual(photo["author"], "Jane & Co", "ข้อความที่ซ่อนไว้ใน Artist ต้องไม่ทำให้ชื่อซ้ำ")
        self.assertEqual(photo["license_url"], "https://cc/by")
        self.assertEqual(photo["url"], "https://thumb/7.jpg")

    def test_photos_already_used_in_the_clip_and_grim_photos_are_skipped(self):
        reply = commons((1, "Public domain", 3000), (2, "Public domain", 3000), (3, "Public domain", 3000))
        body = json.loads(reply.getvalue())
        body["query"]["pages"]["2"]["title"] = "File:Deceased emu during Emu War.jpg"
        with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(body).encode())):
            photo = recap.find_photo("emu war", skip={"https://commons/1"})
        self.assertEqual(photo["title"], "photo3.jpg")

    def test_long_thai_title_fits_the_screen(self):
        self.assertEqual(recap.fit_title("สั้นๆ", 100), ("สั้นๆ", 100))
        text, size = recap.fit_title("เหตุผลที่ลูฟี่ไม่ยอม ให้ใครแตะต้องนามิเลยแม้แต่นิดเดียว", 100)
        self.assertEqual(text.count(r"\N"), 1, "มีช่องว่าง: แบ่งสองบรรทัด")
        base = lambda s: sum(recap.unicodedata.category(c) != "Mn" for c in s)  # ไม่นับสระบน/ล่าง วรรณยุกต์
        self.assertLessEqual(max(map(base, text.split(r"\N"))) * size * 0.5, 980)
        text, size = recap.fit_title("เหตุผลที่ลูฟี่ไม่ยอมให้ใครแตะต้องนามิเลยแม้แต่นิดเดียว", 100)
        self.assertNotIn(r"\N", text)
        self.assertLess(size, 100, "ไม่มีช่องว่าง: ย่อฟอนต์แทน")

    def test_emoji_is_removed_from_subtitles(self):
        subs = recap.ass("นกอีมูชนะ! 🦃", ["ฝูงนกแตก 😱 กระจาย"], 2.0)
        self.assertIn("นกอีมูชนะ!", subs)
        self.assertNotIn("🦃", subs)
        self.assertNotIn("😱", subs)

    def test_no_usable_photo_returns_none(self):
        with patch("urllib.request.urlopen", return_value=commons((1, "CC BY-ND 4.0", 3000))):
            self.assertIsNone(recap.find_photo("emu"))

    @patch.object(recap, "MAC", True)  # วาดรูป/เสียง Higgs มีเฉพาะ Mac
    def test_real_photo_scene_skips_drawing_and_fictional_scene_is_drawn(self):
        model = Model()
        photo = {"url": "u", "title": "Emu.jpg", "author": "Jane", "license": "CC BY 2.0", "page": "https://commons/emu"}
        with tempfile.TemporaryDirectory() as d, patch.object(recap, "find_photo", return_value=photo) as find, \
                patch.object(recap, "fetch_photo", side_effect=lambda p, path: path.write_bytes(b"photo")), \
                patch.object(recap, "load_image_model", return_value=model):
            recap.draw(Path(d), PLAN, log=lambda m: None)
            files = {recap.scene(PLAN, s)[1]: (Path(d) / recap.scene(PLAN, s)[1]).read_bytes() for s in PLAN["segments"]}
            credits = json.loads((Path(d) / "photo-credits.json").read_text())
        find.assert_called_once_with("Dromaius novaehollandiae", skip=set())
        self.assertEqual(sorted(files.values()), [b"drawn", b"photo"])
        self.assertEqual(len(model.prompts), 1, "ฉากเรื่องแต่งเท่านั้นที่ต้องวาด")
        self.assertEqual(list(credits.values()), [photo])

    @patch.object(recap, "MAC", True)  # วาดรูป/เสียง Higgs มีเฉพาะ Mac
    def test_photo_search_failure_falls_back_to_drawing_and_drops_its_old_credit(self):
        model = Model()
        with tempfile.TemporaryDirectory() as d, patch.object(recap, "find_photo", side_effect=OSError("offline")), \
                patch.object(recap, "load_image_model", return_value=model):
            first = recap.scene(PLAN, PLAN["segments"][0])[1]
            (Path(d) / "photo-credits.json").write_text(json.dumps({first: {"title": "Emu.jpg"}}))
            recap.draw(Path(d), PLAN, log=lambda m: None)
            self.assertEqual(json.loads((Path(d) / "photo-credits.json").read_text()), {})
        self.assertEqual(len(model.prompts), 2)

    @patch.object(recap, "MAC", False)
    def test_windows_reuses_a_real_photo_instead_of_drawing(self):
        photo = {"url": "u", "title": "Emu.jpg", "page": "https://commons/emu"}
        with tempfile.TemporaryDirectory() as d, patch.object(recap, "find_photo", return_value=photo), \
                patch.object(recap, "fetch_photo", side_effect=lambda p, path: path.write_bytes(b"photo")), \
                patch.object(recap, "load_image_model", side_effect=AssertionError("ห้ามโหลดตัววาดบน Windows")):
            recap.draw(Path(d), PLAN, log=lambda m: None)
            files = [(Path(d) / recap.scene(PLAN, s)[1]).read_bytes() for s in PLAN["segments"]]
        self.assertEqual(files, [b"photo", b"photo"])

    def test_photo_credits_reach_the_caption_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            work = root / "out" / "story-x"
            work.mkdir(parents=True)
            (work / "recap.mp4").write_bytes(b"video")
            photo = {"url": "u", "title": "Emu.jpg", "author": "Jane", "license": "CC BY 2.0", "page": "https://commons/emu"}
            names = [recap.scene(PLAN, s)[1] for s in PLAN["segments"]]
            stale = dict(photo, title="Old.jpg", page="https://commons/old")
            (work / "photo-credits.json").write_text(json.dumps({names[0]: photo, names[1]: photo, "scene-gone.png": stale}))
            with patch.object(recap, "OUT", root / "out"), patch.object(recap, "FINAL", root / "final"), \
                    patch.object(recap, "HISTORY", root / "history.txt"):
                final = recap.finalize(work / "recap.mp4", PLAN, "story-x", "เรื่องเล่า", "", "-", "local-male")
            caption = final.with_suffix(".txt").read_text(encoding="utf-8")
        self.assertIn('"Emu.jpg" โดย Jane | CC BY 2.0 | https://commons/emu', caption)
        self.assertIn("ดัดแปลง", caption, "CC BY/BY-SA ต้องบอกว่าดัดแปลงรูป")
        self.assertEqual(caption.count("Emu.jpg"), 1, "รูปเดียวกันหลายฉากใส่เครดิตครั้งเดียว")
        self.assertNotIn("Old.jpg", caption, "รูปของฉากที่ไม่อยู่ในคลิปแล้วห้ามใส่เครดิต")
        self.assertIn("บทพากย์ที่ส่งให้เสียงอ่าน", caption, "ต้องมีข้อความที่ส่งให้เสียงพากย์ ไว้เทียบตอนฟังว่าอ่านผิดตรงไหน")


if __name__ == "__main__":
    unittest.main()
