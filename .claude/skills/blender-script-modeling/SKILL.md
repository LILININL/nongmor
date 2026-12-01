---
name: blender-script-modeling
description: Use when editing a bpy Blender model script (build_cat.py).
category: blender-modeling
---

# Blender script modeling

Keep the model in a re-runnable bpy script, and verify every change with a rendered still you actually look at, not by reasoning about coordinates.

## Rules

- `bpy.ops.object.transform_apply(scale=True)` also bakes location and rotation. On a primitive that is already positioned, that moves the part and can cut it in the wrong place. Use `transform_apply(location=False, rotation=False, scale=True)`.
- Place face parts (eyes, nose, whiskers) on the real surface by ray-casting from outside with `body.ray_cast`. Ellipsoid formulas are wrong after a metaball or boolean join, because the joined surface bulges past the formula. Offset a little along the normal to avoid z-fighting.
- Rig with ARMATURE_AUTO parenting for the body. Attach small parts (eyes, ears, scarf) to the bone of the region they sit on, so they follow the pose.
- Keep a `POSES` dict of bone rotations. Render each pose to a still, then join the stills into one contact sheet.
- When a part looks sunk or missing, probe its world-space bounding box before changing offsets. Details: `references/bpy-probes.md`.
- Loop: run `Blender -b -P build_cat.py -- out_dir`, build the sheet with ffmpeg `hstack`/`vstack`, then Read the JPG and judge it.

## Pitfalls

- A "fix" that is not re-rendered is unverified. Always render after each edit.
- Offsets tuned blind pile up. Measure first, then change one value.
