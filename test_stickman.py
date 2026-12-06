"""สติ๊กแมนวาดสด: ตัดซับ/เวลาคำ/แบ่งช่วง/แบบตัวละคร และ sandbox ของตัววาด (ไม่เรียก AI ไม่ใช้เครดิตเสียง)"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import stickman


class Captions(unittest.TestCase):
    def test_key_word_stays_one_chunk_and_punct_sticks(self):
        got = stickman.chunks("ทำไมเห็นคนหาวแล้วเราหาวตามทุกที?", key="หาวตาม")
        self.assertIn({"text": "หาวตาม", "key": True}, got)
        self.assertEqual("".join(c["text"] for c in got), "ทำไมเห็นคนหาวแล้วเราหาวตามทุกที?")
        self.assertFalse(any(c["text"] == "?" for c in got))

    def test_missing_words_share_time_in_order(self):
        words = [{"text": "ปี", "key": False}, {"text": "2567", "key": False}, {"text": "นะ", "key": False}]
        chars = "ปี สองพันห้าร้อยหกสิบเจ็ด นะ"
        got = {"alignment": {"characters": list(chars), "character_start_times_seconds": [i * .1 for i in range(len(chars))],
                             "character_end_times_seconds": [i * .1 + .1 for i in range(len(chars))]}}
        out = stickman.timed(words, got, 10.0, 3.0)
        self.assertEqual(out[0]["start"], 10.0)
        self.assertTrue(out[0]["end"] <= out[1]["start"] < out[1]["end"] <= out[2]["start"])  # ตัวเลขหาไม่เจอ แบ่งเวลาระหว่างคำข้างเคียง

    def test_parts_split_long_clip(self):
        sents = [{"start": i * 10.0, "end": i * 10.0 + 9} for i in range(12)]
        got = stickman.parts(sents, 125.0)
        self.assertEqual(got[0][0], 0.0)
        self.assertEqual(got[-1][1], 125.0)
        self.assertEqual(sum(len(g) for _, _, g in got), 12)
        self.assertTrue(all(sents[g[-1]]["end"] - sents[g[0]]["start"] <= stickman.CHUNK for _, _, g in got))

    def test_cast_looks_fixed_per_character(self):
        plan = {"narrator": "yai", "narrator_gender": "female", "narrator_age": "old",
                "characters": [{"id": "boy", "name": "หลาน", "look": "a little boy"}, {"id": "yai", "name": "ยาย", "look": "an old grandmother"}]}
        got = stickman.cast_looks(plan).splitlines()
        self.assertIn("narrator", got[0])
        self.assertIn("who:'grandma'", got[0])
        self.assertIn("actor(", got[1])
        self.assertIn("who:'boy'", got[1])  # ตัวการ์ตูนจากคลังหุ่นเชิดตามเพศ+วัย
        two = stickman.cast_looks({"characters": [{"id": "a", "name": "ก", "look": "a young woman"}, {"id": "b", "name": "ข", "look": "her friend, a woman"}]})
        self.assertIn("who:'woman'", two)
        self.assertIn("who:'mother'", two)  # ผู้หญิงสองคนไม่ใช้หน้าเดียวกัน
        ages = stickman.cast_looks({"characters": [{"id": "s", "name": "ลูก", "look": "as a 15-year-old teen, school shirt"},
                                                   {"id": "d", "name": "พ่อ", "look": "middle-aged man, small mustache"}]})
        self.assertNotIn("grandpa", ages)  # "15-year-old"/"middle-aged" ไม่ใช่คนแก่ (เคยกลายเป็นปู่ทั้งเรื่อง)
        lung = stickman.cast_looks({"narrator": "ek", "narrator_age": "adult", "characters": [
            {"id": "ek", "name": "ลุงเอก", "look": "Thai man about 55, short graying hair"}, {"id": "p", "name": "ภู (วัยผู้ใหญ่)", "look": "Thai man about 25, tall"}]}).splitlines()
        self.assertIn("who:'father'", lung[0])  # ลุง 55 ปี ไม่ใช่ตัวหนุ่ม
        self.assertIn("who:'man'", lung[1])


class Voice(unittest.TestCase):
    def test_random_content_block_is_retried(self):
        import io
        import urllib.error
        from unittest.mock import patch
        calls = []

        def urlopen(req, timeout=0):
            calls.append(req.data)
            if len(calls) < 3:
                raise urllib.error.HTTPError(req.full_url, 403, "x", {}, io.BytesIO(b'{"detail":{"status":"content_against_policy"}}'))
            return io.BytesIO(b'{"audio_base64":""}')

        with TemporaryDirectory() as d, patch.object(stickman.nongmor, "api_key", lambda: "k"), patch("urllib.request.urlopen", urlopen):
            got = stickman.speak_timed("ประโยคทดสอบ", Path(d) / "v.json", prev="ก่อน", nxt="หลัง")
        self.assertEqual(got, {"audio_base64": ""})  # บล็อกสุ่ม 2 รอบ รอบที่ 3 ผ่าน
        self.assertEqual(len(calls), 3)


class StoryPoses(unittest.TestCase):
    def test_reuse_library_and_draw_only_missing(self):
        import sys
        import types
        with TemporaryDirectory() as d:
            d = Path(d)
            (d / "cast" / "poses" / "man").mkdir(parents=True)
            pj = d / "cast" / "poses" / "man" / "poses.json"
            pj.write_text(json.dumps({"stand": {"h": 1}, "phone": {"h": 1, "desc": "staring at a phone"}}), encoding="utf-8")
            drawn = []

            def draw_extra(who, items, log):
                drawn.append((who, dict(items)))
                m = json.loads(pj.read_text(encoding="utf-8"))
                m.update({n: {"h": 1, "desc": v} for n, v in items.items()})
                pj.write_text(json.dumps(m), encoding="utf-8")
                return list(items)

            answer = {"use": [{"who": "man", "pose": "phone"}, {"who": "man", "pose": "stand"}],
                      "new": [{"who": "man", "name": "carrypot", "desc": "lifting a rice pot"}, {"who": "man", "name": "Bad Name", "desc": "x"},
                              {"who": "ghost", "name": "fly", "desc": "x"}, {"who": "man", "name": "phone", "desc": "again"}]}
            old = stickman.KIT, stickman.ask_ai, sys.modules.get("make_poses")
            stickman.KIT, stickman.ask_ai = d, lambda *a, **k: answer
            sys.modules["make_poses"] = types.SimpleNamespace(draw_extra=draw_extra)
            try:
                plan = {"scenes": [{"lines": ["ผมจ้องจอโทรศัพท์", "แม่ยกหม้อข้าว"]}]}
                out = stickman.story_poses(plan, d, "- pat (ภัทร): actor({...,who:'man'})", "auto", print)
            finally:
                stickman.KIT, stickman.ask_ai = old[0], old[1]
                if old[2] is None:
                    sys.modules.pop("make_poses", None)
                else:
                    sys.modules["make_poses"] = old[2]
            self.assertEqual(drawn, [("man", {"carrypot": "lifting a rice pot"})])  # วาดเฉพาะท่าที่ยังไม่มี ชื่อเสีย/ตัวนอกเรื่องไม่วาด
            self.assertIn("pose:'phone'", out)  # ท่าที่คลังมีแล้วใช้ซ้ำ
            self.assertIn("pose:'carrypot'", out)
            self.assertNotIn("pose:'stand'", out)
            self.assertTrue((d / "poses.json").is_file())

    def test_figures_merge_loose_object_into_nearest_person(self):
        import sys
        from PIL import Image, ImageDraw
        sys.path.insert(0, str(stickman.KIT / "cast"))
        import make_poses
        with TemporaryDirectory() as d:
            im = Image.new("RGB", (900, 400), "white")
            g = ImageDraw.Draw(im)
            g.rectangle([100, 50, 160, 350], fill=(200, 120, 90))
            g.rectangle([500, 50, 560, 350], fill=(200, 120, 90))
            g.rectangle([600, 150, 650, 190], fill=(90, 90, 200))  # ของในมือที่วาดแยกจากตัว
            im.save(Path(d) / "s.png")
            figs = make_poses.figures(Path(d) / "s.png", 2)
            self.assertEqual(len(figs), 2)
            self.assertGreater(figs[1].width, figs[0].width + 40)  # ของรวมเข้าตัวที่ใกล้สุด
            self.assertIsNone(make_poses.figures(Path(d) / "s.png", 3))


@unittest.skipUnless(shutil.which("node") and (stickman.KIT / "node_modules" / "sharp").is_dir(), "ต้องมี node + sharp")
class Sandbox(unittest.TestCase):
    def test_check_reports_errors_and_blocks_escape(self):
        with TemporaryDirectory() as d:
            d = Path(d)
            codes = ["function draw(t){return ['town','park','room','night','sea','class'].map(k=>backdrop(k,40,300,1000,940,1215,t))[Math.floor(t)%6]+G(540,700,1,0,man({mood:'laugh',t}))+heart()+actor({who:'father',pose:[[0,'stand'],[1,'walk']],x:[[0,300],[2,700]],y:1215,t})+prop('chair',800,1215,1)+prop('cup',...actorPoint({who:'man',pose:'hold',x:500,y:1215,t},'hand'),1,{center:true});}",
                     "function draw(t){return nope(t);}",
                     "function draw(t){return P.constructor('return process')().version;}",
                     "function draw(t){return '';}"]
            for k, c in enumerate(codes):
                (d / f"scene-{k}.js").write_text(c, encoding="utf-8")
            words = [{"text": "ทดสอบ", "key": True, "start": .2, "end": .8, "width": 200}]
            job = {**{k: stickman.LAYOUT["doctor"][k] for k in ("width", "height", "stage", "title", "caption")}, "fps": 30, "duration": 8,
                   "words": words, "groups": [{"lines": [[0]]}], "sentences": [{"start": .2, "end": .8, "key": "ทดสอบ"}], "levels": [.5] * 240,
                   "presenter": None, "titles": [[0, 8, "หัวข้อ"]], "scenes": [{"start": k * 2.0, "file": f"scene-{k}.js"} for k in range(4)]}
            (d / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            out = subprocess.run(stickman.node_cmd(["check", d / "job.json"], d), capture_output=True, text=True, encoding="utf-8", timeout=120)
            rep = json.loads(out.stdout)
            self.assertTrue(rep[0]["ok"], rep[0])
            self.assertIn("nope", rep[1]["error"])
            self.assertIn("Code generation", rep[2]["error"])  # หลุดออกไปหา process ไม่ได้
            self.assertIn("returns nothing", rep[3]["error"])
            frames = subprocess.run(stickman.node_cmd(["frames", d / "job.json", 0, 2], d), capture_output=True, timeout=120)
            self.assertEqual(len(frames.stdout), 2 * 1080 * 1920 * 3)

    def test_cape_hangs_from_neck_not_over_face(self):
        js = ("const k=require('./kit.cjs'),fs=require('fs'),p='./cast/poses/man/poses.json',q='./cast/props/props.json';"
              "if(!fs.existsSync(p)||!fs.existsSync(q)){console.log('skip');process.exit(0);}"
              "k.setCast({P_man:JSON.parse(fs.readFileSync(p)),props:JSON.parse(fs.readFileSync(q))});"
              "const o={who:'man',pose:'sad',x:400,y:900,s:1,t:0};const g=k.finish(k.actor(o)+k.G(400,665,1,0,k.prop('cape',0,0,1,{center:true}))+k.actor({who:'man',pose:'sit',x:1000,y:900,s:1,t:0}).replace(/<use[^>]*>/g,''));"
              "const ny=k.actorPoint(o,'neck')[1];console.log(!g.includes('<!--cape')&&g.includes('c-props-cape\" transform=\"translate(400 '+k.n(ny)+')')?'ok':g);")
        out = subprocess.run(["node", "-e", js], cwd=stickman.KIT, capture_output=True, text=True, timeout=60).stdout.strip()
        if out == "skip":
            self.skipTest("ยังไม่มีคลังท่า/ของ")
        self.assertEqual(out, "ok")  # ผ้าคลุมใน G() ที่ AI วางทับหัว ต้องย้ายไปคล้องคอ


if __name__ == "__main__":
    unittest.main()
