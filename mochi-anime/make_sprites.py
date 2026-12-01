"""ตัดพื้นขาวของภาพโมจิที่ Codex วาด (sprites-src/*.png) -> sprites/<ชื่อ>.png โปร่งใส + sprites/sprites.json
จุดยึด (ax, ay) = กลางลำตัวที่ขอบล่าง (ไม่นับหาง) ให้ทุกสีหน้าวางตรงที่เดียวกันแม้ Codex วาดตำแหน่ง/ขนาดต่างกันนิดหน่อย
รัน: uv run python make_sprites.py
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).parent
SRC, OUT = HERE / "sprites-src", HERE / "sprites"


def cutout(src):
    """flood fill พื้นขาวจากขอบภาพ (แบบ nongmor.key_white แต่ไม่ครอป/ไม่ปิดขอบแข็ง) คืน RGBA"""
    img = Image.open(src).convert("RGB")
    mark = (255, 0, 255)
    for xy in ((0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1)):
        if img.getpixel(xy) != mark:
            ImageDraw.floodfill(img, xy, mark, thresh=48)
    alpha = ImageChops.difference(img, Image.new("RGB", img.size, mark)).convert("L").point(lambda v: 255 if v else 0)
    rgba = Image.new("RGB", img.size, "white")
    rgba.paste(img, mask=alpha)
    rgba = rgba.convert("RGBA")
    rgba.putalpha(alpha)
    return rgba


def anchor(rgba):
    """ครอปเหลือตัวละคร แล้วหาจุดกลางลำตัวที่ขอบล่าง: แถวล่างสุด 4% ของตัว (เท้า/ก้น ไม่มีหาง) เอาช่วงกว้างสุดมาหาจุดกลาง"""
    box = rgba.getbbox()
    if not box:
        raise RuntimeError("ตัดพื้นหลังแล้วไม่เหลือตัวละคร")
    im = rgba.crop(box)
    a = im.getchannel("A")
    w, h = im.size
    xs = [x for y in range(int(h * 0.94), h) for x in range(w) if a.getpixel((x, y)) > 0]
    return im, {"w": w, "h": h, "ax": (min(xs) + max(xs)) / 2, "ay": h, "bw": max(xs) - min(xs)}


def main():
    OUT.mkdir(exist_ok=True)
    meta = {}
    for src in sorted(SRC.glob("*.png")):
        im, m = anchor(cutout(src))
        if m["h"] < 0.4 * Image.open(src).height:
            print(f"ข้าม {src.name}: ตัดพื้นแล้วตัวเล็กผิดปกติ ({m['h']} px)", file=sys.stderr)
            continue
        im.save(OUT / src.name)
        meta[src.stem] = m
        print(src.stem, m)
    (OUT / "sprites.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
