"""คลังท่าโมจิแบบวนลูป (แบบท่าขยับของน้องหมอ doctor-kid/assets/poses/anim): ทำครั้งเดียวแล้วใช้ทุกตอน
ภาพนิ่ง sprites/<ท่า>.png บนพื้นขาว -> Wan 2.2 ภาพต้น = ภาพจบ (วนต่อกันเนียน) -> เติมเฟรมเป็น 32 fps
-> ตัดพื้นขาว + เงาเทาที่ Wan ใส่มา (โค้ดวาดเงาเอง) -> loops/<ท่า>/<ท่า>-fNNN.webp + loops/index.json
รัน: uv run python mochi-anime/make_loops.py [ท่า ...]   (ไม่ใส่ = ทุกท่าใน LOOPS ที่ยังไม่มี) ต้องมี ComfyUI (เปิดให้เอง)
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "series"))
import wan_shot  # noqa: E402

SPRITES, LIB = HERE / "sprites", HERE / "loops"
SIZE, FPS = 512, 32
LOOK = ("Mochi the chubby round lavender cat with a cream-white cloud-shaped belly and a mint-green scarf. Plain pure white "
        "background, no floor, static camera, 2D cartoon with warm brown outlines and flat pastel colors, keep the face and "
        "colors exactly the same, ends in exactly the starting pose.")
# ท่า: (ภาพตั้งต้น, การเคลื่อนไหว) เติมได้เรื่อยๆ ไม่ต้องแก้ส่วนอื่น
LOOPS = {
    "happy": ("happy", "Mochi bounces happily in place: squashes down, springs up into a small hop, lands softly with a squash, wiggles its tail."),
    "idle": ("sleepy", "Mochi sits and breathes slowly with sleepy half-closed eyes, blinks slowly once, ears twitch, tail sways gently."),
    "look": ("open", "Mochi looks around curiously, tilts its head left then right, ears perk up and twitch, tail swishes."),
    "excited": ("delight", "Mochi with sparkly eyes wiggles excitedly, bouncing quickly on its tiny paws, tail swishing fast."),
    "surprised": ("surprised", "Mochi startles: jumps straight up in surprise with fur puffed out, then lands back down with wide eyes."),
    "pout": ("pout", "Grumpy Mochi stomps its front paws twice, puffs its cheeks and flicks its tail irritably."),
    "cry": ("cry", "Mochi cries: its round body shakes with sobs, little tears fly, small hiccups."),
    "yawn": ("yawn", "Mochi does a big yawn, stretching up tall, then settles back down sleepily."),
    "walk": ("side-walk", "Mochi faces right and walks IN PLACE with a waddling step cycle: paws stepping, round body bobbing, tail bouncing. It does not move across the frame."),
    "side": ("side", "Mochi sits facing right, looks ahead, blinks, ears twitch, tail sways."),
    "crouch": ("side", "Mochi faces right, crouches low and wiggles its rear end side to side, getting ready to pounce, eyes focused."),
    "back": ("back", "Mochi seen from behind sits still while its tail swishes side to side and its ears twitch."),
    "sleep": ("asleep", "Mochi sleeps soundly with eyes closed, breathing slowly, belly rising and falling, ears twitch once."),
}


def key(img):
    """flood fill จากขอบภาพ: พื้นขาว + เงาเทา (สว่าง สีจืด) โปร่งใส พุงขาวไม่โดนเพราะมีเส้นขอบกั้น คืน RGBA"""
    rgb = img.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    bg = lambda p: min(p) > 120 and max(p) - min(p) < 22  # ขาว/เทา ไม่มีสี (ขนลาเวนเดอร์ max-min ~45)
    alpha = Image.new("L", (w, h), 255)
    a = alpha.load()
    stack = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    while stack:
        x, y = stack.pop()
        if a[x, y] == 0 or not bg(px[x, y]):
            continue
        a[x, y] = 0
        stack += [(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= x + dx < w and 0 <= y + dy < h]
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def start_image(sprite, dst):
    """ท่าบนพื้นขาว 512x512 วางล่างกลาง เหลือที่ด้านบนให้กระโดด"""
    im = Image.open(SPRITES / f"{sprite}.png").convert("RGBA")
    k = 300 / im.height
    im = im.resize((round(im.width * k), 300), Image.LANCZOS)
    canvas = Image.new("RGB", (SIZE, SIZE), "white")
    canvas.paste(im, ((SIZE - im.width) // 2, SIZE - im.height - 40), im)
    canvas.save(dst)
    return dst


def frames(video, folder, name):
    """เติมเฟรม 16 -> 32 fps แล้วตัดพื้นทีละเฟรม (เฟรมสุดท้าย = เฟรมแรก ตัดทิ้งให้วนไม่ซ้ำ)"""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                        f"minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1", str(Path(tmp) / "%03d.png")], check=True)
        pngs = sorted(Path(tmp).glob("*.png"))[:-1]
        folder.mkdir(parents=True, exist_ok=True)
        for i, p in enumerate(pngs, 1):
            key(Image.open(p)).save(folder / f"{name}-f{i:03d}.webp", lossless=True)
    return len(pngs)


def make(name):
    sprite, motion = LOOPS[name]
    with tempfile.TemporaryDirectory() as tmp:
        img = start_image(sprite, Path(tmp) / f"{name}.png")
        video = Path(tmp) / f"{name}.mp4"
        wan_shot.run(str(img), f"{motion} {LOOK}", str(video), 5, seed=7, width=SIZE, height=SIZE, end=str(img))
        shutil.copy(video, LIB / f"{name}.mp4")  # เก็บไฟล์ดิบไว้ ตัดพื้นใหม่ได้โดยไม่ต้องทำ Wan ซ้ำ
    count = frames(LIB / f"{name}.mp4", LIB / name, name)
    index = json.loads((LIB / "index.json").read_text(encoding="utf-8")) if (LIB / "index.json").is_file() else {}
    index[name] = {"frames": count, "fps": FPS, "w": SIZE, "h": SIZE}
    (LIB / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


def ensure_comfy(log):
    """ComfyUI ต้องเปิดอยู่ ถ้ายังไม่เปิดให้เปิดหน้าต่างใหม่เอง คืน process ที่เปิด (None = เปิดอยู่แล้ว)"""
    try:
        wan_shot.call("/system_stats")
        return None
    except OSError:
        pass
    python = wan_shot.COMFY / (".venv/Scripts/python.exe" if sys.platform == "win32" else ".venv/bin/python")
    if not python.is_file():
        raise RuntimeError(f"ไม่พบ ComfyUI ที่ {wan_shot.COMFY} (ตั้ง COMFY_DIR ได้)")
    log("เปิด ComfyUI (ตัวสร้างวิดีโอ Wan) ในหน้าต่างใหม่...")
    # ห้ามใส่ --lowvram / --disable-smart-memory: ทดสอบแล้วช้าลง 35%
    proc = subprocess.Popen([str(python), "main.py", "--listen", "127.0.0.1", "--port", "8188", "--reserve-vram", "0.5"],
                            cwd=wan_shot.COMFY, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    for _ in range(90):
        time.sleep(2)
        if proc.poll() is not None:
            raise RuntimeError("ComfyUI ปิดตัวเองตอนเปิด (ดูข้อความในหน้าต่าง ComfyUI)")
        try:
            wan_shot.call("/system_stats")
            return proc
        except OSError:
            continue
    proc.terminate()
    raise RuntimeError("รอ ComfyUI เปิดเกิน 3 นาที")


def main(names):
    LIB.mkdir(exist_ok=True)
    todo = [n for n in (names or LOOPS) if not (LIB / n).is_dir()]
    comfy = ensure_comfy(print) if todo else None
    try:
        for n in todo:
            print(f"ทำท่า {n}...", flush=True)
            make(n)
    finally:
        if comfy:
            comfy.terminate()


if __name__ == "__main__":
    # self-check การตัดพื้น: พื้นขาว + เงาเทาติดขอบหาย, ตัวม่วงกับพุงขาวที่มีเส้นล้อมอยู่ครบ
    t = Image.new("RGB", (60, 60), "white")
    d = ImageDraw.Draw(t)
    d.ellipse((10, 50, 50, 59), fill=(190, 190, 190))
    d.ellipse((15, 10, 45, 48), fill=(176, 170, 217), outline=(107, 70, 54), width=2)
    d.ellipse((24, 22, 36, 36), fill="white")
    k = key(t).getchannel("A")
    assert k.getpixel((0, 0)) == 0 and k.getpixel((30, 55)) == 0 and k.getpixel((30, 15)) == 255 and k.getpixel((30, 29)) == 255
    main(sys.argv[1:])
