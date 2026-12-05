"""ทดลอง (2026-12-05): ตัวละครเป็น "ท่าทั้งตัวสำเร็จรูป" แทนหุ่นเชิดต่อชิ้น (ต่อชิ้นแล้วแขนขาบิดเบี้ยวทุกท่าที่ไม่ใช่ยืนตรง)
Codex วาดท่าทั้งตัวของตัวละครเดียว 16 ท่า ลาย/ขนาดเดียวกัน แล้วโค้ดแค่สลับท่า ขยับตำแหน่ง เด้ง หายใจ
ขั้น 1: uv run --with pillow --with pythainlp python stickman/cast/make_poses.py draw all   (หรือชื่อตัว)
ขั้น 2: uv run --with pillow python stickman/cast/make_poses.py build all  -> poses/<ตัว>/<ท่า>.png + poses.json
"""
import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from make_parts import PEOPLE, SRC, pieces  # noqa: E402

INTRO = (
    "Match EXACTLY the art style of the attached reference style-ref.jpg (soft watercolor chibi, big gentle eyes with one highlight, "
    "watercolor wash leaking slightly outside a thin brown pencil outline, muted pastel colors), and draw EXACTLY the same character "
    "as in the attached character reference (same face, hair, glasses or mustache if any, clothes, colors and shoes). "
    "This is a pose sheet for animation: every figure is the complete character from head to feet, all figures exactly the same size "
    "and the same head size (chibi: head about 40% of the height), standing on the same invisible ground line in their row. "
    "Pure flat white background (#FFFFFF), no paper texture, no ground shadow, no props, no furniture, no text, letters or numbers. "
    "Wide white gaps between the figures; no figure touches another. Clean natural anatomy: arms and legs bend only at elbows and knees, "
    "each hand has a clear readable mitten shape."
)

SHEETS = {
    "a": ("8 poses in 2 rows of 4, all front view or slightly turned. Row 1: "
          "1) standing relaxed, arms hanging naturally, gentle smile; "
          "2) talking, one open hand raised at chest height explaining, mouth half open; "
          "3) pointing with one arm stretched toward the viewer's right, looking that way; "
          "4) both hands on hips, confident; "
          "Row 2: 5) arms crossed on the chest, slight frown; "
          "6) waving one hand high above the shoulder, happy laughing; "
          "7) one hand pressed on the heart, sad touched eyes; "
          "8) both hands covering the face, crying, shoulders up."),
    "b": ("8 poses in 2 rows of 4. Row 1: "
          "9) sitting on an invisible low stool, front view, knees bent, hands resting on the knees; "
          "10) walking toward the viewer's right, three-quarter view, left leg forward, arms swinging; "
          "11) walking toward the viewer's right, three-quarter view, right leg forward, arms swinging the other way; "
          "12) holding both hands together in front of the chest as if holding a small object, looking down at it; "
          "Row 2: 13) crouching down on one knee, reaching one hand toward the ground; "
          "14) arms opened forward toward the viewer's right to hug someone, three-quarter view, warm smile; "
          "15) tired and sad, shoulders slumped, head down, arms hanging; "
          "16) jumping for joy, both arms up, feet off the ground, laughing."),
}
NAMES = {"a": ["stand", "talk", "point", "hips", "cross", "wave", "heart", "cover"],
         "b": ["sit", "walk1", "walk2", "hold", "crouch", "hug", "sad", "jump"]}


def draw(who):
    import longstory
    folder = HERE / "poses-src" / who  # โฟลเดอร์ละตัว (Codex หลายตัวทำพร้อมกันได้ ไฟล์ log ไม่ชนกัน)
    folder.mkdir(parents=True, exist_ok=True)
    ref = folder / "style-ref.jpg"
    ref.write_bytes((SRC / "style-ref.jpg").read_bytes())
    # ภาพอ้างอิงตัวละคร: แผ่นหัว + แผ่นชิ้นตัวที่ Codex วาดไว้ ย่อเป็น jpg เล็ก (ไฟล์ใหญ่ทำ Codex หลุดค้าง)
    h, b = Image.open(SRC / f"{who}-heads.png").convert("RGB"), Image.open(SRC / f"{who}-body.png").convert("RGB")
    sheet = Image.new("RGB", (max(h.width, b.width), h.height + b.height), "white")
    sheet.paste(h, (0, 0))
    sheet.paste(b, (0, h.height))
    sheet.thumbnail((900, 900))
    sheet.save(folder / f"{who}-ref.jpg", quality=80)
    jobs = [(f"{who}-{k}.png", f"Pose sheet of {PEOPLE[who]}: {d}") for k, d in SHEETS.items()]
    miss = longstory.codex_batches(folder, jobs, [ref, folder / f"{who}-ref.jpg"], INTRO, print, workers=2, timeout=1200)
    print("ยังไม่ได้:", miss)


