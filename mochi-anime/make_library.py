"""คลังฉากและของเล่นของโมจิ: Codex วาดครั้งเดียวแล้วใช้ทุกตอน (ผู้ใช้ 2026-12-02: วาดทุกรูปทุกตอนเปลืองไป)
rooms/<ห้อง>.png = ห้องเปล่าแบบเวทีมองด้านข้าง · props/<ของ>.png = ของตัดพื้นขาวแล้ว · library.json = ข้อมูลให้ AI เขียนบทและตัวเล่นตอน
รัน: uv run --with pillow python mochi-anime/make_library.py   (วาดเฉพาะที่ยังไม่มี เพิ่มห้อง/ของได้ที่ ROOMS/PROPS)
"""
import json
import shutil
import sys
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
LIB = HERE / "library"
FLOOR = 0.78  # พื้นห้องอยู่ที่ 78% ของความสูงภาพ (ตัวเล่นวางโมจิ/ของบนเส้นนี้)
STYLE = ("2D hand-drawn cartoon matching the attached style-ref.jpg: warm brown outlines, soft flat pastel colors, cozy and cute. "
         "No text, no letters, no logos, no characters, no animals.")
# ห้อง: คำบรรยายภาษาไทยให้ AI เลือก, คำสั่งวาด
ROOMS = {
    "living": ("ห้องนั่งเล่น โซฟา ชั้นหนังสือ หน้าต่าง", "a cozy living room with a sofa on the left, a bookshelf and a window with daylight"),
    "kitchen": ("ห้องครัว ตู้ เคาน์เตอร์ ตู้เย็น", "a cozy kitchen with cabinets, a counter on the right and a fridge on the left"),
    "bedroom": ("ห้องนอน เตียง โคมไฟ", "a cozy bedroom with a bed on the right, a bedside lamp and a window at night-blue dusk"),
    "garden": ("สวนหลังบ้าน หญ้า รั้ว ดอกไม้", "a sunny backyard garden with soft green grass, a low wooden fence, flowers and a blue sky"),
}
# ของ: คำบรรยายไทย, คำสั่งวาด, ความสูงบนจอ (พิกเซลที่ 720p โมจิสูง ~200), โมจิทำอะไรกับมันได้ ("in" มุดเข้า / "on" ขึ้นไปนั่ง / "")
PROPS = {
    "box": ("กล่องกระดาษใหญ่ มุดเข้าได้", "a big open cardboard box, opening facing up, front view", 150, "in"),
    "shoebox": ("กล่องรองเท้าใบจิ๋ว เล็กกว่าโมจิ", "a tiny open shoe box with its lid leaning on it, front view", 70, "in"),
    "ball": ("ลูกบอลยางสีแดง เด้งได้", "a shiny red rubber ball", 60, ""),
    "yarn": ("ลูกไหมพรมสีชมพู กลิ้งได้", "a pink ball of yarn with a loose strand", 55, ""),
    "cushion": ("เบาะนุ่มสีมิ้นต์ นอนได้", "a round soft mint-green pet cushion, side view", 60, "on"),
    "bowl": ("ชามข้าวแมวมีปลาเม็ด", "a cat food bowl full of fish-shaped kibble, side view", 45, ""),
    "fishtoy": ("ตุ๊กตาปลาของเล่น", "a cute plush fish toy lying on its side", 45, ""),
    "basket": ("ตะกร้าผ้า มุดเข้าได้", "a woven laundry basket with a folded towel inside, front view", 130, "in"),
    "vacuum": ("หุ่นยนต์ดูดฝุ่นกลมแบน วิ่งได้", "a flat round robot vacuum cleaner, side view", 58, "on"),
    "stool": ("เก้าอี้ไม้เตี้ย ขึ้นไปยืนได้", "a short wooden stool, side view", 110, "on"),
}


def info():
    """ข้อมูลคลังให้ตัวเล่นและ AI (เฉพาะที่วาดแล้ว)"""
    return {"floor": FLOOR,
            "rooms": {k: v[0] for k, v in ROOMS.items() if (LIB / "rooms" / f"{k}.png").is_file()},
            "props": {k: {"desc": v[0], "h": v[2], "use": v[3]} for k, v in PROPS.items() if (LIB / "props" / f"{k}.png").is_file()}}


def main():
    import longstory
    from make_loops import key
    (LIB / "rooms").mkdir(parents=True, exist_ok=True)
    (LIB / "props").mkdir(parents=True, exist_ok=True)
    # โฟลเดอร์วาดถาวร (ไม่ใช้ temp): ครั้งแรกเปิดภาพไม่ได้แล้ว temp ถูกลบ ภาพ 14 ภาพหาย · รันใหม่ = วาดเฉพาะที่ขาด
    tmp = LIB / "_draw"
    tmp.mkdir(exist_ok=True)
    ref = longstory.small_ref(HERE.parent / "mochi-wan" / "reference" / "shot1-start.png", tmp / "style-ref.jpg")
    rooms = [(f"room-{k}.png", f"{v[1]}. EMPTY room seen straight from the side like a theatre stage, landscape 16:9. The floor "
              f"is a wide flat open strip across the bottom {round((1 - FLOOR) * 100) + 4}% of the image with NOTHING standing on it; "
              "furniture only at the far left/right edges or on the back wall.") for k, v in ROOMS.items()
             if not (LIB / "rooms" / f"{k}.png").is_file()]
    props = [(f"prop-{k}.png", f"ONE {v[1]}, centered, on a plain pure white background, no shadow, no floor, nothing else.")
             for k, v in PROPS.items() if not (LIB / "props" / f"{k}.png").is_file()]
    missing = longstory.codex_batches(tmp, rooms + props, [ref], STYLE, print)
    time.sleep(5)  # Codex เพิ่งถูกปิด ไฟล์ล่าสุดอาจยังล็อกอยู่ (ครั้งแรกเปิดไม่ได้: Permission denied)
    for name, _ in rooms + props:
        if name in missing:
            continue
        kind, k = name[:-4].split("-", 1)
        if kind == "room":
            Image.open(tmp / name).convert("RGB").resize((1280, 720), Image.LANCZOS).save(LIB / "rooms" / f"{k}.png")
        else:  # ตัดพื้นขาว แล้วครอปให้พอดีของ
            cut = key(Image.open(tmp / name))
            cut.crop(cut.getbbox()).save(LIB / "props" / f"{k}.png")
    if missing:
        print("วาดไม่ได้:", ", ".join(missing), "(รันใหม่จะวาดเฉพาะที่ขาด)")
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    (LIB / "library.json").write_text(json.dumps(info(), ensure_ascii=False, indent=1), encoding="utf-8")
    print("คลัง:", json.dumps(info(), ensure_ascii=False))


if __name__ == "__main__":
    main()
