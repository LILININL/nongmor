# งานต่อบน Mac: ลอง Wan 2.2 แล้วเทียบเวลากับ Windows

ผู้ใช้สั่ง (2026-11-08): ลองสร้างวิดีโอซีรีส์ "หมอหลวงทะลุมิติ" ด้วย Wan 2.2 บน Mac (M4 Pro แรม 24 GB) แล้วเทียบกับเครื่อง Windows
ทุกข้อความที่ผู้ใช้เห็นต้องเป็นภาษาไทย (ดู CLAUDE.md)

## ผลบน Windows (ไว้เทียบ)
- RTX 5050 Laptop 8 GB, แรม 15 GB, ComfyUI + torch cu128
- ช็อต 5 วิ (480×848, 16fps, 81 เฟรม) ใช้ **~9 นาที/ช็อต** (ช็อตทดสอบด้านล่าง = 571 วินาที, ~90 วิ/สเต็ป)
- ภาพตัวอย่างจาก Windows: `หมอหลวงทะลุมิติ/ep02/mac-test/windows-part01-sheet.jpg` (5 เฟรมจาก 0.5–4.8 วิ)

## ขั้นที่ 1: ติดตั้ง ComfyUI ที่ ~/ComfyUI (ทำครั้งเดียว)
```bash
cd ~ && git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git
cd ~/ComfyUI/custom_nodes && git clone --depth 1 https://github.com/city96/ComfyUI-GGUF
cd ~/ComfyUI && uv venv -p 3.12 .venv
uv pip install -p .venv torch torchvision torchaudio      # Mac ใช้ตัวปกติ (MPS) ห้ามใส่ --index-url cu128 แบบ Windows
uv pip install -p .venv -r requirements.txt -r custom_nodes/ComfyUI-GGUF/requirements.txt
.venv/bin/python -c "import torch; print(torch.backends.mps.is_available())"   # ต้องได้ True
```
ถ้าติดตั้งที่อื่นให้ตั้ง `COMFY_DIR=/ที่อยู่/ComfyUI` (`series/wan_shot.py` อ่านค่านี้)

## ขั้นที่ 2: โหลดโมเดล (~24 GB ชุดเดียวกับ Windows)
```bash
cd ~/ComfyUI/models
HF=https://huggingface.co
curl -L -C - -o diffusion_models/Wan2.2-I2V-A14B-HighNoise-Q4_K_S.gguf $HF/QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/HighNoise/Wan2.2-I2V-A14B-HighNoise-Q4_K_S.gguf
curl -L -C - -o diffusion_models/Wan2.2-I2V-A14B-LowNoise-Q4_K_S.gguf $HF/QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/LowNoise/Wan2.2-I2V-A14B-LowNoise-Q4_K_S.gguf
curl -L -C - -o text_encoders/umt5-xxl-encoder-Q4_K_M.gguf $HF/city96/umt5-xxl-encoder-gguf/resolve/main/umt5-xxl-encoder-Q4_K_M.gguf
curl -L -C - -o loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors $HF/Comfy-Org/Wan-2.2/resolve/main/split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors
curl -L -C - -o loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors $HF/Comfy-Org/Wan-2.2/resolve/main/split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors
curl -L -C - -o vae/wan_2.1_vae.safetensors $HF/Comfy-Org/Wan-2.2/resolve/main/split_files/vae/wan_2.1_vae.safetensors
```
ขนาดที่ควรได้: gguf ตัวใหญ่ 8.75 GB ×2, ตัวอ่านข้อความ 3.66 GB, lora 1.23 GB ×2 — โหลดนาน ให้รันเบื้องหลัง

## ขั้นที่ 3: เปิด ComfyUI (ในแท็บ Terminal ให้ผู้ใช้เห็น ค้างไว้ตลอด)
```bash
cd ~/ComfyUI && caffeinate -i .venv/bin/python main.py --listen 127.0.0.1 --port 8188
```
- **ห้ามใส่ `--lowvram` / `--disable-smart-memory`** (บน Windows ทำให้ช้าลง 35%)
- ถ้าวิดีโอออกมาเป็นสีโมเสก/ภาพเพี้ยน ให้ปิดแล้วเปิดใหม่โดยเติม `--force-fp16`
- ปิด Chrome และแอปหนักอื่นก่อน (แรม 24 GB ตึง) ห้ามรัน `app.py` ระหว่างทดสอบ

