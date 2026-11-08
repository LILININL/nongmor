"""ส่งคลิปใน final/ ขึ้น Buffer ทันที เฉพาะปลายทางที่เลือก (รันนอกแอป Claude เพื่อใช้สิทธิ์ rclone ตัวจริง)
uv run --no-project --with pillow --with psutil --with tzdata python series/post_now.py <รหัส nongmor-...> tiktok facebook
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import nongmor  # noqa: E402

if len(sys.argv) < 3:
    sys.exit(__doc__)
key, services = sys.argv[1], sys.argv[2:]
names = [p.name for p in nongmor.recap.FINAL.glob(f"*({key}).mp4")]
if not names:
    sys.exit(f"ไม่เจอคลิปรหัส {key} ใน final/")
print("ผลลัพธ์:", nongmor.publish_pending("instant", log=print, selected_paths=names, services=services))
