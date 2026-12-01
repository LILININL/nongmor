"""โมจิแมว 3D เต็มตัว + กระดูกทั้งตัว (ผู้ใช้ 2026-12-01: "สร้างโมเดลใหม่ทั้งหมด ให้เป็นแมวไปเลย ... rig กระดูกทั้งหมด เอาไปใช้ทุกท่าทาง")
ตัวละครตามแบบ previews/cute-anime-chars-20261201/mochi-v2.png: แมวอ้วนสีลาเวนเดอร์ หัวโต ขาสั้น พุง/เท้า/ปลายหางขาว ผ้าพันคอมิ้นต์ ตาง่วง
วิธี: ตัวปั้นด้วย metaball (หลอมก้อนกลมเป็นผิวเดียว) -> mesh -> ผูกกระดูกอัตโนมัติ ชิ้นเล็ก (หู ตา จมูก หนวด ผ้าพันคอ) ผูกกับกระดูกตรงๆ
แสงเงาการ์ตูน 2 ระดับ + เส้นขอบ inverted hull (สกิล rendering/npr-rendering)

รัน: /Applications/Blender.app/Contents/MacOS/Blender -b -P build_cat.py -- out_cat
ได้ mochi_cat.blend (ท่ายืนเป็นท่าตั้งต้นของกระดูก, มี action "นั่ง") + ภาพตรวจท่านั่ง 3 มุม + ท่ายืน
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = Path(ARGV[0]) if ARGV else Path(__file__).parent / "out_cat"
OUT.mkdir(parents=True, exist_ok=True)

FUR, FUR_SH = (0.69, 0.67, 0.85), (0.55, 0.52, 0.76)
WHITE, WHITE_SH = (0.99, 0.98, 0.96), (0.84, 0.83, 0.90)
PINK = (0.95, 0.64, 0.71)
MINT, MINT_SH = (0.66, 0.84, 0.65), (0.52, 0.72, 0.52)
INK = (0.42, 0.27, 0.21)
EYE = (0.36, 0.2, 0.13)


def srgb(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1,)


def toon(name, lit, shade, cut=0.42):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    bsdf, s2r = nt.nodes.new("ShaderNodeBsdfDiffuse"), nt.nodes.new("ShaderNodeShaderToRGB")
    ramp, emit, out = nt.nodes.new("ShaderNodeValToRGB"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = srgb(shade)
    ramp.color_ramp.elements[1].position = cut
    ramp.color_ramp.elements[1].color = srgb(lit)
    nt.links.new(bsdf.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs[0], out.inputs["Surface"])
    return m


def flat(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e, o = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    e.inputs["Color"].default_value = srgb(color)
    nt.links.new(e.outputs[0], o.inputs["Surface"])
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
OUTLINE = flat("outline", INK)
OUTLINE.use_backface_culling = True
M_FUR, M_WHITE, M_MINT = toon("fur", FUR, FUR_SH), toon("white", WHITE, WHITE_SH), toon("mint", MINT, MINT_SH)
M_PINK, M_EYE, M_INK = flat("pink", PINK), flat("eye", EYE), flat("ink", INK)


def add_outline(obj, thick=0.03):
    obj.data.materials.append(OUTLINE)
    mod = obj.modifiers.new("outline", "SOLIDIFY")
    mod.thickness, mod.offset, mod.use_flip_normals, mod.use_rim = thick, 1, True, False
    mod.material_offset = len(obj.data.materials) - 1


def link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


# ---------------- ตัว: ก้อนรีหลายก้อนรวมเป็นผิวเดียว ----------------
# แมวหันหน้าไป -Y (เข้าหากล้องหน้า) หางไป +Y ยืนบนพื้น z=0 หน่วย ~ ความสูงหัว
# (ลอง metaball แล้ว ก้อนหลอมเล็กกว่าที่ตั้ง 2026-12-01 ได้แมวผอม จึงใช้ก้อนรี -> รวมผิวด้วย voxel remesh -> ลบรอยต่อ)
HEAD_C, HEAD_R = (0, -0.5, 1.6), (0.95, 0.78, 0.72)
BALLS = [  # (ศูนย์กลาง, รัศมี xyz)
    (HEAD_C, HEAD_R),                          # หัวโต
    ((0, 0.1, 0.72), (0.78, 0.95, 0.62)),      # ลำตัวกลมอ้วน
    ((0, -0.35, 0.86), (0.62, 0.5, 0.56)),     # อก
    ((0, 0.55, 0.64), (0.66, 0.55, 0.56)),     # สะโพก
    ((0.52, -0.66, 1.4), (0.32, 0.28, 0.26)),  # แก้มฟูซ้าย
    ((-0.52, -0.66, 1.4), (0.32, 0.28, 0.26)), # แก้มฟูขวา
]
LEGS = {  # ขาสั้นอ้วน: จุดบน -> จุดล่าง, รัศมี
    "front.L": ((0.32, -0.42, 0.55), (0.34, -0.46, 0.16), 0.21),
    "front.R": ((-0.32, -0.42, 0.55), (-0.34, -0.46, 0.16), 0.21),
    "back.L": ((0.4, 0.55, 0.5), (0.38, 0.5, 0.16), 0.25),
    "back.R": ((-0.4, 0.55, 0.5), (-0.38, 0.5, 0.16), 0.25),
}
TAIL = [(0, 1.0, 0.6), (0, 1.38, 0.78), (0, 1.58, 1.1), (0, 1.56, 1.46), (0, 1.36, 1.68)]  # หางม้วนขึ้น
parts = []
def blob(co, r):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=co)
    o = bpy.context.object
    o.scale = r
    parts.append(o)
for co, r in BALLS:
    blob(co, r)
for top, bot, r in LEGS.values():
    for k in range(7):  # ก้อนเรียงตามขา = ขาแคปซูล
        t = k / 6
        rr = r * (1.05 - 0.1 * t)
        blob(tuple(a + (b - a) * t for a, b in zip(top, bot)), (rr, rr, rr))
    blob((bot[0], bot[1] - 0.06, bot[2] - 0.02), (r * 1.15, r * 1.3, r * 0.8))  # อุ้งเท้ากลมแบน
prev = (0, 0.7, 0.62)
for k, co in enumerate(TAIL):  # หางฟู ปลายใหญ่กว่าโคน
    for t in (0.5, 1.0):
        rr = 0.24 + 0.05 * k
        blob(tuple(a + (b - a) * t for a, b in zip(prev, co)), (rr, rr, rr))
    prev = co
bpy.ops.object.select_all(action="DESELECT")
for o in parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.transform_apply(scale=True)
bpy.ops.object.join()
body = bpy.context.object
body.name = "โมจิ · ตัว"
rm = body.modifiers.new("remesh", "REMESH")
rm.mode, rm.voxel_size = "VOXEL", 0.03
bpy.ops.object.modifier_apply(modifier=rm.name)
sm = body.modifiers.new("smooth", "SMOOTH")
sm.iterations, sm.factor = 20, 0.5
bpy.ops.object.modifier_apply(modifier=sm.name)
bpy.ops.object.shade_smooth()

# สีตามตำแหน่งบนตัว: เท้าขาว, พุงขาวลายเมฆด้านหน้า, ปลายหางขาว
body.data.materials.append(M_FUR)
body.data.materials.append(M_WHITE)
for f in body.data.polygons:
    c, n = f.center, f.normal
    paw = c.z < 0.22
    cloud = 0.06 * math.sin(c.x * 14)  # ขอบบนเป็นลอนเมฆ
    belly = n.y < -0.4 and abs(c.x) < 0.45 and 0.38 + abs(c.x) * 0.3 < c.z < 1.0 + cloud  # พุงใต้ผ้าพันคอ
    tx, ty, tz = TAIL[-1]
    tip = (c.x - tx) ** 2 + (c.y - ty) ** 2 + (c.z - tz) ** 2 < 0.45 ** 2  # ปลายหางขาวทั้งก้อน (ลอนคลื่นเดิมกลายเป็นลายทาง คล้าย Pusheen)
    f.material_index = 1 if (paw or belly or tip) else 0
add_outline(body, 0.03)

# ---------------- กระดูก ----------------
arm = bpy.data.armatures.new("โมจิ · กระดูก")
arm.display_type = "STICK"
rig = link(bpy.data.objects.new("โมจิ · ริก", arm))
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = arm.edit_bones


def bone(name, head, tail, parent=None, connect=False, deform=True):
    b = eb.new(name)
    b.head, b.tail = head, tail
    if parent:
        b.parent = eb[parent]
        b.use_connect = connect
    b.use_deform = deform
    return b


bone("root", (0, 0.1, 0), (0, 0.6, 0), deform=False)
bone("สะโพก", (0, 0.6, 0.66), (0, 0.15, 0.74), "root")
bone("สันหลัง", (0, 0.15, 0.74), (0, -0.22, 0.82), "สะโพก", True)
bone("อก", (0, -0.22, 0.82), (0, -0.45, 1.0), "สันหลัง", True)
bone("คอ", (0, -0.45, 1.0), (0, -0.5, 1.22), "อก", True)
bone("หัว", (0, -0.5, 1.22), (0, -0.5, 2.3), "คอ", True)
for sd, s in (("L", 1), ("R", -1)):
    bone(f"หู.{sd}", (s * 0.55, -0.45, 2.05), (s * 0.75, -0.45, 2.45), "หัว")
    ft, fb, _ = LEGS[f"front.{sd}"]
    mid = tuple((a + b) / 2 for a, b in zip(ft, fb))
    bone(f"ต้นขาหน้า.{sd}", ft, mid, "อก")
    bone(f"ปลายขาหน้า.{sd}", mid, fb, f"ต้นขาหน้า.{sd}", True)
    bone(f"อุ้งเท้าหน้า.{sd}", fb, (fb[0], fb[1] - 0.25, fb[2] - 0.04), f"ปลายขาหน้า.{sd}", True)
    bt, bb, _ = LEGS[f"back.{sd}"]
    bmid = (bt[0], bt[1] - 0.08, (bt[2] + bb[2]) / 2)
    bone(f"ต้นขาหลัง.{sd}", bt, bmid, "สะโพก")
    bone(f"ปลายขาหลัง.{sd}", bmid, bb, f"ต้นขาหลัง.{sd}", True)
    bone(f"อุ้งเท้าหลัง.{sd}", bb, (bb[0], bb[1] - 0.25, bb[2] - 0.04), f"ปลายขาหลัง.{sd}", True)
prev = "สะโพก"
tail_pts = [(0, 0.7, 0.62)] + TAIL
for k in range(len(tail_pts) - 1):
    bone(f"หาง{k + 1}", tail_pts[k], tail_pts[k + 1], prev, k > 0)
    prev = f"หาง{k + 1}"
bpy.ops.object.mode_set(mode="OBJECT")

# ผูกผิวกับกระดูกแบบคำนวณน้ำหนักอัตโนมัติ (ลำดับ modifier: armature ก่อน solidify เส้นขอบตามผิวที่ขยับแล้ว)
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
mods = body.modifiers
bpy.context.view_layer.objects.active = body
bpy.ops.object.modifier_move_to_index(modifier=[m for m in mods if m.type == "ARMATURE"][0].name, index=0)


def to_bone(obj, bname):
    """ชิ้นเล็กติดกระดูกตรงๆ (ขยับตามกระดูกทั้งชิ้น)"""
    bpy.context.view_layer.update()  # การหมุน/ย้ายที่เพิ่งตั้งต้องมีผลก่อนคัดลอกตำแหน่ง (เดิมหนวด/เปลือกตาตั้งดิ่ง)
    mw = obj.matrix_world.copy()
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bname
    obj.matrix_world = mw


def ball(name, loc, scale, mat, bname, outline=0.0, seg=32, flatten_top=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc)
    o = bpy.context.object
    o.name, o.scale = name, scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)  # ค่าเริ่มต้นยึดตำแหน่งด้วย = ตัดครึ่งตาผิดที่จนแบนหาย
    if flatten_top is not None:  # เก็บครึ่งล่าง (ตาง่วงใต้เปลือกตา)
        for v in o.data.vertices:
            if v.co.z > flatten_top:
                v.co.z = flatten_top
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat)
    if outline:
        add_outline(o, outline)
    to_bone(o, bname)
    return o


def stick(name, a, b, r, mat, bname):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=r, depth=(b - a).length, location=(a + b) / 2)
    o = bpy.context.object
    o.name = name
    o.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    o.data.materials.append(mat)
    to_bone(o, bname)
    return o


def head_front(x, z, out=0.0):
    """y ของผิวด้านหน้าจริงของตัว (ยิงเส้นจากหน้าไปหลัง) ลบ out = ยื่นออกจากผิว
    (เดิมคำนวณจากทรงรี แต่ลบรอยต่อแล้วผิวจริงนูนกว่า ตาเลยจม 2026-12-01)"""
    hit, loc, _n, _i = body.ray_cast(Vector((x, -6, z)), Vector((0, 1, 0)))
    return (loc.y if hit else HEAD_C[1] - HEAD_R[1]) - out


# หู: กรวยมนบนหัว ด้านในชมพู
for sd, s in (("L", 1), ("R", -1)):
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.4, radius2=0.07, depth=0.6, location=(s * 0.6, -0.48, 2.2), rotation=(0.05, s * 0.45, 0))
    ear = bpy.context.object
    ear.name = f"หู.{sd}"
    bpy.ops.object.shade_smooth()
    ear.data.materials.append(M_FUR)
    add_outline(ear, 0.025)
    to_bone(ear, f"หู.{sd}")
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.24, radius2=0.03, depth=0.38, location=(s * 0.6, -0.68, 2.18), rotation=(0.05, s * 0.45, 0))
    inner = bpy.context.object
    inner.name = f"หูใน.{sd}"
    inner.data.materials.append(M_PINK)
    to_bone(inner, f"หู.{sd}")

# หน้า (ตาง่วงตามแบบ): เปลือกตาเส้นหนา ใต้เส้นตาขาวครึ่งวงรี + ลูกตาน้ำตาลครึ่งวงกลม จมูกชมพู หนวดข้างละ 2
EZ = 1.68
for sd, s in (("L", 1), ("R", -1)):
    ex = s * 0.4
    ball(f"ตาขาว.{sd}", (ex, head_front(ex, EZ, -0.01), EZ), (0.19, 0.05, 0.13), M_WHITE, "หัว", flatten_top=0)
    ball(f"ลูกตา.{sd}", (ex, head_front(ex, EZ, 0.005), EZ), (0.115, 0.05, 0.11), M_EYE, "หัว", flatten_top=0)
    stick(f"เปลือกตา.{sd}", (ex - 0.22, head_front(ex - 0.22, EZ, 0.02), EZ + 0.01), (ex + 0.22, head_front(ex + 0.22, EZ, 0.02), EZ + 0.01), 0.03, M_INK, "หัว")
    for k, dz in enumerate((0.0, -0.08)):
        wx = s * 0.8
        stick(f"หนวด.{sd}{k}", (wx, head_front(wx, 1.45 + dz, 0.02), 1.45 + dz), (s * 1.08, head_front(wx, 1.45 + dz, 0.02) + 0.05, 1.47 + dz - 0.04 * k), 0.009, M_INK, "หัว")
ball("จมูก", (0, head_front(0, 1.55, 0.0), 1.55), (0.06, 0.035, 0.045), M_PINK, "หัว", outline=0.012)

# ผ้าพันคอ: วงรอบคอ (ระหว่างหัวกับอก) + ชายผ้าห้อยด้านหน้าขวา
bpy.ops.mesh.primitive_torus_add(major_radius=0.68, minor_radius=0.15, major_segments=64, minor_segments=16, location=(0, -0.42, 1.08), rotation=(0.2, 0, 0))
scarf = bpy.context.object
scarf.name = "ผ้าพันคอ"
scarf.scale = (1.12, 0.92, 0.85)
bpy.ops.object.transform_apply(scale=True)
bpy.ops.object.shade_smooth()
scarf.data.materials.append(M_MINT)
add_outline(scarf, 0.025)
to_bone(scarf, "คอ")
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.42, -1.02, 0.82))
end = bpy.context.object
end.name = "ชายผ้าพันคอ"
end.scale = (0.28, 0.07, 0.42)
end.rotation_euler = (0.25, 0, -0.2)
bpy.ops.object.transform_apply(scale=True, rotation=True)
bev = end.modifiers.new("round", "BEVEL")
bev.width, bev.segments = 0.05, 4
end.data.materials.append(M_MINT)
add_outline(end, 0.02)
to_bone(end, "อก")

# ---------------- ท่า ----------------
def pose(name, rots):
    """rots = {กระดูก: (rx, ry, rz) องศา} -> action ชื่อ name"""
    act = bpy.data.actions.new(name)
    rig.animation_data_create()
    rig.animation_data.action = act
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler([math.radians(a) for a in rots.get(pb.name, (0, 0, 0))])
        pb.keyframe_insert("rotation_euler", frame=1)
    return act


# ท่านั่ง: ก้นลงพื้น ตัวตั้งขึ้น ขาหลังพับ ขาหน้าตรง หางวางข้างตัว
SIT = {
    "สะโพก": (-38, 0, 0), "สันหลัง": (14, 0, 0), "อก": (12, 0, 0), "คอ": (6, 0, 0), "หัว": (8, 0, 0),
    "ต้นขาหน้า.L": (-22, 0, 0), "ต้นขาหน้า.R": (-22, 0, 0), "อุ้งเท้าหน้า.L": (10, 0, 0), "อุ้งเท้าหน้า.R": (10, 0, 0),
    "ต้นขาหลัง.L": (80, 0, 0), "ต้นขาหลัง.R": (80, 0, 0), "ปลายขาหลัง.L": (-110, 0, 0), "ปลายขาหลัง.R": (-110, 0, 0),
    "หาง1": (25, 0, 0), "หาง2": (10, 0, 0),
}
STAND = {}
POSES = {  # ท่าทดสอบกระดูก (ใช้เป็นท่าตั้งต้นของคลิปได้)
    "เดิน": {"ต้นขาหน้า.L": (-28, 0, 0), "ปลายขาหน้า.L": (35, 0, 0), "ต้นขาหน้า.R": (22, 0, 0), "ต้นขาหลัง.L": (25, 0, 0),
             "ต้นขาหลัง.R": (-30, 0, 0), "ปลายขาหลัง.R": (-30, 0, 0), "หาง1": (-15, 0, 10), "หาง2": (-10, 0, 10), "หัว": (0, 0, 6)},
    "กระโดด": {"สะโพก": (8, 0, 0), "อก": (-10, 0, 0), "หัว": (-12, 0, 0), "ต้นขาหน้า.L": (-60, 0, 0), "ต้นขาหน้า.R": (-60, 0, 0),
               "ต้นขาหลัง.L": (55, 0, 0), "ต้นขาหลัง.R": (55, 0, 0), "หาง1": (-30, 0, 0), "หาง2": (-20, 0, 0), "หาง3": (-15, 0, 0)},
    "หมอบ": {"ต้นขาหน้า.L": (-80, 0, 0), "ต้นขาหน้า.R": (-80, 0, 0), "ปลายขาหน้า.L": (-10, 0, 0), "ปลายขาหน้า.R": (-10, 0, 0),
              "ต้นขาหลัง.L": (75, 0, 0), "ต้นขาหลัง.R": (75, 0, 0), "ปลายขาหลัง.L": (-120, 0, 0), "ปลายขาหลัง.R": (-120, 0, 0),
              "หัว": (-6, 0, 0), "หาง1": (40, 0, 25), "หาง2": (30, 0, 25)},
    "หันหัว": {**SIT, "คอ": (6, 0, 25), "หัว": (14, 8, 15), "หู.L": (0, -20, 0), "หาง3": (0, 0, 30), "หาง4": (0, 0, 30)},
}
sit_act = pose("นั่ง", SIT)
pose("ยืน", STAND)
for nm, rots in POSES.items():
    pose(nm, rots)

# ---------------- ฉาก กล้อง แสง ----------------
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = 1024
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("bg")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = srgb((0.99, 0.91, 0.86))
bpy.ops.object.light_add(type="SUN")
sun = bpy.context.object
sun.data.energy = 3
sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.type = "ORTHO"
cam.data.ortho_scale = 4.4
scene.camera = cam


def shot(name, angle_deg, look_z=1.1):
    a = math.radians(angle_deg)
    cam.location = (math.sin(a) * 9, -math.cos(a) * 9, look_z + 0.6)
    cam.rotation_euler = (Vector((0, 0.2, look_z)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)


rig.animation_data.action = bpy.data.actions["ยืน"]
scene.frame_set(1)
shot("stand_side", 90)
shot("stand_front", 0)
rig.animation_data.action = sit_act
scene.frame_set(1)
for nm, ang in (("sit_front", 0), ("sit_three_quarter", 35), ("sit_side", 90)):
    shot(nm, ang)
for nm in POSES:
    rig.animation_data.action = bpy.data.actions[nm]
    scene.frame_set(1)
    shot(f"pose_{nm}", 50)
rig.animation_data.action = sit_act
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "mochi_cat.blend"))
print("OK", OUT, "bones", len(arm.bones))
