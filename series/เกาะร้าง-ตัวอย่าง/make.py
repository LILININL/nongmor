"""ตัวอย่างแนว "นับวันรอด": ภาพนิ่ง 16:9 + เสียงเล่าแบบ "คุณ" + แถบสถานะแบบเกม
uv run --with pillow make.py voice   = เสียง ElevenLabs ทีละฉาก → ep01/voice/NN.mp3 (ทำแล้วไม่ทำซ้ำ)
uv run --with pillow make.py cut     = ภาพ ep01/img/NN.png + เสียง + แถบสถานะ → ep01/ตัวอย่าง.mp4
"""
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import nongmor  # noqa: E402

EP = HERE / "ep01"
NARRATOR = "jucSqawHKM1rUNf78oZQ"  # เสียงผู้ชายผู้ใหญ่ในคลังที่ซีรีส์ใช้ (หมอเฉิน) ช่องต้นแบบใช้ผู้บรรยายผู้ใหญ่
FONT = "C:/Windows/Fonts/LeelaUIb.ttf"
W, H, FPS = 1920, 1080, 30


def scenes():
    rows = re.findall(r"^\| (\d\d) \|(.*)\|$", (HERE / "บท-ตอน01.md").read_text(encoding="utf-8"), re.M)
    out = []
    for n, rest in rows:
        _, water, food, energy, day, clock, line = [c.strip() for c in rest.split("|")]
        out.append(dict(n=n, water=int(water), food=int(food), energy=int(energy), day=day, clock=clock, line=line))
    return out


def voice():
    (EP / "voice").mkdir(parents=True, exist_ok=True)
    rows = scenes()
    nongmor.VOICE_ID = NARRATOR
    for i, s in enumerate(rows):
        path = EP / "voice" / f"{s['n']}.mp3"
        if path.is_file():
            continue
        nongmor.speak(s["line"], path, prev=rows[i - 1]["line"] if i else "",
                      nxt=rows[i + 1]["line"] if i + 1 < len(rows) else "")
        print("เสียงฉาก", s["n"], "เสร็จ")


def hud(s, path):
    """แถบสถานะแบบเกม: ซ้ายบน น้ำ/อาหาร/แรง ขวาบน วันที่ + เวลา"""
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    f, small = ImageFont.truetype(FONT, 34), ImageFont.truetype(FONT, 28)
    d.rounded_rectangle((36, 30, 560, 210), 22, fill=(15, 20, 28, 190))
    for i, (name, v, color) in enumerate((("น้ำ", s["water"], (86, 170, 200)), ("อาหาร", s["food"], (230, 150, 50)),
                                          ("แรง", s["energy"], (110, 190, 90)))):
        y = 52 + i * 52
        d.text((62, y - 4), name, font=f, fill="white")
        d.rounded_rectangle((180, y + 6, 470, y + 30), 12, fill=(40, 48, 60, 255))
        d.rounded_rectangle((180, y + 6, 180 + max(24, int(290 * v / 100)), y + 30), 12, fill=color + (255,))
        d.text((486, y - 1), str(v), font=small, fill=(200, 200, 200))
    d.rounded_rectangle((1440, 30, 1884, 120), 22, fill=(15, 20, 28, 190))
    d.text((1470, 44), f"วันที่ {s['day']}", font=ImageFont.truetype(FONT, 44), fill=(240, 170, 60))
    d.text((1700, 44), s["clock"], font=ImageFont.truetype(FONT, 44), fill="white")
    img.save(path)


def seconds(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                capture_output=True, text=True).stdout)


def cut():
    tmp = EP / "tmp"
    tmp.mkdir(exist_ok=True)
    parts = []
    for s in scenes():
        img, mp3 = EP / "img" / f"{s['n']}.png", EP / "voice" / f"{s['n']}.mp3"
        if not img.is_file():  # Codex ยังวาดไม่ครบ ใช้ภาพฉากก่อนหน้าแทน
            img = parts and Path(parts[-1][1]) or img
        hud(s, tmp / f"hud{s['n']}.png")
        dur = seconds(mp3) + 0.6
        frames = int(dur * FPS)
        out = tmp / f"{s['n']}.mp4"
        # ภาพ 3:2 → เต็มจอ 16:9 แล้วซูมเข้าช้าๆ (ขยาย 2 เท่าก่อน zoompan กันภาพสั่น)
        vf = (f"[0:v]scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
              f"zoompan=z='1+0.06*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS}[bg];"
              f"[bg][1:v]overlay=0:0,format=yuv420p[v]")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-i", str(img), "-i", str(tmp / f"hud{s['n']}.png"),
                        "-i", str(mp3), "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-af", "apad",
                        "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                        "-ar", "44100", str(out)], check=True)
        parts.append((out, img))
        print("ฉาก", s["n"], f"{dur:.1f} วิ")
    (tmp / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p, _ in parts), encoding="utf-8")
    final = EP / "ตัวอย่าง.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
                    "-c", "copy", str(final)], check=True)
    print("เสร็จ", final, f"{seconds(final):.1f} วิ")


if __name__ == "__main__":
    {"voice": voice, "cut": cut}[sys.argv[1]]()
