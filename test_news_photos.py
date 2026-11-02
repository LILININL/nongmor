import unittest
from unittest.mock import patch

import nongmor
import recap

recap.STATE_WRITES = False

PAGE = b"""<html><head><title>fallback</title>
<meta property="og:site_name" content="Thai PBS">
<meta property="og:title" content="&#3626;&#3619;&#3640;&#3611;&#3619;&#3634;&#3588;&#3634;&#3607;&#3629;&#3591;">
<meta content="https://img.example.com/news/gold.jpg" property="og:image">
<meta name="description" content="desc"></head></html>"""


class NewsPhotoTests(unittest.TestCase):
    def setUp(self):
        ok = patch.object(nongmor, "news_image_ok", return_value=True)  # ไม่โหลดภาพจริงในเทสต์
        ok.start()
        self.addCleanup(ok.stop)

    # 2026-11-03: ผู้ใช้สั่งให้ใช้ภาพจากเว็บข่าวก่อน หาไม่ได้ค่อยใช้ Wikipedia/คลังฟรี
    def test_news_page_becomes_a_credited_photo(self):
        with patch.object(recap, "fetch_bytes", return_value=PAGE) as fetch:
            photo = recap.news_photo("https://www.thaipbs.or.th/news/content/1")
        self.assertTrue(fetch.call_args.kwargs["browser"], "เว็บข่าวต้องเรียกด้วย UA เบราว์เซอร์")
        self.assertEqual(photo["url"], "https://img.example.com/news/gold.jpg")
        self.assertEqual(photo["title"], "ข่าว: สรุปราคาทอง")
        self.assertEqual(photo["author"], "Thai PBS")
        self.assertEqual(photo["source"], "เว็บข่าว thaipbs.or.th")
        self.assertEqual(photo["page"], "https://www.thaipbs.or.th/news/content/1")
        self.assertTrue(photo["news"])

    def test_logo_or_missing_image_is_skipped(self):
        for page in (PAGE.replace(b"news/gold.jpg", b"static/logo.png"), PAGE.replace(b"news/gold.jpg", b"images/social-media/home.png"),
                     PAGE.replace(b"news/gold.jpg", b"metadata/poster-1024x576.png"), b"<html><title>x</title></html>"):
            with patch.object(recap, "fetch_bytes", return_value=page):
                self.assertIsNone(recap.news_photo("https://example.com/a"))
        self.assertIsNone(recap.news_photo("javascript:alert(1)"))

    def test_news_pool_maps_ai_links_to_scenes_and_merges_duplicates(self):
        segs = [{"text": f"ประโยค {i}"} for i in range(6)]
        ai = {"articles": [{"url": "https://a.example/1", "scenes": [0, 2]}, {"url": "https://a.example/1", "scenes": [4]},
                           {"url": "https://b.example/2", "scenes": []}, {"url": "https://c.example/3", "scenes": [5]}]}
        photo = lambda url: {"url": url + ".jpg", "title": "ข่าว: x", "page": url, "news": True}
        with patch.object(nongmor, "ask_ai", return_value=ai), patch.object(recap, "news_photo", side_effect=photo):
            per, general = nongmor.news_pool(segs, "ทอง", ["https://a.example/1"], {5}, "auto", lambda _: None)
        self.assertEqual(sorted(per), [0, 2, 4], "ลิงก์ซ้ำรวมเลขฉาก ฉากที่เว้นไว้ (ปิดท้าย) ไม่ได้ภาพ")
        self.assertEqual([p["page"] for p in general], ["https://b.example/2", "https://c.example/3"], "ฉากที่ระบุใช้ไม่ได้ = ใช้ได้ทั้งเรื่อง")

    def test_same_image_on_many_articles_is_a_site_banner_and_sources_are_normalised(self):
        ai = {"articles": [{"url": "https://a.example/1", "scenes": [0]}, {"url": "https://a.example/2", "scenes": [1]}, {"url": "https://a.example/3", "scenes": [2]}]}
        photo = lambda url: {"url": "https://a.example/banner.jpg" if url != "https://a.example/3" else url + ".jpg", "title": "ข่าว: x", "page": url, "news": True}
        with patch.object(nongmor, "ask_ai", return_value=ai), patch.object(recap, "news_photo", side_effect=photo) as opened:
            per, general = nongmor.news_pool([{"text": "ก"}] * 4, "ทอง", "abc", set(), "auto", lambda _: None)
        self.assertEqual(sorted(per), [2], "ภาพเดียวกันหลายข่าวถูกตัดทิ้ง")
        self.assertEqual(per[2][0]["query"], "ทอง", "ภาพข่าวต้องมี query ให้ขั้นเลือกภาพ")
        self.assertEqual(opened.call_count, 3, "sources เป็นข้อความ = ไม่แตกเป็นตัวอักษร")

    def test_news_search_failure_still_uses_script_sources(self):
        with patch.object(nongmor, "ask_ai", side_effect=RuntimeError("quota")), \
                patch.object(recap, "news_photo", side_effect=lambda u: {"url": u + ".jpg", "title": "ข่าว", "page": u, "news": True}):
            per, general = nongmor.news_pool([{"text": "ก"}] * 3, "t", ["https://s.example/1"], set(), "auto", lambda _: None)
        self.assertEqual(per, {})
        self.assertEqual([p["page"] for p in general], ["https://s.example/1"])


if __name__ == "__main__":
    unittest.main()
