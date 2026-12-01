"""FastMetal-5B (Wan2.2 TI2V-5B ย่อ 3 สเต็ป) บน Mac แบบใส่ภาพเฟรมต้น เพื่อคุมหน้าตาโมจิ (สคริปต์ต้นฉบับรับแค่ข้อความ)
วิธี: เข้ารหัสภาพด้วย VAE ของ Wan2.2 -> ล็อก latent เฟรมแรกเป็นภาพนั้น และให้ timestep ของโทเคนเฟรมแรก = 0 ทุกสเต็ป
(แบบเดียวกับ TI2V ของ Wan2.2 ต้นฉบับ) ส่วนอื่นใช้สคริปต์ของ FastVideo ทั้งหมด

รัน (ด้วย python ของ ~/FastVideo/.venv):
  ~/FastVideo/.venv/bin/python fastmetal_i2v.py --image start.png --prompt "..." --output-path out.mp4 [ตัวเลือกอื่นของ mlx_wan22_generate.py]
shortcut: โมเดลย่อฝึกจากข้อมูลแบบข้อความล้วน การล็อกเฟรมแรกอาจคุมได้ไม่ครบทุกคลิป ถ้าไม่พอค่อยเปลี่ยนไป Wan2.2 TI2V-5B เต็ม
"""
import json
import runpy
import sys
from pathlib import Path

import numpy as np

FV = Path.home() / "FastVideo"
SCRIPT = FV / "examples/inference/basic/mlx_wan22_generate.py"
MODEL = FV / "FastMetal-5B-QAD"


def take(flag):
    """ดึงตัวเลือกของเราออกจาก argv ก่อนส่งที่เหลือให้สคริปต์ต้นฉบับ"""
    if flag not in sys.argv:
        return None
    i = sys.argv.index(flag)
    value = sys.argv[i + 1]
    del sys.argv[i:i + 2]
    return value


def image_latent(path, frames_hw, vae_dir):
    """ภาพ -> latent เฟรมแรกที่ normalize แล้ว (1, 48, 1, h, w) ขนาดตรงกับ latent ของวิดีโอ"""
    import torch
    from diffusers import AutoencoderKLWan
    from PIL import Image
    lat_h, lat_w = frames_hw
    img = Image.open(path).convert("RGB").resize((lat_w * 16, lat_h * 16), Image.LANCZOS)
    x = torch.from_numpy(np.asarray(img, dtype=np.float32) / 127.5 - 1).permute(2, 0, 1)[None, :, None]  # B C T H W
    vae = AutoencoderKLWan.from_pretrained(vae_dir, torch_dtype=torch.float32).eval()
    with torch.no_grad():
        z = vae.encode(x).latent_dist.mode()
    cfg = json.loads((Path(vae_dir) / "config.json").read_text())
    mean = torch.tensor(cfg["latents_mean"]).view(1, -1, 1, 1, 1)
    std = torch.tensor(cfg["latents_std"]).view(1, -1, 1, 1, 1)
    return ((z - mean) / std).numpy().astype(np.float32)


