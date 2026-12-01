# bpy probes and sheet commands (from the mochi cat session)

Probe world-space bounds of a part to see if it is sunk into the body:

```python
import bpy
from mathutils import Vector
b = bpy.data.objects["โมจิ · ตัว"]
print("DBG body ray", b.ray_cast(Vector((0.4, -6, 1.68)), Vector((0, 1, 0)))[:2])
o = bpy.data.objects["ตาขาว.L"]
ws = [o.matrix_world @ Vector(c) for c in o.bound_box]
print("DBG bbox y", min(w.y for w in ws), max(w.y for w in ws))
```

Run headless: `/Applications/Blender.app/Contents/MacOS/Blender -b out/mochi_cat.blend -P probe.py 2>&1 | grep DBG`

Contact sheet of stills:

```
ffmpeg -v error -y -i a.png -i b.png -i c.png -filter_complex "[0]scale=400:400[a];[1]scale=400:400[b];[2]scale=400:400[c];[a][b][c]hstack=3" sheet.jpg
```
