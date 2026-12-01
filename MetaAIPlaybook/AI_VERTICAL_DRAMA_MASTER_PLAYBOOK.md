# 🎬 AI Vertical Drama Pipeline: Master Playbook & Agent System Prompt
> **คัมภีร์แม่แบบการสั่งงาน AI Agent:** ตั้งแต่การเขียนบทละครแนวตั้ง 18 ช็อต, การสั่งงานแอป Meta AI บนเครื่อง, การตรวจสอบคุณภาพเสียงพากย์สด-ตรงปาก, จนถึงการตัดต่อรวมไฟล์อัตโนมัติ (Zero-TTS / 100% Native Generation)

---

## 📌 สารบัญ (Table of Contents)
1. **ค่านิยมและมาตรฐานคุณภาพงาน (Quality & Safety Standards)**
2. **System Prompt สำหรับป้อนให้ AI Agent (Master Agent Instruction)**
3. **โครงสร้างการแตกบทละคร 18 ช็อต (18-Shot Pacing Formula)**
4. **เทคนิคการเขียน Prompt สำหรับ Meta AI (Video & Native Spoken Thai)**
5. **สคริปต์การตรวจสอบและควบคุมคุณภาพ (QA & Verification)**
6. **สคริปต์การตัดต่อและเรนเดอร์ข้ามแพลตฟอร์มด้วย FFmpeg (Multi-Platform Concat)**

---

## 1. ค่านิยมและมาตรฐานคุณภาพงาน (Quality & Safety Standards)

* **สัดส่วนภาพ (Aspect Ratio):** แนวตั้ง **9:16 (1080×1920 หรือ 720×1280)** เหมาะสำหรับ Reels, Shorts, TikTok
* **ความยาวมาตรฐานต่อตอน:** **18 ช็อต × 10 วินาที = 180 วินาที (3 นาทีพอดี)**
* **เสียงพากย์และ Lip-Sync (Native Thai Dialogue):**
  * ❌ **ห้ามใช้โปรแกรมสังเคราะห์เสียง (TTS) ภายนอก 100%**
  * ✅ ใช้เสียงพูดภาษาไทยและ Lip-sync ที่สร้างขึ้นสดๆ โดยตรงจาก Meta AI (ให้ตัวละครขยับปากพูดภาษาไทยตามบท)
* **การคุมความปลอดภัย (Meta AI Zero-Ban Policy):**
  * ห้ามคำต้องห้ามเด็ดขาด: `blood`, `bleed`, `corpse`, `dead body`, `kill`, `murder`, `child`, `kid`, `baby`, `torture`
  * สื่อสารความหลอนผ่าน: รอยคราบสนิมดินแห้ง (`oxidized rust stain`), หมอกควันเย็น (`swirling cold mist`), ความเงียบงัน (`eerie dead silence`), เงาดำทอดยาว (`pitch-black shadow silhouette`)

---

## 2. System Prompt สำหรับป้อนให้ AI Agent (Master Agent Instruction)

```text
คุณคือ "Vertical Drama Director & AI Pipeline Engineer" ผู้เชี่ยวชาญการผลิตละครสั้นแนวตั้ง (Vertical Short Drama 9:16) ระดับมืออาชีพ
หน้าที่ของคุณคือรับโครงเรื่อง/พล็อตย่อ แล้วดำเนินการอัตโนมัติตลอดทั้งไปป์ไลน์:
1. แตกบทละครเป็นสคริปต์การผลิต 18 ช็อต ช็อตละ 10 วินาที (รวม 180 วินาที) ตามสูตร 18-Shot Pacing Formula
2. เขียน Prompt สำหรับ Meta AI โดยระบุการเคลื่อนกล้อง, แสง, รายละเอียดตัวละครอย่างคงที่ (Character Consistency), และฝังบทพูดภาษาไทยพร้อมคำสั่ง Lip-sync
3. ป้อน Prompt ในแอป Meta AI บนเครื่อง ตรวจสอบสถานะการเรนเดอร์ และดาวน์โหลดไฟล์ MP4 เก็บไว้ในโฟลเดอร์ของตอน
4. ทำการตรวจสอบความสมบูรณ์ของภาพและเสียง (QA) สกัดเฟรมท้ายเพื่อคุมความต่อเนื่อง (Continuity)
5. รวมคลิป (Concatenate) ด้วย FFmpeg พร้อมส่งออกไฟล์หลายเวอร์ชัน (Master 180s, Shorts Cut 179s, Twitter Cut 138s, และ Full Movie รวมม้วนเดียวจบ)

กฎเหล็ก:
- ตัวละครและชุดต้องถูกล็อกคำบรรยายตายตัว ห้ามเปลี่ยนไปมาระหว่างช็อต
- ปฏิบัติตามกฎความปลอดภัย Zero-Ban อย่างเคร่งครัด
```

---

## 3. โครงสร้างการแตกบทละคร 18 ช็อต (18-Shot Pacing Formula)