## ขั้นที่ 4: ทดสอบ 1 ช็อต — ช็อตเดียวกับ Windows (ตอน 2 ช็อต 1, seed 2001)
```bash
cd <โฟลเดอร์โปรเจกต์>/series
uv run --no-project python -c "
import json, wan_shot, wan_episode as w
cfg = json.loads((w.SERIES / 'wan-ตอน02-03.json').read_text(encoding='utf-8'))
s = cfg['2'][0]
wan_shot.run(str(w.SERIES / s['img']), w.full_prompt(cfg, s['prompt']), str(w.SERIES / 'ep02/mac-test/mac-part01.mp4'), 5, seed=2001)
"
```
- รันเบื้องหลัง แล้วดูเวลาต่อสเต็ป (`s/it`) ในแท็บ ComfyUI ระหว่างรอ ถ้าสเต็ปแรกเกิน ~15 นาที (เท่ากับทั้งช็อตใช้ >1 ชม.) ให้แจ้งผู้ใช้ก่อนว่าจะรอต่อไหม
- เสร็จแล้วสคริปต์พิมพ์ "เสร็จใน N วินาที"

## ขั้นที่ 5: เทียบและรายงานผู้ใช้ (ภาษาไทย)
1. ทำภาพ 5 เฟรมจากคลิป Mac แบบเดียวกับของ Windows แล้ววางคู่กันดูด้วยตา (หน้าตรงไหม ภาพพังไหม สีเพี้ยนไหม)
   ```bash
   cd หมอหลวงทะลุมิติ/ep02/mac-test
   for i in 1 2 3 4 5; do t=$(echo "0.5 1.5 2.5 3.5 4.8" | cut -d' ' -f$i); ffmpeg -v error -y -ss $t -i mac-part01.mp4 -frames:v 1 -vf scale=240:-1 s$i.png; done
   ffmpeg -v error -y -i s%d.png -vf tile=5x1 -frames:v 1 mac-part01-sheet.jpg && rm s?.png
   ```
2. รายงาน: เวลา Mac เทียบ 571 วินาทีของ Windows, เวลาต่อสเต็ป, แรมที่ใช้/เครื่องอืดไหม, คุณภาพภาพ
3. คิดให้ผู้ใช้ว่าตอนละ 12 ช็อตจะใช้กี่ชั่วโมงบน Mac และสรุปว่าควรใช้เครื่องไหนทำซีรีส์ต่อ
4. เขียนผลลงตาราง "ผลบน Mac" ด้านล่าง แล้ว commit (`mac-part01.mp4` ไม่ขึ้น git เพราะ .gitignore ไม่เอา mp4 ส่วนภาพ jpg ขึ้นได้)

## ผลบน Mac
| วันที่ | เครื่อง | เวลา/ช็อต | วิ/สเต็ป | คุณภาพ | หมายเหตุ |
|---|---|---|---|---|---|
| (ยังไม่ได้ทดสอบ) | M4 Pro 24 GB | | | | |

## ถ้าจะทำทั้งตอนบน Mac
`uv run --no-project python wan_episode.py <เลขตอน>` (ช็อตที่มีไฟล์แล้วข้าม) → `uv run series/make_episode.py cut <ตอน> "<ชื่อ> (nongmor-series-epNN)"` จากโฟลเดอร์โปรเจกต์
ภาพตั้งต้นบางช็อตดึงจากวิดีโอ `ep00/video`, `ep01/video` ซึ่งไม่อยู่ใน git — บน Mac ต้องก๊อปโฟลเดอร์ video มาจาก Windows ก่อน (ช็อตทดสอบด้านบนใช้ jpg ไม่ต้องก๊อป)
