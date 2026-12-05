"""คลังของประกอบลายสีน้ำเดียวกับตัวละคร (2026-12-06) — Codex วาดครั้งเดียว แทนของที่ AI เคยวาดเป็นเส้นดำหนาเอง
ขั้น 1: uv run --with pillow --with pythainlp python stickman/cast/make_props.py draw
ขั้น 2: uv run --with pillow python stickman/cast/make_props.py build  -> props/<ของ>.png + props.json
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from make_parts import SRC, pieces  # noqa: E402

INTRO = (
    "Match EXACTLY the art style of the attached reference style-ref.jpg (soft watercolor, thin brown pencil outline, "
    "watercolor wash leaking slightly outside the line, muted pastel colors, cute simple shapes). "
    "These are separate cut-out objects for an animated story set in Thailand. Pure flat white background (#FFFFFF), no paper texture, "
    "no ground shadow, no people, no text, letters, numbers or symbols on anything. Draw each object whole, upright, seen from the front "
    "or slightly from above, laid out in 2 rows of 4 with wide white gaps; no object touches another."
)

# ชื่อ, คำบรรยาย, ความสูงเทียบความสูงผู้ใหญ่ในเรื่อง (ตัวคนสูง 1.0; ของถือมือขยายราว 1.5 เท่าของจริง ตัวจิบิมือโต ของจริงเล็กจนมองไม่เห็น) — ของจึงมีขนาดสมจริงเสมอ AI ขยายจนล้นจอไม่ได้
PROPS = {
    "a": [("stool", "a low red plastic stool", .28), ("chair", "a simple wooden chair", .55), ("table", "a small wooden table", .42),
          ("bed", "a single bed with a pillow and a folded blanket, side view", .38), ("sofa", "a small two-seat sofa", .45),
          ("door", "a closed wooden house door in its frame", 1.1), ("lamp", "a tall floor lamp", .95), ("plant", "a potted green plant", .42)],
    "b": [("scissors", "a pair of old steel scissors, closed, lying horizontally", 0.13), ("bowl", "a bowl of Thai noodle soup", 0.14),
          ("cup", "a glass of water", 0.1), ("phone", "a smartphone with a blank screen", 0.12), ("letter", "a closed paper envelope", 0.11),
          ("gift", "a small gift box with a ribbon", 0.18), ("box", "a closed cardboard box", .22), ("bag", "a cloth shoulder bag", .22)],
    "c": [("book", "a closed book", 0.13), ("umbrella", "an open umbrella", .55), ("coin", "one plain gold coin with nothing engraved", 0.07),
          ("frame", "a small photo frame with an empty pale picture", 0.16), ("flowers", "a bouquet of flowers wrapped in paper", .24),
          ("cape", "a barber's cape: a plain light blue cloth sheet spread flat", .5), ("heart", "a soft red heart", 0.16),
          ("cat", "a cute orange cat sitting", .25)],
}


def draw():
    import longstory
    folder = HERE / "props-src"
    folder.mkdir(exist_ok=True)
    ref = folder / "style-ref.jpg"
    ref.write_bytes((SRC / "style-ref.jpg").read_bytes())
    jobs = [(f"props-{k}.png", "8 objects, row 1 left to right then row 2: " + "; ".join(f"{i}) {d}" for i, (_, d, _) in enumerate(v, 1)))
            for k, v in PROPS.items()]
    print("ยังไม่ได้:", longstory.codex_batches(folder, jobs, [ref], INTRO, print, workers=2, timeout=1200))


def build():
    out = HERE / "props"
    out.mkdir(exist_ok=True)
    meta = {}
    for k, items in PROPS.items():
        ps = pieces(HERE / "props-src" / f"props-{k}.png")
        assert len(ps) == len(items), f"props-{k}: ได้ {len(ps)} ชิ้น ต้องการ {len(items)}"
        for (name, _, size), (_, _, im) in zip(items, ps):
            im.save(out / f"{name}.png", optimize=True)
            meta[name] = {"w": im.width, "h": im.height, "size": size}
    (out / "props.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta))


if __name__ == "__main__":
    {"draw": draw, "build": build}[sys.argv[1]]()
