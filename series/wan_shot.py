"""สร้างวิดีโอ 1 ช็อตจากภาพตั้งต้นด้วย Wan 2.2 I2V (GGUF Q4 + LightX2V 4 สเต็ป) ผ่าน ComfyUI ในเครื่อง

ต้องเปิด ComfyUI ไว้ก่อนที่ http://127.0.0.1:8188 (C:\\Users\\INFR\\ComfyUI)
ใช้: python series/wan_shot.py <ภาพตั้งต้น> <ไฟล์พรอมต์.txt> <ผลลัพธ์.mp4> [วินาที]
"""
import json, os, shutil, sys, time, urllib.request, uuid
from pathlib import Path

# Windows ติดตั้งไว้ที่ C:\Users\INFR\ComfyUI, Mac ที่ ~/ComfyUI (เปลี่ยนได้ด้วย COMFY_DIR)
COMFY = Path(os.environ.get("COMFY_DIR") or (r"C:\Users\INFR\ComfyUI" if os.name == "nt" else "~/ComfyUI")).expanduser()
URL = "http://127.0.0.1:8188"
FPS = 16
NEG = ("static, frozen, still image, blurry, low quality, jpeg artifacts, deformed face, face morphing, "
       "changing identity, extra fingers, merged fingers, deformed hands, extra limbs, subtitles, text, watermark")


def workflow(image, prompt, seconds, seed=42, w=480, h=848, end=None):
    """end = ชื่อภาพจบ (ไม่ใส่ = ภาพต้นอย่างเดียว) ใช้บังคับให้ช็อตจบตรงท่าที่บทต้องการ"""
    length = FPS * seconds + 1  # Wan ต้องการ 4n+1 เฟรม; 16*s+1 เข้าเงื่อนไขเสมอ
    g = {
        "1": ("UnetLoaderGGUF", {"unet_name": "Wan2.2-I2V-A14B-HighNoise-Q4_K_S.gguf"}),
        "2": ("UnetLoaderGGUF", {"unet_name": "Wan2.2-I2V-A14B-LowNoise-Q4_K_S.gguf"}),
        "3": ("LoraLoaderModelOnly", {"model": ["1", 0], "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", "strength_model": 1.0}),
        "4": ("LoraLoaderModelOnly", {"model": ["2", 0], "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", "strength_model": 1.0}),
        "5": ("ModelSamplingSD3", {"model": ["3", 0], "shift": 5.0}),
        "6": ("ModelSamplingSD3", {"model": ["4", 0], "shift": 5.0}),
        "7": ("CLIPLoaderGGUF", {"clip_name": "umt5-xxl-encoder-Q4_K_M.gguf", "type": "wan"}),
        "8": ("CLIPTextEncode", {"clip": ["7", 0], "text": prompt}),
        "9": ("CLIPTextEncode", {"clip": ["7", 0], "text": NEG}),
        "10": ("VAELoader", {"vae_name": "wan_2.1_vae.safetensors"}),
        "11": ("LoadImage", {"image": image}),
        "12": ("WanImageToVideo", {"positive": ["8", 0], "negative": ["9", 0], "vae": ["10", 0], "start_image": ["11", 0],
                                   "width": w, "height": h, "length": length, "batch_size": 1}),
        "13": ("KSamplerAdvanced", {"model": ["5", 0], "positive": ["12", 0], "negative": ["12", 1], "latent_image": ["12", 2],
                                    "add_noise": "enable", "noise_seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler",
                                    "scheduler": "simple", "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "enable"}),
        "14": ("KSamplerAdvanced", {"model": ["6", 0], "positive": ["12", 0], "negative": ["12", 1], "latent_image": ["13", 0],
                                    "add_noise": "disable", "noise_seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler",
                                    "scheduler": "simple", "start_at_step": 2, "end_at_step": 4, "return_with_leftover_noise": "disable"}),
        "15": ("VAEDecode", {"samples": ["14", 0], "vae": ["10", 0]}),
        "16": ("CreateVideo", {"images": ["15", 0], "fps": FPS}),
        "17": ("SaveVideo", {"video": ["16", 0], "filename_prefix": "wan_shot", "format": "mp4", "codec": "h264"}),
    }
    if end:
        g["18"] = ("LoadImage", {"image": end})
        g["12"] = ("WanFirstLastFrameToVideo", {**g["12"][1], "end_image": ["18", 0]})
    return {k: {"class_type": c, "inputs": i} for k, (c, i) in g.items()}


def call(path, data=None):
    req = urllib.request.Request(URL + path, json.dumps(data).encode() if data else None, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def run(image, prompt, out, seconds=5, seed=42, tries=2, *, width=480, height=848, end=None):
    name = f"wan_{uuid.uuid4().hex[:8]}{Path(image).suffix}"
    shutil.copy(image, COMFY / "input" / name)
    end_name = None
    if end:
        end_name = f"wan_{uuid.uuid4().hex[:8]}{Path(end).suffix}"
        shutil.copy(end, COMFY / "input" / end_name)
    t0 = time.time()
    for attempt in range(tries):  # เคยโดนหยุดกลางทางเองครั้งหนึ่ง (ไม่รู้สาเหตุ) ส่งใหม่ 1 รอบ
        pid = call("/prompt", {"prompt": workflow(name, prompt, seconds, seed, w=width, h=height, end=end_name)})["prompt_id"]
        while True:
            h = call(f"/history/{pid}").get(pid)
            if h and (h["status"].get("completed") or h["status"].get("status_str") == "error"):
                break
            print(f"\rกำลังสร้าง... {int(time.time() - t0)} วินาที", end="", flush=True)
            time.sleep(5)
        if h["status"].get("completed"):
            break
        print(f"\nComfyUI แจ้งข้อผิดพลาด: {json.dumps(h['status']['messages'], ensure_ascii=False)[-1500:]}")
    else:
        raise RuntimeError("สร้างวิดีโอไม่สำเร็จ")
    v = next(x for o in h["outputs"].values() for k in ("images", "videos", "gifs") for x in o.get(k, []))
    shutil.copy(COMFY / "output" / v.get("subfolder", "") / v["filename"], out)
    took = int(time.time() - t0)
    print(f"\nเสร็จใน {took} วินาที → {out}")
    return took


if __name__ == "__main__":
    w = workflow("x.png", "p", 5)
    assert w["12"]["inputs"]["length"] == 81 and (81 - 1) % 4 == 0
    f = workflow("a.png", "p", 5, end="b.png")
    assert f["12"]["class_type"] == "WanFirstLastFrameToVideo" and f["12"]["inputs"]["end_image"] == ["18", 0]
    if len(sys.argv) >= 4:
        run(sys.argv[1], Path(sys.argv[2]).read_text(encoding="utf-8"), sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 5)
