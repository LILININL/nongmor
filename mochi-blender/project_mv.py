"""ลงสีโมเดลจาก Hunyuan3D-2mv ด้วยภาพ 4 มุม (front/left/back/right.png): ผิวแต่ละหน้าใช้ภาพจากมุมที่หันหาที่สุด
+ ลบเศษก้อนลอย ลดจำนวนหน้า แสงเงาการ์ตูน 2 ระดับ เส้นขอบ แล้วเรนเดอร์ 4 มุม
รัน: Blender -b -P project_mv.py -- model.glb views_dir out_dir

ทิศ (Blender, ตัวละครหันหน้า -Y): front กล้องอยู่ -Y ภาพขวา=+X / back กล้อง +Y ภาพขวา=-X
left (หัวชี้ซ้ายในภาพ) กล้อง +X ภาพขวา=+Y / right (หัวชี้ขวา) กล้อง -X ภาพขวา=-Y
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
src, views, out = Path(a[0]), Path(a[1]), Path(a[2])
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
ob = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
me = ob.data

# ลบเศษก้อนลอย: เก็บเฉพาะชิ้นที่ใหญ่ที่สุด
bm = bmesh.new()
bm.from_mesh(me)
seen, parts = set(), []
for f in bm.faces:
    if f.index in seen:
        continue
    stack, comp = [f], []
    seen.add(f.index)
    while stack:
        g = stack.pop()
        comp.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen:
                    seen.add(h.index)
                    stack.append(h)
    parts.append(comp)
parts.sort(key=len, reverse=True)
bmesh.ops.delete(bm, geom=[f for comp in parts[1:] for f in comp], context="FACES")
bm.to_mesh(me)
bm.free()
print("parts removed", len(parts) - 1)
dec = ob.modifiers.new("decimate", "DECIMATE")
dec.ratio = 60000 / max(1, len(me.polygons))
bpy.ops.object.modifier_apply(modifier=dec.name)
print("faces", len(me.polygons))


def srgb(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1,)


def toon_mat(name, image):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    b, s2r, ramp, mix, em, o = (nt.nodes.new(t) for t in ("ShaderNodeBsdfDiffuse", "ShaderNodeShaderToRGB", "ShaderNodeValToRGB", "ShaderNodeMixRGB", "ShaderNodeEmission", "ShaderNodeOutputMaterial"))
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.8, 0.8, 0.85, 1)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1
    tex, uvn = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
    tex.image, uvn.uv_map = image, "views"
    tex.extension = "EXTEND"
    for x, y in ((b.outputs[0], s2r.inputs[0]), (s2r.outputs["Color"], ramp.inputs["Fac"]), (ramp.outputs["Color"], mix.inputs["Color2"]),
                 (uvn.outputs[0], tex.inputs[0]), (tex.outputs["Color"], mix.inputs["Color1"]), (mix.outputs[0], em.inputs["Color"]), (em.outputs[0], o.inputs["Surface"])):
        nt.links.new(x, y)
    return m


# มุมมอง: ชื่อ, ทิศที่ผิวต้องหันไป (เข้าหากล้อง), แกนแนวนอนในภาพ (ค่าบวก = ขวา)
VIEWS = [("front", Vector((0, -1, 0)), Vector((1, 0, 0))), ("back", Vector((0, 1, 0)), Vector((-1, 0, 0))),
         ("left", Vector((1, 0, 0)), Vector((0, 1, 0))), ("right", Vector((-1, 0, 0)), Vector((0, -1, 0)))]
lo = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
hi = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
mats, boxes = [], {}
for name, _d, _r in VIEWS:
    img = bpy.data.images.load(str(views / f"{name}.png"))
    W, H = img.size
    px = img.pixels[:]
    xs, ys = [], []
    for y in range(0, H, 4):
        row = y * W
        for x in range(0, W, 4):
            if px[(row + x) * 4 + 3] > 0.5:
                xs.append(x)
                ys.append(y)
    boxes[name] = (min(xs) / W, min(ys) / H, max(xs) / W, max(ys) / H)  # กรอบตัวละครในภาพ (0..1, y จากล่าง)
    mats.append(toon_mat(f"view_{name}", img))
ink = bpy.data.materials.new("ink")
ink.use_nodes = True
ink.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = srgb((0.42, 0.27, 0.21))
ink.use_backface_culling = True
me.materials.clear()
for m in mats + [ink] * 4:
    me.materials.append(m)
uv = me.uv_layers.new(name="views")
for p in me.polygons:
    p.use_smooth = True
    k = max(range(4), key=lambda i: p.normal.dot(VIEWS[i][1]))
    p.material_index = k
    name, _d, right = VIEWS[k]
    x0, y0, x1, y1 = boxes[name]
    h_lo, h_hi = min(lo.dot(right), hi.dot(right)), max(lo.dot(right), hi.dot(right))
    for li in p.loop_indices:
        co = me.vertices[me.loops[li].vertex_index].co
        u = x0 + (co.dot(right) - h_lo) / (h_hi - h_lo) * (x1 - x0)
        v = y0 + (co.z - lo.z) / (hi.z - lo.z) * (y1 - y0)
        uv.data[li].uv = (u, v)
# ลงสีทึบตามโซน: อ่านสีภาพที่จุดกลางหน้า แล้วจัดเข้ากลุ่มสีหลักของโมจิ (ภาพฉายซ้อนกันหลายมุมทำให้เส้นขอบเลอะเหมือนแก้ว)
if "--flat" in sys.argv:
    PALETTE = {"fur": (0.69, 0.67, 0.85), "white": (0.99, 0.98, 0.96), "mint": (0.66, 0.84, 0.65), "pink": (0.95, 0.64, 0.71), "ink": (0.36, 0.22, 0.17)}
    pix = {}
    for name, _d, _r in VIEWS:
        img = bpy.data.images[f"{name}.png"]
        pix[name] = (img.size[0], img.size[1], img.pixels[:])
    flat_mats = {}
    for key, col in PALETTE.items():
        m = bpy.data.materials.new(f"flat_{key}")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        bsd, s2r, ramp, em, o = (nt.nodes.new(t) for t in ("ShaderNodeBsdfDiffuse", "ShaderNodeShaderToRGB", "ShaderNodeValToRGB", "ShaderNodeEmission", "ShaderNodeOutputMaterial"))
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = srgb(tuple(c * 0.82 for c in col))
        ramp.color_ramp.elements[1].position = 0.42
        ramp.color_ramp.elements[1].color = srgb(col)
        for x, y in ((bsd.outputs[0], s2r.inputs[0]), (s2r.outputs["Color"], ramp.inputs["Fac"]), (ramp.outputs["Color"], em.inputs["Color"]), (em.outputs[0], o.inputs["Surface"])):
            nt.links.new(x, y)
        flat_mats[key] = m
    keys = list(PALETTE)
    me.materials.clear()
    for k in keys:
        me.materials.append(flat_mats[k])
    for _ in keys:
        me.materials.append(ink)
    # สีที่วัดจริงในภาพ 4 มุม (sRGB, image.pixels ของไฟล์ 8 บิตเป็น sRGB อยู่แล้ว) ใช้จัดกลุ่ม ส่วน PALETTE คือสีที่ใช้แสดง
    # (มิ้นต์ในภาพซีดมาก ถ้าเทียบกับสีแสดงตรงๆ ผ้าพันคอจะถูกจัดเป็นสีขาว)
    lin = {"fur": (0.74, 0.73, 0.86), "white": (0.99, 0.99, 0.99), "mint": (0.8, 0.93, 0.8), "pink": (0.99, 0.75, 0.77), "ink": (0.45, 0.26, 0.17)}
    for p in me.polygons:
        name = VIEWS[max(range(4), key=lambda i: p.normal.dot(VIEWS[i][1]))][0]
        W, H, px = pix[name]
        u = sum(uv.data[li].uv[0] for li in p.loop_indices) / p.loop_total
        v = sum(uv.data[li].uv[1] for li in p.loop_indices) / p.loop_total
        i = (min(H - 1, max(0, int(v * H))) * W + min(W - 1, max(0, int(u * W)))) * 4
        c = px[i:i + 3] if px[i + 3] > 0.5 else lin["fur"]
        p.material_index = keys.index(min(keys, key=lambda k: sum((c[j] - lin[k][j]) ** 2 for j in range(3))))
    OUTLINE_OFFSET = len(keys)
else:
    OUTLINE_OFFSET = 4
sol = ob.modifiers.new("outline", "SOLIDIFY")
sol.thickness, sol.offset, sol.use_flip_normals, sol.use_rim, sol.material_offset = 0.012, 1, True, False, OUTLINE_OFFSET

center, size = (lo + hi) / 2, max(hi - lo)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x = sc.render.resolution_y = 900
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("bg")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = srgb((0.99, 0.91, 0.86))
bpy.ops.object.light_add(type="SUN")
bpy.context.object.rotation_euler = (math.radians(50), 0, math.radians(-35))
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.type, cam.data.ortho_scale = "ORTHO", size * 1.25
sc.camera = cam
for name, ang in (("a_front", 0), ("b_three_quarter", 35), ("c_side", 90), ("d_back", 180)):
    r = math.radians(ang)
    cam.location = center + Vector((math.sin(r), -math.cos(r), 0.12)) * size * 3
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = str(out / f"{name}.png")
    bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "mochi_mv_colored.blend"))
print("OK")