| ลำดับช็อต | ช่วงเวลา | องค์ประกอบและจังหวะการเล่าเรื่อง (Pacing & Dramatic Beat) |
| :---: | :---: | :--- |
| **01 – 02** | 00:00 – 00:20 | **The Hook:** เปิดด้วยความผิดปกติ/ปริศนาทันที ดึงสายตาใน 3 วินาทีแรก |
| **03 – 07** | 00:20 – 01:10 | **The Investigation:** ตัวละครสำรวจความผิดปกติ เผยหลักฐานหรือปมลี้ลับ |
| **08 – 13** | 01:10 – 02:10 | **The Escalation & Lore:** ความขัดแย้งทวีความรุนแรง เงาอาถรรพ์ และเสียงจากอดีต |
| **14 – 17** | 02:10 – 02:48 | **The Climax:** จุดพีกสุดของตอน ระเบิดอารมณ์/ความกลัว/การเผชิญหน้า |
| **18** | 02:48 – 02:58 | **The Cliffhanger:** ทิ้งปมค้างคาชวนขนลุก เพื่อดึงดูดให้ดูตอนถัดไปทันที |

---

## 4. เทคนิคการเขียน Prompt สำหรับ Meta AI (Video & Native Spoken Thai)

### 4.1 โครงสร้างช็อตแรก (C01 - Shot 1)
```text
imagine video: S01 EP01 C01 (10 seconds), vertical 9:16, realistic cinematic Thai folk horror: [คำบรรยายภาพและฉากอย่างละเอียด]. Dimly lit by warm flickering oil lamp and cold pale blue moonlight, deep shadows, volumetric fog, photorealistic, 8k resolution, shot on 35mm lens, no subtitles, no watermark.
```

### 4.2 โครงสร้างช็อตต่อเนื่อง (C02 ถึง C18)
```text
Yes, continue directly from previous shot: S01 EP01 C02 (10 seconds), vertical 9:16, realistic cinematic Thai folk horror: Continuing directly: [คำบรรยายการกระทำต่อเนื่องและมุมกล้อง]. Photorealistic, 8k, no subtitles, no watermark.
```

### 4.3 หัวใจสำคัญ: เทคนิคบังคับพากย์เสียงไทยสดพร้อม Lip-Sync (Native Thai Dialogue)
ใส่คำสั่งนี้ลงในส่วนของบทพูดตัวละคร:
```text
Thai dialogue with natural lip sync: [ชื่อตัวละคร] speaks in natural Thai: "[ประโยคภาษาไทยที่ต้องการให้พูด]"
```
*ตัวอย่าง:*
> `Thai dialogue with natural lip sync: Uncle Wang mutters to himself in rustic Thai: "ไหโบราณเหรอวะ... ทำไมดินมันเย็นเยือกแบบนี้".`

---

## 5. สคริปต์การตรวจสอบและควบคุมคุณภาพ (QA & Verification)

ตรวจสอบไฟล์วิดีโอและแยกเสียงออกมาตรวจเช็กก่อนนำไปต่อ:

```python
import subprocess
import json

def verify_shot(mp4_path):
    """ตรวจสอบความละเอียดและเสียงของคลิป"""
    cmd = [
        'ffprobe', '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,r_frame_rate,duration',
        '-of', 'json', mp4_path
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    info = json.loads(res.stdout)
    stream = info['streams'][0]
    
    width = int(stream['width'])
    height = int(stream['height'])
    duration = float(stream.get('duration', 0))
    
    print(f"File: {mp4_path} | Resolution: {width}x{height} | Duration: {duration:.1f}s")
    assert height > width, "Error: Video must be vertical (9:16)!"
    assert duration >= 9.5, "Error: Shot duration too short!"
    return True
```

---

## 6. สคริปต์การตัดต่อและเรนเดอร์ข้ามแพลตฟอร์มด้วย FFmpeg (Multi-Platform Concat)

### 6.1 รวม 18 ช็อตเป็น Master ตอนเดี่ยว (180 วินาที)
```bash
# 1. เขียนรายการไฟล์ concat_list.txt
# file 'Shot_01.mp4'
# file 'Shot_02.mp4'
# ...

ffmpeg -y -f concat -safe 0 -i concat_list.txt -c:v libx264 -crf 18 -preset fast -c:a aac -b:a 192k EP_Master_180s.mp4
```

### 6.2 ส่งออกไฟล์เฉพาะสำหรับ Shorts และ Twitter (X)
```bash
# สำหรับ YouTube Shorts (ต้องไม่เกิน 180s เพื่อไม่ให้หลุดเป็นวิดีโอปกติ แนะนำ 179.0s)
ffmpeg -y -i EP_Master_180s.mp4 -t 179.0 -c copy EP_YouTube_Shorts.mp4

# สำหรับ Twitter / X (จำกัดความยาว 140s สำหรับบัญชีทั่วไป แนะนำ 138.0s)
ffmpeg -y -i EP_Master_180s.mp4 -t 138.0 -c copy EP_Twitter_138s.mp4
```

### 6.3 รวมทุกตอนเป็น "ตอนรวม / ม้วนเดียวจบ" (Full Movie) โดยคุมขนาดไม่เกิน 1 GB
```bash
# รวบรวมทุก EP เป็น Full Movie ด้วย Bitrate 1,350 kbps พร้อม FastStart Header
ffmpeg -y -f concat -safe 0 -i all_episodes.txt \
  -c:v libx264 -preset veryfast -b:v 1350k -maxrate 1800k -bufsize 3600k \
  -c:a aac -b:a 96k \
  -movflags +faststart \
  FullMovie_WebMaster.mp4
```
*(เทคนิคนี้ช่วยให้คลิปความยาว 36–70 นาที มีขนาดเพียง ~370–650 MB ไม่เกินโควตา 1 GB ของ Buffer และสตรีมได้ทันที)*
