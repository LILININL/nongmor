"""ภาพหลายมุม (front/left/back/right.png พื้นโปร่ง) -> โมเดล 3D ด้วย Hunyuan3D-2mv บน Mac (MPS)
ใช้ venv และน้ำหนักของ ~/hunyuan3d-2.1-mac (โค้ด Hunyuan3D-2 อยู่ ~/hunyuan3d-2.1-mac/Hunyuan3D-2)
รัน: ~/hunyuan3d-2.1-mac/venv/bin/python hunyuan_mv.py views_dir out.glb [octree] [steps] [seed]
"""
import os
import sys
import time
from pathlib import Path

HY = Path.home() / "hunyuan3d-2.1-mac"
views, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
octree, steps, seed = (int(x) for x in (sys.argv[3:] + ["256", "30", "12345"][len(sys.argv[3:]):]))
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")  # op ที่ MPS ยังไม่มี ให้ไปทำบน CPU แทนการล้ม
os.environ["HY3DGEN_MODELS"] = str(HY / "weights")  # โหลดจาก weights/Hunyuan3D-2mv ในเครื่อง ไม่โหลดซ้ำ
sys.path.insert(0, str(HY / "Hunyuan3D-2"))

import torch  # noqa: E402
from PIL import Image  # noqa: E402
from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline  # noqa: E402

images = {k: Image.open(views / f"{k}.png").convert("RGBA") for k in ("front", "left", "back", "right") if (views / f"{k}.png").exists()}
print("views", list(images), flush=True)
t = time.time()
pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained("Hunyuan3D-2mv", subfolder="hunyuan3d-dit-v2-mv", variant="fp16",
                                                        use_safetensors=True, device="mps", dtype=torch.float16)
print(f"loaded {time.time() - t:.0f}s", flush=True)
with torch.inference_mode():
    mesh = pipe(image=images, num_inference_steps=steps, octree_resolution=octree, num_chunks=8000,
                generator=torch.Generator("cpu").manual_seed(seed), output_type="trimesh")[0]
mesh.export(dst)
print(f"OK {dst} faces={len(mesh.faces)} {time.time() - t:.0f}s")