HAND = {"hold": "mid", "heart": "mid", "point": "right", "hug": "right", "crouch": "left"}  # talk: ยกมือคนละข้างแล้วแต่ภาพ หาไม่แม่น  # ท่าที่มือถือ/ชี้/แตะของได้


def hand(im, side):
    """จุดมือในภาพ (สำหรับวางของในมือ): ผิวส่วนลำตัว (ใต้หัว เหนือขา) ที่อยู่ขวาสุด/ซ้ายสุด หรือกลางมวลผิวกลางตัว"""
    px, w, h = im.load(), im.width, im.height
    lo, hi = (.3, .75) if side != "left" else (.45, 1)
    skin = [(x, y) for y in range(int(h * lo), int(h * hi), 2) for x in range(0, w, 2)
            if px[x, y][3] > 200 and px[x, y][0] > 200 and px[x, y][1] > 150 and px[x, y][0] - px[x, y][2] > 30]
    if side == "mid":
        skin = [p for p in skin if abs(p[0] - w / 2) < w * .3 and p[1] < h * .65] or skin
    if not skin:
        return [w / 2, h * .55]
    if side == "mid":
        return [round(sum(p[0] for p in skin) / len(skin), 1), round(sum(p[1] for p in skin) / len(skin), 1)]
    ex = max(skin) if side == "right" else min(skin)
    near = [p for p in skin if abs(p[0] - ex[0]) < w * .08]  # ปลายมือ: กลางกลุ่มผิวที่อยู่สุดขอบ
    return [round(sum(p[0] for p in near) / len(near), 1), round(sum(p[1] for p in near) / len(near), 1)]


