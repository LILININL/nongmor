"""ปั้นโมจิ 3D แบบการ์ตูน (toon + เส้นขอบ) ใน Blender ตามแบบ previews/cute-anime-chars-20261201/mochi-v2.png
รัน: /Applications/Blender.app/Contents/MacOS/Blender -b -P build_mochi.py -- [out_dir]
ได้ mochi.blend + ภาพเทียบ front/three_quarter/side.png
หลักการ (สกิล rendering/npr-rendering + stylized-style): Shader to RGB -> ColorRamp 2 ขั้น, เส้นขอบแบบ inverted hull
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

OUT = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else Path(__file__).parent / "out"
OUT.mkdir(parents=True, exist_ok=True)

# สีตามแบบ (เหมือน mochi.js ของคลิปตัวละครภาพนิ่ง)
FUR, FUR_SH = (0.69, 0.67, 0.85), (0.55, 0.52, 0.76)
WHITE, WHITE_SH = (0.99, 0.98, 0.96), (0.86, 0.85, 0.90)
PINK = (0.95, 0.64, 0.71)
MINT, MINT_SH = (0.66, 0.84, 0.65), (0.52, 0.72, 0.52)
INK = (0.42, 0.27, 0.21)
EYE = (0.30, 0.18, 0.13)


def srgb(c):
    """สีที่ตั้งเป็น sRGB -> linear ที่ Blender ใช้ข้างใน"""
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1,)


def toon(name, lit, shade, cut=0.45):
    """วัสดุการ์ตูน: สว่าง/เงา 2 ระดับ ขอบเงาคม"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    emit = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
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
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = srgb(color)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(emit.outputs[0], out.inputs["Surface"])
    return m


def outline_mat():
    m = flat("outline", INK)
    m.use_backface_culling = True  # inverted hull: เห็นเฉพาะด้านหลังที่พลิก = เส้นขอบ
    return m


def add_outline(obj, thick=0.035):
    obj.data.materials.append(OUTLINE)
    mod = obj.modifiers.new("outline", "SOLIDIFY")
    mod.thickness = thick
    mod.offset = 1
    mod.use_flip_normals = True
    mod.material_offset = len(obj.data.materials) - 1
    mod.use_rim = False


def sphere(name, loc, scale, mat, seg=48, outline=0.035, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat)
    if outline:
        add_outline(o, outline)
    if parent:
        o.parent = parent
    return o


BODY_C, BODY_R = (0, 0, 0.9), (1.12, 0.95, 0.95)  # โดมสูงขึ้นตามแบบ (เดิมกว้างแบนเหมือนหมวก)


def surf(x, z, out=0.0):
    """y ของผิวตัวด้านหน้าที่ตำแหน่ง (x, z) ลบ out = ยื่นออกจากผิวเท่านี้ (หน้า/พุงต้องติดผิว ไม่จมในตัว)"""
    h = (z - BODY_C[2]) / BODY_R[2]
    w = 1.12 - 0.2 * max(h, -0.6)  # ต้องตรงกับการปั้นทรงก้อนแป้งด้านล่าง
    k = 1 - (x / (BODY_R[0] * w)) ** 2 - h ** 2
    return -BODY_R[1] * (0.5 + 0.5 * w) * math.sqrt(max(k, 0.0)) - out


bpy.ops.wm.read_factory_settings(use_empty=True)
OUTLINE = outline_mat()
M_FUR, M_WHITE, M_MINT = toon("fur", FUR, FUR_SH), toon("white", WHITE, WHITE_SH), toon("mint", MINT, MINT_SH)
M_PINK, M_EYE = flat("pink", PINK), flat("eye", EYE)

# ราก: ทุกชิ้นผูกกับ empty ตัวนี้ ขยับ/ยืด/หด ทั้งตัวทีเดียว (origin อยู่ที่พื้นใต้ตัว)
bpy.ops.object.empty_add(location=(0, 0, 0))
ROOT = bpy.context.object
ROOT.name = "Mochi"

