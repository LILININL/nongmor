import bpy, math, numpy as np
from mathutils import Vector
from pathlib import Path

out=Path(__file__).resolve().parent
scene=bpy.context.scene
body=bpy.data.objects['โมจิ']
rig=next(obj for obj in scene.objects if obj.type=='ARMATURE')
rig.animation_data_clear()
for bone in rig.pose.bones:
    bone.matrix_basis.identity()
body.modifiers.remove(body.modifiers['outline'])
# Relax thin ridges left by the multiview reconstruction before skinning.
smooth=body.modifiers.new('เก็บผิวก่อนขยับ','SMOOTH')
smooth.factor=.78
smooth.iterations=18
body.modifiers.move(1,0)
bpy.context.view_layer.objects.active=body
bpy.ops.object.modifier_apply(modifier=smooth.name)
mesh=body.data
# ใช้น้ำหนักต่อเนื่องตามตำแหน่งจริง แม้เส้นแบ่งผิวเดิมจะมีจุดยอดซ้ำ
def fade(a,b,x):
    t=min(1,max(0,(x-a)/(b-a)))
    return t*t*(3-2*t)
body.vertex_groups.clear()
groups={b.name:body.vertex_groups.new(name=b.name) for b in rig.data.bones if b.use_deform}
for vert in mesh.vertices:
    x,y,z=vert.co
    weights={'สะโพก':1}
    def cover(name,t):
        for k in weights:weights[k]*=1-t
        weights[name]=t
    cover('สันหลัง',.78*fade(.43,-.38,y))
    cover('คอ',.48*fade(-.29,.12,z))
    cover('หัว',.95*fade(-.19,.28,z))
    side='L' if x>0 else 'R'
    cover('หู.'+side,fade(.48,.78,z)*fade(.17,.35,abs(x))*(1-fade(.30,.57,y)))
    for leg,cy in [('หน้า',-.46),('หลัง',.25)]:
        limb=fade(.42,.19,abs(y-cy))*fade(.37,.14,abs(abs(x)-.42))*fade(-.42,-.77,z)
        cover('ต้นขา'+leg+'.'+side,limb)
        cover('ปลายขา'+leg+'.'+side,limb*fade(-.69,-.89,z))
    tailmix=fade(.41,.71,y)*fade(-.40,-.05,z)
    for index,h in enumerate((-.38,.13,.46,.72)):
        cover('หาง'+str(index+1),tailmix*fade(h,h+.18,z))
    for k,t in weights.items():
        if t>.00001: groups[k].add([vert.index],t,'REPLACE')
for mod in body.modifiers:
    if mod.type=='ARMATURE': mod.use_deform_preserve_volume=True
bounds=[(min(v.co[i] for v in mesh.vertices),max(v.co[i] for v in mesh.vertices)) for i in range(3)]
print('bounds',bounds,flush=True)
size=1536
v,u=np.mgrid[0:size,0:size]
angle=((u+.5)/size-.5)*2*math.pi
z=bounds[2][0]+(v+.5)/size*(bounds[2][1]-bounds[2][0])
def rgb(h):
    return np.array([int(h[i:i+2],16)/255 for i in (0,2,4)])
paint=np.zeros((size,size,3),dtype=np.float32)
ink='684137'
def color(mask,h):
    paint[mask]=rgb(h)
def ellipse(x,y,w,h,rot=0):
    a=angle-x;b=z-y
    c=math.cos(rot);s=math.sin(rot)
    return ((a*c+b*s)/w)**2+((b*c-a*s)/h)**2<1
color(z<5,'B4AFD9')
# Cloud bib and small white toes.
for x,w,h in [(-.59,.32,.24),(-.3,.38,.29),(0,.36,.33),(.31,.35,.29),(.6,.30,.23)]:
    color(ellipse(x,-.42,w,h),'FFFAF4')
color(z<-.83,'FFF9EF')
# Ear interiors, tapered to match the tips.
for side in (-1,1):
    a=side*angle
    height=(z-.48)/.32
    color((height>0)&(height<1)&(abs(a-(.94+.18*height))<.22*np.maximum(0,1-height)**.72),'F3A9B6')
# A continuous scarf wrapped around the back, with a rounded hanging end.
belt=-.175+.067*(1-np.cos(angle))
color(abs(z-belt)<.104,ink);color(abs(z-belt)<.093,'B6DCAC')
tip=((np.abs((angle+.73)/.16)**4+np.abs((z+.30)/.215)**4)<1)
color(tip,ink);color(((np.abs((angle+.73)/.145)**4+np.abs((z+.30)/.203)**4)<1),'ACD3A1')
for side in (-1,1):
    a=side*angle
    eye=.245+.018*(a-.38)
    color(ellipse(side*.395,.205,.178,.102)&(z<eye),'FFFDF7')
    color(ellipse(side*.395,.221,.136,.093)&(z<eye),ink)
    color(ellipse(side*.395-.047,.223,.030,.022),'FFF9E9')
    color((abs(a-.395)<.178)&(abs(z-eye)<.009),ink)
    color(ellipse(side*.68,.095,.078,.027),'EBB5C3')
    for dy,tilt in ((.107,.035),(.046,-.07)):
        color((a>.71)&(a<.93)&(abs(z-dy-(a-.82)*tilt)<.007),ink)
