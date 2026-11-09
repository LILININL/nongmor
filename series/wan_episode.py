"""สร้างวิดีโอทั้งตอนด้วย Wan 2.2 ในเครื่อง ตาม series/หมอหลวงทะลุมิติ/wan-ตอน*.json → ep<NN>/video/partNN.mp4
ใช้: python series/wan_episode.py 2 3      (ช็อตที่มีไฟล์แล้วข้าม ทำต่อจากที่ค้างได้)
"""
import json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wan_shot  # noqa: E402

SERIES = Path(__file__).resolve().parent / os.environ.get("SERIES_DIR", "หมอหลวงทะลุมิติ")  # เหมือน make_episode.py
FPS32 = os.environ.get("OUT_FPS") == "32"  # ตั้งคู่กับ make_episode.py


def full_prompt(cfg, text):
    for key, desc in cfg["_cast"].items():
        text = text.replace("{" + key + "}", desc)
    return f"{text} {cfg['_look']}"


def start_image(src, t, dst):
    """ภาพนิ่งใช้ตรงๆ ถ้าเป็นวิดีโอดึงเฟรมที่วินาที t (ติดลบ = นับจากท้าย)"""
    if src.suffix != ".mp4":
        return src
    seek = ["-sseof", str(t)] if t < 0 else ["-ss", str(t)]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *seek, "-i", str(src), "-frames:v", "1", "-q:v", "2", "-pix_fmt", "yuvj420p", str(dst)], check=True)
    return dst


def episode(ep, cfg):
    base = SERIES / f"ep{ep:02d}"
    (base / "video").mkdir(parents=True, exist_ok=True)
    (base / "wan-start").mkdir(exist_ok=True)
    log = base / "wan-log.txt"
    for n, shot in enumerate(cfg[str(ep)], 1):
        out = base / "video" / f"part{n:02d}.mp4"
        if out.is_file():
            continue
        img = start_image(SERIES / shot["img"], shot.get("t", 0), base / "wan-start" / f"{n:02d}.jpg")
        print(f"ตอน {ep} ช็อต {n}: {shot['img']}", flush=True)
        raw = out
        if FPS32:  # Wan ได้ 16 เฟรม/วิ เก็บไฟล์ดิบใน video16/ แล้วเติมเฟรมเป็น 32 (ผู้ใช้เลือก 2026-11-08)
            raw = base / "video16" / out.name
            raw.parent.mkdir(exist_ok=True)
        took = 0 if raw.is_file() else wan_shot.run(str(img), full_prompt(cfg, shot["prompt"]), str(raw), 5, seed=1000 * ep + n)
        if FPS32:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-vf",
                            "minterpolate=fps=32:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
                            "-c:v", "libx264", "-crf", "16", str(out)], check=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} ช็อต {n} {took} วินาที\n")


if __name__ == "__main__":
    cfg = {}
    for f in sorted(SERIES.glob("wan-*.json")):  # รวมทุกไฟล์ wan-*.json ของเรื่อง
        cfg.update(json.loads(f.read_text(encoding="utf-8")))
    for ep in map(int, sys.argv[1:]):
        for s in cfg[str(ep)]:
            assert (SERIES / s["img"]).is_file(), s["img"]
            assert "{" not in full_prompt(cfg, s["prompt"]), s["prompt"]
    for ep in map(int, sys.argv[1:]):
        episode(ep, cfg)
    print("เสร็จทุกตอน")
