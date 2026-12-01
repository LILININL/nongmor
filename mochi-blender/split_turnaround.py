"""ตัดภาพ turnaround (ตัวละครเดียวกัน 4 มุมเรียงแถวบนพื้นขาว) เป็น front/left/back/right.png พื้นโปร่ง จัตุรัส ขนาดเท่ากันทุกมุม
ขนาดตัวละครในทุกภาพใช้สเกลเดียวกัน (ไม่ขยายทีละภาพ) ความสูง/ความกว้างจริงของแต่ละมุมจึงยังเทียบกันได้
รัน: uv run --with pillow python split_turnaround.py turnaround.png out_dir
"""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
img = Image.open(src).convert("RGB")
mark = (255, 0, 255)
for xy in ((0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1)):
    ImageDraw.floodfill(img, xy, mark, thresh=80)  # พื้นขาวที่ต่อจากขอบ = โปร่ง (พุงขาวในตัวไม่โดน เพราะมีเส้นขอบล้อม)
alpha = ImageChops.difference(img, Image.new("RGB", img.size, mark)).convert("L").point(lambda v: 255 if v else 0)
rgba = img.convert("RGBA")
rgba.putalpha(alpha)

# แบ่งตัวละครตามคอลัมน์ว่าง (ช่องว่างแนวตั้งระหว่างตัว)
cols = [any(alpha.getpixel((x, y)) for y in range(0, alpha.height, 2)) for x in range(alpha.width)]
spans, start = [], None
for x, on in enumerate(cols + [False]):
    if on and start is None:
        start = x
    elif not on and start is not None:
        if x - start > alpha.width * 0.04:  # ตัดเศษเล็กๆ (หนวด/เส้นหลุด) ทิ้ง
            spans.append((start, x))
        start = None
if len(spans) != 4:
    sys.exit(f"เจอตัวละคร {len(spans)} ตัว ไม่ใช่ 4 (ตรวจภาพ {src})")
boxes = [rgba.crop((a, 0, b, rgba.height)).getbbox() for a, b in spans]
size = max(max(bx[2] - bx[0], bx[3] - bx[1]) for bx in boxes)
side = int(size * 1.15)
bottom = max(bx[3] for bx in boxes)
for name, (a, b), bx in zip(("front", "left", "back", "right"), spans, boxes):
    piece = rgba.crop((a + bx[0], 0, a + bx[2], bottom))  # ทุกมุมยึดเส้นพื้นเดียวกัน
    canvas = Image.new("RGBA", (side, side), (255, 255, 255, 0))
    canvas.paste(piece, ((side - piece.width) // 2, side - piece.height - (side - size) // 2), piece)
    canvas.resize((1024, 1024), Image.LANCZOS).save(out / f"{name}.png")
    print(name, piece.size)
