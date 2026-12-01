"""ลงสีโมเดลจาก Hunyuan3D: ฉายภาพโมจิต้นฉบับ (หน้าตรง) ลงผิวที่หันหน้าเข้ากล้อง ด้านอื่นเป็นสีลาเวนเดอร์ แสงเงาการ์ตูน + เส้นขอบ
รัน: Blender -b -P project_color.py -- model.glb ภาพ.png out_dir"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
src, img_path, out = Path(a[0]), Path(a[1]), Path(a[2])
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
ob = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
me = ob.data
bpy.context.view_layer.objects.active = ob
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def srgb(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1,)


def toon_mat(name, image=None, flat=None):
    """วัสดุการ์ตูน: สี (จากภาพผ่าน UV "front" หรือสีเดียว) คูณแสงเงา 2 ระดับ"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    b, s2r, ramp, mix, em, o = (nt.nodes.new(t) for t in ("ShaderNodeBsdfDiffuse", "ShaderNodeShaderToRGB", "ShaderNodeValToRGB", "ShaderNodeMixRGB", "ShaderNodeEmission", "ShaderNodeOutputMaterial"))
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.8, 0.8, 0.85, 1)  # เงา = คูณสีลงราว 20%
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1
    nt.links.new(b.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["Color2"])
    if image is not None:
        tex, uvn = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeUVMap")
        tex.image, uvn.uv_map = image, "front"
        nt.links.new(uvn.outputs[0], tex.inputs[0])
        nt.links.new(tex.outputs["Color"], mix.inputs["Color1"])
    else:
        mix.inputs["Color1"].default_value = srgb(flat)
    nt.links.new(mix.outputs[0], em.inputs["Color"])
    nt.links.new(em.outputs[0], o.inputs["Surface"])
    return m


# หน้าแบนเป็นผนัง (AI เห็นภาพหน้าตรงภาพเดียว) -> ดันผิวด้านหน้าให้นูนเป็นทรงโดม ส่วนกลางนูนมากสุด
lo0 = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
hi0 = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
mid0, half0 = (lo0 + hi0) / 2, (hi0 - lo0) / 2
BULGE = 0.38 * half0.y
for v in me.vertices:
    near_front = max(0.0, 1 - (v.co.y - lo0.y) / (0.35 * (hi0.y - lo0.y)))  # เฉพาะเนื้อส่วนหน้า ค่อยๆ ลดลงไปด้านหลัง
    k = 1 - ((v.co.x - mid0.x) / half0.x) ** 2 - ((v.co.z - mid0.z) / half0.z) ** 2
    if k > 0 and near_front > 0:
        v.co.y -= BULGE * math.sqrt(k) * near_front
me.update()

# ภาพ: ตัวโมจิอยู่กลางภาพจัตุรัส ขนาด (กว้าง 1148, สูง 846) / 1320 ของด้านภาพ (ดู hunyuan/mochi_front.png)
CW, CH = 1148 / 1320, 846 / 1320
lo = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
hi = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
uv = me.uv_layers.new(name="front")
for loop in me.loops:
    co = me.vertices[loop.vertex_index].co
    u = 0.5 + ((co.x - lo.x) / (hi.x - lo.x) - 0.5) * CW
    v = 0.5 + ((co.z - lo.z) / (hi.z - lo.z) - 0.5) * CH
    uv.data[loop.index].uv = (u, v)

m_front = toon_mat("front_image", image=bpy.data.images.load(str(img_path)))
m_fur = toon_mat("fur", flat=(0.69, 0.67, 0.85))
ink = bpy.data.materials.new("ink")
ink.use_nodes = True
ink.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = srgb((0.42, 0.27, 0.21))
ink.use_backface_culling = True
m_mint = toon_mat("mint", flat=(0.66, 0.84, 0.65))
me.materials.clear()
# 0 ภาพหน้าตรง 1 ขนลาเวนเดอร์ 2 ผ้าพันคอ แล้ว 3-5 หมึกเส้นขอบ (solidify บวก index เดิม +3 ทุกช่องต้องเป็นหมึก)
for mm in (m_front, m_fur, m_mint, ink, ink, ink):
    me.materials.append(mm)
img = m_front.node_tree.nodes["Image Texture"].image
W, H = img.size
px = list(img.pixels)
def sample(u, v):
    i = (min(H - 1, max(0, int(v * H))) * W + min(W - 1, max(0, int(u * W)))) * 4
    return px[i:i + 4]
def proj_uv(co):
    return (0.5 + ((co.x - lo.x) / (hi.x - lo.x) - 0.5) * CW, 0.5 + ((co.z - lo.z) / (hi.z - lo.z) - 0.5) * CH)
bpy.context.view_layer.update()
for p in me.polygons:
    p.use_smooth = True
    c = p.center
    hit, loc, _n, idx = ob.ray_cast(Vector((c.x, lo.y - 5, c.z)), Vector((0, 1, 0)))
    visible = hit and idx == p.index or (hit and (loc - c).length < 0.01)
    if p.normal.y < -0.2 and visible:
        p.material_index = 0  # มองเห็นจากหน้าตรง = ใช้ภาพต้นฉบับ
    else:
        # พันรอบตัวเฉพาะแถบผ้า: อ่านสีจากฝั่งซ้ายของภาพที่ระดับความสูงเดียวกัน (ชายผ้า+พู่อยู่ฝั่งขวา ไม่ให้ไปโผล่ที่หลัง/หาง)
        tail = c.x > mid0.x + 0.55 * half0.x and c.y > mid0.y
        r, g, b_, al = sample(*proj_uv(Vector((mid0.x - abs(c.x - mid0.x) * 0.5, c.y, c.z)))) if not tail else (0, 0, 0, 0)
        mint = al > 0.5 and g > r + 0.08 and g > b_ + 0.08  # ระดับความสูงเดียวกับผ้าพันคอ -> พันรอบตัว
        p.material_index = 2 if mint else 1
sol = ob.modifiers.new("outline", "SOLIDIFY")
sol.thickness, sol.offset, sol.use_flip_normals, sol.use_rim, sol.material_offset = 0.012, 1, True, False, 3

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
bpy.ops.wm.save_as_mainfile(filepath=str(out / "mochi_hunyuan_colored.blend"))
print("OK")