def color_match(video, ref_image):
    """ปรับสีทั้งคลิปให้ค่าเฉลี่ย/ความกระจายของแต่ละช่องสี (YCbCr; LAB ของ Pillow แปลงจาก RGB ตรงๆ ผิด ได้แมวสีฟ้า) ตรงกับภาพเฟรมต้น ใช้ค่าชุดเดียวทั้งคลิป ไม่กะพริบ
    (โมเดลล็อกได้แค่เฟรมแรก เฟรมที่เหลือสีสดกว่าลายของเรา)"""
    import subprocess
    from PIL import Image
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                            "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout.strip().split(",")
    w, h, fps = int(probe[0]), int(probe[1]), probe[2]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    lab = lambda a: np.asarray(Image.fromarray(a).convert("YCbCr"), np.float32)
    ref = lab(np.asarray(Image.open(ref_image).convert("RGB").resize((w, h))))
    sample = np.stack([lab(f) for f in frames[:: max(1, len(frames) // 12)]])
    gain = ref.std((0, 1)) / np.maximum(sample.std((0, 1, 2)), 1e-3)
    shift = ref.mean((0, 1)) - sample.mean((0, 1, 2)) * gain
    out = bytearray()
    for f in frames:
        x = np.clip(lab(f) * gain + shift, 0, 255).astype(np.uint8)
        out += np.asarray(Image.frombytes("YCbCr", (w, h), x.tobytes()).convert("RGB")).tobytes()
    tmp = Path(video).with_suffix(".match.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", fps, "-i", "-",
                    "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(tmp)], input=bytes(out), check=True)
    tmp.replace(video)


def main():
    if take("--color-match-only"):  # แก้สีคลิปที่ทำไว้แล้ว: --color-match-only 1 --image ภาพ --output-path คลิป
        return color_match(take("--output-path"), take("--image"))
    image = take("--image")
    if not image:
        sys.exit("ต้องใส่ --image ภาพเฟรมต้น")
    out_path = sys.argv[sys.argv.index("--output-path") + 1] if "--output-path" in sys.argv else None
    vae_dir = take("--vae-dir") or str(MODEL / "vae")
    sys.path.insert(0, str(FV))
    import mlx.core as mx
    import fastvideo.mlx_runtime.wan22_sample as ws

    def sample_i2v(model, ehs, noise_latents, freqs_cis, *, dmd_denoising_steps=None, flow_shift=5.0,
                   warp_denoising_step=True, seed=0):
        # เหมือน ws.sample_wan22_dmd ทุกอย่าง ยกเว้นเฟรมแรกถูกล็อกเป็นภาพ (timestep 0 = "สะอาดแล้ว")
        schedule, timesteps = ws.build_wan22_dmd_schedule(dmd_denoising_steps, flow_shift=flow_shift,
                                                          warp_denoising_step=warp_denoising_step)
        rng = np.random.default_rng(seed)
        batch, _c, frames, height, width = noise_latents.shape
        pt, ph, pw = model.patch_size
        z0 = mx.array(image_latent(image, (height, width), vae_dir))
        first = (height // ph) * (width // pw) if pt == 1 else 0
        tokens = (frames // pt) * (height // ph) * (width // pw)
        lock = lambda lat: mx.concatenate([z0.astype(lat.dtype), lat[:, :, 1:]], axis=2)
        # ลองแล้ว (2026-12-01): ให้ทุกเฟรมเริ่มจากภาพผสมสัญญาณรบกวน (เริ่มสเต็ปต่ำกว่า 1000) = จุดขาวลอยเต็มจอ
        # โมเดลย่อ 3 สเต็ปลบสัญญาณรบกวนกลางทางไม่หมด จึงเริ่มจากสัญญาณรบกวนล้วน แล้วไปแก้สีทีหลังด้วย color_match
        latents = lock(noise_latents)
        last = len(timesteps) - 1
        for i, t in enumerate(timesteps):
            ts = mx.concatenate([mx.zeros((batch, first)), mx.full((batch, tokens - first), float(t))], axis=1).astype(mx.float32)
            pred = model(latents.astype(mx.float16), ehs, ts, freqs_cis)
            ni, pn = latents.astype(mx.float32), pred.astype(mx.float32)
            if i < last:
                renoise = mx.array(rng.standard_normal(tuple(latents.shape)).astype(np.float32))
                latents = ws.dmd_step(latents=ni, noise_input_latent=ni, pred_noise=pn, schedule=schedule, timestep=float(t),
                                      next_timestep=float(timesteps[i + 1]), noise=renoise).astype(latents.dtype)
            else:
                latents = ws.pred_noise_to_pred_video(pn, ni, schedule.sigma_for(float(t))).astype(latents.dtype)
            latents = lock(latents)
            mx.eval(latents)
        return latents

    ws.sample_wan22_dmd = sample_i2v  # สคริปต์ต้นฉบับ import ฟังก์ชันนี้ตอนเรียก main() จึงได้ตัวที่แก้แล้ว
    sys.argv[0] = str(SCRIPT)
    runpy.run_path(str(SCRIPT), run_name="__main__")
    if out_path:
        color_match(out_path, image)


if __name__ == "__main__":
    main()
