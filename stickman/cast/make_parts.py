"""คลังตัวละครหุ่นเชิด (ลาย ค จิบิสีน้ำ ที่ผู้ใช้เลือก 2026-12-05) — Codex วาดครั้งเดียว ไม่ได้รันทุกคลิป
ขั้น 1: uv run python stickman/cast/make_parts.py draw   -> src/<ตัว>-heads.png, src/<ตัว>-body.png
ขั้น 2: uv run python stickman/cast/make_parts.py cut    -> src/<ตัว>-*-pieces.png (ภาพเลขชิ้น) ให้ดูแล้วใส่ชื่อชิ้นใน cast.json
ขั้น 3: uv run python stickman/cast/make_parts.py build  -> <ตัว>/<ชิ้น>.png + parts.json (จุดต่อข้อ)
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
sys.path.insert(0, str(HERE.parents[1]))

PEOPLE = {
    "woman": "the young woman from the reference sheet: short brown bob hair, pink t-shirt, lilac shorts, cream shoes",
    "man": "the young man from the reference sheet: messy short brown hair, light blue short-sleeve button shirt, brown long trousers, brown shoes",
    "mother": "a Thai mother in her late 30s: black shoulder-length hair tied in a low ponytail, mint green short-sleeve blouse, dark navy long trousers, flat dark shoes",
    "father": "a Thai father in his 40s: short neat black hair, small mustache, white short-sleeve polo shirt, gray long trousers, brown sandals",
    "grandma": "the grandmother from the reference sheet: gray hair in a bun, round glasses, kind wrinkles, cream short-sleeve button blouse, loose lilac calf-length pants (NOT a skirt), brown slip-on shoes",
    "grandpa": "a Thai grandfather: short white hair, thin white mustache, round glasses, kind wrinkles, beige short-sleeve shirt, brown loose long trousers, brown sandals",
    "girl": "a little Thai girl about 7 years old: black hair in two short pigtails, coral t-shirt, denim blue shorts, white sneakers",
    "boy": "the little boy from the reference sheet: messy short brown hair, yellow t-shirt, blue shorts, white sneakers",
}  # ทุกตัวใส่กางเกง ไม่มีกระโปรง (ขาต้องขยับเป็นท่อนได้)

INTRO = (
    "Match EXACTLY the art style of the attached reference sheet style-ref.jpg (soft watercolor chibi, big gentle eyes with one highlight, "
    "watercolor wash leaking slightly outside a thin brown pencil outline, muted pastel colors). "
    "These are cut-out puppet pieces for animation. Pure flat white background (#FFFFFF), no paper texture, no shadows on the ground, "
    "no text, letters or numbers. Every piece is separated from the others by wide white gaps; no piece touches or overlaps another."
)

HEADS = ("A sheet of 10 heads of {who}, all exactly the same size, same hair, laid out in 3 rows with wide gaps. "
         "Each head ends at the chin: no neck, no shoulders. "
         "Row 1 (front view): gentle closed-mouth smile; talking with mouth half open; laughing with happy closed eyes and open mouth; crying with big tears. "
         "Row 2 (front view): surprised with round eyes and small round open mouth; eyes peacefully closed (sleeping or blinking); sad worried with eyebrows up; angry pouting with frowning eyebrows. "
         "Row 3: head turned three-quarters to the viewer's right, gentle smile; the same three-quarter head talking with mouth half open.")

BODY = ("Body pieces of {who} for a puppet, front view, at the scale of a full figure about 1000 px tall, laid out in one row left to right with wide gaps: "
        "1) torso: short neck stub plus the top from neckline down to the waist, sleeves cut off at the shoulders with rounded arm holes, no arms, no head; "
        "2) hips: the waist and pants/shorts from waist down to the top of the thighs only, no legs; "
        "3) ONE upper arm from shoulder to elbow, hanging straight down, with its sleeve, both ends rounded; "
        "4) ONE forearm hanging straight down with a soft relaxed mitten hand at the bottom, rounded top end; "
        "5) ONE thigh hanging straight down with its pants fabric, both ends rounded; "
        "6) ONE lower leg hanging straight down with its shoe at the bottom seen from the front, rounded top end. No skirt or dress.")


def draw():
    import longstory
    jobs = []
    for k, who in PEOPLE.items():
        jobs += [(f"{k}-heads.png", HEADS.format(who=who)), (f"{k}-body.png", BODY.format(who=who))]
    miss = longstory.codex_batches(SRC, jobs, [SRC / "style-ref.jpg"], INTRO, print, workers=4, timeout=900)
    print("ยังไม่ได้:", miss)


def pieces(path, thresh=40, gap=18):
    """ตัดพื้นขาว แล้วแยกชิ้นตามก้อนที่ติดกัน (ก้อนใกล้กันไม่เกิน gap px เช่นน้ำตา รวมเป็นชิ้นเดียว)"""
    img = Image.open(path).convert("RGB")
    mark = (255, 0, 255)
    for xy in ((0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1)):
        if img.getpixel(xy) != mark:
            ImageDraw.floodfill(img, xy, mark, thresh=thresh)
    alpha = Image.eval(Image.frombytes("L", img.size, bytes(0 if p == mark else 255 for p in img.getdata())), lambda v: v)
    grown = alpha.filter(ImageFilter.MaxFilter(gap | 1))  # ขยายก้อนให้ชิ้นเล็กข้างๆ แตะกัน
    lab = grown.copy().convert("I")
    w, h = alpha.size
    px, boxes, n = lab.load(), [], 0
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            if px[x, y] == 255:
                n += 1
                ImageDraw.floodfill(lab, (x, y), 1000 + n)
    lp = lab.load()
    for i in range(1, n + 1):
        boxes.append([w, h, 0, 0])
    for y in range(h):
        for x in range(w):
            v = lp[x, y]
            if v > 1000:
                b = boxes[v - 1001]
                b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x + 1), max(b[3], y + 1)
    rgba = img.convert("RGBA")
    rgba.putalpha(alpha)
    out = []
    for b in boxes:
        crop = rgba.crop(b)
        box = crop.getchannel("A").getbbox()
        if box and (box[2] - box[0]) * (box[3] - box[1]) > 1500:
            out.append((b[0] + box[0], b[1] + box[1], crop.crop(box)))
    out.sort(key=lambda p: p[1] + p[2].height / 2)  # เรียงแถวบนลงล่าง (กลางชิ้นห่างกันเกิน 150 px = แถวใหม่) แล้วซ้ายไปขวา
    rows, last = [], None
    for p in out:
        cy = p[1] + p[2].height / 2
        if last is None or cy - last > 150:
            rows.append([])
        rows[-1].append(p)
        last = cy
    return [p for r in rows for p in sorted(r, key=lambda p: p[0])]


CROP = {("woman", "hips"): (0, .86), ("woman", "thigh"): (.68, 1)}  # (บน, ล่าง) สัดส่วนความสูงที่เก็บไว้ ดูจากภาพจริง
HEAD_NAMES = ["smile", "talk", "laugh", "cry", "shock", "sleep", "sad", "angry", "side", "sideTalk"]
BODY_NAMES = ["torso", "hips", "uarm", "farm", "thigh", "shin"]


def widths(im):
    """ความกว้างทึบของแต่ละแถว (กลางแถว, กว้าง)"""
    a, out = im.getchannel("A").load(), []
    for y in range(im.height):
        xs = [x for x in range(im.width) if a[x, y] > 128]
        out.append(((xs[0] + xs[-1]) / 2, xs[-1] - xs[0]) if xs else (im.width / 2, 0))
    return out


def chin(im):
    """คาง = กลางของสีผิวในแถวล่างๆ (ไม่นับหางม้า/มวยผมที่ห้อยต่ำข้างหนึ่ง ซึ่งทำให้หัวเยื้อง)"""
    px, w, h = im.load(), im.width, im.height
    skin = [(x, y) for y in range(int(h * .6), h) for x in range(w)
            if px[x, y][3] > 200 and px[x, y][0] > 200 and px[x, y][1] > 150 and px[x, y][0] - px[x, y][2] > 30]
    if not skin:
        return [w / 2, h]
    return [sum(p[0] for p in skin) / len(skin), max(p[1] for p in skin)]  # กลางมวลผิวส่วนล่างของหน้า


def tube(im):
    """ความกว้างของท่อน (มัธยฐานความกว้างแถวช่วงกลางชิ้น ไม่นับมือ/รองเท้า/ปลายมน)"""
    rw = sorted(c[1] for c in widths(im)[int(im.height * .3):int(im.height * .7)])
    return rw[len(rw) // 2]


def trim(name, im):
    """ต่อข้อให้เนียน: แขนบนตัดแขนเสื้อทิ้ง (แขนเสื้อของตัวเสื้อคลุมโคนแขนอยู่แล้ว ไม่ซ้อนสองชั้น)
    แขนบน/ต้นขาตัดปลายล่างที่มนทิ้งเป็นรอยตัดตรง แล้ววางทับหัวมนของท่อนล่าง = ศอก/เข่าไม่มีเส้นขอบวงซ้อน"""
    w, h, rw = im.width, im.height, widths(im)
    top = 0
    if name == "uarm":  # แขนเสื้อกว้างกว่าแขน: หาแถวสุดท้ายที่ยังกว้างเกินแขน (ดูความกว้าง ไม่ดูสี เสื้อพาสเทลสีใกล้ผิว)
        arm = sorted(c[1] for c in rw[int(h * .75):int(h * .9)])[0]
        wide = [y for y in range(int(h * .8)) if rw[y][1] > arm * 1.12]
        top = wide[-1] + 10 if wide else 0  # เผื่อเส้นขอบชายแขนเสื้อ
    bot = h - int(tube(im) * .55)
    return im.crop((0, top, w, max(bot, top + 20)))


def joints(name, im):
    """จุดต่อของชิ้น (พิกัดในภาพ): a = ข้อบน, b = ข้อล่าง/ปลาย"""
    w, h, rw = im.width, im.height, widths(im)
    top = rw[int(h * .04)]
    if name == "torso":  # a = โคนคอ (หัววางทับ), b = เอว, sh = ไหล่ (แขนต่อ)
        neck = next(y for y in range(h) if rw[y][1] > w * .45)  # แถวแรกที่กว้างเกินคอ = ไหล่
        hem = next(y for y in range(h) if rw[y][1] > w * .9)  # ชายแขนเสื้อ
        return {"a": [top[0], neck], "b": [w / 2, h * .97], "sh": [w * .24, neck + (hem - neck) * .62], "bw": rw[int(h * .95)][1]}
    if name == "hips":  # ขาต่อในกางเกง (โคนขาซ่อนใต้กางเกง) legw = ความกว้างปากขากางเกง (ต้นขากว้างเท่านี้ ไม่เป็นขั้น)
        px, y = im.load(), int(h * .9)
        run = [x for x in range(w // 2) if px[x, y][3] > 128]
        return {"a": [w / 2, h * .1], "leg": [w * .3, h * .5], "legw": (run[-1] - run[0] + 1) if run else w * .36}
    tw = tube(im)
    wat = lambda y: rw[min(h - 1, max(0, int(y)))][1]  # topw/botw = กว้างตรงรอยต่อ: ท่อนล่างย่อให้หัวกว้างเท่าปลายท่อนบน
    if name in ("uarm", "thigh"):
        return {"a": [rw[2][0], 0], "b": [rw[-3][0], h], "tw": tw, "topw": wat(2), "botw": wat(h - 3)}  # ตัดตรงทั้งสองปลายแล้ว
    if name == "farm":  # ข้อบน = กลางหัวมน (ซ่อนใต้ปลายตัดของแขนบน) ปลายล่าง = กลางมือ
        hw = max(c[1] for c in rw[int(h * .6):])
        return {"a": [top[0], tw * .5], "b": [rw[int(h * .96)][0], h - hw * .5], "tw": tw, "topw": wat(tw * .5)}
    if name == "shin":  # ปลายล่าง = พื้นรองเท้า
        return {"a": [top[0], tw * .5], "b": [rw[int(h * .5)][0], h], "tw": tw, "topw": wat(tw * .5)}


def build():
    meta = {}
    for who in PEOPLE:
        d = HERE / who
        d.mkdir(exist_ok=True)
        m = {}
        for kind, names in (("heads", HEAD_NAMES), ("body", BODY_NAMES)):
            ps = pieces(SRC / f"{who}-{kind}.png")
            assert len(ps) == len(names), f"{who}-{kind}: ได้ {len(ps)} ชิ้น ต้องการ {len(names)}"
            for name, (_, _, im) in zip(names, ps):
                if (who, name) in CROP:  # ตัดส่วนที่ซ้อนกันออก (ขาสั้นๆ ใต้กางเกง / ผ้าบนต้นขา) ไม่ให้โผล่เป็นรอยแหว่ง
                    top, bot = CROP[who, name]
                    im = im.crop((0, int(im.height * top), im.width, int(im.height * bot)))
                if name in ("uarm", "thigh"):
                    im = trim(name, im)
                im.save(d / f"{name}.png", optimize=True)
                j = {"w": im.width, "h": im.height}
                if kind == "body":
                    j.update(joints(name, im))
                else:
                    j.update({"chin": chin(im)})
                m[name] = j
        meta[who] = m
    (HERE / "parts.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta)[:600])


def cut():
    for src in sorted(SRC.glob("*-heads.png")) + sorted(SRC.glob("*-body.png")):
        ps = pieces(src)
        sheet = Image.new("RGB", (Image.open(src).width, Image.open(src).height), (60, 60, 70))
        d = ImageDraw.Draw(sheet)
        for i, (x, y, im) in enumerate(ps):
            sheet.paste(im, (x, y), im)
            d.rectangle([x, y, x + im.width, y + im.height], outline=(255, 80, 80), width=3)
            d.text((x + 6, y + 4), str(i), fill=(255, 255, 0), font_size=48)
        sheet.save(src.with_name(src.stem + "-pieces.png"))
        print(src.name, len(ps), "ชิ้น")


if __name__ == "__main__":
    {"draw": draw, "cut": cut, "build": build}[sys.argv[1]]()