def build(who):
    out = HERE / "poses" / who
    out.mkdir(parents=True, exist_ok=True)
    meta, ref = {}, None
    for k, names in NAMES.items():
        ps = pieces(HERE / "poses-src" / who / f"{who}-{k}.png")
        assert len(ps) == len(names), f"{who}-{k}: ได้ {len(ps)} ท่า ต้องการ {len(names)}"
        heads = []
        for name, (_, _, im) in zip(names, ps):
            im.save(out / f"{name}.png", optimize=True)
            a = im.getchannel("A").load()
            feet = [x for x in range(im.width) if a[x, im.height - 3] > 128]  # จุดยืน = กลางเท้าแถวล่างสุด
            heads.append(im.height)
            meta[name] = {"w": im.width, "h": im.height, "foot": [(feet[0] + feet[-1]) / 2 if feet else im.width / 2, im.height]}
            if name in HAND:
                meta[name]["hand"] = hand(im, HAND[name])
        mid = max(heads)  # ท่าที่สูงสุดของแผ่น = ยืนตรง ใช้เทียบขนาดข้ามแผ่น (วัดความกว้างหัวพลาด เพราะแขนที่ยกขึ้นนับรวม)
        ref = ref or mid
        for name in names:  # สองแผ่นวาดคนละครั้ง ขนาดอาจต่างกัน: ย่อ/ขยายให้ท่ายืนสูงเท่าแผ่นแรก
            meta[name]["scale"] = round(ref / mid, 4)
    (out / "poses.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta))


def figures(path, n):
    """แผ่นท่าเพิ่ม (แถวเดียว) -> n ภาพตัวคน: ชิ้นเล็กที่แยกจากตัว (ของในมือ หยดน้ำตา) รวมเข้าตัวที่อยู่ใกล้สุด"""
    ps = pieces(path)
    top = max(p[2].height for p in ps)
    big = [p for p in ps if p[2].height > top * .5]
    if len(big) != n:
        return None
    groups = [[p] for p in big]
    for p in ps:
        if all(p is not b for b in big):
            min(groups, key=lambda g: abs(g[0][0] + g[0][2].width / 2 - p[0] - p[2].width / 2)).append(p)
    out = []
    for g in groups:
        x0, y0 = min(p[0] for p in g), min(p[1] for p in g)
        im = Image.new("RGBA", (max(p[0] + p[2].width for p in g) - x0, max(p[1] + p[2].height for p in g) - y0))
        for x, y, piece in g:
            im.alpha_composite(piece, (x - x0, y - y0))
        out.append(im)
    return out


def draw_extra(who, items, log=print):
    """ท่าเพิ่มของเรื่องนี้ items = {ชื่อ: คำอธิบาย} -> Codex วาดแผ่นเดียว (ท่ายืนอ้างอิงขนาด + ท่าใหม่) -> poses/<ตัว>/ + poses.json
    คืนชื่อท่าที่ได้ (Codex พัง/ตัดชิ้นไม่ตรงจำนวน = [] ใช้ท่าเดิมไป)"""
    import hashlib
    import longstory
    out = HERE / "poses" / who
    meta = json.loads((out / "poses.json").read_text(encoding="utf-8"))
    folder = HERE / "poses-src" / who
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "style-ref.jpg").write_bytes((SRC / "style-ref.jpg").read_bytes())
    ref = Image.new("RGB", (1500, 560), "white")  # ภาพอ้างอิง = ท่าทั้งตัวที่ใช้จริง (หน้า/ชุด/ลายตรงกับคลังกว่าแผ่นหัว-ชิ้นตัว)
    for k, name in enumerate(["stand", "talk", "walk1"]):
        im = Image.open(out / f"{name}.png").convert("RGBA")
        im.thumbnail((480, 540))
        ref.paste(im, (k * 500 + 10, 550 - im.height), im)
    ref.save(folder / f"{who}-poses-ref.jpg", quality=80)
    names = list(items)
    file = f"{who}-x-{hashlib.md5('|'.join(names).encode()).hexdigest()[:8]}.png"
    desc = (f"Pose sheet of {PEOPLE[who]}: {len(names) + 1} figures in ONE row, left to right. "
            "1) standing relaxed, front view, arms hanging, gentle smile (size reference); "
            + "; ".join(f"{k + 2}) {items[n]}" for k, n in enumerate(names))
            + ". Any object a figure holds is drawn in its hands, touching them, small enough to stay inside the figure's width.")
    try:
        if longstory.codex_batches(folder, [(file, desc)], [folder / "style-ref.jpg", folder / f"{who}-poses-ref.jpg"], INTRO, log, workers=1, timeout=900):
            return []
    except RuntimeError as e:
        log(f"วาดท่าใหม่ของ {who} ไม่ได้ ({str(e)[:120]}) · ใช้ท่าเดิม")
        return []
    figs = figures(folder / file, len(names) + 1)
    if not figs:
        log(f"แผ่นท่าใหม่ของ {who} ได้จำนวนตัวไม่ตรง · ใช้ท่าเดิม")
        return []
    st = meta["stand"]
    scale = round(st["h"] * st["scale"] / figs[0].height, 4)  # เทียบท่ายืนในแผ่นเดียวกัน = ขนาดเท่าท่าในคลัง
    for name, im in zip(names, figs[1:]):
        im.save(out / f"{name}.png", optimize=True)
        a = im.getchannel("A").load()
        feet = [x for x in range(im.width) if a[x, im.height - 3] > 128]
        meta[name] = {"w": im.width, "h": im.height, "foot": [(feet[0] + feet[-1]) / 2 if feet else im.width / 2, im.height],
                      "scale": scale, "desc": items[name]}
    # shortcut: สองงานวาดท่าตัวเดียวกันพร้อมกันจะเขียน poses.json ทับกัน (หน้าเว็บทำทีละงานอยู่แล้ว) ถ้าเปิดหลายงานพร้อมกันค่อยใส่ล็อก
    (out / "poses.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return names


def run(cmd, names):
    """names = ชื่อตัว หรือ all · วาดพร้อมกันทีละ 2 ตัว (Codex 4 ตัว)"""
    names = list(PEOPLE) if names == ["all"] else names
    if cmd == "build":
        for w in names:
            build(w)
        return
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(draw, names))


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:] or ["father"])
