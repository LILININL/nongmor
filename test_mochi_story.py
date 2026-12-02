import unittest

import mochi_story

LIB = {"poses": {"idle": "", "walk": "", "happy": ""}, "loops": {}, "rooms": {"living": ""}, "floor": 0.78,
       "props": {"box": {"desc": "", "h": 150, "use": "in"}, "ball": {"desc": "", "h": 60, "use": ""}}}


def raw(title="โมจิกับกล่อง", desc="โมจิอยากนอนในกล่อง จะทำได้ไหม?"):
    beat = lambda **k: {"pose": "idle", "move": "stay", "dur": 2, **k}
    return {"title": title, "description": desc, "hashtags": ["#แมว", "#TomAndJerry"],
            "scenes": [{"room": "kitchen?", "mood": "funny", "props": [{"id": "box", "x": 70}, {"id": "sofa", "x": 20}], "start": 20,
                        "beats": [beat(pose="walk", move="walk", to=50, cat="curious"),
                                  beat(pose="happy", move="jump", to="box", cat="effort", fx="whoosh"),
                                  beat(pose="dance", move="fly", to="sofa", prop={"id": "box", "do": "tip"}, cat="surprised", fx="crash"),
                                  beat(move="tumble", to=10, dur=99, fx="boing", cat="effort")]},
                       {"room": "living", "beats": []}]}


class Plan(unittest.TestCase):
    def test_clean_keeps_only_library_things(self):
        plan = mochi_story.clean_plan(raw(), LIB)
        s = plan["scenes"][0]
        self.assertEqual(len(plan["scenes"]), 1)  # ฉากไม่มีจังหวะตัดทิ้ง
        self.assertEqual((s["room"], [p["id"] for p in s["props"]]), ("living", ["box"]))  # ห้อง/ของนอกคลังไม่ใช้
        self.assertEqual(plan["hashtags"], ["#แมว"])  # แท็กชื่อการ์ตูนดังตัดทิ้ง
        b = s["beats"]
        self.assertEqual((b[2]["pose"], b[2]["move"], b[2]["to"]), ("idle", "stay", None))
        self.assertEqual((b[3]["dur"], "fx" in b[3]), (6.0, False))
        self.assertIn("ค่าอาหารแมว", plan["description"])

    def test_rejects_famous_cartoon_title(self):
        with self.assertRaises(RuntimeError):
            mochi_story.clean_plan(raw(title="โมจิแบบทอมแอนด์เจอร์รี่"), LIB)


class Timeline(unittest.TestCase):
    def test_jump_into_box_then_box_tips_drops_mochi(self):
        segs, total = mochi_story.timeline(mochi_story.clean_plan(raw(), LIB), LIB)
        floor = 0.78 * mochi_story.H
        self.assertEqual(segs[1]["b"]["in"], "box")  # กระโดดลงกล่อง
        self.assertLess(segs[1]["b"]["y"], floor)
        self.assertEqual(segs[2]["b"]["in"], "")  # กล่องล้ม = หล่นออกมา
        self.assertEqual(segs[2]["pb"]["box"]["rot"], 90.0)
        self.assertEqual(segs[3]["b"]["y"], floor)
        self.assertAlmostEqual(total, sum(s["dur"] for s in segs))
        self.assertGreaterEqual(segs[0]["dur"], 2)  # เดินไม่ทันเวลา = ยืดเวลา ไม่วาร์ป

    def test_mochi_rides_moving_prop(self):
        plan = mochi_story.clean_plan({"title": "ขี่", "description": "?", "scenes": [{"room": "living", "props": [{"id": "box", "x": 50}], "start": 20,
                                       "beats": [{"pose": "idle", "move": "jump", "to": "box"},
                                                 {"pose": "happy", "move": "stay", "prop": {"id": "box", "do": "slide", "to": 80}},
                                                 {"pose": "idle"}, {"pose": "idle"}]}]}, LIB)
        segs, _ = mochi_story.timeline(plan, LIB)
        self.assertTrue(segs[1]["ride"])
        self.assertEqual((segs[1]["b"]["x"], segs[1]["b"]["in"]), (0.8 * mochi_story.W, "box"))

    def test_mochi_voice_on_pose_change_sparse_and_alternating(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            for n in ("happy-1", "happy-2"):
                (Path(d) / f"{n}.m4a").write_bytes(b"")
            beats = [{"pose": "happy"}, {"pose": "idle"}, {"pose": "happy"}, {"pose": "happy"}, {"pose": "idle"}, {"pose": "happy"},
                     {"pose": "surprised"}]
            plan = mochi_story.clean_plan({"title": "ท", "description": "?", "scenes": [{"room": "living", "start": 20, "beats": beats}]},
                                          {**LIB, "poses": {"idle": "", "happy": "", "surprised": ""}})
            segs, _ = mochi_story.timeline(plan, LIB)
            with mock.patch.object(mochi_story, "VOICE_DIR", Path(d)):
                got = [(round(t, 1), p.stem) for t, p in mochi_story.voice_items(plan, segs)]
        # t=0 ต้นคลิปเงียบ · t=4 เปลี่ยนเป็นดีใจ · t=6 ท่าเดิม ไม่ซ้ำ · t=10 ดีใจอีก (ห่าง 6 วิ) ใช้อีกแบบ · ตกใจไม่มีไฟล์ = เงียบ
        self.assertEqual(got, [(4.1, "happy-1"), (10.1, "happy-2")])


if __name__ == "__main__":
    unittest.main()
