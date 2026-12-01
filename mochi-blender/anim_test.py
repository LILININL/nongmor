"""ทดสอบแอนิเมชันโมจิ 3 วิ (ย่อตัว -> กระโดด -> ลงพื้นยุบ -> เด้งกลับ) จาก out/mochi.blend แล้วเรนเดอร์ MP4 720p วัดเวลา
รัน: Blender -b out/mochi.blend -P anim_test.py
"""
import math
import time
from pathlib import Path

import bpy

scene = bpy.context.scene
root = bpy.data.objects["Mochi"]
cam = scene.camera
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.render.fps = 30
scene.frame_start, scene.frame_end = 1, 90
cam.data.ortho_scale = 7.5
cam.location = (0, -8, 2.1)
cam.rotation_euler = (math.radians(86), 0, 0)

# ท่า: (เฟรม, x, สูง z, ยืด sz, แบน sxy)
keys = [(1, -1.5, 0, 1, 1), (18, -1.5, 0, 0.78, 1.15), (24, -1.0, 0.6, 1.15, 0.92), (33, 0.0, 1.5, 1.08, 0.95),
        (42, 1.0, 0.6, 1.12, 0.92), (47, 1.5, 0, 0.72, 1.2), (53, 1.5, 0, 1.08, 0.95), (60, 1.5, 0, 0.96, 1.02), (68, 1.5, 0, 1, 1), (90, 1.5, 0, 1, 1)]
for f, x, z, sz, sxy in keys:
    root.location = (x, 0, z)
    root.scale = (sxy, sxy, sz)
    root.keyframe_insert("location", frame=f)
    root.keyframe_insert("scale", frame=f)
root.rotation_euler = (0, 0, 0)
for f, r in [(24, 0), (33, -0.12), (42, 0), (47, 0.05), (53, 0)]:
    root.rotation_euler = (0, r, 0)
    root.keyframe_insert("rotation_euler", frame=f)

out = Path(bpy.data.filepath).parent / "anim_test"
out.mkdir(exist_ok=True)
scene.render.filepath = str(out / "f_")
scene.render.image_settings.file_format = "PNG"
t = time.time()
bpy.ops.render.render(animation=True)
print(f"RENDER {scene.frame_end} frames in {time.time() - t:.1f}s")
