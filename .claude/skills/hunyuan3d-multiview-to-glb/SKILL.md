---
name: hunyuan3d-multiview-to-glb
description: Use when Hunyuan3D makes a 3D GLB from cartoon views.
category: 3d-modeling
---

# Hunyuan3D multiview: only feed views that agree

Multiview image-to-3D fuses every view into one shape. Views that disagree on geometry (tail side, head shape, accessory position) produce slabs and duplicate parts, and rerunning the same views will not fix it.

- Feed front, left and back (the Hunyuan example uses these three). Add the right view only if it matches the others.
- Each view must match the front on every asymmetric detail. If not, regenerate the views through Codex with each detail named per side, not by tweaking the mesh.
- Judge the result from side and back renders, not the front. A good front can hide a broken side.
- Mac runtime is long (about 8-11 minutes per run). Run it in the background and report only after the GLB and multi-angle render exist.
- Ask the user before paying for a third-party 3D service (Meshy, Tripo); give the price and the free-tier commercial-use limit first.
