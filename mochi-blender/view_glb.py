"""เปิดโมเดล .glb ใน Blender ใส่แสงเงาการ์ตูน + เส้นขอบ แล้วเรนเดอร์ 4 มุม (หน้า เฉียง ข้าง หลัง) ไว้ตรวจรูปทรง
รัน: Blender -b -P view_glb.py -- model.glb out_dir [สีตัว r,g,b]"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
src, out = Path(a[0]), Path(a[1])
out.mkdir(parents=True, exist_ok=True)
col = tuple(float(x) for x in a[2].split(",")) if len(a) > 2 else (0.69, 0.67, 0.85)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]


def srgb(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1,)


m = bpy.data.materials.new("toon")
m.use_nodes = True
nt = m.node_tree
nt.nodes.clear()
b, s2r, ramp, em, o = (nt.nodes.new(t) for t in ("ShaderNodeBsdfDiffuse", "ShaderNodeShaderToRGB", "ShaderNodeValToRGB", "ShaderNodeEmission", "ShaderNodeOutputMaterial"))
ramp.color_ramp.interpolation = "CONSTANT"
ramp.color_ramp.elements[0].color = srgb(tuple(c * 0.8 for c in col))
ramp.color_ramp.elements[1].position = 0.42
ramp.color_ramp.elements[1].color = srgb(col)
for x, y in ((b.outputs[0], s2r.inputs[0]), (s2r.outputs["Color"], ramp.inputs["Fac"]), (ramp.outputs["Color"], em.inputs["Color"]), (em.outputs[0], o.inputs["Surface"])):
    nt.links.new(x, y)
ink = bpy.data.materials.new("ink")
ink.use_nodes = True
ink.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = srgb((0.42, 0.27, 0.21))
ink.use_backface_culling = True
for ob in meshes:
    ob.data.materials.clear()
    ob.data.materials.append(m)
    ob.data.materials.append(ink)
    for p in ob.data.polygons:
        p.use_smooth = True
    sol = ob.modifiers.new("outline", "SOLIDIFY")
    sol.thickness, sol.offset, sol.use_flip_normals, sol.use_rim, sol.material_offset = 0.012, 1, True, False, 1
# กรอบรวมของโมเดล -> วางกล้องให้พอดี
pts = [ob.matrix_world @ Vector(c) for ob in meshes for c in ob.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center, size = (lo + hi) / 2, max(hi - lo)
print("BOUNDS", tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))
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
# glTF: แกน +Y ของ glTF กลายเป็น +Z ใน Blender, ด้านหน้าของโมเดลมักหันไป -Y หรือ +Y แล้วแต่โมเดล จึงเรนเดอร์ 4 ทิศ
for name, ang in (("a_front", 0), ("b_three_quarter", 35), ("c_side", 90), ("d_back", 180)):
    r = math.radians(ang)
    cam.location = center + Vector((math.sin(r), -math.cos(r), 0.12)) * size * 3
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = str(out / f"{name}.png")
    bpy.ops.render.render(write_still=True)
print("OK")
