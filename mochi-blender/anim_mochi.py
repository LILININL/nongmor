"""แอนิเมชันสั้นของโมจิ 3D ที่ใส่กระดูกแล้ว (hunyuan/mv3/rigged/mochi_rigged.blend): เดิน / ยืนสองขา / เลียมือ
รัน: Blender -b hunyuan/mv3/rigged/mochi_rigged.blend -P anim_mochi.py -- out_dir [stills|walk|stand|lick|all]
stills = ภาพนิ่งท่าหลักไว้ตรวจก่อน, อย่างอื่น = เรนเดอร์ลำดับภาพของคลิปนั้น (24 fps 1280x720)
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

a = sys.argv[sys.argv.index("--") + 1:]
OUT, MODE = Path(a[0]), (a[1] if len(a) > 1 else "stills")
OUT.mkdir(parents=True, exist_ok=True)
sc = bpy.context.scene
rig = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
rig.animation_data_create()
rig.animation_data.action = None  # ท่า "ยืน" ที่เก็บในไฟล์จะทับท่าที่ตั้งเอง
FPS = 24
sc.render.fps = FPS

# ลิ้นชมพูเล็กๆ ติดกระดูกหัว (ซ่อนไว้ โผล่เฉพาะตอนเลียมือ)
bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, location=(0, -0.93, 0.02))
tongue = bpy.context.object
tongue.name = "ลิ้น"
tongue.scale = (0.07, 0.05, 0.035)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
mt = bpy.data.materials.new("tongue")
mt.use_nodes = True
mt.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.9, 0.35, 0.45, 1)
tongue.data.materials.append(mt)
bpy.context.view_layer.update()
mw = tongue.matrix_world.copy()
tongue.parent, tongue.parent_type, tongue.parent_bone = rig, "BONE", "หัว"
tongue.matrix_world = mw


body = [o for o in bpy.data.objects if o.type == "MESH" and o.name == "โมจิ"][0]
fur = bpy.data.materials.new("under_fur")
fur.use_nodes = True
nt = fur.node_tree
nt.nodes.clear()
em, o = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
em.inputs["Color"].default_value = (0.42, 0.40, 0.68, 1)
nt.links.new(em.outputs[0], o.inputs["Surface"])
ink = body.data.materials[4]
while len(body.data.materials) < 8:
    body.data.materials.append(ink)
body.data.materials.append(fur)
for _ in range(4):
    body.data.materials.append(ink)
FUR = len(body.data.materials) - 5
for p in body.data.polygons:
    if p.normal.z < -0.55:
        p.material_index = FUR


def pose(rots, loc=(0, 0, 0)):
    """ตั้งท่า: rots = {กระดูก: (rx, ry, rz) องศา}, loc = เลื่อนทั้งตัว (root)"""
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler([math.radians(v) for v in rots.get(pb.name, (0, 0, 0))])
        pb.location = (0, 0, 0)
    rig.pose.bones["root"].location = loc


def key(frame):
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_euler", frame=frame)
        pb.keyframe_insert("location", frame=frame)


# ท่าหลัก (ตรวจเป็นภาพนิ่งก่อน)
# ยืนสองขา: เงยทั้งตัวขึ้นจากสะโพก ขาหลังกลับมาชี้ลงพื้น ขาหน้าห้อยหน้าอก ลดตัวลงให้เท้าหลังแตะพื้น
STAND = ({"สะโพก": (-38, 0, 0), "สันหลัง": (-6, 0, 0), "คอ": (14, 0, 0), "หัว": (16, 0, 0), "ต้นขาหลัง.L": (38, 0, 0), "ต้นขาหลัง.R": (38, 0, 0),
          "ต้นขาหน้า.L": (-20, 0, 0), "ต้นขาหน้า.R": (-20, 0, 0), "ปลายขาหน้า.L": (35, 0, 0), "ปลายขาหน้า.R": (35, 0, 0),
          "หาง1": (30, 0, 0)}, (0, 0, 0.05))
# เลียมือ: ตัวตั้งเกือบตรง ยกขาหน้าซ้ายขึ้นมาหน้าปาก ก้มหัวเอียงลงหาเท้านิดๆ ลิ้นโผล่
LICK = ({"สะโพก": (-10, 0, 0), "ต้นขาหลัง.L": (10, 0, 0), "ต้นขาหลัง.R": (10, 0, 0),
         "ต้นขาหน้า.L": (-75, 0, -12), "ปลายขาหน้า.L": (55, 0, 0),
         "หัว": (10, 0, 12), "หาง1": (0, 20, 0)}, (0, 0, 0.02))
WALK_A = ({"ต้นขาหน้า.L": (-28, 0, 0), "ต้นขาหน้า.R": (24, 0, 0), "ต้นขาหลัง.L": (24, 0, 0), "ต้นขาหลัง.R": (-28, 0, 0),
           "หัว": (0, 0, 5), "หาง2": (0, 12, 0), "หาง3": (0, 12, 0)}, (0, 0, 0))

cam = sc.camera
cam.data.ortho_scale = 5.2  # ภาพ 16:9 ความสูงที่เห็น = 5.2*9/16 ≈ 2.9 (ตัว+หางสูง ~2.1)
sc.render.resolution_x, sc.render.resolution_y = 1280, 720


def aim(ang, z=0.1, target=Vector((0, -0.15, 0.1))):
    r = math.radians(ang)
    cam.location = target + Vector((math.sin(r), -math.cos(r), z)) * 6
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()


if MODE == "stills":
    sc.render.resolution_x = sc.render.resolution_y = 600
    cam.data.ortho_scale = 2.9
    for name, (rots, loc) in (("1_stand", STAND), ("2_lick", LICK), ("3_walk", WALK_A)):
        pose(rots, loc)
        tongue.hide_render = name != "2_lick"
        for tag, ang in (("q", 35), ("s", 90)):
            aim(ang)
            sc.render.filepath = str(OUT / f"{name}_{tag}.png")
            bpy.ops.render.render(write_still=True)
    print("OK stills")
    sys.exit(0)

rig.animation_data_create()
rig.animation_data.action = bpy.data.actions.new(MODE)
tongue.hide_render = True


def mix(p, q, t):
    """ผสมท่า p กับ q ที่สัดส่วน t (0..1)"""
    names = set(p[0]) | set(q[0])
    rots = {n: tuple(x + (y - x) * t for x, y in zip(p[0].get(n, (0, 0, 0)), q[0].get(n, (0, 0, 0)))) for n in names}
    return rots, tuple(x + (y - x) * t for x, y in zip(p[1], q[1]))


if MODE == "walk":
    # เดินวน 2 รอบ รอบละ 0.75 วิ ขาทแยงสลับ ตัวเด้งขึ้นลงทุกก้าว เดินไปข้างหน้าช้าๆ
    cyc, n = int(FPS * 0.75), 4
    frames = cyc * n + 1
    for f in range(frames):
        ph = 2 * math.pi * f / cyc
        s = math.sin(ph)
        rots = {"ต้นขาหน้า.L": (-26 * s, 0, 0), "ต้นขาหน้า.R": (26 * s, 0, 0), "ต้นขาหลัง.L": (26 * s, 0, 0), "ต้นขาหลัง.R": (-26 * s, 0, 0),
                "ปลายขาหน้า.L": (max(0, 25 * s), 0, 0), "ปลายขาหน้า.R": (max(0, -25 * s), 0, 0),
                "หัว": (2 * math.sin(2 * ph), 0, 4 * s), "สันหลัง": (0, 2 * s, 0),
                "หาง2": (0, 14 * math.sin(ph + 1), 0), "หาง3": (0, 14 * math.sin(ph + 1.6), 0), "หาง4": (0, 10 * math.sin(ph + 2.2), 0)}
        pose(rots, (0, -0.55 * f / frames, 0.035 * abs(math.cos(ph))))  # เดินไปทางหน้า (-Y) + เด้ง
        key(f + 1)
    aim(70)
elif MODE == "stand":
    # ยืน 4 ขา -> ลุกยืนสองขา (0.8 วิ) -> ยืนส่ายนิดๆ -> ลงกลับ
    seq = [(0, ({}, (0, 0, 0))), (8, mix(({}, (0, 0, 0)), STAND, 0.25)), (20, STAND), (32, STAND), (44, STAND), (60, ({}, (0, 0, 0))), (72, ({}, (0, 0, 0)))]
    frames = 73
    for f, (rots, loc) in seq:
        r = dict(rots)
        if 20 <= f <= 44:  # ส่ายตัวกับโบกขาหน้าตอนยืน
            w = 1 if f == 32 else -1 if f == 44 else 0
            r["หัว"] = (r.get("หัว", (0, 0, 0))[0], 8 * w, 0)
            r["ปลายขาหน้า.L"] = (40 + 25 * w, 0, 0)
        pose(r, loc)
        key(f + 1)
    aim(35)
elif MODE == "lick":
    # นั่ง -> ยกมือขึ้นเลีย 3 ครั้ง (หัวขยับขึ้นลง ลิ้นโผล่) -> วางมือ
    SIT = ({"สะโพก": (-30, 0, 0), "สันหลัง": (12, 0, 0), "ต้นขาหลัง.L": (70, 0, 0), "ต้นขาหลัง.R": (70, 0, 0), "ต้นขาหน้า.L": (-15, 0, 0),
            "ต้นขาหน้า.R": (-15, 0, 0), "หาง1": (35, 0, 20)}, (0, 0, -0.1))
    frames = 85
    key_list = [(0, SIT), (12, LICK)]
    for k in range(3):
        up = dict(LICK[0]); up["หัว"] = (8, -8, 10)
        key_list += [(18 + k * 16, (up, LICK[1])), (26 + k * 16, LICK)]
    key_list += [(72, LICK), (84, SIT)]
    for f, (rots, loc) in key_list:
        pose(rots, loc)
        key(f + 1)
    tongue.hide_render = True
    tongue.keyframe_insert("hide_render", frame=1)
    for f in range(13, 74):  # ลิ้นโผล่ตอนเลีย
        tongue.hide_render = ((f - 13) % 16) >= 9
        tongue.keyframe_insert("hide_render", frame=f)
    tongue.hide_render = True
    tongue.keyframe_insert("hide_render", frame=74)
    aim(20)
sc.frame_start, sc.frame_end = 1, frames
sc.render.filepath = str(OUT / f"{MODE}_")
sc.render.image_settings.file_format = "PNG"
bpy.ops.render.render(animation=True)
print("OK", MODE, frames)
