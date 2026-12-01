"""ใส่กระดูกทั้งตัวให้โมจิ 3D (จาก Hunyuan3D-2mv ลงสีแล้ว: hunyuan/mv3/colored/mochi_mv_colored.blend) + ท่าทดสอบ + ภาพตรวจ
ตำแหน่งกระดูกมาจากการวัดโมเดลจริง (ตัวสูง z -0.98..0.98 หันหน้า -Y, เท้าหน้า y -0.46 เท้าหลัง y 0.25 x ±0.42,
หูบน x ±0.4 z 0.55-0.89, หางตั้งท้ายตัว y ~0.8-0.99 ขึ้นไปถึง z 0.98 แล้วม้วนมาข้างหน้า)
รัน: Blender -b hunyuan/mv3/colored/mochi_mv_colored.blend -P rig_mochi.py -- out_dir
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

OUT = Path(sys.argv[sys.argv.index("--") + 1])
OUT.mkdir(parents=True, exist_ok=True)
body = [o for o in bpy.data.objects if o.type == "MESH"][0]
body.name = "โมจิ"

arm = bpy.data.armatures.new("โมจิ · กระดูก")
rig = bpy.data.objects.new("โมจิ · ริก", arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")


def bone(name, head, tail, parent=None, connect=False, deform=True):
    b = arm.edit_bones.new(name)
    b.head, b.tail, b.use_deform = head, tail, deform
    if parent:
        b.parent, b.use_connect = arm.edit_bones[parent], connect


bone("root", (0, 0, -0.98), (0, 0.4, -0.98), deform=False)
bone("สะโพก", (0, 0.4, -0.4), (0, 0.0, -0.35), "root")
bone("สันหลัง", (0, 0.0, -0.35), (0, -0.25, -0.22), "สะโพก", True)
bone("คอ", (0, -0.25, -0.22), (0, -0.2, 0.05), "สันหลัง", True)
bone("หัว", (0, -0.2, 0.05), (0, -0.2, 0.75), "คอ", True)
for sd, s in (("L", 1), ("R", -1)):
    bone(f"หู.{sd}", (s * 0.36, -0.2, 0.55), (s * 0.48, -0.2, 0.86), "หัว")
    for part, y, parent in (("หน้า", -0.46, "สันหลัง"), ("หลัง", 0.25, "สะโพก")):
        bone(f"ต้นขา{part}.{sd}", (s * 0.42, y, -0.55), (s * 0.42, y, -0.76), parent)
        bone(f"ปลายขา{part}.{sd}", (s * 0.42, y, -0.76), (s * 0.42, y - 0.02, -0.95), f"ต้นขา{part}.{sd}", True)
TAIL = [(0, 0.8, -0.2), (0, 0.9, 0.18), (0, 0.9, 0.55), (0, 0.8, 0.84), (0, 0.62, 0.96)]
prev = "สะโพก"
for k in range(len(TAIL) - 1):
    bone(f"หาง{k + 1}", TAIL[k], TAIL[k + 1], prev, k > 0)
    prev = f"หาง{k + 1}"
bpy.ops.object.mode_set(mode="OBJECT")

# ผูกผิวกับกระดูกแบบคำนวณน้ำหนักอัตโนมัติ แล้วให้ armature ทำงานก่อนเส้นขอบ (solidify) เส้นขอบจะได้ขยับตามผิว
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
bpy.context.view_layer.objects.active = body
am = [m for m in body.modifiers if m.type == "ARMATURE"][0]
bpy.ops.object.modifier_move_to_index(modifier=am.name, index=0)
empty = [g.name for g in body.vertex_groups if not any(w for v in body.data.vertices for gg in v.groups if gg.group == g.index for w in [gg.weight] if w > 0.01)]
print("RIG bones", len(arm.bones), "groups", len(body.vertex_groups), "empty", empty)

# ท่า: {กระดูก: (rx, ry, rz) องศา} -> action
POSES = {
    "ยืน": {},
    "นั่ง": {"สะโพก": (-30, 0, 0), "สันหลัง": (15, 0, 0), "คอ": (10, 0, 0), "หัว": (5, 0, 0),
             "ต้นขาหลัง.L": (70, 0, 0), "ต้นขาหลัง.R": (70, 0, 0), "ต้นขาหน้า.L": (-15, 0, 0), "ต้นขาหน้า.R": (-15, 0, 0), "หาง1": (35, 0, 0)},
    "เดิน": {"ต้นขาหน้า.L": (-30, 0, 0), "ต้นขาหน้า.R": (25, 0, 0), "ต้นขาหลัง.L": (25, 0, 0), "ต้นขาหลัง.R": (-30, 0, 0),
             "หัว": (0, 0, 8), "หาง2": (0, 15, 0), "หาง3": (0, 15, 0)},
    "กระโดด": {"สะโพก": (10, 0, 0), "หัว": (-12, 0, 0), "ต้นขาหน้า.L": (-60, 0, 0), "ต้นขาหน้า.R": (-60, 0, 0),
               "ต้นขาหลัง.L": (60, 0, 0), "ต้นขาหลัง.R": (60, 0, 0), "หาง2": (-25, 0, 0), "หาง3": (-20, 0, 0)},
    "หันหัว": {"คอ": (0, 0, 20), "หัว": (10, 10, 15), "หู.L": (0, -25, 0)},
    "แกว่งหาง": {"หาง1": (0, 25, 0), "หาง2": (0, 25, 0), "หาง3": (0, 20, 0), "หาง4": (0, 15, 0), "หัว": (0, -8, 0)},
}
rig.animation_data_create()
for name, rots in POSES.items():
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler([math.radians(a) for a in rots.get(pb.name, (0, 0, 0))])
        pb.keyframe_insert("rotation_euler", frame=1)
    act.use_fake_user = True  # เก็บทุกท่าไว้ในไฟล์ แม้ไม่ได้ใช้งานอยู่

sc = bpy.context.scene
cam = sc.camera
center, size = Vector((0, 0, 0)), 2.0
cam.data.ortho_scale = size * 1.35
shots = []
for name in POSES:
    rig.animation_data.action = bpy.data.actions[name]
    sc.frame_set(1)
    for tag, ang in (("q", 35), ("s", 90)):
        r = math.radians(ang)
        cam.location = center + Vector((math.sin(r), -math.cos(r), 0.12)) * size * 3
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.resolution_x = sc.render.resolution_y = 600
        sc.render.filepath = str(OUT / f"pose_{len(shots):02d}_{tag}.png")
        bpy.ops.render.render(write_still=True)
        shots.append(name)
rig.animation_data.action = bpy.data.actions["ยืน"]
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "mochi_rigged.blend"))
print("OK", OUT, shots)
