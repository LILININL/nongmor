"""เริ่มช็อตโมจิจากเรฟในชุดส่งต่อ ใช้กราฟ Wan เดียวกับงานซีรีส์"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "series"))
import wan_shot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="ตรวจกราฟโดยไม่ส่งงาน")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    image = HERE / "reference" / "shot1-start.png"
    prompt = (HERE / "jump.txt").read_text(encoding="utf-8").strip()
    if not image.is_file() or not prompt:
        parser.error("ไม่พบภาพตั้งต้นหรือข้อความกำกับช็อต")
    seconds, width, height = 5, 768, 432
    if args.dry_run:
        graph = wan_shot.workflow(image.name, prompt, seconds, args.seed, width, height)
        print(json.dumps(graph, ensure_ascii=True, indent=2))
        return
    if not (wan_shot.COMFY / "input").is_dir():
        parser.error("หาโฟลเดอร์ input ไม่พบ ให้ตั้ง COMFY_DIR เป็นโฟลเดอร์ ComfyUI ที่ใช้งาน")
    folder = HERE / "out"
    folder.mkdir(exist_ok=True)
    target = folder / f"mochi-jump-{args.seed}.mp4"
    if target.exists():
        parser.error("มีคลิป seed นี้แล้ว กรุณาย้ายคลิปเดิมหรือเลือก seed ใหม่")
    wan_shot.run(image, prompt, target, seconds, args.seed, width=width, height=height)


if __name__ == "__main__":
    main()
