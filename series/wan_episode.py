"""สร้างวิดีโอทั้งตอนด้วย Wan 2.2 ในเครื่อง ตาม series/หมอหลวงทะลุมิติ/wan-ตอน*.json → ep<NN>/video/partNN.mp4
ใช้: python series/wan_episode.py 2 3      (ช็อตที่มีไฟล์แล้วข้าม ทำต่อจากที่ค้างได้)
"""
import json, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wan_shot  # noqa: E402

SERIES = Path(__file__).resolve().parent / "หมอหลวงทะลุมิติ"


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
        took = wan_shot.run(str(img), full_prompt(cfg, shot["prompt"]), str(out), 5, seed=1000 * ep + n)
        with log.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} ช็อต {n} {took} วินาที\n")


if __name__ == "__main__":
    cfg = json.loads((SERIES / "wan-ตอน02-03.json").read_text(encoding="utf-8"))
    assert "{" not in full_prompt(cfg, cfg["2"][0]["prompt"])
    for ep in map(int, sys.argv[1:]):
        for s in cfg[str(ep)]:
            assert (SERIES / s["img"]).is_file(), s["img"]
            assert "{" not in full_prompt(cfg, s["prompt"]), s["prompt"]
    for ep in map(int, sys.argv[1:]):
        episode(ep, cfg)
    print("เสร็จทุกตอน")