# ตัว: ก้อนกว้าง แบน ก้นแบนเล็กน้อย หัวกับตัวเป็นก้อนเดียว (ไม่มีคอ)
body = sphere("body", BODY_C, BODY_R, M_FUR, parent=ROOT)
for v in body.data.vertices:  # ทรงก้อนแป้ง: ก้นกว้าง หัวแคบลง ก้นแบน
    h = (v.co.z - BODY_C[2]) / BODY_R[2]  # -1 ก้น .. 1 หัว
    w = 1.12 - 0.2 * max(h, -0.6)
    v.co.x *= w
    v.co.y *= 0.5 + 0.5 * w
    if v.co.z < 0.15:
        v.co.z = 0.15 + (v.co.z - 0.15) * 0.25

# พุงขาวลายเมฆ: ทรงกลมขาวหลายลูกดันออกมาทะลุผิวด้านหน้าส่วนล่าง ขอบบนเป็นปุยเมฆ
for i, (x, z, r) in enumerate([(-0.5, 0.5, 0.26), (-0.17, 0.56, 0.27), (0.17, 0.56, 0.27), (0.5, 0.5, 0.26), (0, 0.4, 0.5)]):  # ลูกใหญ่ไม่ล้นใต้ตัว
    sphere(f"belly{i}", (x, surf(x, z) + r * 0.4, z), (r, r * 0.6, r * 0.8), M_WHITE, seg=32, outline=0, parent=ROOT)

# หู: สามเหลี่ยมมนบนหัว ด้านในชมพู
for sd in (-1, 1):
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.42, radius2=0.06, depth=0.5, location=(sd * 0.6, 0.0, 1.7), rotation=(0, sd * 0.5, 0))
    ear = bpy.context.object
    ear.name = f"ear{sd}"
    bpy.ops.object.shade_smooth()
    ear.data.materials.append(M_FUR)
    add_outline(ear, 0.03)
    ear.parent = ROOT
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.24, radius2=0.03, depth=0.3, location=(sd * 0.6, -0.22, 1.68), rotation=(0, sd * 0.5, 0))
    inner = bpy.context.object
    inner.name = f"ear_in{sd}"
    inner.data.materials.append(M_PINK)
    inner.parent = ROOT

# เท้าหน้าขาว
for sd in (-1, 1):
    sphere(f"paw{sd}", (sd * 0.48, surf(sd * 0.48, 0.3) - 0.02, 0.12), (0.24, 0.2, 0.14), M_WHITE, seg=24, outline=0.025, parent=ROOT)

# หางฟูม้วนขึ้นด้านขวาหลัง ปลายขาว
curve = bpy.data.curves.new("tail", "CURVE")
curve.dimensions = "3D"
sp = curve.splines.new("BEZIER")
pts = [(1.0, 0.45, 0.45), (1.55, 0.55, 0.75), (1.65, 0.5, 1.35), (1.25, 0.45, 1.55)]
sp.bezier_points.add(len(pts) - 1)
for bp, p in zip(sp.bezier_points, pts):
    bp.co = p
    bp.handle_left_type = bp.handle_right_type = "AUTO"
curve.bevel_depth = 0.24
curve.bevel_resolution = 6
curve.use_fill_caps = True
tail = bpy.data.objects.new("tail", curve)
bpy.context.collection.objects.link(tail)
tail.data.materials.append(M_FUR)
tail.parent = ROOT
bpy.context.view_layer.objects.active = tail
tail.select_set(True)
bpy.ops.object.convert(target="MESH")
bpy.ops.object.shade_smooth()
add_outline(tail, 0.03)
sphere("tail_tip", pts[-1], (0.27, 0.27, 0.27), M_WHITE, seg=32, outline=0.03, parent=ROOT)