color(ellipse(0,.23,.074,.039),ink);color(ellipse(0,.233,.056,.026),'F7A9B4')
for side in (-1,1):
    a=angle*side
    color((a>=0)&(a<.068)&(abs(z-(.177+.015*(a/.068)**2))<.004),ink)
atlas=bpy.data.images.new('สีโมจิ · ใบหน้าเดียวรอบตัว',width=size,height=size,alpha=True)
rgba=np.ones((size,size,4),dtype=np.float32)
rgba[:,:,:3]=np.where(paint<=.04045,paint/12.92,((paint+.055)/1.055)**2.4)
atlas.colorspace_settings.name='Non-Color'
atlas.pixels.foreach_set(rgba.ravel());atlas.pack()
def toon(name,image=None):
    m=bpy.data.materials.new(name);m.use_nodes=True
    tree=m.node_tree;tree.nodes.clear()
    node=tree.nodes.new
    base=node('ShaderNodeTexImage') if image else node('ShaderNodeRGB')
    if image: base.image=image
    else: base.outputs[0].default_value=(.456,.429,.694,1)
    diff=node('ShaderNodeBsdfDiffuse');shade=node('ShaderNodeShaderToRGB');ramp=node('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color=(.66,.64,.73,1)
    ramp.color_ramp.elements[1].position=.76
    ramp.color_ramp.interpolation='EASE'
    mul=node('ShaderNodeMixRGB');mul.blend_type='MULTIPLY';mul.inputs[0].default_value=1
    em=node('ShaderNodeEmission');output=node('ShaderNodeOutputMaterial')
    for a,b in [(diff.outputs[0],shade.inputs[0]),(shade.outputs[0],ramp.inputs[0]),(base.outputs[0],mul.inputs[1]),(ramp.outputs[0],mul.inputs[2]),(mul.outputs[0],em.inputs[0]),(em.outputs[0],output.inputs[0])]:tree.links.new(a,b)
    geom=node('ShaderNodeNewGeometry'); dot=node('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT'
    tree.links.new(geom.outputs['Normal'],dot.inputs[0]);tree.links.new(geom.outputs['Incoming'],dot.inputs[1])
    absolute=node('ShaderNodeMath');absolute.operation='ABSOLUTE';tree.links.new(dot.outputs['Value'],absolute.inputs[0])
    contour=node('ShaderNodeValToRGB');r=contour.color_ramp
    r.elements[0].color=(.21,.145,.20,1);r.elements[1].position=.82;r.elements[1].color=(1,1,1,1)
    for pos,col in ((.075,(.32,.24,.32,1)),(.12,(.66,.62,.74,1)),(.4,(.84,.81,.9,1))):
        r.elements.new(pos).color=col
    tree.links.new(absolute.outputs[0],contour.inputs[0]);tree.links.new(contour.outputs[0],mul.inputs[2])
    return m
# กะพริบโดยวาดเส้นตาบนผิวเดิม
for sign in (-1,1):
    a=sign*angle
    color((abs(a-.395)<.19)&(z>.094)&(z<.31),'B4AFD9')
    color((abs(a-.395)<.158)&(abs(z-(.195+.021*((a-.395)/.158)**2))<.009),ink)
blink=atlas.copy();blink.name='โมจิ · หลับตา'
rgba[:,:,:3]=np.where(paint<=.04045,paint/12.92,((paint+.055)/1.055)**2.4)
blink.pixels.foreach_set(rgba.ravel());blink.pack()
mat=toon('ผิวโมจิ',atlas)
tree=mat.node_tree
tex=next(n for n in tree.nodes if n.type=='TEX_IMAGE')
target=tex.outputs[0].links[0].to_socket
closed=tree.nodes.new('ShaderNodeTexImage');closed.image=blink
swap=tree.nodes.new('ShaderNodeMixRGB');swap.label='กะพริบตา'
tree.links.new(tex.outputs[0],swap.inputs[1]);tree.links.new(closed.outputs[0],swap.inputs[2]);tree.links.new(swap.outputs[0],target)
for f,value in [(1,0),(19,0),(21,1),(23,0),(58,0),(61,1),(64,0),(96,0),(98,1),(100,0)]:
    swap.inputs[0].default_value=value;swap.inputs[0].keyframe_insert('default_value',frame=f)
tail=toon('หางลาเวนเดอร์');white=tail.copy();white.name='ปลายหางครีม'
next(n for n in white.node_tree.nodes if n.type=='RGB').outputs[0].default_value=(.99,.95,.90,1)
mesh.materials.clear()
for m in (mat,tail,white):mesh.materials.append(m)
uv=mesh.uv_layers.new(name='สีรอบตัว')
uv.active_render=True
for p in mesh.polygons:
    p.use_smooth=True
    x,y,height=p.center
    p.material_index=(2 if height>.64+.03*math.cos(x*17) else 1) if y>.47 and height>-.10 else 0
    vals=[]
    for i in p.loop_indices:
        co=mesh.vertices[mesh.loops[i].vertex_index].co
        vals.append((math.atan2(co.x,-co.y-.05)/math.tau+.5,(co.z-bounds[2][0])/(bounds[2][1]-bounds[2][0])))
    seam=max(x for x,y in vals)-min(x for x,y in vals)>.5
    for i,(x,y) in zip(p.loop_indices,vals):uv.data[i].uv=(x+(seam and x<.5),y)
scene.render.engine='BLENDER_EEVEE'
scene.eevee.taa_render_samples=12
scene.view_settings.view_transform='Standard'
scene.render.resolution_x=800;scene.render.resolution_y=600;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
cam=scene.camera;cam.data.ortho_scale=3.35
def aim(deg):
    t=math.radians(deg);cam.location=(5*math.sin(t),-5*math.cos(t),.58)
    cam.rotation_euler=(Vector((0,0,-.02))-cam.location).to_track_quat('-Z','Y').to_euler()
for f,deg in [(1,0),(28,64),(51,20),(76,-25),(100,5)]:
    aim(deg);cam.keyframe_insert(data_path='location',frame=f);cam.keyframe_insert(data_path='rotation_euler',frame=f)
# คีย์หลักสำหรับก้าว ย่อ ส่งตัว ค้าง และลงน้ำหนัก
for f,stride,up,reach,lean,ear,tail_swing in [
 (1,-1,0,0,0,0,-5),(7,0,.02,0,0,-3,5),(13,1,0,0,0,2,12),
 (19,0,.02,0,0,0,4),(25,-1,0,0,0,-2,-9),(32,0,0,0,0,0,0),
 (38,0,-.065,0,10,-11,-9),(48,0,.065,.32,-44,8,11),(53,0,.045,.40,-37,0,18),
 (60,0,.035,1,-33,-7,6),(65,0,.03,.84,-32,5,-7),(70,0,.033,1,-32,-4,-12),
 (75,0,.03,.9,-31,1,-7),(81,0,.026,.45,-28,3,2),(87,0,-.04,0,5,-8,11),
 (94,0,.008,0,-2,3,4),(100,0,0,0,0,0,-2)]:
    for bone in rig.pose.bones:
        name=bone.name
        bone.rotation_mode='XYZ';bone.rotation_euler=(0,0,0);bone.location=(0,0,0)
        if name=='root':bone.location.y=up
        if name=='สะโพก':bone.rotation_euler.x=math.radians(lean)
        if name=='คอ':bone.rotation_euler.x=math.radians(-lean*.30)
        if name=='หัว':bone.rotation_euler=(math.radians(-lean*.30+reach*9),math.radians(reach*12),stride*.06)
        if name.startswith('ต้นขา'):
            bone.rotation_euler.x=.42*stride*(1 if ('หน้า' in name)==name.endswith('L') else -1)
            if 'หลัง' in name: bone.rotation_euler.x-=math.radians(lean*.78)
        if name=='ต้นขาหน้า.L':bone.rotation_euler.x-=1.10*reach
        if name=='ปลายขาหน้า.L':bone.rotation_euler.x+=.55*reach
        if name.startswith('หู'):bone.rotation_euler.y=math.radians(ear*(1 if name.endswith('L') else -.7))
        if name.startswith('หาง'):bone.rotation_euler.y=math.radians(tail_swing*.54)
        delay=int(name[-1])*1.4 if name.startswith('หาง') else (2 if name.startswith('หู') else 0)
        when=min(100,f+delay) if f>1 else 1
        bone.keyframe_insert(data_path='rotation_euler',frame=when)
        if name=='root':bone.keyframe_insert(data_path='location',frame=f)
for f,label in [(1,'เดิน'),(38,'ย่อ'),(48,'ส่งตัว'),(60,'ยกเท้า'),(70,'เลียซ้ำ'),(87,'ลงน้ำหนัก')]:
    scene.timeline_markers.new(label,frame=f)
scene.frame_end=100;scene.frame_set(12);scene.render.fps=24;scene.render.filepath='//frames/f'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(out/'mochi-toon.blend'))
scene.render.filepath=str(out/'portrait.png');bpy.ops.render.render(write_still=True)
