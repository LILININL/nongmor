"""ภาพ -> โมเดล 3D (เฉพาะรูปทรง) ด้วย Hunyuan3D 2.1 เวอร์ชัน Mac (~/hunyuan3d-2.1-mac) ไม่เปิดหน้าเว็บ
รัน: ~/hunyuan3d-2.1-mac/venv/bin/python hunyuan_shape.py ภาพ.png ผล.glb [octree] [steps] [seed]
"""
import os
import shutil
import sys
import time
from pathlib import Path

HY = Path.home() / "hunyuan3d-2.1-mac"
ARGS = [str(Path(a).resolve()) for a in sys.argv[1:3]]
os.chdir(HY)
sys.path.insert(0, str(HY))
import gradio_app as g  # noqa: E402  (โหลดอย่างเดียว ไม่เปิดเซิร์ฟเวอร์: launch อยู่ใต้ __main__)
from PIL import Image  # noqa: E402

src, dst = ARGS  # resolve ก่อน chdir
octree, steps, seed = (int(x) for x in (sys.argv[3:] + ["256", "30", "1234"][len(sys.argv[3:]):]))
t = time.time()
glb, state, log, _ = g.generate_3d(Image.open(src), False, steps, 5.0, octree, seed, False, "en")
print(log, flush=True)
if not glb:
    sys.exit("สร้างโมเดลไม่สำเร็จ")
shutil.copy(glb, dst)
print(f"OK {dst} faces={state['original_faces']} {time.time() - t:.0f}s")