# ผ้าพันคอ: วงแหวนแบนรอบช่วงกลางตัว + ชายผ้าห้อยด้านขวา
bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.19, major_segments=64, minor_segments=16, location=(0, 0, 0.9))
scarf = bpy.context.object
scarf.name = "scarf"
scarf.scale = (1.25, 1.02, 0.8)  # ตามหน้าตัดของตัวทรงก้อนแป้งที่ความสูงนี้
bpy.ops.object.transform_apply(scale=True)
bpy.ops.object.shade_smooth()
scarf.data.materials.append(M_MINT)
add_outline(scarf, 0.03)
scarf.parent = ROOT
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.6, surf(0.6, 0.6) - 0.14, 0.56))
tail_end = bpy.context.object
tail_end.name = "scarf_end"
tail_end.scale = (0.3, 0.1, 0.55)
tail_end.rotation_euler = (0.1, 0, -0.15)
bpy.ops.object.transform_apply(scale=True, rotation=True)
bev = tail_end.modifiers.new("round", "BEVEL")
bev.width, bev.segments = 0.06, 4
tail_end.data.materials.append(M_MINT)
add_outline(tail_end, 0.025)
tail_end.parent = ROOT

# หน้า (ท่าง่วงตามแบบ): เปลือกตาเส้นหนาตรง ใต้เส้นเป็นตาขาวครึ่งวงรี + ลูกตาน้ำตาลครึ่งวงกลม จมูกชมพู หนวดข้างละ 2 เส้น
# ท่าง่วงในแบบไม่มีปากและแก้มชมพู
EZ = 1.34


def half_below(o, cz):
    """ตัดครึ่งบนของทรงกลมทิ้ง (เหลือครึ่งล่างใต้เส้นเปลือกตา)"""
    for v in o.data.vertices:
        if v.co.z > cz:
            v.co.z = cz


for sd in (-1, 1):
    ex = sd * 0.4
    sc = sphere(f"sclera{sd}", (ex, surf(ex, EZ, -0.005), EZ), (0.2, 0.05, 0.12), M_WHITE, seg=32, outline=0, parent=ROOT)
    half_below(sc, EZ)
    ir = sphere(f"eye{sd}", (ex, surf(ex, EZ, 0.006), EZ), (0.11, 0.05, 0.1), M_EYE, seg=32, outline=0, parent=ROOT)
    half_below(ir, EZ)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.03, depth=0.44, location=(ex, surf(ex, EZ, 0.03), EZ + 0.01), rotation=(0, math.pi / 2, 0))
    lash = bpy.context.object
    lash.name = f"lash{sd}"
    lash.data.materials.append(flat("lash", INK))
    lash.parent = ROOT
    for k, (dz, ang) in enumerate([(0.03, 0.06), (-0.07, -0.12)]):  # หนวด
        wx = sd * 0.86
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.009, depth=0.28, location=(wx, surf(wx, 1.18 + dz, 0.02), 1.18 + dz), rotation=(0, math.pi / 2 + sd * ang, 0))
        wh = bpy.context.object
        wh.name = f"whisker{sd}{k}"
        wh.data.materials.append(flat("whisker", INK))
        wh.parent = ROOT
sphere("nose", (0, surf(0, 1.25, 0.0), 1.25), (0.055, 0.03, 0.04), M_PINK, seg=16, outline=0.012, parent=ROOT)
# เมฆขาวบนอก เหนือผ้าพันคอ ใต้จมูก
for i, (x, z, r) in enumerate([(-0.22, 1.08, 0.17), (0.0, 1.12, 0.18), (0.22, 1.08, 0.17), (0, 1.0, 0.24)]):
    sphere(f"chest{i}", (x, surf(x, z) + r * 0.4, z), (r, r * 0.6, r * 0.8), M_WHITE, seg=24, outline=0, parent=ROOT)

# ---------- ฉาก/กล้อง/แสง สำหรับภาพเทียบ ----------
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 1024, 1024
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("bg")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = srgb((0.99, 0.91, 0.86))
bpy.ops.object.light_add(type="SUN", location=(-3, -4, 6))
sun = bpy.context.object
sun.data.energy = 3
sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.type = "ORTHO"
cam.data.ortho_scale = 4.2
scene.camera = cam


def shot(name, angle_deg, height=1.0):
    a = math.radians(angle_deg)
    cam.location = (math.sin(a) * 8, -math.cos(a) * 8, height + 0.25)
    direction = Vector((0, 0, 0.85)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)


for name, ang in (("front", 0), ("three_quarter", 35), ("side", 90)):
    shot(name, ang)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "mochi.blend"))
print("OK", OUT)
