"""น้องหมอ = เอกลักษณ์ของช่อง: ทุกโหมดทำคลิปแบบนี้ (ผู้ใช้สั่ง 2026-10-30)
บทแบบช่างสงสัย + ท่าน้องหมอทีละประโยค -> เสียง ElevenLabs -> คลิปวาดเส้นบนกระดาษ (โปรเจกต์ doctor-kid/: Node + Chrome วาดทุกเฟรม)
- make_doctor(หัวข้อ)            ให้น้องหมออธิบายหัวข้อ (เว้นว่าง = AI หาเรื่องเอง)
- make_doctor_auto(N, แนวเรื่อง)   AI หาเรื่อง/ข่าวเองทีละคลิป
- make_doctor_story(ข้อความ)      เล่าเรื่องของผู้ใช้ใหม่
- make_doctor_anime(ลิงก์ YouTube) สปอยอนิเมะ ใช้ภาพจากคลิปจริงแปะบนกระดาษ (make_anime(maker=...) หาคลิปเอง)

    uv run nongmor.py "ทำไมแมวชอบกล่อง"
ต้องมีคีย์ ElevenLabs (ขึ้นต้น sk_) ในตัวแปร ELEVENLABS_API_KEY หรือไฟล์ elevenlabs-key.txt ข้าง recap.py
"""
import hashlib, io, json, math, os, random, re, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from recap import (FFMPEG, OUT, SECONDS, TONE_RULES, USER_AGENT, ask_ai, download, duration, finalize, find_free_photo, fit_length,
                   history_titles, no_emoji, random_angle, random_outro, report, run, save_json, speakable, story_key)
import recap
import boardplan
import buffer_publisher
from live_command import stream_command

ROOT = Path(__file__).parent
STUDIO = ROOT / "doctor-kid"
CLIP = STUDIO / "clip"
SKETCH_LIB = STUDIO / "assets" / "sketch-lib"  # custom.json = คลังภาพวาดเฉพาะเรื่อง, history.json = แบบที่ใช้ในคลิปล่าสุด (กันซ้ำ)
VOICE_ID = "8atS0jQsJyub53qcTmGk"  # เสียง "น้องหมอ" ที่ออกแบบใน ElevenLabs (ผู้ใช้เลือกเสียงใหม่ 1)
VOICE_MODEL = "eleven_v4"  # แพ็กเกจฟรีใช้ v4 ไม่ได้ ผู้ใช้อัปเกรดแล้ว
CHARS_PER_SEC = 11  # เสียงน้องหมอพูดช้ากว่า OmniVoice (บท 585 ตัวได้ 52 วิ ไม่ใช่ 45)
LEAD, GAP = 0.6, 0.15  # วินาทีก่อนเริ่มพูด / ช่องว่างระหว่างประโยค
SEG_BASE, SEG_PER_CHAR = 1.19, 0.06  # วินาทีต่อฉาก = 1.19 + 0.06 x ตัวอักษร (วัดจากเสียงน้องหมอจริง: คลิป 46 ฉาก 180.6 วิ, คลิป 17 ฉาก 62.1 วิ · 2026-10-31f)
LENGTH_TOL = 0.05  # ความยาวที่ผู้ใช้ตั้งเอง: หลังขั้นสุดท้ายต้องห่างไม่เกิน ±5% ไม่งั้นเติม/ตัดอีก 1 รอบ
MAX_HOLD = 8.0  # ภาพบนจอ (ภาพจริงเดียวกัน หรือกระดานเดียวกัน) ค้างได้ไม่เกิน 8 วินาที
HOOK_MAX = 22  # ตัวอักษร hook บนจอ (นับเว้นวรรค)
# ความยาวคลิป (2026-10-31e): seconds = 0/None = อัตโนมัติ 45-75 วิ ตามขนาดเรื่อง · ผู้ใช้ใส่เอง (ตั้งแต่ 15 วิ) = ทำตามนั้นจริง เช่น 170 วิ
AUTO_SECONDS = (45, 75)
MIN_SECONDS = 15
STYLE_HISTORY = Path(__file__).parent / "doctor-kid" / "assets" / "sketch-lib" / "style-history.json"  # กันคลิปหน้าตาเหมือนกันทุกคลิป
CHROME = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]

# ท่าในคลัง doctor-kid/assets/poses/<ชื่อ>.png (ดู ท่าทั้งหมด.md)
POSES = {
    "wave": "โบกมือทักทาย", "point-down": "ชี้ลงชวนกดติดตาม", "bow": "โค้งขอบคุณ", "heart": "ทำมือหัวใจ",
    "curious": "เอียงหัวสงสัย มีเครื่องหมายคำถาม", "think": "เท้าคางคิด", "confused": "งง ตาหมุน เหงื่อตก", "magnify": "ส่องแว่นขยายสืบหา",
    "point-up": "ชี้นิ้วขึ้น 'รู้ไหม'", "point-side": "ชี้ไปที่ภาพ", "present": "กางมือนำเสนอ 'ตาด๊า'", "clipboard": "จดบันทึก",
    "book": "อ่านหนังสือ", "count": "นับนิ้ว 1 2 3", "whisper": "กระซิบความลับ", "shocked": "ตกใจ", "cheer": "กระโดดดีใจ",
    "idea": "ไอเดียบรรเจิด หลอดไฟ", "laugh": "หัวเราะ", "sad": "เศร้า", "scared": "กลัวตัวสั่น", "pout": "แก้มป่องไม่พอใจ",
    "proud": "กอดอกมั่นใจ", "thumbs-up": "ยกนิ้วโป้ง", "base": "ถือขวดทดลองพูดทั่วไป",
    # ข่าว
    "news-mic": "ถือไมค์รายงานข่าว", "newspaper": "อ่านหนังสือพิมพ์", "warn": "ทำมือหยุด เตือนภัย", "worried": "กังวล",
    "nod": "พยักหน้ายืนยัน ใช่แล้ว", "sigh": "ถอนหายใจ เหนื่อยใจ", "megaphone": "ตะโกนข่าวด่วนผ่านโทรโข่ง", "phone": "ดูมือถือ เจอแจ้งเตือน",
    "globe": "ถือลูกโลก เรื่องต่างประเทศ", "chart": "ชี้กราฟ ตัวเลข สถิติ", "clock": "ถือนาฬิกา เรื่องเวลา เร่งด่วน",
    "umbrella": "กางร่ม เรื่องฝน อากาศ", "money": "ถือเหรียญ เรื่องเงิน เศรษฐกิจ", "anchor": "ยืนประสานมือ สรุปข่าว",
    # เรื่องเล่า
    "gasp": "เอามือปิดปาก อึ้ง", "sob": "ร้องไห้หนักมาก", "angry": "โกรธจริงจัง", "peek": "แอบมองหลังคลิปบอร์ด กลัวแต่อยากรู้",
    "flashlight": "ส่องไฟฉายใต้คาง เปิดเรื่องผี", "yawn": "หาว ง่วง กลางคืน", "sneak": "ย่องเงียบ จุ๊ๆ", "hope": "ประสานมือภาวนา หวัง",
    "relieved": "เช็ดเหงื่อ โล่งอก", "shrug": "ยักไหล่ ใครจะรู้",
    # การ์ตูน
    "fanboy": "ตาเป็นประกาย กำหมัดตื่นเต้น", "popcorn": "กินป๊อปคอร์นลุ้น", "facepalm": "ตบหน้าผาก เอาอีกแล้ว",
    "mindblown": "หัวระเบิด ช็อกสุดๆ", "touched": "ซึ้ง น้ำตาซึม", "hero": "โพสท่าฮีโร่", "fight": "ตั้งการ์ดพร้อมสู้",
    "lightstick": "ชูแท่งไฟเชียร์",
    # ทั่วไป
    "peace": "ชูสองนิ้วขยิบตา", "salute": "ตะเบ๊ะ รับทราบ", "hips": "เท้าเอวมั่นใจ", "whistle": "ผิวปากทำไม่รู้ไม่ชี้",
    "plush": "กอดตุ๊กตาแมว (ปิดท้ายขอค่าอาหารแมว)",
    # ชุดที่ 3 (2026-10-31)
    "run": "วิ่งรีบเร่ง ไปดูกัน", "selfie": "ถ่ายเซลฟี่ ตื่นเต้นอยากอวด", "dance": "เต้นสนุก ฉลอง",
}

DRAW_GROUPS = {  # แบบภาพวาดบนกระดาษ (ต้องตรงกับ templates ใน doctor-kid/sketch.js) ชื่อ[รูปแบบ draw_text]
    "ข้อความ": "word[คำสำคัญ] question[คำถามสั้น] warning[ข้อควรระวัง] quote[คำคม, ผู้พูด] burst[คำอุทาน, โน้ต] spiral[อาการงง/เวียนหัว]",
    "ตัวเลข": "number[ตัวเลข, หน่วย, คำอธิบาย] percent[เลข, คำอธิบาย] bars[[ชื่อ, ค่า], [ชื่อ, ค่า]] trend[เพิ่มขึ้นหรือลดลง, โน้ต] ratio[1, 10, คำอธิบาย] meter[0-100, ป้าย] thermo[0-100, ป้าย, โน้ต] calendar[วันที่, ข้อความ, เดือน]",
    "ลำดับ/เหตุผล": "arrow[A, B, คำบนลูกศร] cause[เหตุ, ตัวกลาง, ผล] steps[ขั้น1, ขั้น2, ขั้น3] cycle[ขั้น1, ขั้น2, ขั้น3, ขั้น4] flow[จุดเริ่ม, คำถาม?, ถ้าใช่, ถ้าไม่] timeline[[ปี, เหตุการณ์], [ปี, เหตุการณ์]] path[จุด1, จุด2, จุด3] funnel[บนสุด, กลาง, ล่าง, ผล] pyramid[ยอด, ชั้น2, ชั้น3, ฐาน] layers[ชั้นบน, ชั้นกลาง, ชั้นล่าง] equation[A, B, ผลลัพธ์]",
    "เปรียบเทียบ": "compare[A, B, โน้ตA, โน้ตB] beforeafter[ก่อน, หลัง] cross[สิ่งที่ผิด, สิ่งที่ถูก] balance[ฝั่งหนัก, ฝั่งเบา, โน้ต] venn[A, B, ส่วนที่เหมือน] proscons[ข้อดี1 คั่นด้วยจุลภาค, ข้อเสีย1 คั่นด้วยจุลภาค] dodont[ควรทำ, ไม่ควรทำ] podium[ที่1, ที่2, ที่3]",
    "รายการ": "checklist[ข้อ1, ข้อ2, ข้อ3] list[ข้อ1, ข้อ2, ข้อ3, ข้อ4] notes[โน้ต1, โน้ต2, โน้ต3] icons[ไอคอน:ป้าย x2-4] mindmap[หัวข้อกลาง, กิ่ง1, กิ่ง2, กิ่ง3, กิ่ง4] target[เป้าหมาย]",
    "คน/ร่างกาย": "icon[ไอคอน:คำอธิบาย] body[อวัยวะ:คำอธิบาย] scene[ท่าคน:คำอธิบาย] speech[คนพูด, คนตอบ] thought[สิ่งที่คิด1, สิ่งที่คิด2] spread[ข้อความ, จำนวนคน] shield[ข้อความ] magnify[ไอคอน:ป้าย] zoomin[ไอคอนใหญ่:ป้าย, ไอคอนซูม:ป้าย]",
    "แผนที่": "map[ชื่อประเทศภาษาอังกฤษ เช่น Thailand, ชื่อสถานที่]",
    "ภาพจริง": "photo[ป้ายสั้น] zoom[ป้ายสั้น] circle[ป้ายชี้, x 0-1, y 0-1]",
}
DRAWS = tuple(re.findall(r"([a-z]+)\[", " ".join(DRAW_GROUPS.values())))
DRAW_ALIAS = {"xray": "body", "organ": "body", "magnifier": "magnify", "thermometer": "thermo", "gauge": "meter", "chart": "bars", "pie": "percent", "people": "ratio", "sticky": "notes", "idea": "thought", "bubble": "speech", "vs": "compare"}
ICONS = {  # ไอคอนที่วาดได้ ใส่หน้าข้อความใน draw_text แบบ "lungs:ปอดพัง" หรือไม่ใส่ก็ได้ ระบบเดาจากคำไทยให้
    "ร่างกาย": "heart lungs brain stomach kidney liver intestine bone skull tooth eye ear nose mouth hand foot muscle blood rbc wbc",
    "การแพทย์": "bacteria virus dna cell syringe pill tablet bottle stethoscope thermometer bandage mask microscope flask tube atom molecule hospital ambulance ecg xray",
    "อาหาร": "apple banana rice bread fish meat egg carrot broccoli milk coffee burger sugar salt glass soda cake",
    "ธรรมชาติ": "sun moon star cloud rain bolt snow fire smoke gas drop wave lake mountain volcano tree leaf flower earth",
    "ของใช้": "house car bed clock phone money coin book bulb magnifier calendar bell lock battery trash gear laptop toothbrush cigarette beer dumbbell shoe bike rocket camera scale pin flag trophy gift key",
    "สัตว์": "cat dog mosquito bird mouse",
    "สัญลักษณ์/หน้า": "check cross question exclaim plus up down zzz love sparkle face-happy face-sad face-sick face-shock face-angry face-love",
    "คน": "person hello cheer run think cough eat sleep sick doctor patient crowd family baby elder walk point",
}
PHOTO_DRAWS = ("photo", "zoom", "circle")
PHOTO_REUSE = 2  # ภาพเดียวกันใช้ได้ไม่เกินกี่ฉากต่อคลิป
DRAW_RULE = """- กระดานวาด: ฉากที่ไม่มีภาพจริง น้องหมอวาดด้วยมือบนกระดาษ ประโยคต่อกัน 1-3 ประโยคที่อธิบายเรื่องเดียวกันใช้กระดานเดียว ("beat" เดียวกัน)
  "beat" = ชื่อกระดาน เช่น "b1" "b2" ฉากที่ต่อกันและเป็นเรื่องเดียวกันใช้ชื่อเดียวกัน ฉากที่มีภาพจริงไม่ต้องใส่ "beat"
- "boards" (ใส่เฉพาะฉากแรกของแต่ละ beat) = แบบวาด 2-3 แบบที่ตรงเนื้อหาของกระดานนั้น เรียงจากเหมาะที่สุด [{{"draw": "...", "draw_text": [...]}}, ...]
  ระบบจะเลือกแบบที่วาดทันเวลาและไม่ซ้ำกับคลิปก่อนๆ เอง "draw" ใช้ชื่อจากรายการนี้เท่านั้น ในวงเล็บคือรูปแบบ "draw_text":
""" + "\n".join(f"  {k}: {v}" for k, v in DRAW_GROUPS.items() if k != "ภาพจริง") + """
  เลือกแบบที่บอกเนื้อหาเจาะจง: มีตัวเลขใช้ number/percent/bars/ratio มีปีใช้ timeline มีสาเหตุใช้ cause/arrow/flow มีวิธีทำใช้ steps/path/checklist
  เทียบกันใช้ compare/beforeafter/balance/venn/dodont พูดถึงอวัยวะใช้ body พูดถึงคนทำอะไรใช้ scene หลีกเลี่ยงแบบกว้างๆ word/question/cross ถ้ามีแบบที่ตรงกว่า
  แบบเดียวกันไม่เกิน 2 กระดานต่อคลิป
- "draw_text" = ข้อความบนภาพวาด ภาษาไทยสั้นๆ ข้อละไม่เกิน 18 ตัวอักษร ตัวเลขต้องตรงกับบท ห้ามแต่งเพิ่ม ใส่ไอคอนนำหน้าได้แบบ "lungs:ปอดพัง" ไอคอนที่มี:
""" + "\n".join(f"  {k}: {v}" for k, v in ICONS.items()) + """
- "custom" (ไม่บังคับ ใส่ในฉากแรกของ beat ได้ไม่เกิน 4 กระดานต่อคลิป) = ภาพวาดเส้นเฉพาะเรื่องที่แบบสำเร็จรูปวาดไม่ได้ เช่น ตัวสัตว์ เครื่องมือ หรือกลไกที่เล่าอยู่
  {{"id": "ชื่ออังกฤษ-สั้น", "tags": ["คำอังกฤษ"], "strokes": [{{"p": [[x, y], ...], "c": 0-3, "w": 4-12, "closed": true/false, "curve": true/false, "fill": 0-3 หรือไม่ใส่}}], "labels": [{{"t": "ป้ายไทยสั้น", "x": 0-1, "y": 0-1}}]}}
  พิกัด x, y อยู่ระหว่าง 0-1 วาดให้เต็มกรอบ 8-40 เส้น เส้นละ 2-30 จุด ป้ายไม่เกิน 3 อัน ระบบตรวจรูปก่อนใช้ ไม่ผ่านจะใช้แบบแรกใน "boards" แทน"""
# 2026-11-01a: ชื่อบอกเหตุการณ์ชัดเจน เก็บเฉพาะเหตุผลและวิธีไว้เฉลย
TITLE_STYLE = """- กฎความชัดเจน: ชื่อต้องบอกชัดเจนว่าเกิดอะไรขึ้น คนไม่มีบริบทอ่านแล้วเข้าใจ ซ่อนเฉพาะทำไม/อย่างไร ไม่บอกคำตอบ
  ใกล้ตัวคนไทย ภาษาพูดธรรมชาติ สั้น ซื่อสัตย์ คลิปต้องตอบสิ่งที่สัญญาไว้ ห้ามเกินจริง ห้ามข่าวด่วนหรือช็อก!
  ตัวอย่างดี: "ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?", "ฟ้าผ่าครั้งเดียว ทำไมยาวได้หลายร้อยกิโล?", "ยานญี่ปุ่นลงดวงจันทร์สำเร็จ แต่ทำไมหัวทิ่ม?", "แมลงบินเข้าโคมไฟแล้วหายไป มันไปไหน?", "สัตว์ในทะเลสาบนี้ตายแล้วแข็งเป็นหิน ทำไม?"
  ตัวอย่างแย่ (ไม่รู้ว่าเกิดอะไร): "ทะเลทรายจมน้ำ คนติดบนหลังคาทั้งเมือง", "ฟ้าผ่าที่ยาวกว่ากรุงเทพไปเชียงใหม่!?"
  ตัวอย่างแย่ (คลุมเครือ/ประโยคแปลก): "ฝนยุคโบราณ มีใครจดตัวเลขไว้ก่อนใคร?" (ไม่รู้ว่าใครทำอะไร), "ถ้าคุณจ่ายค่ากับข้าว ได้แบงก์ปีแรกปลอม?" (ประโยคไม่ถูกไวยากรณ์ อ่านไม่รู้เรื่อง)
  ชื่อต้องเป็นประโยคไทยที่ถูกไวยากรณ์ มีของจริงเป็นตัวเอก (สัตว์ คน ยาน เมือง ของกิน) + สิ่งที่เกิดขึ้น + คำถาม ทำไม/ยังไง/ไปไหน/อะไร
  ตัวอย่างแย่ (เฉลย/ภาษาข่าว): "ช็อก! สายฟ้าครั้งเดียวพาดไกล 829 กิโลเมตร", "ป่าซ่อนเมืองมายา 30 ปี จนทีมสำรวจพบร่องรอย", "องค์การอุตุนิยมวิทยาโลกยืนยันสถิติใหม่"
  แข็ง → พูด: "ส่งผลให้" → "ทำให้" · "ดังกล่าว" → "นี้" · "ทำการศึกษา" → "ไปดู/ลองวัด" · "ได้รับการยืนยัน" → "เช็กแล้วจริง" · "อย่างไรก็ตาม" → "แต่" · "นักวิทยาศาสตร์ได้ค้นพบว่า" → "นักวิทย์เจอว่า" · "มีความยาว 5 เมตร" → "ยาวพอๆ รถกระบะ" · "ซึ่งเป็น" → ตัดทิ้ง
  ใช้ของใกล้ตัว เช่น ร้านเซเว่น รถไฟฟ้า ส้มตำ หรือพาคนดูเข้าเหตุการณ์ด้วย "ถ้าคุณ…"
"""
OPENING_RULES = """ประโยค 1 (0-2 วินาที): เปิดด้วยภาพที่สะดุดตาที่สุดหรือพาคนดูเข้าเหตุการณ์ ไม่ทักทาย ไม่เริ่มด้วยปี สถานที่ นักวิจัย มหาวิทยาลัย และไม่เฉลย
ประโยค 2: คำถามหรือจุดพลิก ประโยค 3: สัญญาว่าจะเฉลยหรือชวนสงสัยต่อ รายละเอียดข่าว ปี สถานที่ ชื่อ สถาบัน เริ่มได้ตั้งแต่ประโยค 4
ทุกประโยคไม่เกิน 40 ตัวอักษร (ยาวกว่านั้นให้แบ่งเป็น 2 ฉาก) ประโยค 2 ต้องมีเนื้อหาจริงของเรื่อง ห้ามพูดลอยๆ เช่น "แต่มันไม่ได้ธรรมดาอย่างที่เห็น" "แต่เรื่องนี้ไม่ง่ายอย่างที่คิด"
ตัวอย่าง: "ปลาตัวนี้อ้าปาก…ตรงลิ้นดันมีตาจ้องมา!" / "แต่มันไม่ใช่ลิ้นเลย แล้วมันคืออะไร?" / "เดี๋ยวเฉลยครับ"
hook 2-5 คำ ไม่เกิน 22 ตัวอักษร จบด้วย ! หรือ ? ไม่ซ้ำชื่อคลิป เช่น "ลิ้นปลาหายไปไหน!?" "นึกว่าแก๊สรั่ว!?"
"""
DOCTOR_PROMPT = """เขียนบทคลิปภาษาไทยตามความยาวที่กำหนด ผู้เล่าคือ "น้องหมอ" ตัวการ์ตูนเด็กหมอนักวิทย์ ใส่แว่น ผมสีเงิน ช่างสงสัย อธิบายเก่ง
วันนี้: {today}
{task}
ห้ามซ้ำกับเรื่องที่ทำไปแล้ว: {done}

- บุคลิกน้องหมอ: สงสัยไปซะทุกอย่าง ชอบตั้งคำถามแบบ "...กันนะ?" "...ได้ยังไงล่ะ?" แล้วเฉลยแบบตื่นเต้นและอธิบายให้เข้าใจง่ายทีละขั้น สุภาพ ลงท้าย "ครับ" บ้าง
  เรื่องผีหรือเรื่องน่ากลัว น้องหมอเล่าแบบกลัวๆ แต่อยากรู้ เรื่องเศร้าเล่าแบบเห็นใจ อารมณ์ตามเรื่อง
- คำลงท้ายสะกดให้ถูก: "ล่ะ" (ไม่ใช่ "ละ" หรือ "หล่ะ"), "นะ", "น่ะ", "จ้ะ" เขียนคำไทยตามพจนานุกรมทุกคำ
""" + TONE_RULES + """
{hook_rules}
{length_rule}
- แบ่งเป็น {min_segs}-{max_segs} ฉาก ฉากละ 1 ประโยคพูด: "lines" = ["ประโยคเดียว ไม่เกิน 40 ตัวอักษร"] (ฉากสุดท้ายเท่านั้นมี 2 ประโยคได้: ["คำถามชวนคอมเมนต์", "ประโยคขอค่าอาหารแมว"] ประโยคขอค่าอาหารแมวยาวได้ถึง 60 ตัวอักษร เพื่อใส่คำอ้อนและหางเสียงให้ครบ)
- "pose" = ท่าของน้องหมอที่เข้ากับประโยคนั้น เลือกจากรายการนี้เท่านั้น เปลี่ยนท่าทุกฉาก ห้ามใช้ท่าเดิมติดกัน กลับมาใช้ท่าเดิมได้เมื่อเปลี่ยนประเด็น:
{poses}
  ฉากแรกและฉากสุดท้ายเลือกท่าให้เข้ากับประโยคนั้น ไม่ต้องใช้ท่าเดิมทุกคลิป ท่าที่ใช้เปิดคลิปล่าสุด (เลี่ยง): {open_poses} ท่าที่ใช้ปิดคลิปล่าสุด (เลี่ยง): {close_poses}
  ข่าวใช้ท่าหมวดข่าวเป็นหลัก เรื่องเล่า/เรื่องผีใช้หมวดเรื่องเล่า สปอยการ์ตูนใช้หมวดการ์ตูน ผสมท่าทั่วไปได้
{image_rule}
- "word" = คำสำคัญสั้นๆ ภาษาไทย ไม่เกิน 12 ตัวอักษร ใช้เฉพาะเมื่อไม่มีภาพ ห้ามคัดลอกประโยคพูดมาเต็มประโยค
""" + DRAW_RULE + """
- "title" = ชื่อคลิปที่คนเลื่อนผ่านแล้วต้องหยุดกด ยาว 25-45 ตัวอักษร ห้ามอีโมจิ ตามสไตล์ด้านล่าง:
  - แซวจุดที่แปลกหรือขัดกับความรู้สึกที่สุด บอกแค่ครึ่งเดียว ห้ามเฉลยคำตอบหรือตัวเลขเด็ด (ตัวเลขเด็ดใช้การเปรียบเทียบใกล้ตัวแทน)
  - คลิปต้องตอบสิ่งที่ชื่อสัญญาไว้ครบจริง ห้ามใช้คำว่า "ข่าวด่วน" ห้ามหลอก ห้ามเกินจริง ห้ามขึ้นต้นด้วย "ทำไม" ทุกครั้ง สลับรูปแบบ
""" + TITLE_STYLE + """
- คิด angle ก่อนเขียนบท: belief = สิ่งที่คนส่วนใหญ่เชื่อ/คาดไว้, contradiction = สิ่งที่ขัดกับความเชื่อนั้น, thai_link = เชื่อมกับชีวิตประจำวันคนไทยยังไง, question = คำถามเดียวที่คนดูอยากรู้คำตอบ เก็บคำตอบไว้ฉากเฉลยช่วง 30-50% ของคลิปและหลังฉาก 3 แล้วใช้เวลาที่เหลืออธิบายกลไก หลักฐาน และสรุป
- "reveal" = {{"answer": "คำตอบ/ตัวเลขเด็ดที่ชื่อคลิปแซวไว้ (เช่น 829 กิโลเมตร)", "scene": เลขฉากที่เฉลย (ต้องหลังฉาก 3)}} ระบบตรวจว่าชื่อ hook และ 2 ประโยคแรกไม่มีคำตอบนี้
- "description" = แคปชันโพสต์ 2 บรรทัด: บรรทัดแรก = ประโยคชวนสงสัยที่ยังไม่เฉลย บรรทัดสอง = คำถามชวนคอมเมนต์ (ใช้ "comment_q") ใส่อีโมจิได้ 1 ตัว
- "hashtags" = แฮชแท็ก 3-5 อัน (รวม #น้องหมอ) เป็นรายการ ["#...", ...]: หมวดกว้างภาษาไทย 2 อัน (เช่น #รู้หรือไม่ #สาระน่ารู้ #เรื่องแปลก #ข่าว #เรื่องผี #สปอยอนิเมะ) + เรื่องเฉพาะของคลิป 1-2 อัน + #น้องหมอ
  ห้ามแท็กสแปมกว้างๆ (#fyp #foryou #viral #trending #shorts #ฟีด #ขึ้นฟีด) ห้ามเว้นวรรคในแฮชแท็ก

ตอบเป็น JSON อย่างเดียว ไม่มีข้อความอื่น:
{{"angle": {{"belief": "...", "contradiction": "...", "thai_link": "...", "question": "..."}}, "title": "...", "hook": "2-5 คำ ไม่เกิน 22 ตัวอักษร (นับเว้นวรรค)", "reveal": {{"answer": "...", "scene": 6}}, "comment_q": "...?", "structure": {{"teaser": 2, "twist": 8, "payoff": 6, "loop": 13, "question": 14}}, "series": null, "description": "...", "hashtags": ["#...", "#น้องหมอ"], "sources": ["https://..."], "segments": [{{"lines": ["..."], "pose": "magnify", {example}"word": "..."}}, {{"lines": ["..."], "pose": "count", "beat": "b1", "boards": [{{"draw": "cause", "draw_text": ["sugar:กินหวาน", "เบาหวาน"]}}, {{"draw": "arrow", "draw_text": ["กินหวาน", "เบาหวาน", "นานปี"]}}], "word": "..."}}, {{"lines": ["..."], "pose": "think", "beat": "b1", "word": "..."}}]}}"""
PHOTO_RULE = """- ฉาก 1 (cold open) ต้องมี "photo" เสมอ = ภาพจริงที่สะดุดตาที่สุดของทั้งเรื่อง (ตัวสิ่งนั้นชัดๆ ใกล้ๆ) ห้ามเว้นว่าง
- ภาพจริงมาก่อน: ตั้งเป้าประมาณ 45-60% ของฉากมีภาพจริง (ภาพแสดงใหญ่เต็มจอ ไม่มีกรอบ) ฉากที่เหลือเป็นกระดานวาด ไม่ปล่อยให้เป็นกระดานวาดติดต่อกันเกิน 3 ฉาก
  เลือกสิ่งที่คนดูเห็นแล้วเข้าใจประโยคนั้นทันที: สถานที่ วัตถุ สัตว์ พืช อุปกรณ์ ยานอวกาศ หรือภาพที่ตรงเนื้อหา เปลี่ยนมุมหรือรายละเอียดเมื่อเปลี่ยนประเด็น
- "photo" = คำค้นภาพจริงภาษาอังกฤษ 2-5 คำ (ค้นจาก Wikimedia Commons, Openverse, iNaturalist, NASA) ใช้ชื่อสิ่งหลักที่เจาะจง เช่น "Dead Sea sinkhole" ไม่ใช่คำอารมณ์กว้างๆ
  สัตว์/พืชใช้ชื่อสายพันธุ์อังกฤษหรือวิทยาศาสตร์ เรื่องอวกาศใช้ชื่อภารกิจ/วัตถุ
- "photo_alt" = รายการคำค้นสำรอง 1-2 แบบที่ยังเป็นสิ่งเดียวกันแต่ค้นง่ายขึ้น เช่น ["Dead Sea shore", "Dead Sea salt"] ไม่เปลี่ยนประเทศ บุคคล หรือเหตุการณ์เพื่อให้ได้รูป
- "point" (ไม่บังคับ) = [x, y] 0-1 จุดสำคัญในภาพที่กล้องค่อยๆ ซูมเข้าหา เช่น [0.5, 0.4]
- ฉากที่มีภาพจริงใส่ "boards" สำรองไว้ 1 แบบได้ (ใช้เมื่อหาภาพไม่เจอ)
  ห้ามใช้คำค้นซ้ำกับฉากอื่น ภาพเดียวกันจะขึ้นได้ไม่เกิน 2 ฉาก ประโยคนามธรรมหรืออารมณ์ให้ใช้กระดานวาดแทน หากไม่มีภาพที่อธิบายได้จริงจึงเว้น "photo" เป็น "" และ "photo_alt" เป็น []
  เรื่องแต่งใช้รูปสถานที่หรือวัตถุทั่วไปเป็นภาพประกอบเท่านั้น ห้ามใช้รูปคนจริงแทนตัวละคร
  ข่าวใช้ภาพบุคคล สถานที่ หรือสิ่งของที่ตรงข่าว ไม่ใช้ภาพเหตุการณ์อื่นอ้างเป็นเหตุการณ์นี้ ห้ามแต่งตัวเลขหรือข้อเท็จจริงจากภาพ"""
HOOK_RULES = OPENING_RULES + """- โครงคลิปให้คนดูดูจนจบ (ทุกคลิป ทุกความยาว):
  1) ฉาก 1 = cold open: ประโยคแซวที่ทำให้ต้องดูต่อ (ใกล้ตัวคนไทย / "ถ้า..." / ความขัดแย้ง) ห้ามเฉลยคำตอบหรือตัวเลขเด็ด ห้ามทักทาย ห้ามแนะนำตัว ห้ามเกริ่น ห้ามเริ่มด้วย "วันนี้" หรือ "สวัสดี"
     แบบเปิดรอบนี้ (สลับทุกคลิปไม่ให้ซ้ำแพทเทิร์น): {open_style}
  2) ฉาก 2 = ช่องว่างความสงสัย (ทีเซอร์): ขยายความแปลกให้คาใจขึ้นอีก บอกว่าเดี๋ยวจะเจออะไร แต่ยังไม่เฉลย ห้ามมีคำตอบหรือตัวเลขเด็ด
  ฉาก 3 สัญญาว่าจะเฉลย ฉาก 4 เป็นต้นไปเล่ารายละเอียดข่าว คำตอบหลักเฉลยช่วง 30-50% ของคลิป (คลิปยาวไม่ช้ากว่าราว 60 วินาที) ตัวเลขจริงพูดพร้อมการเปรียบเทียบใกล้ตัว (เช่น ไกลกว่ากรุงเทพไปเชียงใหม่)
  3) ช่วง 50-60% ของคลิป = จุดหักมุม ข้อมูลจริงที่พลิกความเข้าใจ (ต้องเป็นข้อมูลใหม่ ไม่ใช่ประโยคบอกว่ากำลังจะหักมุม)
  4) ฉากเฉลย = ตอบประโยคแรก hook และชื่อคลิปให้ครบจริง ห้ามหลอกให้รอแล้วไม่เฉลย
     ต่อด้วยฉากอธิบายกลไก: เกิดขึ้นได้ยังไงทีละขั้น ฉากละ 1 ขั้น (เหตุ -> เกิดอะไรขึ้น -> ผล) ต่อกันด้วย "เพราะ" "พอ...ก็" "เลย" "สุดท้าย" ภาษาง่ายๆ ใช้ของใกล้ตัวเทียบในประโยคเดียวกับข้อมูล
  4.1) ฉากสรุป 1-2 ฉาก (ก่อนฉากวนกลับ) = ตอบคำถามในชื่อคลิปตรงๆ ในประโยคเดียว ขึ้นต้นแบบ "สรุปคือ" หรือ "สรุปง่ายๆ" พูดให้หนักแน่นเท่าที่ข้อมูลยืนยัน + ข้อคิดที่เอาไปใช้ได้
     (เล่าเรื่อง/สปอยการ์ตูน: เล่าเหตุการณ์ตามลำดับจนจบเรื่อง ไม่ต้องมีฉากอธิบายกลไกหรือคำว่า "สรุปคือ" ปิดด้วยประโยคที่บอกตอนจบชัดๆ)
  5) ฉากก่อนคำถามปิด = ประโยควนกลับหาประโยคแรก (loop) ให้ต่อกับฉาก 1 ได้ลื่นเวลาคลิปเล่นซ้ำ (ฉากสรุปเป็นฉากวนกลับเองได้)
  6) ฉากสุดท้าย = คำถามชวนคอมเมนต์ที่ตอบง่ายเกี่ยวกับเรื่องที่เพิ่งเล่า (ถามความเห็น เลือกข้าง หรือประสบการณ์คนดู ไม่เปิดประเด็นใหม่) แล้วปิดขอค่าอาหารแมวตามกติกา
- เปลี่ยนภาพทุก 5-8 วินาที (ภาพจริงสลับกระดานวาด) และให้ข้อมูลใหม่ทุก 5-8 วินาที (ตัวเลข ตัวอย่าง ขั้นของกลไก เปรียบเทียบใกล้ตัว) คำถามสั้นหรือคำอุทานใช้ได้เมื่ออยู่ในประโยคเดียวกับข้อมูลใหม่
- 2026-11-01c ทุกประโยคต้องมีข้อมูลใหม่หรือเป็นขั้นต่อจากประโยคก่อน ห้ามพูดซ้ำความเดิมด้วยคำใหม่ (ยกเว้นฉาก 2-3 ทีเซอร์/สัญญาว่าจะเฉลย ฉากสรุป ฉากวนกลับ และฉากสุดท้าย)
  ห้ามประโยคที่แค่เกริ่น บอกให้รอ หรือประกาศโครงเรื่อง เช่น "ฟังดีๆ" "หักมุมมาแล้ว" "ประเด็นพลิกอยู่ตรงนี้" "เตรียมเปลี่ยนใจ" "อย่าเพิ่งกระพริบตา" "แต่ช้าก่อน"
  ข้อควรระวัง/สิ่งที่ยังไม่ยืนยัน พูดรวมทั้งคลิปไม่เกิน 2 ประโยค พูดครั้งเดียวต่อจากข้อมูลที่เกี่ยวข้อง สิ่งที่ยืนยันแล้วพูดให้หนักแน่น ห้ามใส่ "อาจ" ทุกประโยค
- "hook" = ข้อความตัวใหญ่บนจอช่วง 2 วินาทีแรก ภาษาไทย 2-5 คำ ไม่เกิน 22 ตัวอักษร (นับเว้นวรรค) ห้ามอีโมจิ ห้ามตัวอังกฤษ สไตล์เดียวกับชื่อคลิป:
  แซว ไม่เฉลย ภาษาพูด ต้องจบด้วย ! หรือ ? ไม่ซ้ำชื่อคลิป เช่น "ลิ้นปลาหายไปไหน!?" "นึกว่าแก๊สรั่ว!?" ห้ามมีตัวเลขเด็ด ต้องเป็นสิ่งที่คลิปเฉลยจริง
- "comment_q" = คำถามชวนคอมเมนต์ (ประโยคเดียวกับในฉากสุดท้าย) ลงท้ายด้วย "?"
- "structure" = เลขฉาก นับจาก 1: {{"teaser": ฉากทีเซอร์, "twist": ฉากหักมุม, "payoff": ฉากเฉลย, "loop": ฉากวนกลับ, "question": ฉากคำถามปิด}}"""
SERIES_RULE = """- เรื่องใหญ่เกินจะเล่าให้สนุกใน 75 วินาที: เล่าภาค 1 ให้จบประเด็นหนึ่งและเฉลย hook ของภาคนี้ แล้วทิ้งปมต่อไว้ ใส่ "series": {"part": 1, "next": "ภาค 2 จะเล่าอะไร"} (เป็นข้อเสนอให้เจ้าของช่องตัดสินใจ) เรื่องจบในคลิปเดียวได้ใส่ "series": null"""
TOPIC_BIAS = """- เลือกเรื่อง: คิดหัวข้อในใจ 5 เรื่อง ให้คะแนนแต่ละเรื่อง 1-10 ตาม (ก) ใกล้ตัวคนดูทุกวัน: อาหาร ร่างกาย สัตว์ เงิน ของใช้ในบ้าน คำถามแบบ "กินได้ไหม?" "ทำไม...?" "ถ้า...จะเกิดอะไรขึ้น?" (ข) เหตุการณ์จริงที่ช็อกและตรวจสอบได้ (ค) คนส่วนใหญ่ยังไม่รู้
  แล้วเลือกเรื่องที่คะแนนรวมสูงสุด ใส่ "topic_pick": {"picked": "เรื่องที่เลือก", "others": ["อีก 4 เรื่อง"], "why": "เหตุผลสั้นๆ"}"""
OPEN_STYLES = {"fact": "เปิดด้วยภาพสะดุดตา เช่น ปลาที่อ้าปากแล้วมีตาจ้องกลับมา ยังไม่เฉลย",
               "paradox": "ความย้อนแย้งในประโยคเดียว (เช่น ประเทศที่แทบไม่มีฝน…กลับมีคนจมน้ำในเมือง) ยังไม่บอกว่าเพราะอะไร",
               "myth": "คนส่วนใหญ่คิดว่า... แต่มันไม่ใช่แบบนั้น (ยังไม่บอกว่าจริงๆ คืออะไร)",
               "whatif": "ถ้า...เกิดที่ไทย/ใกล้ตัวคนดู (เช่น ถ้าฟ้าผ่าที่กรุงเทพ มันอาจไปโผล่ถึงเชียงใหม่…) ยังไม่เฉลยว่าจริงแค่ไหน",
               "you": "พาคนดูเข้าไปอยู่ในเหตุการณ์จริงนั้น ทิ้งผลลัพธ์ไว้ให้ลุ้น"}
HOOK_LOOKS = ["punch", "stamp", "slide"]  # ท่าโผล่ของข้อความ hook ใน film.js
MUSIC = ["c-am-f-g", "f-g-em-am", "am-f-c-g", "c-g-am-f", "d-bm-g-a"]  # คอร์ดดนตรีประกอบ (score.js)
BPMS = [84, 88, 92, 96, 100]
VOICE_LOOKS = {"calm": {"stability": 0.55, "similarity_boost": 0.8, "style": 0.05, "speed": 0.98},
               "bright": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.18, "speed": 1.03},
               "steady": {"stability": 0.6, "similarity_boost": 0.85, "style": 0.0, "speed": 1.0},
               "lively": {"stability": 0.4, "similarity_boost": 0.75, "style": 0.25, "speed": 1.05}}
SPAM_TAGS = {"fyp", "foryou", "foryoupage", "viral", "trending", "trend", "shorts", "short", "tiktok", "reels", "explore", "fypシ",
             "ฟีด", "ขึ้นฟีด", "ฟีดดดシ", "เทรนด์", "ไวรัล", "fy", "xyzbca", "youtube", "youtubeshorts"}
BROAD_TAGS = {"รู้หรือไม่", "สาระน่ารู้", "เรื่องแปลก", "ข่าว", "เรื่องผี", "สปอยอนิเมะ", "วิทยาศาสตร์", "เรื่องเล่า", "ความรู้รอบตัว", "สัตว์โลกน่ารัก"}
GREETING = re.compile(r"^\s*(สวัสดี|หวัดดี|ฮัลโหล|วันนี้|ทุกคน|เพื่อนๆ|น้องหมอมา)")
FAKE_NEWS = re.compile(r"ข่าวด่วน|ด่วนที่สุด|ด่วน!+")
TITLE_SPAM = re.compile(r"^(?:ช็อก|ช๊อก|ช็อค|ช๊อค|อึ้ง|ว้าว|ด่วน)(?:\s*[!！:]+\s*|\s+)")  # 2026-10-31g: ห้ามขึ้นต้นชื่อด้วยคำแรงสำเร็จรูป
TOPIC_TASK = """หัวข้อ: {topic}
- ถ้าไม่ได้ให้หัวข้อมา เลือกเรื่องเองตามแนว "{genre}" (โจทย์สุ่ม: {angle}) เลือกเรื่องที่คนส่วนใหญ่ยังไม่เคยได้ยิน เรื่องจริงหรือข่าวต้องค้นเว็บตรวจ
- เรื่องต้องอยู่ในแนว "{genre}" จริงๆ (ถ้ามี / ให้ยึดคำแรกเป็นหลัก) แนวสำคัญกว่าโจทย์สุ่มและเกณฑ์เลือกเรื่อง ห้ามข้ามไปแนวอื่น
- ค้นเว็บตรวจข้อเท็จจริง 3-5 ครั้ง (2026-11-03 ผู้ใช้อยากให้ค้นและอธิบายละเอียดขึ้น) อ่านอย่างน้อย 2-3 แหล่งที่น่าเชื่อถือจากหลายแหล่ง ไม่จำกัดเฉพาะแหล่งไทย (ค้นภาษาอังกฤษด้วย) ให้ได้ข้อเท็จจริงหลายข้อ กลไกว่าเกิดขึ้นยังไงทีละขั้น และหลักฐาน ข้อมูลต้องถูกต้อง ใส่แหล่งที่มาใน "sources" เรื่องแต่งใหม่ (เช่น ผีแต่ง) ห้ามอ้างว่าเกิดจริง และ "sources" เป็น []"""
STORY_TASK = """ให้น้องหมอเล่าเรื่องต้นฉบับด้านล่างใหม่ให้คนดูเข้าใจทั้งเรื่องจนจบ ยึดเนื้อเรื่องต้นฉบับ ห้ามแต่งเหตุการณ์ใหม่ ไม่ต้องค้นเว็บ "sources" เป็น []

เนื้อเรื่องต้นฉบับ:
{text}"""
ANIME_TASK = """ให้น้องหมอเล่าสปอยการ์ตูนตอนนี้ให้คนดูเข้าใจทั้งตอนจนจบ (เฉลยตอนจบด้วย) ภาพประกอบใช้ฉากจากคลิปการ์ตูนจริง ความยาวคลิปต้นฉบับ {length} วินาที
ชื่อตัวละครสะกดตามฉบับพากย์ไทย/ซับไทยลิขสิทธิ์ "sources" เป็น []

ชื่อ: {title}
คำอธิบาย: {description}
บทพูด (พร้อมเวลา):
{transcript}"""
ANIME_RULE = """- "start" = วินาทีในคลิปต้นฉบับ (0 ถึง {max_start}) ที่ภาพตรงกับประโยคนั้นที่สุด เรียงจากน้อยไปมาก (ระบบจะดึงภาพนิ่งจากวินาทีนั้นมาแปะบนกระดาษ)"""


def api_key():
    key = os.environ.get("ELEVENLABS_API_KEY") or ""
    path = ROOT / "elevenlabs-key.txt"
    if not key and path.is_file():
        key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise RuntimeError("ยังไม่มีคีย์ ElevenLabs: สร้างไฟล์ elevenlabs-key.txt ข้าง recap.py แล้ววางคีย์ (ขึ้นต้น sk_) ไว้บรรทัดเดียว")
    return key


FIXES = ROOT / "คำอ่านผิด.txt"  # ผู้ใช้เพิ่มเอง: คำในบท = ตัวสะกดที่ทำให้เสียงอ่านถูก


def read_fixes(path=FIXES):
    """{คำ: คำอ่าน} อ่านใหม่ทุกครั้ง (แก้ไฟล์แล้วไม่ต้องปิดโปรแกรม) คำยาวก่อน ไม่ให้คำสั้นไปแทนกลางคำยาว"""
    pairs = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            word, eq, say = line.partition("=")
            if eq and not line.lstrip().startswith("#") and word.strip() and say.strip():
                pairs[word.strip()] = say.strip()
    return dict(sorted(pairs.items(), key=lambda kv: -len(kv[0])))


def tts_text(text, fixes=None):
    """ข้อความที่ส่งให้เสียงอ่าน (ซับยังแสดงตามบท) 2026-11-03 ผู้ใช้ว่าตัวเลข/ปีหยุดยาวก่อนพูด:
    ไทยไม่เว้นวรรคระหว่างคำ ตัวเสียงถือช่องว่างเป็นจุดหยุด จึงตัดช่องว่างหน้าตัวเลข และ พ.ศ./ค.ศ. มีจุด = จบประโยค อ่านเป็นคำเต็ม"""
    fixes = read_fixes() if fixes is None else fixes
    if fixes:
        text = re.sub("|".join(map(re.escape, fixes)), lambda m: fixes[m.group(0)], text)
    text = re.sub(r"พ\.\s*ศ\.?", "พุทธศักราช", text)  # 2026-11-03c ผู้ใช้เลือกคำเต็ม (พอศอ/คอศอ เสียงอ่านเป็น คอ-ออ-สอ)
    text = re.sub(r"ค\.\s*ศ\.?", "คริสต์ศักราช", text)
    # 2026-11-03b ผู้ใช้ฟังแล้วยังหยุดยาว "ปี .... 1746 .......... ตัว": ตัดช่องว่างทั้งหน้าและหลังตัวเลข และหลัง "ปี" ก่อน พุทธศักราช/คริสต์ศักราช
    text = re.sub(r"(?<=[฀-๿])\s+(?=\d)|(?<=\d)\s+(?=[฀-๿])|(?<=ปี)\s+(?=พุทธศักราช|คริสต์ศักราช)", "", text)
    return speakable(text)


def speak_body(text, settings=None, prev="", nxt=""):
    tagged = ("[curious] " if text.rstrip().endswith("?") else "") + tts_text(text)
    body = {"text": tagged, "model_id": VOICE_MODEL, "language_code": "th"}
    if settings:
        body["voice_settings"] = dict(settings)
    # ประโยคก่อน/หลังให้เสียงรู้บริบท น้ำเสียงต่อกันและอ่านคำสั้นๆ ถูกขึ้น (ไม่ถูกอ่านออกเสียง)
    if prev:
        body["previous_text"] = tts_text(prev)
    if nxt:
        body["next_text"] = tts_text(nxt)
    return json.dumps(body).encode()


def speak(text, path, settings=None, prev="", nxt="", voice=None):
    """เสียงน้องหมอ 1 ประโยค คำถามใส่แท็ก [curious] ให้ขึ้นเสียงสงสัย (แท็กไม่ถูกอ่านออกเสียงในรุ่น v4)
    settings = โทนเสียงของคลิปนี้ (สลับทุกคลิป กันเสียงเหมือนเดิมทุกคลิป) prev/nxt = ประโยคข้างเคียง
    ถ้ารุ่นนี้ไม่รับ (400/422) ส่งใหม่โดยตัด settings แล้วตัดบริบทออกทีละขั้น"""
    bodies = list(dict.fromkeys([speak_body(text, settings, prev, nxt), speak_body(text, None, prev, nxt), speak_body(text)])) + [speak_body(text)]  # ท้ายสุดส่งซ้ำอีกครั้ง: ElevenLabs บล็อกข้อความ (403 content_against_policy) แบบสุ่ม ส่งข้อความเดิมรอบหลังผ่าน (คลิปลุงตัดผม 2026-12-06)
    for i, body in enumerate(bodies):
        request = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{voice or VOICE_ID}?output_format=mp3_44100_128", body,
                                         headers={"xi-api-key": api_key(), "Content-Type": "application/json", "Accept": "audio/mpeg"})
        try:
            data = urllib.request.urlopen(request, timeout=120).read()
            break
        except urllib.error.HTTPError as e:  # ElevenLabs บอกเหตุผลไว้ในเนื้อคำตอบ (คีย์ผิด เครดิตหมด รุ่นไม่รองรับ)
            msg = e.read().decode('utf-8', 'replace')
            if (e.code in (400, 422) or 'content_against_policy' in msg) and i < len(bodies) - 1:
                continue
            raise RuntimeError(f"ElevenLabs ทำเสียงไม่ได้ ({e.code}): {msg[:300]}") from None
    path.write_bytes(data)


def post_text(plan):
    """ชื่อ + คำอธิบาย + แฮชแท็ก ก๊อปไปโพสต์ได้เลย (ผู้ใช้สั่ง: ต่อจากชื่อคลิปทุกคลิป) แฮชแท็กไม่มี # หรือมีช่องว่างก็แก้ให้"""
    tags = plan.get("hashtags") or []
    tags = tags.split() if isinstance(tags, str) else [str(t) for t in tags]
    tags = clean_tags(tags)
    desc = str(plan.get("description") or "").strip()
    q = str(plan.get("comment_q") or "").strip()
    if q and q not in desc and "?" not in desc:  # แคปชันต้องมีคำถามชวนคอมเมนต์เสมอ
        desc = (desc + "\n" + q).strip()
    return "\n\n".join(x for x in (plan["title"], desc, " ".join(tags)) if x)


def clean_tags(tags, cap=5):
    """แฮชแท็ก 3-5 อัน: ตัดแท็กสแปมกว้างๆ (#fyp #viral ...) ตัดซ้ำ ใส่ #น้องหมอ เสมอ (2026-10-31e)"""
    out = []
    for t in tags:
        t = "#" + "".join(str(t).split()).lstrip("#")
        if len(t) > 1 and t.lstrip("#").lower() not in SPAM_TAGS and t not in out:
            out.append(t)
    out = [t for t in out if t != "#น้องหมอ"][:cap - 1]
    return out + ["#น้องหมอ"]


def rclone():
    found = shutil.which("rclone") or next(iter(Path(os.environ.get("LOCALAPPDATA", "")).glob(
        "Microsoft/WinGet/Packages/Rclone.Rclone_*/rclone-*/rclone.exe")), None)
    if not found:
        raise RuntimeError("ยังไม่มี rclone (ตัวอัปขึ้น Google Drive): winget install Rclone.Rclone")
    return str(found)


def upload_clip(path, key, log=print, progress=None):
    """อัปคลิปขึ้น Google Drive โฟลเดอร์ Alumilite แล้วคืนลิงก์ MP4 โดยตรงสำหรับ Buffer
    ใช้ remote "gdrive" ของ rclone ที่ตั้งด้วย OAuth client ของผู้ใช้เอง (client กลางของ rclone โดน Google จำกัดจนอัปไม่ได้)
    key = รหัสงาน ตัวอังกฤษล้วน ชื่อไฟล์ไทยในลิงก์แล้วยุ่ง"""
    exe, dest = rclone(), f"gdrive:Alumilite/{key}.mp4"
    # จำกัดการลองซ้ำ: ถ้า Google ตอบ rateLimitExceeded ค่าเริ่มต้นของ rclone จะวนลองเป็นสิบนาทีจนดูเหมือนค้าง
    size = Path(path).stat().st_size
    try:
        # เวลารอยืดตามขนาดไฟล์: เน็ตช้าสุดที่เจอ ~0.06 MB/วิ คลิป 64 MB ใช้ ~1,000 วิ (2026-11-08 เคยโดนตัดที่ 600 วิ ตอนอัปไป 78%)
        # --bind 0.0.0.0 = บังคับ IPv4: เน็ตเครื่องนี้ไป Google ผ่าน IPv6 ได้ ~0.06 MB/วิ แต่ IPv4 ~7 MB/วิ (วัด 2026-12-03)
        # ก้อน 64M: วัด 100 MB 2 รอบ ก้อน 8M (ค่าเดิม) 9.9-12.6 MB/วิ, 32M ขึ้นไป ~14 MB/วิ
        stream_command([exe, "copyto", str(path), dest, "--bind", "0.0.0.0", "--drive-chunk-size", "64M", "--retries", "2", "--low-level-retries", "3",
                        "--use-json-log", "--stats", "1s", "--stats-log-level", "NOTICE", "--log-level", "INFO"],
                       log=log, progress=progress, timeout=max(600, size // 30_000), total=size)
        log('อัปโหลดเสร็จแล้ว · กำลังขอลิงก์แชร์จาก Google Drive')
        link = run([exe, "link", dest], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120).stdout.strip()
        log('ได้ลิงก์แชร์แล้ว · กำลังตรวจว่าเปิดเป็นไฟล์ MP4 ได้จริง')
        return buffer_publisher.media_url(link)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f'Google Drive ใช้เวลานานเกิน {e.timeout} วินาที จึงหยุดรอบนี้ คลิปยังอยู่ในเครื่อง') from e
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or e.stdout or "").strip()
        if "didn't find section in config file" in detail or 'Config file' in detail and 'not found' in detail:
            raise RuntimeError("ยังไม่ได้เชื่อมต่อ Google Drive ในโปรแกรมนี้ (ไม่พบการตั้งค่าบัญชี gdrive) ต้องเชื่อมต่อบัญชีเดิมก่อน แล้วกดโพสต์ใหม่ คลิปยังอยู่ครบ") from e
        raise RuntimeError("อัปหรือแชร์คลิปบน Google Drive ไม่สำเร็จ: " + (detail[-1200:] or f"รหัสข้อผิดพลาด {e.returncode}")) from e


def chrome():
    found = os.environ.get("CHROME_PATH") or next((p for p in CHROME if Path(p).is_file()), None)
    if not found:
        raise RuntimeError("หา Google Chrome ไม่เจอ (ใช้วาดเฟรมคลิป) ติดตั้ง Chrome หรือตั้ง CHROME_PATH")
    return found


# ปกคลิป (ผู้ใช้เลือกแบบ 3 เมื่อ 2026-11-02): รูปจริงฉากเปิดเต็มจอ + hook ตัวเหลืองใหญ่ + ชื่อคลิป + น้องหมอตกใจมุมขวาล่าง + ลูกศรแดง
# Buffer ส่งรูปปกแยกไม่ได้ (โซเชียลไม่รับ) จึงเก็บไว้คู่คลิปใน final/ ให้ผู้ใช้อัปเองในแอป
COVER_POSES = ("shocked", "gasp", "mindblown")
STICKMAN = True  # ภาพคลิปน้องหมอ: สติ๊กแมนวาดสด (ติ๊กเปลี่ยนในหน้าเว็บ) · พัง = กลับไปใช้ภาพแบบเดิมให้เอง
COVER_NEW_POSE = False  # ฟังก์ชันเสริม (ติ๊กในหน้าเว็บ): ให้ Codex วาดท่าน้องหมอใหม่ทุกปก
NEW_POSES = STUDIO / "assets" / "poses-new"  # ท่าที่ Codex วาด (ตัดพื้นหลังแล้ว) ปกแบบปกติสุ่มใช้ต่อด้วย
COVER_POSE_PROMPT = """Use your image generation tool to draw ONE new pose of the channel mascot in the attached reference images
(nongmor-chibi.png is the official design, the other image is an existing pose for style). Save it as new-pose.png in the current directory.
Keep the character EXACTLY the same design and art style: chibi little GIRL doctor (the mascot is a girl), big head, fluffy silver-white hair with an ahoge, big blue eyes,
round gold glasses, doctor's head mirror on a black headband, oversized white lab coat, black stethoscope, orange bow tie, mint shirt,
navy shorts, white sneakers with cat faces, soft anime cel shading, clean outlines.
The pose goes on the cover of a short clip titled "[[TITLE]]" (hook: "[[HOOK]]"). Invent a NEW strong reaction pose that fits this topic
(shocked, scared, amazed, curious, disgusted... with hands and body language that match the story), different from these existing poses: [[USED]].
Full body, centered, character only, plain pure white background (#FFFFFF), no floor shadow, no text, no extra props. Landscape 16:9 canvas."""


def key_white(src, dst):
    """ตัดพื้นขาวที่ต่อจากขอบรูปให้โปร่งใส แล้วครอปเหลือแค่ตัวละคร (แบบเดียวกับ flood fill จากขอบใน film.js)"""
    from PIL import Image, ImageChops, ImageDraw
    img = Image.open(src).convert("RGB")
    mark = (255, 0, 255)
    for xy in ((0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1)):
        if img.getpixel(xy) != mark:
            ImageDraw.floodfill(img, xy, mark, thresh=40)
    alpha = ImageChops.difference(img, Image.new("RGB", img.size, mark)).convert("L").point(lambda v: 255 if v else 0)
    rgba = Image.new("RGB", img.size, "white")  # ส่วนโปร่งใสเป็นสีขาว ไม่ให้สีม่วงที่ใช้มาร์กซึมขอบตอนย่อรูป
    rgba.paste(img, mask=alpha)
    rgba = rgba.convert("RGBA")
    rgba.putalpha(alpha)
    box = rgba.getbbox()
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < 0.03 * img.width * img.height:
        raise RuntimeError("ตัดพื้นหลังแล้วไม่เหลือตัวละคร")
    rgba.crop(box).save(dst)
    return dst


def codex_pose(work, plan, log=print):
    """ให้ Codex วาดท่าน้องหมอใหม่ที่เข้ากับเรื่อง -> ตัดพื้นหลัง -> เก็บเข้า NEW_POSES คืนชื่อไฟล์ใน work"""
    shutil.copy(STUDIO / "assets" / "nongmor-chibi.png", work / "nongmor-chibi.png")
    style = random.choice(COVER_POSES)
    shutil.copy(STUDIO / "assets" / "poses" / f"{style}.png", work / "style-pose.png")
    used = ", ".join(list(POSES)[:40] + [p.stem for p in sorted(NEW_POSES.glob("*.png"))[-20:]])
    prompt = COVER_POSE_PROMPT.replace("[[TITLE]]", plan["title"]).replace("[[HOOK]]", plan.get("hook") or "").replace("[[USED]]", used)
    log("ปก: ให้ Codex วาดท่าน้องหมอใหม่ (ราว 5-10 นาที)...")
    # ไม่ใช้ --ignore-user-config/-m เหมือน ask_ai: เครื่องมือวาดรูปมากับรุ่นหลักใน config ของผู้ใช้ (ทดสอบแล้ว 2026-11-02)
    r = subprocess.run(["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "workspace-write", "-C", str(work),
                        "-i", "nongmor-chibi.png", "-i", "style-pose.png", "--", prompt],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
    raw = work / "new-pose.png"
    if r.returncode or not raw.is_file():
        raise RuntimeError(f"Codex วาดท่าไม่สำเร็จ: {(r.stdout + r.stderr).strip()[-200:]}")
    NEW_POSES.mkdir(exist_ok=True)
    keep = NEW_POSES / f"{datetime.now():%Y%m%d-%H%M}-{work.name}.png"
    key_white(raw, keep)
    shutil.copy(keep, work / "cover-pose.png")
    log(f"ปก: ได้ท่าใหม่แล้ว เก็บไว้ที่ {keep.relative_to(STUDIO)}")
    return "cover-pose.png"
_OUTLINE = ",".join(f"{x}px {y}px 0 #000" for x in (-9, 0, 9) for y in (-9, 0, 9))


def cover_html(hook, title, photo, pose):
    """หน้า HTML 1080x1920 ของปก (photo/pose = ชื่อไฟล์ในโฟลเดอร์เดียวกัน, photo ว่าง = พื้นมืด)"""
    from html import escape
    size = 190 if len(hook) <= 9 else 150 if len(hook) <= 15 else 120
    words = lambda t: " ".join(f"<span>{escape(w)}</span>" for w in t.split())  # Chrome ตัดคำไทยกลางคำ (นัก|ฆ่า) จึงให้ขึ้นบรรทัดได้แค่ตรงช่องว่าง
    bg = f"url('{escape(photo)}') center/cover" if photo else "linear-gradient(#1b2a3a,#0b0b0b)"
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:1080px;height:1920px;overflow:hidden;background:#0b0b0b;font-family:"Leelawadee UI","Thonburi",sans-serif}}
.bg{{position:absolute;inset:0;background:{bg};filter:saturate(1.35) contrast(1.15)}}
.shade{{position:absolute;inset:0;background:linear-gradient(#000d 0%,#0006 30%,#0000 50%,#000a 100%)}}
.top{{position:absolute;top:110px;left:50px;right:50px;text-align:center}} .top span{{white-space:nowrap}}
h1{{margin:0;font-size:{size}px;line-height:1.05;font-weight:900;color:#FFE11A;transform:rotate(-3deg);text-shadow:{_OUTLINE},0 18px 0 #000}}
h2{{margin:40px 10px 0;font-size:72px;line-height:1.25;font-weight:800;color:#fff;text-shadow:{_OUTLINE.replace('9px', '6px')}}}
.mor{{position:absolute;right:-30px;bottom:40px;height:880px}}
svg{{position:absolute;inset:0}}
</style></head><body><div class="bg"></div><div class="shade"></div>
<div class="top"><h1>{words(hook)}</h1><h2>{words(title)}</h2></div>
<svg viewBox="0 0 1080 1920"><g fill="none" stroke-linecap="round" stroke-linejoin="round">
<path d="M640 1250 C 560 1250, 460 1230, 380 1180" stroke="#fff" stroke-width="40"/><path d="M640 1250 C 560 1250, 460 1230, 380 1180" stroke="#E8202A" stroke-width="24"/>
<path d="M420 1130 L 370 1180 L 435 1215" stroke="#E8202A" stroke-width="24"/>
<ellipse cx="260" cy="1150" rx="210" ry="110" stroke="#E8202A" stroke-width="14" stroke-dasharray="40 16"/></g></svg>
<img class="mor" src="{escape(pose)}">
<script>/* ตัดบรรทัดได้แค่ตรงช่องว่าง ยาวเกินจอก็ย่อตัวอักษรจนพอดี */
for (const e of document.querySelectorAll(".top h1,.top h2")) {{ let f = parseFloat(getComputedStyle(e).fontSize);
  while (e.scrollWidth > e.clientWidth + 2 && f > 48) {{ f -= 6; e.style.fontSize = f + "px"; }} }}</script></body></html>"""


def make_cover(work, plan, segs, log=print):
    """เขียนปก work/cover.png (ก่อน finalize ลบโฟลเดอร์งาน) คืน path หรือ None (ปกพังไม่ทำให้คลิปพัง)"""
    try:
        photo = next((s["image"] for s in segs if s.get("image")), "")
        pose = ""
        if COVER_NEW_POSE:
            try:
                pose = codex_pose(work, plan, log)
            except Exception as e:
                log(f"ปก: {e} · ใช้ท่าเดิมแทน")
        if not pose:  # ปกแบบปกติ: สุ่มจากท่ารีแอกต์ที่ตัดพื้นแล้ว + ท่าที่ Codex เคยวาดเก็บไว้
            pick = random.choice([STUDIO / "assets" / "keyed" / f"{p}.png" for p in COVER_POSES] + sorted(NEW_POSES.glob("*.png")))
            pose = "cover-pose.png"
            shutil.copy(pick, work / pose)
        page = work / "cover.html"
        page.write_text(cover_html(plan.get("hook") or plan["title"], plan["title"], photo, pose), encoding="utf-8")
        target = work / "cover.png"
        subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--window-size=1080,1920", f"--screenshot={target}", page.resolve().as_uri()],
                       check=True, capture_output=True, timeout=90)
        if not target.is_file():
            raise RuntimeError("Chrome ไม่ได้เขียนไฟล์ปก")
        log("ทำปกคลิปแล้ว")
        return target
    except Exception as e:
        log(f"ทำปกคลิปไม่ได้ ({e}) · คลิปยังใช้ได้ตามปกติ")
        return None


PHOTO_PICK_PROMPT = """คลิปเรื่อง: [[TITLE]]
ด้านล่างคือประโยคพูดของแต่ละฉาก และรูปจริงฟรีที่ระบบค้นเจอ (ชื่อไฟล์ | คำอธิบาย | หมวด) เลือกรูปที่ตรงกับ "สิ่งที่ประโยคนั้นพูดถึงจริงๆ" ให้คนดูเห็นแล้วเข้าใจทันที
- รูปต้องเป็นสิ่งเดียวกับในประโยค (สัตว์ชนิดเดียวกัน อวัยวะ/สิ่งของ/สถานที่/บุคคลเดียวกัน) ไม่ใช่แค่มีคำเหมือนกัน
  เช่น ประโยคเรื่องเลือดของปลาหมึก ห้ามใช้รูปเม็ดเลือดคนติดเชื้อมาลาเรีย หรือรูปฟอสซิลแอมโมไนต์ ประโยคเรื่องหัวใจปลาหมึก ห้ามใช้รูปตลาดชื่อ Heart of ...
- ประโยคพูดถึงสัตว์ชนิดไหน รูปต้องเป็นสัตว์ชนิดนั้น (หรือกลุ่มเดียวกัน เช่น นกฮูกชนิดอื่น) รูปกายวิภาคของคนหรือสัตว์อื่นไม่นับว่าตรง (ให้ -1 แล้วเสนอคำค้นใหม่)
  รูปทั่วไปของสัตว์ตัวนั้น (ไม่เห็นส่วนที่ประโยคพูดถึง) ให้ sure 2 ได้เฉพาะเมื่อประโยคพูดถึงตัวสัตว์โดยรวม
- ห้ามรูปคอสเพลย์ ตัวการ์ตูน โลโก้ ภาพวาดยุคเก่าที่ไม่เกี่ยว รูปคนที่ไม่ใช่บุคคลในเรื่อง รูปที่น่ากลัวเกินไปสำหรับเด็ก ไม่มีรูปไหนตรง = -1
- แผนภาพ/ภาพตัดขวางที่ตรงเรื่องใช้ได้ดี ฉากติดกันที่พูดสิ่งเดียวกันใช้รูปเดียวกันได้ (ไม่เกิน 2 ฉาก)
- รูปที่ขึ้นต้นด้วย "ข่าว:" คือภาพหลักจากเว็บข่าวเรื่องนี้ (ผู้ใช้ให้ใช้ก่อน) ถ้าตรงกับประโยคพอๆ กับรูปฟรี ให้เลือกภาพข่าว
- ตั้งเป้ามีรูปจริง [[LO]]-[[HI]] ฉากจาก [[N]] ฉาก ฉากที่ยังไม่มีรูปที่ตรง แต่ประโยคพูดถึงสิ่งที่ถ่ายรูปได้ ใส่คำค้นภาษาอังกฤษใหม่ 2-3 แบบใน "retry"
  (ชื่อเจาะจง ชื่อวิทยาศาสตร์ หรือชื่อบทความ Wikipedia ภาษาอังกฤษ เช่น "Octopus vulgaris", "hemocyanin", "cephalopod gills") ประโยคนามธรรม/ชวนกดติดตามไม่ต้องหารูป
ฉาก:
[[SCENES]]
ตอบเป็น JSON อย่างเดียว: {"picks": [{"scene": 0, "pick": 1, "sure": 3}], "retry": [{"scene": 2, "queries": ["...", "..."]}]}
"sure" = รูปตรงแค่ไหน 1 (พอได้) ถึง 3 (ตรงเป๊ะ) ใส่ทุกฉากที่มีรูปให้เลือก"""
PHOTO_LO, PHOTO_HI = 0.40, 0.55  # สัดส่วนฉากที่มีภาพจริง (ผู้ใช้กำหนด 2026-10-31d)
# 2026-11-03: ภาพข่าวก่อน (ผู้ใช้สั่ง) AI ค้นเว็บหาลิงก์ข่าวที่ภาพหลักตรงฉาก 1 ครั้งต่อคลิป -> ดึงภาพหลักของข่าว -> เป็นตัวเลือกแรกของฉากนั้น
NEWS_LINKS_PROMPT = """คลิปเรื่อง: [[TITLE]]
ค้นเว็บข่าวทั่วโลก ไม่จำกัดประเทศ (เช่น BBC, Reuters, AP, CNN, Al Jazeera, NHK, Guardian, Bloomberg และเว็บข่าวไทย) หาบทความข่าว 8-14 ลิงก์ ที่ภาพหลักของข่าวน่าจะตรงกับฉากด้านล่าง
รวบรวมจากหลายสำนักข่าว (เว็บเดียวกันไม่เกิน 2 ลิงก์) ค้นด้วยคำภาษาอังกฤษด้วยเพื่อเจอข่าวต่างประเทศ
(บุคคล สถานที่ สิ่งของ สัตว์ เหตุการณ์ หรือหัวข้อเดียวกับประโยค) ลิงก์ต้องเป็นหน้าข่าวจริงที่เปิดได้ ไม่ใช่หน้าแรก หน้าค้นหา วิดีโอ หรือโซเชียล
ใส่เลขฉากที่ภาพข่าวนั้นน่าจะใช้ได้ใน "scenes" (หลายฉากได้) ข่าวที่ใช้ได้ทั้งเรื่องใส่ "scenes": []
ฉาก:
[[SCENES]]
ตอบเป็น JSON อย่างเดียว: {"articles": [{"url": "https://...", "scenes": [0, 3]}]}"""
NEWS_PER_SCENE = 3  # ภาพข่าวที่ใส่เป็นตัวเลือกแรกต่อฉาก (ที่เหลือเป็นคลังฟรี)
NEWS_BUDGET = 90  # วินาทีสูงสุดที่ใช้เปิดหน้าข่าวต่อคลิป


def news_image_ok(url):
    from PIL import Image
    with Image.open(io.BytesIO(recap.fetch_bytes(url, 30, True))) as image:
        return min(image.size) >= 300


def news_pool(segs, title, sources, reserve, ai, log):
    """ภาพข่าวของทั้งคลิป: ลิงก์ข่าวที่บทใช้อ้างอิง + ลิงก์ที่ AI ค้นให้ (ระบุฉาก) -> {ฉาก: [รูปข่าว]}, [รูปข่าวที่ใช้ได้ทั้งเรื่อง]"""
    rows = "\n".join(f'ฉาก {i}: "{s.get("text") or " ".join(map(str, s.get("lines", [])))}"' for i, s in enumerate(segs) if i not in reserve)
    sources = [sources] if isinstance(sources, str) else sources if isinstance(sources, list) else []
    sources = [s.get("url") if isinstance(s, dict) else s for s in sources]
    links = []
    try:
        res = ask_ai(NEWS_LINKS_PROMPT.replace("[[TITLE]]", title).replace("[[SCENES]]", rows), ai, web=True, log=log)
        for a in res.get("articles", []) if isinstance(res, dict) else []:
            if isinstance(a, dict) and isinstance(a.get("url"), str):
                links.append((a["url"].strip(), [_num(x, -1) for x in a.get("scenes") or [] if isinstance(a.get("scenes"), list)]))
    except Exception as e:
        log(f"ค้นลิงก์ข่าวสำหรับภาพไม่ได้ ({str(e)[:100]}) · ใช้ภาพจากลิงก์อ้างอิงในบทและคลังฟรี")
    links += [(u.strip(), []) for u in sources if isinstance(u, str) and u.strip().startswith("http")]  # ลิงก์อ้างอิงในบทต่อท้าย
    merged, hosts = {}, {}  # ลิงก์เดียวกัน (อ้างอิงในบท + AI ค้นให้) รวมเลขฉากเข้าด้วยกัน
    for url, scenes in links:
        host = urllib.parse.urlparse(url).netloc.removeprefix("www.")
        if url not in merged and hosts.get(host, 0) >= 3:  # 2026-11-03: รวมจากหลายสำนักข่าว เว็บเดียวกันไม่เกิน 3 ลิงก์
            continue
        if url not in merged:
            hosts[host] = hosts.get(host, 0) + 1
        merged.setdefault(url, set()).update(scenes)
    found, started = [], time.monotonic()
    for url, scenes in list(merged.items())[:20]:
        if time.monotonic() - started > NEWS_BUDGET:
            log(f"ภาพข่าว: ใช้เวลาเกิน {NEWS_BUDGET} วินาที หยุดเปิดข่าวที่เหลือ")
            break
        try:
            photo = recap.news_photo(url)
            if photo and not news_image_ok(photo["url"]):  # ตรวจโหลดได้จริงและไม่เล็กเกินก่อนให้ AI เลือก (ภาพข่าวไม่มีข้อมูลขนาดล่วงหน้า)
                photo = None
        except Exception as e:
            log(f"เปิดข่าวไม่ได้ ({type(e).__name__}) {url[:80]}")
            continue
        if photo:
            found.append((photo, scenes))
    count = {}
    for photo, _ in found:
        count[photo["url"]] = count.get(photo["url"], 0) + 1
    per, general, images = {}, [], set()
    for photo, scenes in found:
        if count[photo["url"]] > 1 or photo["url"] in images:  # ภาพเดียวกันจากหลายข่าว = ป้ายประจำเว็บ ไม่ใช่ภาพข่าวนั้น
            continue
        images.add(photo["url"])
        photo["query"] = title  # ฟิลด์ที่ขั้นเลือกภาพต้องใช้ (กันพังตอน AI เลือกภาพไม่ได้)
        hit = sorted(i for i in scenes if 0 <= i < len(segs) and i not in reserve)
        for i in hit:
            per.setdefault(i, []).append(photo)
        if not hit:
            general.append(photo)
    log(f"ภาพข่าว: ได้ {len(images)} ภาพจาก {len(merged)} ลิงก์ข่าว (ตรงฉาก {len(per)} ฉาก)")
    return per, general

BOARD_PROMPT = """คลิปเรื่อง: [[TITLE]]
ฉากด้านล่างไม่มีภาพจริง น้องหมอจะวาดด้วยมือบนกระดาษ จัด "กระดานวาด" ให้ทุกฉากในรายการ (ตัวเลขในวงเล็บ = ความยาวเสียงพูดของฉากนั้น)
[[RUNS]]
กติกา:
- 1 กระดาน = ฉากติดกันในช่วงเดียวกัน 1-3 ฉากที่พูดเรื่องเดียวกัน รวมฉากสั้นให้กระดานยาวอย่างน้อย 4 วินาทีเมื่อทำได้ ทุกฉากต้องอยู่ในกระดานเดียวพอดี ห้ามข้ามช่วง
- "options" = แบบวาด 2-3 แบบ เรียงจากเหมาะที่สุด {"draw": "ชื่อแบบ", "draw_text": [...]} ใช้ชื่อแบบจากรายการนี้เท่านั้น ในวงเล็บคือรูปแบบ draw_text:
[[GROUPS]]
- กระดานควรยาว 6-11 วิ (รวม 2-3 ฉากที่ติดกัน) มือวาดช้าแบบคนจริง วาดเร็วขึ้นได้ไม่เกิน 1.3 เท่า เวลาวาดโดยประมาณ:
  icon ~4 วิ, number/percent/word ~5 วิ, list หรือ checklist 3 ข้อ ~6 วิ, icons 2 ไอคอน ~7 วิ, icons 3 ไอคอน ~10 วิ, body ~7 วิ, ภาพวาดเฉพาะเรื่อง 15 เส้น ~9 วิ,
  แบบหนัก cause, flow, cycle, mindmap, compare, timeline, steps, venn, layers, scene, shield, spread ~13-16 วิ (ใช้เฉพาะกระดานที่ยาวพอ)
  เลือกแบบที่วาดทันในความยาวกระดานนั้น ทุกกระดานต้องมีแบบเบา (icon, number, list, icons 2 ไอคอน) อย่างน้อย 1 แบบใน options
- ห้ามกระดานโล่ง: icons ใส่ 3 ไอคอนพร้อมป้ายเสมอ list ใส่ 3 ข้อ ใส่ไอคอนนำหน้าได้แบบ "heart:หัวใจ" ไอคอนที่มี:
[[ICONS]]
- draw_text ภาษาไทยสั้น ข้อละไม่เกิน 18 ตัวอักษร ตัวเลขต้องตรงกับบท ห้ามแต่งเพิ่ม แบบเดียวกันไม่เกิน 2 กระดานต่อคลิป
- กระดานสุดท้ายที่ชวนกดไลก์/ติดตาม: icons 3 ไอคอนเต็มกระดาน เช่น ["love:กดไลก์", "bell:กดติดตาม", "cat:ค่าอาหารแมว"]
- "custom" = ภาพวาดเส้นเฉพาะเรื่องที่แบบสำเร็จรูปวาดไม่ได้ (ต้องมี 2-4 กระดาน เลือกกระดานยาว 7 วิขึ้นไปที่พูดถึงสิ่งที่วาดเป็นรูปได้ เช่น ตัวสัตว์ อวัยวะของสัตว์ เครื่องมือ กลไก) ระบบใช้ภาพนี้ก่อน options
  รูปแบบ: {"id": "english-id", "tags": ["english", "words"], "strokes": [{"p": [[x, y], ...], "c": 0-3, "w": 4-12, "closed": true/false, "curve": true/false, "fill": 0-3}], "labels": [{"t": "ป้ายไทย", "x": 0-1, "y": 0-1}]}
  x, y อยู่ในกรอบ 0-1 วาดให้เต็มกรอบ (กว้างอย่างน้อย 0.7 สูงอย่างน้อย 0.5) 6-16 เส้น และไม่เกิน 1.5 เส้นต่อวินาทีของกระดาน (กระดาน 8 วิ ไม่เกิน 12 เส้น) เส้นละ 3-20 จุด "fill" ใส่เฉพาะรูปปิดที่อยากระบายสี ป้ายไม่เกิน 3 อัน
  วาดแบบการ์ตูนเส้นเรียบง่ายที่ดูออกทันทีว่าเป็นอะไร ส่วนที่เล่าถึง (เช่น หัวใจ เหงือก) วาดให้เห็นชัดและมีป้ายชี้
  ตัวอย่าง (ปลา): [[EXAMPLE]]
ตอบเป็น JSON อย่างเดียว: {"boards": [{"segments": [2, 3], "options": [{"draw": "icons", "draw_text": ["heart:หัวใจ", "drop:เลือด", "fish:ปลา"]}, {"draw": "number", "draw_text": ["3", "ดวง", "หัวใจ"]}], "custom": {...}}, {"segments": [5], "options": [...]}]}"""
CUSTOM_PROMPT = """คลิปเรื่อง: [[TITLE]]
น้องหมอจะวาดภาพเส้นด้วยมือบนกระดาษ ช่วยออกแบบ "ภาพวาดเฉพาะเรื่อง" [[NEED]] ภาพ สำหรับกระดานด้านล่าง (เลือกกระดานที่พูดถึงสิ่งที่วาดเป็นรูปได้ เช่น ตัวสัตว์ อวัยวะ โครงสร้าง กลไก เครื่องมือ)
[[BOARDS]]
รูปแบบ: {"id": "english-id", "tags": ["english", "words"], "strokes": [{"p": [[x, y], ...], "c": 0-3, "w": 4-12, "closed": true/false, "curve": true/false, "fill": 0-3}], "labels": [{"t": "ป้ายไทย", "x": 0-1, "y": 0-1}]}
- x, y อยู่ในกรอบ 0-1 วาดให้เต็มกรอบ (กว้างอย่างน้อย 0.7 สูงอย่างน้อย 0.5) 6-16 เส้น เส้นละ 3-20 จุด ไม่ซ้ำจุดเดิม "fill" ใส่เฉพาะรูปปิด (ไม่เกิน 3 รูป) ป้ายไทยสั้น ไม่เกิน 3 อัน
- การ์ตูนเส้นเรียบง่ายที่ดูออกทันทีว่าเป็นอะไร ส่วนที่ประโยคเล่าถึงวาดให้เห็นชัดและมีป้ายชี้ ห้ามตัวหนังสือในเส้น
- จำนวนเส้นห้ามเกินที่บอกไว้ของกระดานนั้น (มือวาดช้าแบบคนจริง เกินแล้ววาดไม่ทัน ระบบจะไม่ใช้ภาพนั้น)
ตัวอย่าง (ปลา 13 เส้น): [[EXAMPLE]]
[[FIX]]ตอบเป็น JSON อย่างเดียว: {"customs": [{"board": 0, "custom": {...}}]}"""
CUSTOM_EXAMPLE = {"id": "fish", "tags": ["fish", "sea"], "strokes": [
    {"p": [[0.12, 0.5], [0.3, 0.28], [0.55, 0.24], [0.74, 0.36], [0.8, 0.5], [0.74, 0.64], [0.55, 0.76], [0.3, 0.72]], "c": 0, "w": 8, "closed": True, "curve": True, "fill": 1},
    {"p": [[0.78, 0.5], [0.97, 0.3], [0.94, 0.5], [0.97, 0.7]], "c": 0, "w": 8, "closed": True, "curve": False, "fill": 2},
    {"p": [[0.25, 0.45], [0.27, 0.42], [0.3, 0.45], [0.27, 0.48]], "c": 0, "w": 6, "closed": True, "curve": True, "fill": 0},
    {"p": [[0.13, 0.55], [0.2, 0.58], [0.26, 0.56]], "c": 0, "w": 5, "curve": True},
    {"p": [[0.38, 0.33], [0.4, 0.5], [0.38, 0.68]], "c": 0, "w": 5, "curve": True},
    {"p": [[0.45, 0.25], [0.52, 0.05], [0.66, 0.3]], "c": 0, "w": 7, "curve": True},
    {"p": [[0.48, 0.74], [0.55, 0.95], [0.64, 0.72]], "c": 0, "w": 7, "curve": True},
    {"p": [[0.5, 0.42], [0.55, 0.38], [0.6, 0.42]], "c": 3, "w": 5, "curve": True},
    {"p": [[0.52, 0.55], [0.57, 0.51], [0.62, 0.55]], "c": 3, "w": 5, "curve": True},
    {"p": [[0.62, 0.47], [0.67, 0.43], [0.72, 0.47]], "c": 3, "w": 5, "curve": True},
    {"p": [[0.05, 0.2], [0.07, 0.17], [0.09, 0.2], [0.07, 0.23]], "c": 2, "w": 4, "closed": True, "curve": True},
    {"p": [[0.1, 0.08], [0.12, 0.05], [0.14, 0.08], [0.12, 0.11]], "c": 2, "w": 4, "closed": True, "curve": True},
    {"p": [[0.02, 0.92], [0.2, 0.88], [0.4, 0.93], [0.6, 0.88], [0.8, 0.93], [0.98, 0.88]], "c": 2, "w": 5, "curve": True}],
    "labels": [{"t": "ครีบ", "x": 0.55, "y": 0.1}]}
HEAVY = {"cause", "flow", "body", "cycle", "mindmap", "compare", "timeline", "steps", "venn", "layers", "scene", "shield", "spread"}
OUTRO = re.compile(r"ติดตาม|กดไลก์|กดไลค์|กดกระดิ่ง|แชร์|ค่าอาหารแมว|คอมเมนต์")
SOFT_END = re.compile(r"(ครับ|คร้าบ|น้า+|นะ|จ้า|ค่ะ|หน่อย)[\s!.~]*$")  # ประโยคปิดท้ายต้องลงหางเสียง/คำอ้อน


def norm_boards(raw):
    """[{"draw", "draw_text"}] หรือ [[draw, text]] -> [[draw, [text...]]] เฉพาะแบบที่มีจริง ไม่ซ้ำ ไม่เกิน 4"""
    boards = []
    for b in raw if isinstance(raw, list) else []:
        if isinstance(b, list) and len(b) == 2:  # ผ่าน clean_plan มาแล้ว (โหลดจาก plan.json)
            b = {"draw": b[0], "draw_text": b[1]}
        if not isinstance(b, dict):
            continue
        d = DRAW_ALIAS.get(str(b.get("draw") or "").strip().lower(), str(b.get("draw") or "").strip().lower())
        t = b.get("draw_text")
        t = [t] if isinstance(t, str) else t if isinstance(t, list) else []
        if d in DRAWS and d not in PHOTO_DRAWS and d not in [x[0] for x in boards]:
            boards.append([d, [x if isinstance(x, list) else str(x).strip() for x in t if x not in ("", None)][:6]])
    return boards[:4]


def clean_plan(plan):
    segs = plan.get("segments") if isinstance(plan, dict) else None
    if not isinstance(plan, dict) or not str(plan.get("title", "")).strip() or not isinstance(segs, list) or len(segs) < 3:
        raise ValueError("AI ส่งบทไม่ครบ (ต้องมีชื่อคลิปและอย่างน้อย 3 ฉาก)")
    for s in segs:
        if not isinstance(s, dict) or not any(str(l).strip() for l in s.get("lines", [])):
            raise ValueError("AI ส่งฉากที่ไม่มีบทพูด")
        if s.get("pose") not in POSES:
            s["pose"] = "base"
    prev = ""
    for s in segs:
        draw = str(s.get("draw") or "").strip().lower()
        draw = DRAW_ALIAS.get(draw, draw)
        draw = draw if draw in DRAWS and draw != prev else ""  # ว่าง = film.js เลือกแบบเองจากประโยค
        text = s.get("draw_text")
        if isinstance(text, str):
            text = [text]
        if not isinstance(text, list):
            text = []
        s["draw"], s["draw_text"], prev = draw, [t if isinstance(t, list) else str(t).strip() for t in text if t not in ("", None)][:6], draw
        if draw and draw not in PHOTO_DRAWS and not s.get("start") and not s.get("photo"):
            s["photo"], s["photo_alt"] = "", []
        # กระดานวาด (2026-10-31c): beat = ชื่อกระดาน, boards = แบบวาดที่ AI จัดอันดับ, custom = ภาพวาดเส้นเฉพาะเรื่อง
        s["beat"] = re.sub(r"[^\w-]", "", str(s.get("beat") or ""))[:12]
        boards = norm_boards(s.get("boards"))
        if draw and draw not in PHOTO_DRAWS and draw not in [x[0] for x in boards]:
            boards.append([draw, s["draw_text"]])
        s["boards"] = boards[:4]
        if not isinstance(s.get("custom"), dict):
            s.pop("custom", None)
        pt = s.get("point")
        s["point"] = [min(1.0, max(0.0, float(v))) for v in pt] if isinstance(pt, list) and len(pt) == 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in pt) else None
    clean_meta(plan)
    return plan


def _num(v, default):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def clean_meta(plan):
    """hook / structure / คำถามชวนคอมเมนต์ / ชื่อ (2026-10-31e) แก้ให้อยู่ในกรอบเสมอ ผ่านซ้ำได้ผลเดิม"""
    segs = plan["segments"]
    n = len(segs)
    title = re.sub(r"\s+", " ", FAKE_NEWS.sub("", no_emoji(str(plan["title"])))).strip(" :-|").lstrip("!！ ")
    while TITLE_SPAM.match(title):
        title = TITLE_SPAM.sub("", title, count=1).strip(" :-|").lstrip("!！ ")
    plan["title"] = title.lstrip("!").strip()  # "!?" ท้ายชื่อเก็บไว้ (สไตล์ที่เจ้าของช่องเลือก)
    # 2026-11-01a: มุมเล่าคงอยู่ตลอดการแก้บท
    angle = plan.get("angle")
    plan["angle"] = {k: str(angle.get(k) or "").strip()[:120] for k in ("belief", "contradiction", "thai_link", "question")} if isinstance(angle, dict) else None
    rv = plan.get("reveal")
    plan["reveal"] = {"answer": str(rv.get("answer") or "").strip()[:80], "scene": _num(rv.get("scene"), 0)} if isinstance(rv, dict) and str(rv.get("answer") or "").strip() else None
    hook = re.sub(r"[A-Za-z]", "", no_emoji(str(plan.get("hook") or ""))).strip()
    plan["hook"] = thai_trim(norm_hook(hook), 40, ellipsis=False)  # 2026-10-31h: ไม่ตัดกลางคำ ยาวเกิน 22 ให้ fix_hook ให้ AI เขียนใหม่
    st = plan.get("structure") if isinstance(plan.get("structure"), dict) else {}
    q = min(max(_num(st.get("question"), n), 2), n)
    st = {"teaser": min(max(_num(st.get("teaser"), 2), 2), n), "twist": min(max(_num(st.get("twist"), round(n * 0.55)), 2), n),
          "payoff": min(max(_num(st.get("payoff"), round(n * 0.45)), 2), n), "loop": min(max(_num(st.get("loop"), q - 1), 2), n), "question": q}
    plan["structure"] = st
    cq = str(plan.get("comment_q") or "").strip()
    if not cq:
        cq = spoken_question(segs)
    plan["comment_q"] = no_emoji(cq)
    ser = plan.get("series")
    plan["series"] = {"part": _num(ser.get("part"), 1), "next": str(ser.get("next") or "")[:120]} if isinstance(ser, dict) and ser.get("next") else None
    tp = plan.get("topic_pick")
    plan["topic_pick"] = tp if isinstance(tp, dict) else None
    return plan


QUESTION_ANY = re.compile(r"ไหม(?!้)|มั้ย|มั๊ย|หรือเปล่า|รึเปล่า|หรือยัง|ยังไง|อย่างไร|ทำไม|แบบไหน|อันไหน|ข้างไหน|ทางไหน|ที่ไหน|ตรงไหน|เมื่อไหร่|เมื่อไร|ได้ป่ะ")
QUESTION_END = re.compile(r"(อะไร|ใคร|กี่\S{0,6}|หรือไม่|ป่ะ|เหรอ|หรอ|ล่ะ)\s*(ครับ|คะ|ค่ะ|นะ|จ๊ะ|จ้ะ|กัน|เลย|บ้าง)*\s*[!.…]*$")


def is_question(text):
    """คำถามจริงไหม: มี "?" หรือ ประโยคย่อยลงท้ายด้วยคำถามภาษาไทย (ไหม/อะไร/ยังไง/...) ใช้ตรวจคำถามชวนคอมเมนต์"""
    text = no_emoji(str(text or "")).strip()
    if "?" in text or "？" in text or QUESTION_ANY.search(text):
        return True
    return any(QUESTION_END.search(p.strip()) for p in re.split(r"[!.…]\s*|\s+", text) if p.strip())


def spoken_question(segs, n=2):
    """คำถามในบทพูด n บรรทัดสุดท้าย (คืนเฉพาะส่วนคำถาม ตัดประโยคขอค่าอาหารแมวที่ต่อท้ายในบรรทัดเดียวกันออก) หรือ ''"""
    lines = [str(l).strip() for s in segs for l in s.get("lines", []) if str(l).strip()][-n:]
    for l in lines:
        if is_question(l):
            q = re.match(r"^(.*?[?？])", l)
            return (q.group(1) if q else l).strip()
    return ""


def _flat(text):
    return re.sub(r"[\s,]", "", no_emoji(str(text or "")))


def spoiler_keys(answer):
    """ตัวที่ห้ามโผล่ก่อนเฉลย: ตัวเลขในคำตอบ (2 หลักขึ้นไป หรือเลข+หน่วย) และตัวคำตอบทั้งก้อน"""
    nums = [re.sub(r"[,\s]", "", x).rstrip(".") for x in re.findall(r"[0-9๐-๙][0-9๐-๙,.]*", str(answer or ""))]
    keys = [x for x in nums if len(x) >= 2]
    whole = _flat(answer)
    return keys + ([whole] if len(whole) >= 4 and whole not in keys else [])


def spoiler_issues(plan):
    """ชื่อคลิป hook และ 2 ประโยคแรกห้ามมีคำตอบ/ตัวเลขเด็ด (plan["reveal"]) · ต้องเฉลยจริงหลังฉาก 3"""
    rv, segs = plan.get("reveal"), plan["segments"]
    if not isinstance(rv, dict) or not rv.get("answer"):
        return ["ไม่ได้ระบุ reveal (คำตอบ/ตัวเลขเด็ดที่ชื่อคลิปแซวไว้ และฉากที่เฉลย)"]
    keys, out = spoiler_keys(rv["answer"]), []
    lines = [" ".join(map(str, s.get("lines", []))) for s in segs]
    for name, text in (("ชื่อคลิป", plan.get("title")), ("hook", plan.get("hook")), ("ประโยคแรก", lines[0] if lines else ""), ("ประโยคที่ 2", lines[1] if len(lines) > 1 else "")):
        hit = [k for k in keys if k in _flat(text)]
        if hit:
            out.append(f"{name}เฉลยคำตอบตั้งแต่ต้น ({hit[0]}) ต้องแซวไว้ก่อน แล้วเฉลยหลังฉาก 3 (ใช้การเปรียบเทียบใกล้ตัวแทน)")
    if rv.get("scene", 0) and rv["scene"] <= 3:
        out.append(f"ฉากเฉลย (reveal) อยู่ฉาก {rv['scene']} ต้องหลังฉาก 3")
    nums = [k for k in keys if re.fullmatch(r"[0-9๐-๙.]+", k)]
    if nums and not any(k in _flat(l) for l in lines[2:] for k in nums):
        out.append(f"บทไม่ได้เฉลย {nums[0]} ที่ชื่อคลิปแซวไว้")
    return out


STIFF = re.compile(r"ดังกล่าว|อย่างไรก็ตาม|นอกจากนี้|ทำการ(?:ศึกษา|วิจัย|ทดลอง|สำรวจ)|ได้รับการ|ส่งผลให้|ส่งผลกระทบ|ซึ่งเป็น|โดยที่|ในขณะที่|เป็นที่น่าสนใจ|"
                   r"ถือ(?:ว่า)?เป็น|มีความ(?:สูง|ยาว|กว้าง|ลึก|เร็ว|หนัก)|ได้(?:ทำการ)?ค้นพบ|เปิดเผยว่า|รายงานว่า|ระบุว่า|กล่าวว่า|จากการศึกษา|ดำเนินการ|อันเนื่องมาจาก|องค์การ")


def stiff_issues(plan):
    """2026-10-31h: สำนวนแปล/ภาษาข่าวในชื่อ hook และ 3 ประโยคแรก (ห้ามเลย) หรือทั้งบทเกิน 2 จุด"""
    lines = [" ".join(map(str, s.get("lines", []))) for s in plan.get("segments", [])]
    out = []
    for name, text in (("ชื่อคลิป", plan.get("title")), ("hook", plan.get("hook")), *((f"ประโยคที่ {i + 1}", l) for i, l in enumerate(lines[:3]))):
        m = STIFF.search(str(text or ""))
        if m:
            out.append(f"{name}ใช้ภาษาแข็ง/สำนวนแปล \"{m.group(0)}\" เขียนใหม่เป็นภาษาพูดแบบเล่าให้เพื่อนฟัง")
    rest = [m.group(0) for l in lines[3:] for m in STIFF.finditer(l)]
    if len(rest) > 2:
        out.append(f"บทใช้ภาษาแข็ง {len(rest)} จุด ({', '.join(dict.fromkeys(rest))}) เปลี่ยนเป็นภาษาพูด")
    return out


# 2026-11-01b: ชื่อต้องชัด / ประโยค 2 ต้องมีเนื้อหา / 3 ประโยคแรกไม่เกิน 40 ตัว / เรื่องตรงแนว
OPEN_MAX = 40
VAGUE_TITLE = re.compile(r"ก่อนใคร|มีใคร|ใครบางคน|บางอย่าง|สิ่งนี้|เรื่องนี้|ไม่(?:ได้)?ธรรมดา|อย่างที่เห็น|ความลับ|ยุคโบราณ|สมัยโบราณ|เรื่องแปลก|สิ่งแปลก")
TITLE_QWORD = re.compile(r"เหรอ|หรอ|ทำไม|ยังไง|อย่างไร|ได้ไง|ไปไหน|ที่ไหน|อะไร|ไหม(?!้)|มั้ย|หรือเปล่า|ใคร|เท่าไหร่|แค่ไหน|กี่")
GENERIC_TWIST = re.compile(r"ไม่(?:ได้)?ธรรมดา|อย่างที่เห็น|อย่างที่คิด|มีอะไรมากกว่า|ไม่ง่ายอย่าง|ลึกกว่าที่|ซับซ้อนกว่าที่|เรื่องนี้|สิ่งนี้|ยังไม่จบ|ไม่ใช่แค่นั้น|แต่เดี๋ยวก่อน")
_FILLER = re.compile(r"แต่|แล้ว|มัน|กันนะ|นะ|ได้ยังไง|ยังไง|ทำไม|จริงๆ|จริงเหรอ|เหรอ|หรอ|เลย|ล่ะ|ครับ|ค่ะ|คะ|อะไร|ไหม|ก็|ดัน|กลับ|นี่|นั่น|เนี่ย|[^\u0e00-\u0e7f]")
VAGUE_SAY = re.compile(r"ไม่ชัด|ไม่รู้|ไม่แน่ใจ|คลุมเครือ|ไม่บอก|อะไรบางอย่าง|บางอย่าง|เรื่องหนึ่ง|บางเรื่อง")


def title_clarity_issues(title):
    t = no_emoji(str(title or "")).strip()
    out = []
    m = VAGUE_TITLE.search(t)
    if m:
        out.append(f'ชื่อคลุมเครือ ("{m.group(0)}") ต้องบอกชัดว่าใคร/อะไรเกิดอะไรขึ้น')
    q = TITLE_QWORD.search(t)
    if not q:
        out.append("ชื่อไม่มีคำถามชัด (ทำไม/ยังไง/ไปไหน/อะไร) ต้องบอกเหตุการณ์แล้วถามทำไม/อย่างไร")
    else:
        what = t[:q.start()] if q.start() > 0 else t[q.end():]
        if len(re.sub(r"[^\u0e00-\u0e7f0-9]|แต่|แล้ว|ถ้าคุณ|มัน", "", what)) < 8:
            out.append("ชื่อไม่บอกว่าเกิดอะไรขึ้น (ส่วนเหตุการณ์สั้นเกิน)")
    return out


def vague_paraphrase(text):
    t = str(text or "").strip()
    return len(re.sub(r"[^\u0e00-\u0e7f0-9]", "", t)) < 10 or bool(VAGUE_SAY.search(t) or VAGUE_TITLE.search(t))


def opening_issues(plan):
    # 2026-11-01a: รายละเอียดข่าวเริ่มได้ตั้งแต่ประโยคที่ 4
    if len(plan.get("segments", [])) < 4:
        return []
    lines = [str(s.get("lines", [""])[0]) for s in plan["segments"][:3]]
    out = []
    if re.search(r"^\s*(?:เมื่อ\s*)?(?:ในปี|ปี\s*[0-9๐-๙]|พ\.?ศ\.?|ค\.?ศ\.?|[0-9๐-๙]{4}|นักวิจัย|นักวิทยาศาสตร์|นักวิทย์|ทีมวิจัย|มหาวิทยาลัย|สถาบัน|องค์การ|ที่ประเทศ|ที่เมือง|ณ\s)", lines[0]):
        out.append("ประโยคแรกขึ้นต้นด้วยปี/สถานที่/นักวิจัย ต้องเปิดด้วยภาพที่สะดุดตาหรือพาคนดูเข้าเหตุการณ์")
    for i, line in enumerate(lines, 1):
        if re.search(r"(?<![0-9])(?:1[5-9]|20|25)[0-9]{2}(?![0-9])|นักวิจัย|นักวิทยาศาสตร์|ทีมวิจัย|มหาวิทยาลัย|สถาบัน|องค์การ", line):
            out.append(f"ประโยคที่ {i} มีรายละเอียดข่าว (ปี/ชื่อ/สถาบัน) ให้ย้ายไปหลังประโยคที่ 3")
    if not is_question(lines[1]) and not re.search(r"แต่|กลับ|ดัน|ทั้งที่|ไม่ใช่|เปล่าเลย|จริงเหรอ|ผิด", lines[1]):
        out.append("ประโยคที่ 2 ต้องเป็นคำถามหรือจุดพลิก")
    if GENERIC_TWIST.search(lines[1]) or len(_FILLER.sub("", lines[1])) < 6:
        out.append("ประโยคที่ 2 ลอยเกินไป ต้องมีเนื้อหาจริงของเรื่อง (ห้ามแบบ \"ไม่ได้ธรรมดาอย่างที่เห็น\")")
    for i, line in enumerate(lines, 1):
        if len(line) > OPEN_MAX:
            out.append(f"ประโยคที่ {i} ยาว {len(line)} ตัวอักษร เกิน {OPEN_MAX}")
    if not is_question(lines[2]) and not re.search(r"เดี๋ยว|เฉลย|ดูให้จบ|คำตอบ|ไปดูกัน|มาดูกัน|ลองเดา|รอดู|รู้ไหม|บอกเลย|อยู่ท้ายคลิป", lines[2]):
        out.append("ประโยคที่ 3 ต้องสัญญาว่าจะเฉลยหรือชวนสงสัยต่อ (เช่น เดี๋ยวเฉลยครับ)")
    return out


# 2026-11-01c: บทปูนโรมันมีประโยคเกริ่นว่าง 5 ประโยคติด คำเตือนซ้ำ 6 ประโยค และไม่มีสรุป (ผู้ใช้ว่างงและไม่มีข้อสรุป)
ANNOUNCE = re.compile(r"หักมุมมาแล้ว|ประเด็นพลิกอยู่|จุดพลิกอยู่|เตรียมเปลี่ยนใจ|อย่าเพิ่งกระพริบ|อย่ากระพริบ|ฟังดีๆ|ฟังให้ดี|อย่าเพิ่งไปไหน|รอดูให้ดี")  # ประกาศโครงเรื่องล้วน
TEASER = re.compile(r"หักมุม(?:คือ)?|ประเด็นพลิก|จุดพลิก(?:คือ)?|ช้าก่อน|เดี๋ยวก่อน|ดูให้จบ")  # คำเกริ่น ใช้ได้ถ้าประโยคเดียวกันมีข้อมูล
HEDGE = re.compile(r"การันตี|ห้ามเหมา|อย่าเหมา|ยังไม่ยืนยัน|ยังไม่ได้ทดสอบ|ยังไม่มีใคร(?:ยืนยัน|พิสูจน์)|ยังพิสูจน์ไม่ได้|ไม่ทั่วทุก|ยังสรุปไม่ได้|อย่าเพิ่งเชื่อ")
SUMMARY = re.compile(r"สรุป(?!แล้วคุณ)|พูดง่ายๆ|ง่ายๆ\s*คือ|คำตอบคือ")
SUMMARY_MIN_SECONDS = 60  # คลิปราว 60 วิขึ้นไปต้องมีฉากสรุป (วัดจาก est_seconds ไม่ใช่จำนวนฉาก)


def is_teaser(line):
    """ประโยคที่แค่เกริ่น/บอกให้รอ: มีคำประกาศโครงเรื่อง หรือมีคำเกริ่นแล้วเหลือเนื้อหาไม่ถึง 8 ตัวอักษรและไม่มีตัวเลข"""
    if ANNOUNCE.search(line):
        return True
    if not TEASER.search(line):
        return False
    rest = _FILLER.sub("", TEASER.sub("", line))
    return len(rest) < 8 and not re.search(r"[0-9๐-๙]", line)


def content_issues(plan):
    """ประโยคเกริ่นที่ไม่มีข้อมูล (หลังฉาก 3 ได้ไม่เกิน 1) · คำเตือนไม่เกิน 2 ประโยค · คลิปยาวต้องมีฉากสรุปก่อนฉากคำถามปิด
    plan["narrative"] (เล่าเรื่อง/สปอยการ์ตูน) = ไม่บังคับฉากสรุป และไม่นับคำเกริ่นในบทพูดตัวละคร (นับเฉพาะคำประกาศโครงเรื่อง)"""
    lines = [" ".join(map(str, s.get("lines", []))) for s in plan.get("segments", [])]
    narrative = bool(plan.get("narrative"))
    out = []
    teasers = [i for i, l in enumerate(lines[3:], 4) if (ANNOUNCE.search(l) if narrative else is_teaser(l))]
    if len(teasers) > 1:
        out.append(f"มีประโยคเกริ่น/บอกให้รอที่ไม่มีข้อมูล {len(teasers)} ประโยค (ฉาก {', '.join(map(str, teasers))}) เปลี่ยนเป็นข้อมูลจริงหรือขั้นของกลไก")
    hedges = [i for i, l in enumerate(lines, 1) if HEDGE.search(l)]
    if len(hedges) > 2:
        out.append(f"พูดคำเตือน/ยังไม่ยืนยัน {len(hedges)} ประโยค (ฉาก {', '.join(map(str, hedges))}) รวมให้เหลือไม่เกิน 2 ประโยค")
    if not narrative and est_seconds(plan) >= SUMMARY_MIN_SECONDS and not any(SUMMARY.search(l) for l in lines[-7:-1]):
        out.append(SUMMARY_ISSUE)
    return out


SUMMARY_ISSUE = "ไม่มีฉากสรุปท้ายคลิป ต้องมีประโยค \"สรุปคือ...\" ตอบคำถามในชื่อคลิปตรงๆ ก่อนฉากวนกลับ"


def number_issues(plan):
    # 2026-11-01a: ตัวเลขที่ใช้ขายชื่อคลิปต้องมีในบทพูดจริง
    numbers = lambda text: set(re.findall(r"[0-9๐-๙]{2,}", _flat(text)))
    spoken = set().union(*(numbers(l) for s in plan.get("segments", []) for l in s.get("lines", [])))
    return [f"ชื่อคลิป/hook มีตัวเลข {n} แต่บทไม่ได้พูด" for n in sorted(numbers(str(plan.get("title", "")) + " " + str(plan.get("hook", ""))) - spoken)]


def check_plan(plan):
    """กฎที่ตรวจด้วยโค้ดได้ คืนรายการปัญหา (ว่าง = ผ่าน)"""
    segs, st, issues = plan["segments"], plan["structure"], []
    tl = len(plan["title"])
    if not 25 <= tl <= 45:
        issues.append(f"ชื่อคลิปยาว {tl} ตัวอักษร ต้อง 25-45")
    issues += stiff_issues(plan)  # 2026-10-31h: ภาษาแข็ง
    issues += opening_issues(plan) + number_issues(plan)  # 2026-11-01a
    issues += title_clarity_issues(plan["title"])  # 2026-11-01b
    issues += content_issues(plan)  # 2026-11-01c
    if not hook_ok(plan.get("hook", ""), plan.get("title", "")):
        issues.append("hook ต้องจบด้วย ! หรือ ? ไม่ซ้ำชื่อคลิปหรือส่วนต้นของชื่อคลิป และไม่เกิน 22 ตัวอักษร")
    issues += spoiler_issues(plan)  # 2026-10-31g: ชื่อ/hook/2 ประโยคแรกห้ามเฉลย (แทนกฎเดิม "ชื่อต้องมีตัวเลข")
    words = len([w for w in re.split(r"\s+", plan["hook"]) if w])
    if not plan["hook"] or len(plan["hook"]) > HOOK_MAX:
        issues.append(f"hook ต้องเป็นภาษาไทย 2-5 คำ ไม่เกิน {HOOK_MAX} ตัวอักษร")
    first = " ".join(map(str, segs[0].get("lines", [])))
    if GREETING.search(first):
        issues.append("ประโยคแรกขึ้นต้นด้วยคำทักทาย/เกริ่น ต้องเปิดด้วยประโยคแซวที่ยังไม่เฉลย")
    if not str(segs[0].get("photo") or segs[0].get("start") or "").strip():
        issues.append("ฉาก 1 ไม่มีคำค้นภาพจริง")
    n = len(segs)
    if not 0.4 <= st["twist"] / n <= 0.7:
        issues.append(f"จุดหักมุมอยู่ฉาก {st['twist']}/{n} ควรอยู่ราว 50-60% ของคลิป")
    if not plan["comment_q"] or not is_question(plan["comment_q"]):
        issues.append("ไม่มีคำถามชวนคอมเมนต์ท้ายคลิป")
    last = " ".join(map(str, segs[-1].get("lines", [])))
    if not spoken_question(segs):  # 2026-10-31f: คำถามแบบไหนก็ได้ใน 2 บรรทัดสุดท้าย (ไม่ต้องตรงตัวอักษรกับ comment_q ในแคปชัน)
        issues.append("คำถามชวนคอมเมนต์ไม่ได้อยู่ในบทพูดท้ายคลิป")
    if not re.search(r"ค่าอาหารแมว|อาหารแมว|ข้าวแมว|แมว", last):
        issues.append("ฉากสุดท้ายไม่มีประโยคขอค่าอาหารแมว (กติกาผู้ใช้)")
    elif not SOFT_END.search(last):  # 2026-11-02 ผู้ใช้ว่า "กดไลก์ค่าอาหารแมวด้วย" แข็งเหมือนสั่ง
        issues.append("ประโยคขอค่าอาหารแมวแข็งเหมือนสั่ง ต้องอ้อนน่ารักและลงท้ายหางเสียง เช่น ...หน่อยน้า / ...นะครับ / ขอบคุณครับ")
    tags = plan.get("hashtags") or []
    tags = tags.split() if isinstance(tags, str) else tags
    if not 3 <= len(clean_tags(tags)) <= 5:
        issues.append("แฮชแท็กต้องมี 3-5 อัน")
    return issues


COLLAB_AUTO = (90, 150)  # รวมพลัง 3 AI ไม่ได้ตั้งความยาว = เรื่องยาว 90-150 วิ (ผู้ใช้ตั้งเองชนะเสมอ)


def length_target(seconds, collab=False):
    """(โหมด, วินาทีต่ำสุด, สูงสุด) seconds ว่าง/0 = อัตโนมัติ 45-75 วิ · ใส่เอง = ตามนั้น ±10% (ต่ำสุด 15 วิ)"""
    try:
        s = int(float(seconds or 0))
    except (TypeError, ValueError):
        s = 0
    if s <= 0:
        return ("auto",) + (COLLAB_AUTO if collab else AUTO_SECONDS)
    s = max(MIN_SECONDS, s)
    return "explicit", s, s


# 2026-11-01c: คลิปยาวเติมเวลาด้วยข้อมูลจริง (กลไก ตัวอย่าง หลักฐาน) ไม่ใช่ประโยคเร้าอารมณ์ คำเตือนซ้ำ หรือพูดซ้ำ
LONG_RULE = ("\n- คลิปยาว: ทุก 20-30 วินาทีต้องมีข้อมูลใหม่จริงที่ทำให้ร้อง \"ห๊ะ\" (ตัวเลข หลักฐาน ตัวอย่าง หรือขั้นของกลไก) ยังต้องมี hook ทีเซอร์ หักมุมหลัก ฉากสรุป"
             " และเปลี่ยนภาพทุก 5-8 วินาที เหมือนคลิปสั้น ถ้าข้อมูลจริงไม่พอ ให้ขยายการอธิบายกลไกทีละขั้นและยกตัวอย่างใกล้ตัว ห้ามพูดซ้ำ ห้ามเติมคำเตือนทั่วไปหรือประโยคเร้าอารมณ์")


def length_rule(mode, lo, hi):
    if mode == "auto" and hi > AUTO_SECONDS[1]:  # รวมพลัง: เรื่องยาว
        return (f"- ความยาว: ผู้ใช้ไม่ได้กำหนด (โหมดรวมพลัง เรื่องยาว) เลือกเองระหว่าง {lo}-{hi} วินาที (บทรวม {lo * CHARS_PER_SEC}-{hi * CHARS_PER_SEC} ตัวอักษร) ตามขนาดเรื่อง ห้ามยืดน้ำ"
                + LONG_RULE + "\n" + SERIES_RULE)
    if mode == "auto":
        return (f"- ความยาว: ผู้ใช้ไม่ได้กำหนด เลือกเองระหว่าง {lo}-{hi} วินาที (บทรวม {lo * CHARS_PER_SEC}-{hi * CHARS_PER_SEC} ตัวอักษร) ตามขนาดเรื่อง"
                " เรื่องประเด็นเดียว 45-55 วินาที เรื่องหลายขั้น 60-75 วินาที ห้ามยืดน้ำ\n" + SERIES_RULE)
    return (f"- ความยาว: ผู้ใช้กำหนดเอง {lo} วินาที บทรวมใกล้เคียง {lo * CHARS_PER_SEC} ตัวอักษร ขาดหรือเกินได้ไม่เกิน 10% ห้ามย่อหรือยืดเกินนี้"
            " ห้ามยืดน้ำ ห้ามพูดซ้ำ" + (LONG_RULE if lo > 90 else ""))


EXPAND_PROMPT = """บทคลิปด้านล่างสั้นไป {got} ตัวอักษร ผู้ใช้ต้องการ {want} ตัวอักษร (คลิป {seconds} วินาที)
เพิ่มฉากเนื้อหาจริงที่ตรวจสอบได้ (รายละเอียด ตัวอย่าง ตัวเลข ขั้นของกลไก) ให้ได้ {low}-{high} ตัวอักษร ห้ามยืดน้ำหรือพูดซ้ำ ห้ามเติมประโยคเกริ่น/บอกให้รอ หรือคำเตือนซ้ำ
ถ้าบทมี "research" ให้ใช้ข้อเท็จจริงในนั้นที่ยังไม่ได้พูดก่อน
คงฉาก 1 (cold open) ฉากทีเซอร์ ฉากสรุป ฉากวนกลับ และฉากสุดท้าย (คำถามชวนคอมเมนต์ + ขอค่าอาหารแมว) ไว้เหมือนเดิม (ยังไม่มีฉากสรุป "สรุปคือ..." ให้เพิ่มก่อนฉากวนกลับ) ฉากละ 1 ประโยคไม่เกิน 40 ตัวอักษร
แต่ละฉากใช้รูปแบบเดิม (lines, pose, photo, photo_alt, beat, boards, word) แก้ "structure" ให้ตรงเลขฉากใหม่ (หักมุมหลักอยู่ราว 50-60%)
ตอบเป็น JSON เดิมทั้งก้อน (title, hook, comment_q, structure, description, hashtags, sources, segments) อย่างเดียว:
{plan}"""

REVIEW_PROMPT = OPENING_RULES + """ตรวจบทคลิปสั้นด้านล่างก่อนทำคลิปจริง (ความซื่อสัตย์ต่อคนดูสำคัญที่สุด)
1) hook ("hook") และชื่อคลิป ("title") สัญญาอะไรไว้ บทพูดเฉลยครบจริงไหม ถ้าไม่ครบให้แก้ชื่อ/hook ให้ตรงกับที่บทเฉลยจริง (ห้ามแต่งข้อเท็จจริงเพิ่ม)
2) ชื่อคลิป 25-45 ตัวอักษร ตามสไตล์ด้านล่าง ห้ามคำว่า "ข่าวด่วน" ห้ามขึ้นต้น "ช็อก!" ห้ามเกินจริง ห้ามอีโมจิ
3) hook ภาษาไทย 2-5 คำ ไม่เกิน 22 ตัวอักษร (นับเว้นวรรค) สไตล์เดียวกับชื่อ แซวเรื่องเดียวกับประโยคแรก
3.1) ห้ามเฉลย: ถ้าชื่อคลิป hook ประโยคแรก หรือประโยคที่ 2 บอกคำตอบ/ตัวเลขเด็ดไปแล้ว ให้เขียนใหม่แบบแซว (ประโยคใหม่ส่งใน "lines")
     แล้วให้ตัวเลขจริงไปโผล่ในฉากเฉลยหลังฉาก 3 แทน ส่ง "reveal" = {{"answer": "คำตอบ/ตัวเลขเด็ด", "scene": เลขฉากที่เฉลย}}
3.2) ภาษา: ถ้าชื่อ hook หรือ 3 ประโยคแรกเป็นสำนวนแปล/ภาษาข่าว/ทางการ ให้เขียนใหม่เป็นภาษาพูดไทยธรรมชาติ (อ่านออกเสียงแล้วต้องเหมือนคนไทยพูดจริง)
3.3) ใกล้ตัว: ถ้าชื่อคลิปและประโยคแรกไม่มีทั้งการเทียบกับของที่คนไทยรู้จัก และไม่ได้พาคนดูเข้าไปในเหตุการณ์ ("ถ้าคุณ…") ให้เขียนใหม่ (ยังห้ามเฉลย)
     ส่ง "stiff" = รายการคำ/วลีแข็งที่เจอ และ "relatable" = true/false (หลังแก้แล้ว)
""" + TITLE_STYLE.replace("{", "{{").replace("}", "}}") + """
4) แคปชัน: บรรทัดแรกชวนสงสัยไม่เฉลย บรรทัดสองคำถามชวนคอมเมนต์ แฮชแท็ก 3-5 อัน (กว้างภาษาไทย 2 + เรื่องเฉพาะ 1-2 + #น้องหมอ) ไม่มีแท็กสแปม
5) structure เลขฉากถูกต้อง: teaser = ฉากทีเซอร์ (ปกติ 2), twist = หักมุมหลัก (50-60%), payoff = ฉากเฉลย, loop = ฉากวนกลับหาประโยคแรก, question = ฉากคำถามชวนคอมเมนต์
6) ถ้าประโยคแรกทักทาย/เกริ่น หรือขาดคำถามชวนคอมเมนต์ในฉากสุดท้าย ให้แก้บทพูดฉากนั้น (ฉากละ 1 ประโยคไม่เกิน 40 ตัวอักษร อักษรไทยล้วน ฉากสุดท้ายต้องยังมีประโยคขอค่าอาหารแมว)
7) ถ้าโค้ดเจอประโยคเกริ่นที่ไม่มีข้อมูล คำเตือนเกิน 2 ประโยค หรือไม่มีฉากสรุป ให้เขียนประโยคฉากนั้นใหม่ใน "lines" เป็นข้อเท็จจริงใน "research" ที่บทยังไม่ได้พูด ขั้นของกลไก หรือประโยคสรุป "สรุปคือ..." (ห้ามแต่งข้อเท็จจริงเพิ่ม ห้ามพูดซ้ำประโยคอื่น)
ปัญหาที่โค้ดตรวจเจอ: {issues}

ตอบ JSON อย่างเดียว ใส่เฉพาะช่องที่ต้องแก้:
{{"honest": true/false, "notes": "สรุปสั้นๆ", "stiff": ["วลีแข็งที่เจอ"], "relatable": true/false, "title": "...", "hook": "...", "reveal": {{"answer": "...", "scene": 0}}, "description": "...", "hashtags": ["#..."], "comment_q": "...?",
 "structure": {{"teaser": 2, "twist": 0, "payoff": 0, "loop": 0, "question": 0}}, "lines": {{"เลขฉาก": ["ประโยคใหม่"]}}}}

บท:
{plan}"""


def seg_seconds(text):
    """เวลาพูดของ 1 ฉาก (ประมาณจากความยาวประโยค ใช้ก่อนมีเสียงจริง)"""
    return SEG_BASE + SEG_PER_CHAR * len(str(text))


def est_seconds(plan):
    """ความยาวคลิปโดยประมาณจากบท (สูตรเดียวกับ dry run และตอนเช็กความยาว) = ก่อนพูด + ทุกฉาก + ช่องว่างระหว่างฉาก"""
    texts = [no_emoji(" ".join(str(l).strip() for l in s.get("lines", []))) for s in plan.get("segments", []) if isinstance(s, dict)]
    return round(LEAD + sum(seg_seconds(t) for t in texts) + GAP * max(0, len(texts) - 1), 1)


def length_window(mode, lo, hi):
    """ช่วงที่ยอมรับ (วินาที): ตั้งเอง = ±5% · อัตโนมัติ = lo-5% ถึง hi+5%"""
    return (lo * (1 - LENGTH_TOL), hi * (1 + LENGTH_TOL))


LENGTH_PROMPT = """บทคลิปด้านล่างยาวประมาณ {got} วินาที แต่ต้องยาว {want} วินาที{who} ({tol})
{how}
ตอนนี้บทพูดรวม {chars} ตัวอักษร {nseg} ฉาก ต้องเป็นราว {target} ตัวอักษร (ระหว่าง {low}-{high} ตัวอักษร)
คงฉาก 1 (cold open) ฉากทีเซอร์ ฉากสรุป ("สรุปคือ..." ถ้ายังไม่มีและคลิปยาว 60 วินาทีขึ้นไปให้เพิ่ม 1 ฉากก่อนฉากวนกลับ) ฉากวนกลับ และฉากสุดท้าย (คำถามชวนคอมเมนต์ลงท้าย "?" + ขอค่าอาหารแมว) ไว้ ห้ามเปลี่ยน title, hook, comment_q
ฉากละ 1 ประโยคไม่เกิน 40 ตัวอักษร แต่ละฉากใช้รูปแบบเดิม (lines, pose, photo, photo_alt, beat, boards, word) แก้ "structure" ให้ตรงเลขฉากใหม่ (หักมุมหลักอยู่ราว 50-60%)
ตอบเป็น JSON เดิมทั้งก้อน (title, hook, comment_q, structure, description, hashtags, sources, segments) อย่างเดียว:
{plan}"""
LENGTH_HOW = {"expand": "เพิ่มฉากเนื้อหาจริงที่ตรวจสอบได้ (รายละเอียด ตัวอย่าง ตัวเลข ขั้นของกลไก) จากเรื่องเดิม ใช้ข้อเท็จจริงใน \"research\" ที่ยังไม่ได้พูดก่อน (ถ้ามี)"
                        " ห้ามยืดน้ำ ห้ามพูดซ้ำ ห้ามเติมประโยคเกริ่น/บอกให้รอ หรือคำเตือนซ้ำ ห้ามแต่งข้อเท็จจริงที่ไม่แน่ใจ",
              "trim": "ตัดรายละเอียดรอง ประโยคซ้ำความ และประโยคเกริ่นที่ไม่มีข้อมูลออก ลบฉากที่ไม่จำเป็นได้ เก็บข้อเท็จจริงหลัก จุดหักมุม ฉากเฉลย ฉากอธิบายกลไก และฉากสรุปไว้"}


def _issue_kinds(issues):
    return {re.sub(r"[0-9/]+", "", x)[:14] for x in issues}


def enforce_length(plan, mode, lo, hi, ai, log):
    """หลังขั้นสุดท้าย (ตรวจ hook/ชื่อแล้ว): ความยาวต้องอยู่ในช่วง ±5% ของที่ผู้ใช้ตั้ง (อัตโนมัติ = 45-75 วิ ±5%)
    ไม่อยู่ = ให้ AI เติม/ตัดอีก 1 รอบ รับผลเฉพาะเมื่อใกล้เป้ากว่าเดิมและไม่ทำให้กฎอื่นพังเพิ่ม (2026-10-31f)"""
    got = est_seconds(plan)
    w_lo, w_hi = length_window(mode, lo, hi)
    info = {"est": got, "window": [round(w_lo, 1), round(w_hi, 1)], "pass": None}
    if w_lo <= got <= w_hi:
        log(f"ความยาวหลังตรวจ: ≈ {got:.0f} วิ อยู่ในช่วง {w_lo:.0f}-{w_hi:.0f} วิ")
        plan["length_check"] = info
        return plan
    want = lo if mode == "explicit" else (lo * 1.05 if got < w_lo else hi * 0.95)
    how = "expand" if got < w_lo else "trim"
    chars = recap.script_chars(plan)
    target = int(chars * want / max(1.0, got))
    log(f"ความยาวหลังตรวจ ≈ {got:.0f} วิ นอกช่วง {w_lo:.0f}-{w_hi:.0f} วิ · ให้ AI {'เติม' if how == 'expand' else 'ตัด'}อีก 1 รอบ (เป้า ≈ {want:.0f} วิ)")
    before = check_plan(plan)
    try:
        res = ask_ai(LENGTH_PROMPT.format(got=round(got), want=round(want), who=" (ผู้ใช้กำหนดเอง)" if mode == "explicit" else "",
                                          tol="ขาดหรือเกินได้ไม่เกิน 5%", how=LENGTH_HOW[how], chars=chars, nseg=len(plan["segments"]),
                                          target=target, low=int(target * 0.97), high=int(target * 1.03),
                                          plan=json.dumps({k: plan.get(k) for k in ("title", "hook", "angle", "reveal", "comment_q", "structure", "description", "hashtags", "sources", "research", "segments")},
                                                          ensure_ascii=False)), ai, log=log)
        segs = res.get("segments") if isinstance(res, dict) else None
        if not isinstance(segs, list) or len(segs) < 3:
            raise ValueError("ไม่ได้ฉากกลับมา")
        new = {**plan, "segments": segs}
        if isinstance(res.get("structure"), dict):
            new["structure"] = res["structure"]
        new = clean_plan(new)
        for k in ("title", "hook", "angle", "reveal", "title_pick", "comment_q", "description", "hashtags"):  # ช่องที่ตรวจแล้ว คงของเดิม
            new[k] = plan.get(k)
        clean_meta(new)
        now = est_seconds(new)
        after = check_plan(new)
        worse = _issue_kinds(after) - _issue_kinds(before) - _issue_kinds([SUMMARY_ISSUE])  # 2026-11-01c: ฉากสรุปขึ้นกับความยาว ไม่นับว่าทำกฎพัง
        if abs(now - want) < abs(got - want) and not worse:
            plan = new
            info.update({"pass": how, "est": now})
            log(f"ความยาวหลัง{'เติม' if how == 'expand' else 'ตัด'}: ≈ {now:.0f} วิ" + ("" if w_lo <= now <= w_hi else f" (ยังนอกช่วง {w_lo:.0f}-{w_hi:.0f} วิ)"))
        else:
            info["pass"] = how + "-rejected"
            log(f"บทที่{'เติม' if how == 'expand' else 'ตัด'}ไม่ดีขึ้น (≈ {now:.0f} วิ" + (f" · ทำกฎพัง: {'; '.join(sorted(worse))}" if worse else "") + ") ใช้บทเดิม")
    except Exception as e:
        info["pass"] = how + "-failed"
        log(f"{'เติม' if how == 'expand' else 'ตัด'}บทไม่สำเร็จ ({str(e)[:120]}) ใช้บทเดิม")
    plan["length_check"] = info
    return plan


HOOK_PROMPT = """ข้อความ hook ตัวใหญ่บนจอช่วง 2 วินาทีแรกของคลิปยาวเกิน: "{hook}" ({n} ตัวอักษร ต้องไม่เกิน {max})
ประโยคแรกของคลิป: "{line1}" · ชื่อคลิป: "{title}"
เขียน hook ใหม่ 3 แบบ ภาษาไทย 2-5 คำ แต่ละแบบไม่เกิน {max} ตัวอักษร (นับเว้นวรรคด้วย) ตัวเลขอารบิกได้ ห้ามอีโมจิ ห้ามตัวอังกฤษ
ต้องลงท้ายด้วย ! หรือ ? และไม่ซ้ำชื่อคลิปหรือส่วนต้นชื่อคลิป ความหมายเดิม จริงตามบท ห้ามเกินจริง สไตล์เดียวกับชื่อคลิป: แซวเรื่องของประโยคแรก ไม่เฉลยคำตอบ{avoid} ภาษาพูด ใช้ "!?" หรือ "…" ได้
ตัวอย่างดี: "ลิ้นปลาหายไปไหน!?" "นึกว่าแก๊สรั่ว!?" ตัวอย่างแย่: "สายฟ้ายาว 829 กิโลเมตร" (เฉลยตัวเลข)
ตอบ JSON อย่างเดียว: {{"hooks": ["...", "...", "..."]}}"""


_THAI_MARK = "\u0e31\u0e34-\u0e3a\u0e47-\u0e4e"  # สระบน/ล่าง วรรณยุกต์ (เกาะตัวหน้า)


def _base_len(chunk):
    return len(re.sub(f"[{_THAI_MARK}]", "", chunk))


def norm_hook(h):
    """2026-10-31h: จัดเว้นวรรคแปลกๆ ใน hook ("ห้าง นึกว่า แก๊สรั่ว!?" -> "ห้างนึกว่าแก๊สรั่ว!?")
    ยุบช่องว่างซ้ำ · ไม่เว้นหน้าเครื่องหมาย · คำไทยสั้น (≤4 ตัวหลัก) ไม่เว้นแยกจากคำข้างเคียง · เว้นหลัง ? ! … และรอบตัวเลขคงไว้"""
    h = re.sub(r"\s+", " ", str(h or "")).strip()
    h = re.sub(r" +(?=[!?…,.)])", "", h)
    parts = h.split(" ")
    out = parts[:1]
    for prev, p in zip(parts, parts[1:]):
        a = out[-1]
        thai = lambda s: bool(s) and re.fullmatch(f"[\u0e01-\u0e2e\u0e30-\u0e3a\u0e40-\u0e4e!?…]+", s) and re.match("[\u0e01-\u0e4e]", s[0])
        if thai(a) and thai(p) and not re.search(r"[!?…]$", a) and (_base_len(re.sub(r"[!?…]", "", prev)) <= 4 or _base_len(re.sub(r"[!?…]", "", p)) <= 4):
            out[-1] = a + p
        else:
            out.append(p)
    return " ".join(out)


def _thai_tokens(text):
    """ตัดคำไทย: ใช้ pythainlp ถ้ามี ไม่มี = แบ่งที่เว้นวรรค/เครื่องหมาย"""
    try:
        from pythainlp.tokenize import word_tokenize
        toks = word_tokenize(text, engine="newmm", keep_whitespace=True)
        if "".join(toks) == text:
            return toks, "pythainlp"
    except Exception:
        pass
    return re.findall(r"\s+|[!?…,.]+|[^\s!?…,.]+", text), "เว้นวรรค"


def _safe_cut(text, limit):
    """ตัดสำรองสุดท้าย (ไม่มีขอบคำให้ตัด): ไม่ตัดหน้าสระ/วรรณยุกต์ และไม่ทิ้งสระหน้า (เ แ โ ใ ไ) ไว้ท้าย"""
    i = min(limit, len(text))
    while i > 1 and ((i < len(text) and re.match(f"[{_THAI_MARK}\u0e30\u0e32\u0e33\u0e45]", text[i])) or re.match("[\u0e40-\u0e44]", text[i - 1])):
        i -= 1
    return text[:i]


def thai_trim(text, limit, ellipsis=True):
    """2026-10-31h: ย่อข้อความให้ไม่เกิน limit ตัวอักษรโดยตัดที่ขอบคำเท่านั้น (ห้ามตัดกลางคำ) ตัดแล้วต่อ "…" ถ้ายังพอ"""
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    room = limit - (1 if ellipsis else 0)
    toks, _ = _thai_tokens(text)
    out = ""
    for t in toks:
        if len((out + t).rstrip()) > room:
            break
        out += t
    out = out.rstrip(" ,.")
    if not out:  # คำแรกคำเดียวยาวเกิน
        out = _safe_cut(text, room)
    if ellipsis and not re.search(r"[!?…]$", out):
        out += "…"
    return out


def hook_ok(h, title=""):
    # 2026-11-01a: hook ต้องจบด้วยเครื่องหมายและไม่ซ้ำชื่อหรือหัวชื่อ
    return bool(h) and len(h) <= HOOK_MAX and not re.search(r"[A-Za-z]", h) and bool(re.search(r"[!?]$", h)) and not (title and _flat(title).startswith(_flat(h)))


def short_hook(h):
    """ย่อ hook โดยไม่เรียก AI (ตัวสำรอง): จัดเว้นวรรค -> ตัดเว้นวรรคระหว่างคำไทย -> ตัดที่ขอบคำ (pythainlp ถ้ามี) ห้ามตัดกลางคำ (2026-10-31h)"""
    h = norm_hook(h)
    joined = re.sub(r"(?<=[^\s0-9]) (?=[^\s0-9])", "", h)
    h = h if len(h) <= HOOK_MAX else joined if len(joined) <= HOOK_MAX else thai_trim(h, HOOK_MAX)
    # 2026-11-01a: เผื่อเครื่องหมายโดยตัดเฉพาะขอบคำ
    if not re.search(r"[!?]$", h):
        h = h.rstrip("…").rstrip()  # ไม่ให้เป็น "…!?"
        for end in ("!?", "?", "!"):
            if len(h) + len(end) <= HOOK_MAX:
                return h + end
        h = thai_trim(h, HOOK_MAX - 2).rstrip("…").rstrip() + "!?"
    return h


def fix_hook(plan, ai, log):
    """hook ยาวเกิน 22 ตัว: ให้ AI เขียนใหม่ให้สั้นลงสูงสุด 2 รอบ (เลือกแบบแรกที่ผ่าน) ไม่ได้ = ตัวสำรอง short_hook ตัดที่ขอบคำ (2026-10-31h)"""
    h = norm_hook(plan.get("hook") or "")
    if h != (plan.get("hook") or ""):
        plan["hook"] = h
    if hook_ok(h, plan.get("title", "")):
        return plan
    line1 = " ".join(map(str, plan["segments"][0].get("lines", [])))
    new, tried = "", []
    ans = (plan.get("reveal") or {}).get("answer") or ""
    for attempt in range(2):
        try:
            again = "" if not tried else "\nรอบก่อนยาวเกินหรือเฉลย: " + " · ".join(f'"{x}" ({len(x)} ตัว)' for x in tried[-3:]) + f" เขียนให้สั้นกว่านี้ ไม่เกิน {HOOK_MAX} ตัวจริงๆ (ใช้คำน้อยลง ไม่ใช่ตัดคำ)"
            res = ask_ai(HOOK_PROMPT.format(hook=h, n=len(h), max=HOOK_MAX, line1=line1, title=plan.get("title", ""), avoid=f' ห้ามมี "{ans}"' if ans else "") + again, ai, log=log)
            hooks = res.get("hooks") if isinstance(res, dict) else None
            for x in hooks if isinstance(hooks, list) else []:
                x = norm_hook(no_emoji(str(x)))
                if hook_ok(x, plan.get("title", "")) and not any(k in _flat(x) for k in spoiler_keys(ans)):
                    new = x
                    plan["hook_ai"] = recap.LAST_AI if ai in ("auto", "collab") else ai
                    break
                tried.append(x)
        except Exception as e:
            log(f"ให้ AI เขียน hook ใหม่ไม่ได้ (รอบ {attempt + 1}: {str(e)[:100]})")
        if new:
            break
    if not new:
        new = short_hook(h if h else line1)
        log(f"AI เขียน hook สั้นพอไม่ได้ 2 รอบ · ใช้ตัวสำรองตัดที่ขอบคำ ({_thai_tokens(h)[1]})")
    if new and new != h:
        log(f"hook ยาว {len(h)} ตัว · เขียนใหม่เป็น \"{new}\" ({len(new)} ตัว)")
        plan["hook"] = new
    return plan


def fit_script(plan, mode, lo, hi, ai, log):
    """ให้ความยาวบทตรงที่ผู้ใช้ตั้ง: ยาวเกิน 10% ย่อ 1 รอบ / สั้นกว่า 85% เติม 1 รอบ (เดิมย่ออย่างเดียว คลิปยาวที่ตั้งเองจึงสั้นกว่าที่สั่ง)"""
    want_lo, want_hi = lo * CHARS_PER_SEC, hi * CHARS_PER_SEC
    got = recap.script_chars(plan)
    if got > want_hi * 1.1:
        plan = clean_plan(fit_length(plan, int(want_hi * 0.97) // recap.CHARS_PER_SEC, ai, log))
    elif got < want_lo * 0.85:
        want = want_lo if mode == "explicit" else (want_lo + want_hi) // 2
        log(f"บทสั้น {got} ตัวอักษร ต่ำกว่าเป้า {want} ให้ AI เติมเนื้อหา...")
        try:
            more = ask_ai(EXPAND_PROMPT.format(got=got, want=want, seconds=want // CHARS_PER_SEC, low=int(want * 0.95), high=int(want * 1.08),
                                               plan=json.dumps(plan, ensure_ascii=False)), ai, log=log)
            more = clean_plan({**plan, **more}) if isinstance(more, dict) and more.get("segments") else None
            if more and recap.script_chars(more) > got:
                plan = more
        except Exception as e:  # เติมไม่สำเร็จ ใช้บทเดิม
            log(f"เติมบทไม่สำเร็จ ({e}) ใช้บทเดิม")
    got = recap.script_chars(plan)
    log(f"ความยาวบท: {got} ตัวอักษร ≈ {est_seconds(plan):.0f} วินาที (" +
        ("อัตโนมัติ 45-75 วิ" if mode == "auto" else f"ผู้ใช้กำหนด {lo} วิ") + ")")
    return plan


def review_plan(plan, ai, log):
    """AI ตรวจ hook/ชื่อ/แคปชัน ว่าเฉลยจริง ไม่หลอก แล้วแก้เฉพาะช่องที่ผิด (ผิดพลาด = ใช้บทเดิม)"""
    issues = check_plan(plan)
    try:
        fix = ask_ai(REVIEW_PROMPT.format(issues="; ".join(issues) or "-", plan=json.dumps(
            {k: plan.get(k) for k in ("title", "hook", "angle", "reveal", "comment_q", "structure", "description", "hashtags")} |
            {"segments": [{"scene": i, "lines": s.get("lines"), "photo": s.get("photo", "")} for i, s in enumerate(plan["segments"], 1)]} |
            ({"research": {k: (plan.get("research") or {}).get(k) for k in ("answer", "mechanism", "facts")}} if plan.get("research") else {}),
            ensure_ascii=False)[:14000]), ai, log=log)
    except Exception as e:
        log(f"ตรวจ hook/ชื่อคลิปไม่สำเร็จ ({e}) ใช้บทเดิม")
        return plan, issues
    if not isinstance(fix, dict):
        return plan, issues
    for k in ("title", "hook", "description", "comment_q"):
        if isinstance(fix.get(k), str) and fix[k].strip():
            plan[k] = fix[k].strip()
    if isinstance(fix.get("hashtags"), list) and fix["hashtags"]:
        plan["hashtags"] = fix["hashtags"]
    # 2026-11-01a
    if isinstance(fix.get("angle"), dict):
        plan["angle"] = fix["angle"]
    if isinstance(fix.get("reveal"), dict) and str(fix["reveal"].get("answer") or "").strip():
        plan["reveal"] = fix["reveal"]
    if isinstance(fix.get("structure"), dict) and all(_num(v, 0) > 0 for v in fix["structure"].values()):
        plan["structure"] = fix["structure"]
    segs = plan["segments"]
    for k, lines in (fix.get("lines") or {}).items() if isinstance(fix.get("lines"), dict) else ():
        i = _num(k, 0) - 1
        lines = [no_emoji(str(l)).strip() for l in lines if str(l).strip()] if isinstance(lines, list) else []
        if 0 <= i < len(segs) and lines and all(len(l) <= 44 and not re.search(r"[A-Za-z]", l) for l in lines) and len(lines) <= (2 if i == len(segs) - 1 else 1):
            segs[i]["lines"] = lines
    plan["review"] = {"ai": recap.LAST_AI if ai in ("auto", "collab") else ai, "honest": fix.get("honest"), "notes": str(fix.get("notes") or "")[:300], "issues_before": issues,
                      "stiff": [str(x)[:60] for x in fix.get("stiff", [])][:8] if isinstance(fix.get("stiff"), list) else [], "relatable": fix.get("relatable")}
    clean_meta(plan)
    left = check_plan(plan)
    plan["review"]["issues_after"] = left
    log(f"ตรวจ hook/ชื่อคลิป (โดย {plan['review']['ai']}): " + ("ผ่าน" if not left else "เหลือ " + "; ".join(left)) + (f" · {plan['review']['notes']}" if plan["review"]["notes"] else ""))
    return plan, left


def _seed(text):
    return int(hashlib.sha1(str(text).encode()).hexdigest()[:12], 16)


def pick_style(seed_text, path=None):
    """สลับเพลง แบบเปิด ท่าโผล่ hook และโทนเสียงทุกคลิป (สุ่มแบบมีเมล็ด + เลี่ยงค่าที่ใช้ใน 3 คลิปล่าสุด)"""
    path = path or STYLE_HISTORY
    try:
        recent = json.loads(path.read_text(encoding="utf-8")).get("clips", [])[-3:]
    except (OSError, ValueError, AttributeError):
        recent = []
    rnd = random.Random(_seed(seed_text))
    def choose(key, options):
        used = {c.get(key) for c in recent[-min(3, len(options) - 1):] if isinstance(c, dict)}
        fresh = [o for o in options if o not in used] or list(options)
        return rnd.choice(fresh)
    return {"open": choose("open", list(OPEN_STYLES)), "hook_look": choose("hook_look", HOOK_LOOKS), "music": choose("music", MUSIC),
            "bpm": choose("bpm", BPMS), "voice": choose("voice", list(VOICE_LOOKS)), "pattern": rnd.randrange(4), "cutoff": rnd.choice([2200, 2800, 3400])}


def record_style(key, title, style, path=None):
    path = path or STYLE_HISTORY
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    clips = [c for c in data.get("clips", []) if isinstance(c, dict) and c.get("key") != key] + [{"key": key, "title": title, **style}]
    path.parent.mkdir(parents=True, exist_ok=True)
    save_json(path, {"clips": clips[-40:]})


RESEARCH_PROMPT = """รวมพลัง AI ขั้นที่ 1: คุณคือนักค้นคว้า (ยังไม่ต้องเขียนบท) วันนี้: {today}
โจทย์จากผู้ใช้:
{task}
ห้ามซ้ำกับเรื่องที่ทำไปแล้ว: {done}

- ถ้าโจทย์ให้เลือกเรื่องเอง: คิดเรื่องที่เข้าโจทย์ 5 เรื่อง ให้คะแนนความใกล้ตัว/ความช็อกที่เป็นเรื่องจริง แล้วเลือก 1 เรื่อง (เลือกเรื่องที่มีข้อมูลจริงพอเล่าได้ {seconds} วินาที)
- ค้นเว็บตรวจข้อเท็จจริงของเรื่องที่เลือก (ขั้นนี้ค้นได้ไม่เกิน 6 ครั้ง ใช้แทนกติกาจำนวนครั้งในโจทย์) จากหลายแหล่งทั้งไทยและต่างประเทศ (ค้นภาษาอังกฤษด้วย) เก็บเฉพาะที่มีแหล่งที่มาจริง ห้ามแต่งตัวเลข
- คลิปนี้ยาว {seconds} วินาที ต้องมีข้อเท็จจริงคนละเรื่องกันอย่างน้อย {min_facts} ข้อ (ไม่นับข้อที่พูดซ้ำความเดิม) เพื่อไม่ต้องยืดบทด้วยการพูดซ้ำ
- "answer" = คำตอบของคำถามหลักแบบพูดตรงๆ 1 ประโยค เท่าที่หลักฐานรองรับ
- "mechanism" = เกิดขึ้นได้ยังไง ทีละขั้น 2-5 ขั้น (เหตุ -> เกิดอะไรขึ้น -> ผล) ภาษาง่ายๆ ขั้นละ 1 ประโยค
- หาจุดหักมุม (สิ่งที่คนส่วนใหญ่เข้าใจผิดหรือคาดไม่ถึง) ตัวเลขเด็ด และสิ่งใกล้ตัวคนไทยที่ใช้เปรียบเทียบได้
- "cautions" = เฉพาะข้อจำกัดสำคัญจริงๆ ไม่เกิน 2 ข้อ สิ่งที่ยืนยันแล้วใส่ใน facts ให้ชัด
ตอบ JSON อย่างเดียว:
{{"topic": "...", "why": "ทำไมคนดูต้องสนใจ", "answer": "...", "mechanism": ["ขั้นที่ 1", "ขั้นที่ 2"], "facts": [{{"fact": "ข้อเท็จจริงภาษาไทย", "source": "https://..."}}],
 "numbers": ["ตัวเลขจริง + หน่วย"], "twist": "...", "myths": ["ความเชื่อผิดที่พบบ่อย"], "cautions": ["สิ่งที่ยังไม่ยืนยัน ห้ามพูดว่าจริง"], "photos": ["คำค้นภาพจริงภาษาอังกฤษ"]}}"""
# 2026-11-01c: ข้อมูลค้นคว้าได้น้อยเกินความยาว (3 ข้อ/170 วิ) = ค้นเพิ่มอีก 1 รอบ
MORE_FACTS_PROMPT = """ข้อมูลค้นคว้าเรื่อง "{topic}" ด้านล่างมีข้อเท็จจริง {got} ข้อ ไม่พอสำหรับคลิป {seconds} วินาที (ต้องการอย่างน้อย {want} ข้อ)
ค้นเว็บเพิ่ม (ไม่เกิน 4 ครั้ง) หาข้อเท็จจริงใหม่ของเรื่องเดิมที่ไม่ซ้ำกับที่มี โดยเฉพาะกลไกว่ามันเกิดขึ้นยังไงทีละขั้น หลักฐาน ตัวอย่างจริง และตัวเลขจริง
ห้ามเปลี่ยนเรื่อง ห้ามแต่ง เก็บเฉพาะที่มีแหล่งที่มาจริง
ตอบ JSON อย่างเดียว: {{"facts": [{{"fact": "ข้อเท็จจริงภาษาไทย", "source": "https://..."}}], "mechanism": ["ขั้นที่ 1", "..."], "answer": "..."}}

ข้อมูลเดิม:
{facts}"""


def fact_quota(seconds):
    """ข้อเท็จจริงขั้นต่ำต่อความยาวคลิป ราว 1 ข้อต่อ 14 วิ (170 วิ = 13 ข้อ) ไม่ต่ำกว่า 5"""
    return max(5, math.ceil(max(0, seconds) / 14))


def merge_facts(facts, more):
    """รวมข้อมูลค้นคว้ารอบเพิ่มเข้ากับของเดิม ตัดข้อที่ข้อความซ้ำกัน · กลไก/คำตอบใช้ของใหม่เมื่อของเดิมว่าง"""
    if not isinstance(facts.get("facts"), list):
        facts["facts"] = []
    seen = {_flat(f.get("fact")) for f in facts["facts"] if isinstance(f, dict)}
    for f in more.get("facts") if isinstance(more.get("facts"), list) else []:
        if isinstance(f, dict) and str(f.get("fact") or "").strip() and _flat(f["fact"]) not in seen:
            facts["facts"].append(f)
            seen.add(_flat(f["fact"]))
    for k in ("mechanism", "answer"):
        if not facts.get(k) and more.get(k):
            facts[k] = more[k]
    return facts

COLLAB_FACTS = """

รวมพลัง AI ขั้นที่ 2: คุณคือคนเขียนบท นักค้นคว้าค้นข้อมูลมาให้แล้วด้านล่าง ใช้เรื่องนี้ (ห้ามเปลี่ยนเรื่อง)
ข้อเท็จจริงต้องมาจากรายการนี้เท่านั้น ห้ามแต่งตัวเลขเพิ่ม เรื่องใน "cautions" ห้ามพูดว่าเป็นเรื่องจริง ใส่ URL ที่ใช้ลง "sources"
{facts}"""

CRITIC_PROMPT = """รวมพลัง AI ขั้นที่ 3: คุณคือบรรณาธิการที่โหดที่สุด อ่านบทคลิปสั้นด้านล่างแล้ววิจารณ์ให้คลิปนี้ดีขึ้นจริง
ตรวจ: (1) hook 3 วินาทีแรกหยุดนิ้วได้ไหม ทักทาย/เกริ่นหรือเปล่า (2) ทุกข้อเท็จจริงตรงกับข้อมูลค้นคว้าไหม มีอะไรเกินจริงหรือแต่งเพิ่ม
(3) โครงเรื่อง: ทีเซอร์ฉาก 2, หักมุมราว 50-60%, เฉลย, วนกลับประโยคแรก, คำถามชวนคอมเมนต์ท้ายคลิป
(4) ชื่อคลิป hook และ 2 ประโยคแรก: แซวโดยไม่เฉลยคำตอบ/ตัวเลขเด็ดไหม ใกล้ตัวคนไทยไหม เป็นภาษาพูดธรรมชาติไหม ซื่อสัตย์กับเนื้อหาไหม
""" + TITLE_STYLE.replace("{", "{{").replace("}", "}}") + """
(5) ช่วงไหนน่าเบื่อ ยืด หรือภาพไม่เปลี่ยนนาน
(6) ภาษาแข็ง: อ่านออกเสียงทุกประโยค ประโยคไหนฟังเป็นสำนวนแปล ภาษาข่าว หรือทางการ (เช่น "ส่งผลให้" "ดังกล่าว" "ได้รับการ" "มีความยาว" "ถือเป็น")
    ใส่ใน "stiff" พร้อมเลขฉากและประโยคที่พูดแบบคนไทยจริง แล้วใส่คำสั่งแก้ใน "fixes"
(7) ความเข้าใจ: คนดูที่ไม่รู้เรื่องนี้มาก่อน ดูจบแล้วพูดคำตอบและกลไก (เกิดขึ้นได้ยังไง) ได้ใน 1 ประโยคไหม ใส่ใน "clear" = true/false
(8) ประโยคว่าง: ฉากไหนแค่เกริ่น/บอกให้รอ/ประกาศว่าจะหักมุม (เช่น "ฟังดีๆ" "หักมุมมาแล้ว" "เตรียมเปลี่ยนใจ") หรือพูดซ้ำความของฉากก่อน ใส่เลขฉากใน "filler"
(9) ตอนจบ: มีฉากสรุปตอบคำถามในชื่อคลิปตรงๆ ไหม คำเตือน/ข้อจำกัดพูดซ้ำเกิน 2 ประโยคไหม (ใส่ใน problems และ fixes)
ให้คะแนน 7 ขึ้นไปเฉพาะบทที่ข้อ (2) (7) (8) (9) ผ่าน
ข้อมูลค้นคว้า:
{facts}

บท:
{plan}

ตอบ JSON อย่างเดียว:
{{"honest": true/false, "score": 0-10, "clear": true/false, "filler": [0], "problems": ["..."], "fixes": ["คำสั่งแก้ที่ทำได้จริง ระบุเลขฉาก"], "title": "ชื่อที่ดีกว่า (ถ้ามี)", "hook": "hook ที่ดีกว่า (ถ้ามี)", "line1": "ประโยคแรกที่ดีกว่า (ถ้ามี)", "stiff": [{{"scene": 0, "was": "...", "say": "..."}}]}}"""

MERGE_PROMPT = """รวมพลัง AI ขั้นสุดท้าย: แก้บทด้านล่างตามคำวิจารณ์ของบรรณาธิการ เฉพาะข้อที่ทำให้คลิปดีขึ้นและยังซื่อสัตย์ต่อข้อมูลค้นคว้า
ฉากใน "filler" (ประโยคว่าง/ซ้ำ) ให้เปลี่ยนเป็นข้อเท็จจริงหรือขั้นของกลไกจากข้อมูลค้นคว้าที่ยังไม่ได้ใช้ ถ้าไม่มีให้ลบฉากนั้นทิ้ง ห้ามเติมประโยคเร้าอารมณ์หรือคำเตือนซ้ำแทน
ต้องมีฉากอธิบายกลไกทีละขั้น และฉากสรุปตอบคำถามในชื่อคลิปตรงๆ ก่อนฉากวนกลับ คำเตือน/ข้อจำกัดรวมทั้งบทไม่เกิน 2 ประโยค
ความยาวบทใกล้ของเดิม (ขาดได้ไม่เกิน 15% เมื่อตัดประโยคว่าง เกินได้ไม่เกิน 10%) คงกติกาเดิมทุกข้อ: ฉากละ 1 ประโยคไม่เกิน 40 ตัวอักษร อักษรไทยล้วน ฉากสุดท้ายมีคำถามชวนคอมเมนต์และขอค่าอาหารแมว
ห้ามแต่งข้อเท็จจริงเพิ่ม คงช่อง pose/photo/photo_alt/beat/boards/custom/sources/hook/comment_q/structure ที่ยังใช้ได้

คำวิจารณ์:
{critique}

ข้อมูลค้นคว้า:
{facts}

บท:
{plan}

ตอบเป็น JSON บทเต็มโครงสร้างเดิมเท่านั้น"""


def collab_roles(avail=None):
    """รวมพลัง: สลับหน้าที่ทุกคลิป ค้นคว้า -> เขียน -> วิจารณ์ -> รวมร่าง (ผู้เขียนเป็นคนรวมร่าง) มี 2 ตัวก็ทำได้ (คนค้นคว้าเป็นคนวิจารณ์)"""
    avail = [n for n in (avail if avail is not None else recap.AI_NAMES) if recap.ai_ready(n)]
    if len(avail) < 2:
        return None
    k = recap._rotation() % len(avail)
    order = avail[k:] + avail[:k]
    return {"research": order[0], "write": order[1], "critic": order[2] if len(order) > 2 else order[0], "merge": order[1], "team": order}


def _role(prompt, first, team, web, log, role):
    """เรียก AI ตามหน้าที่ ตัวที่ได้หน้าที่ใช้ไม่ได้ = ให้ตัวอื่นในทีมทำแทน คืน (ชื่อ AI, คำตอบ)"""
    errors = []
    for name in [first] + [n for n in team if n != first]:
        try:
            return name, ask_ai(prompt, name, web=web, log=log)
        except Exception as e:
            errors.append(f"{name}: {str(e)[:160]}")
            log(f"รวมพลัง: {name} ทำหน้าที่{role}ไม่ได้ ({str(e)[:100]}) ให้ตัวอื่นทำแทน")
    raise RuntimeError(f"รวมพลัง: ไม่มี AI ทำหน้าที่{role}ได้ | " + " | ".join(errors))


def critic_failed(crit):
    """2026-11-01c: บรรณาธิการให้ต่ำกว่า 7 / ไม่ซื่อสัตย์ / คนดูไม่เข้าใจ = ต้องแก้อีกรอบ (เดิมคะแนน 5 + ไม่ซื่อสัตย์ก็ยังผ่านไปทำเสียง)"""
    m = re.search(r"\d+(?:\.\d+)?", str(crit.get("score") if crit.get("score") is not None else ""))
    return (float(m.group()) if m else 0) < 7 or crit.get("honest") is False or crit.get("clear") is False


def yes_no(v):
    return {True: "ใช่", False: "ไม่"}.get(v, "ไม่ระบุ")


def collab_write(prompt, task, log, web, done="-", seconds=COLLAB_AUTO[0]):
    """รวมพลัง 3 AI (เรื่องยาว): ค้นคว้า (ค้นเว็บ) -> เขียนบท -> วิจารณ์ (hook/ความถูกต้อง/โครงเรื่อง/ชื่อซื่อสัตย์) -> รวมร่างรอบสุดท้าย
    คืน (plan, ข้อมูลหน้าที่) · มี AI ใช้ได้ไม่ถึง 2 ตัว = เขียนแบบ auto ปกติ
    seconds = ความยาวคลิป (ใช้กำหนดจำนวนข้อเท็จจริงขั้นต่ำ) · บรรณาธิการไม่ผ่าน = ตรวจซ้ำ/รวมร่างเพิ่มได้อีก 1 รอบ"""
    roles = collab_roles()
    if not roles:
        log("รวมพลัง: ตอนนี้ใช้ AI ได้ไม่ถึง 2 ตัว เขียนแบบอัตโนมัติปกติแทน")
        plan = clean_plan(ask_ai(prompt, "auto", web=web, log=log))
        return plan, {"mode": "auto-fallback", "write": recap.LAST_AI}
    team, info = roles["team"], {"mode": "collab", "team": roles["team"]}
    log("รวมพลัง: " + " · ".join(f"{k} = {roles[k]}" for k in ("research", "write", "critic", "merge")))
    facts, want = None, fact_quota(seconds)
    try:
        info["research"], facts = _role(RESEARCH_PROMPT.format(today=datetime.now(ZoneInfo("Asia/Bangkok")).date().isoformat(), task=task, done=done,
                                                               seconds=seconds, min_facts=want), roles["research"], team, web, log, "ค้นคว้า")
        log(f"รวมพลัง: {info['research']} ค้นคว้าแล้ว · เรื่อง: {str(facts.get('topic', ''))[:80]} · ข้อเท็จจริง {len(facts.get('facts') or [])} ข้อ (ต้องการ {want} ข้อ)")
    except Exception as e:
        log(f"รวมพลัง: ค้นคว้าไม่สำเร็จ ({str(e)[:120]}) ให้คนเขียนค้นเว็บเอง")
    need = max(3, math.ceil(seconds / 14))  # ค้นเพิ่ม/เตือน เมื่อไม่พอจริง (fact_quota มีขั้นต่ำ 5 ไว้ในคำสั่งค้นคว้า)
    if isinstance(facts, dict) and web and len(facts.get("facts") or []) < need:
        got = len(facts.get("facts") or [])
        try:
            _, more = _role(MORE_FACTS_PROMPT.format(topic=str(facts.get("topic") or "")[:120], got=got, seconds=seconds, want=want,
                                                     facts=json.dumps(facts, ensure_ascii=False)[:6000]), info["research"], team, web, log, "ค้นคว้าเพิ่ม")
            facts = merge_facts(facts, more if isinstance(more, dict) else {})
            log(f"รวมพลัง: ค้นคว้าเพิ่มแล้ว · ข้อเท็จจริงรวม {len(facts.get('facts') or [])} ข้อ")
        except Exception as e:
            log(f"รวมพลัง: ค้นคว้าเพิ่มไม่สำเร็จ ({str(e)[:120]})")
    if isinstance(facts, dict):
        n = len(facts.get("facts") or [])
        info["facts"], info["facts_wanted"] = n, want
        if n * 14 < seconds:
            log(f"คำเตือน: ข้อมูลค้นคว้ามี {n} ข้อ พอเล่าได้ราว {n * 14} วินาที (คลิปยาวราว {seconds} วินาที) บทจะใช้การอธิบายกลไกและตัวอย่างแทนการพูดซ้ำ")
    facts_txt = json.dumps(facts, ensure_ascii=False)[:8000] if facts else ""
    writer = roles["write"] if facts else roles["research"]
    info["write"], draft = _role(prompt + (COLLAB_FACTS.format(facts=facts_txt) if facts else ""), writer, team, web and not facts, log, "เขียนบท")
    draft = clean_plan(draft)
    if facts and not draft.get("sources"):
        draft["sources"] = [f.get("source") for f in facts.get("facts") or [] if isinstance(f, dict) and str(f.get("source", "")).startswith("http")][:6]
    critic = roles["critic"] if roles["critic"] != info["write"] else next((n for n in team if n != info["write"]), roles["critic"])

    def critique(plan, key):
        plan_txt = json.dumps({k: plan.get(k) for k in ("title", "hook", "angle", "reveal", "comment_q", "structure", "description", "hashtags", "sources")} |
                              {"segments": [{"scene": i, **{k: s.get(k) for k in ("lines", "photo")}} for i, s in enumerate(plan["segments"], 1)]}, ensure_ascii=False)
        info["critic"], crit = _role(CRITIC_PROMPT.format(facts=facts_txt or "(ไม่มี ให้ตรวจจากความรู้และความสมเหตุสมผล)", plan=plan_txt),
                                     critic, [n for n in team if n != info["write"]] or team, False, log, "วิจารณ์")
        crit = crit if isinstance(crit, dict) else {}
        info[key] = {k: crit.get(k) for k in ("honest", "score", "clear", "filler", "problems", "fixes", "title", "hook", "line1", "stiff")}
        return info[key]

    orig = recap.script_chars(draft)  # รวมร่าง 2 รอบต้องไม่หดบทรวมเกิน 30% ของร่างแรก

    def merge(plan, crit, round_no):
        info["merge"], merged = _role(MERGE_PROMPT.format(critique=json.dumps(crit, ensure_ascii=False), facts=facts_txt or "-",
                                                          plan=json.dumps(plan, ensure_ascii=False)), info["write"], team, False, log, "รวมร่าง")
        merged = clean_plan(merged)
        got, had = recap.script_chars(merged), recap.script_chars(plan)
        if len(merged.get("segments") or []) >= 3 and got >= orig * 0.7:
            for k in ("sources", "hook", "angle", "reveal", "comment_q", "structure", "description", "hashtags", "topic_pick", "series"):
                if not merged.get(k) and plan.get(k):
                    merged[k] = plan[k]
            info.pop("merge_rejected", None)
            log(f"รวมพลัง: {info['merge']} รวมร่าง{'รอบสอง' if round_no == 2 else ''}แล้ว ({had} -> {got} ตัวอักษร)")
            return merged
        info["merge_rejected"] = f"รอบ {round_no}: {had} -> {got} ตัวอักษร"
        log(f"รวมพลัง: ร่างรอบ {round_no} สั้นไป/พัง ({had} -> {got} ตัวอักษร) ใช้บท{'ก่อนวิจารณ์' if round_no == 1 else 'รอบก่อน'}")
        return plan

    verdict = lambda c: (f"คะแนน {c.get('score')} · ปัญหา {len(c.get('problems') or [])} ข้อ · ซื่อสัตย์: {yes_no(c.get('honest'))}"
                         f" · เข้าใจง่าย: {yes_no(c.get('clear'))} · ฉากว่าง {len(c.get('filler') or [])} ฉาก")
    try:
        crit = critique(draft, "critique")
        log(f"รวมพลัง: {info['critic']} วิจารณ์ · " + verdict(crit))
        draft = merge(draft, crit, 1)
        if critic_failed(crit):  # 2026-11-01c: ไม่ผ่านบรรณาธิการ = ตรวจบทที่รวมร่างแล้วซ้ำ ยังไม่ผ่านแก้อีก 1 รอบ (ไม่วนต่อ)
            again = critique(draft, "critique_after")
            log(f"รวมพลัง: ตรวจซ้ำหลังรวมร่าง ({info['critic']}) · " + verdict(again))
            if critic_failed(again):
                draft = merge(draft, again, 2)
    except Exception as e:
        log(f"รวมพลัง: ขั้นวิจารณ์/รวมร่างไม่สำเร็จ ({str(e)[:120]}) ใช้บทที่เขียนไว้")
    if facts:
        draft["research"] = {k: facts.get(k) for k in ("topic", "why", "answer", "mechanism", "facts", "twist", "numbers", "cautions")}
    return draft, info


# 2026-11-01a: ใช้ผู้เขียนเสนอชื่อและ AI อีกตัวตรวจความชัดเจน
TITLE_GEN_PROMPT = TITLE_STYLE + """
เสนอชื่อ 5 แบบ สูตร contrast (ขัดกับที่คิด), scene (พาคนดูเข้าเหตุการณ์), compare (เทียบของใกล้ตัวคนไทย), myth (คนเชื่อว่า... แต่), mystery (ปริศนาเปิด)
แต่ละชื่อ 25-45 ตัวอักษร พร้อม hook 2-5 คำ ไม่เกิน 22 ตัวอักษร จบ ! หรือ ? ไม่ซ้ำชื่อ ไม่เฉลย
ตอบ JSON: {{"angle": {{"belief": "...", "contradiction": "...", "thai_link": "...", "question": "..."}}, "candidates": [{{"formula": "contrast", "title": "...", "hook": "..."}}]}}
ข้อมูล (angle, reveal, ชื่อปัจจุบัน, บทพูด 6 ประโยคแรก): {context}
ผลตรวจรอบก่อน: {feedback}
"""
TITLE_JUDGE_PROMPT = TITLE_STYLE + """
ตรวจเข้ม (2026-11-01b): "what_happened" = ประโยคเดียวที่ถอดความว่าเกิดอะไรขึ้นแบบรูปธรรม (ใคร/อะไร + ทำอะไร/เกิดอะไร) เช่น "ฝนตก 4 ชั่วโมงแล้วน้ำท่วมทั้งเมือง" ถ้าถอดความได้แค่ลอยๆ ให้ clarity ไม่เกิน 2
"grammar_ok" = true เฉพาะเมื่อชื่อเป็นประโยคไทยถูกไวยากรณ์ อ่านลื่นเหมือนคนพูด ประโยคแปลกหรือคำวางผิดที่ = false และ natural ไม่เกิน 2
ตัวอย่างที่ต้องตก: "ฝนยุคโบราณ มีใครจดตัวเลขไว้ก่อนใคร?" (clarity 2: ไม่รู้ว่าใครจดอะไร), "ถ้าคุณจ่ายค่ากับข้าว ได้แบงก์ปีแรกปลอม?" (grammar_ok false: "ปีแรกปลอม" อ่านไม่รู้เรื่อง)
ให้คะแนนทุกชื่อ stop, relatable, natural, clarity อย่างละ 1-5 ตรวจว่าคนไม่มีบริบทเข้าใจเหตุการณ์ชัดเจน และไม่เฉลยคำตอบ: {answer}
ตอบ JSON: {{"candidates": [{{"i": 0, "stop": 5, "relatable": 5, "natural": 5, "clarity": 5, "spoils": false, "grammar_ok": true, "what_happened": "สรุปเหตุการณ์ที่คนไม่มีบริบทเข้าใจจากชื่อนี้"}}]}}
รายชื่อ: {candidates}
"""


def second_ai(writer):
    """AI ตัวถัดไปที่พร้อมและไม่ใช่คนเขียน (ไม่มี = คนเขียนเอง)"""
    names = list(recap.AI_NAMES)
    start = names.index(writer) + 1 if writer in names else 0
    return next((n for n in names[start:] + names[:start] if n != writer and recap.ai_ready(n)), writer)


OPENING_FIX_PROMPT = OPENING_RULES + """
เขียน 3 ประโยคแรกของคลิปใหม่ให้ผ่านกฎด้านบนและแก้ปัญหาที่พบ ให้เข้ากับชื่อคลิปและภาพฉากเดิม ห้ามเฉลยคำตอบ ข้อมูลต้องตรงกับบทเดิม ห้ามแต่งเพิ่ม
แต่ละประโยคไม่เกิน 40 ตัวอักษร ภาษาพูดธรรมชาติ ไม่มีอักษรอังกฤษ ประโยค 2 ต้องมีเนื้อหาจริงของเรื่อง ประโยค 4 ของบทเดิมต้องต่อได้ลื่น
ปัญหาที่พบ: {issues}
ชื่อคลิป: {title}
คำตอบ (ต้องเก็บไว้เฉลยกลางคลิป ห้ามพูดใน 3 ประโยคนี้): {answer}
ภาพฉาก 1-3: {photos}
บททั้งหมด: {lines}
ตอบ JSON: {{"lines": ["ประโยค 1", "ประโยค 2", "ประโยค 3"]}}
"""


def fix_opening(plan, ai, log):
    """2026-11-01b: 3 ประโยคแรกผิดกฎ (ยาวเกิน/ประโยค 2 ลอย/ไม่สัญญาเฉลย) ให้ AI เขียนเฉพาะ 3 ประโยคนี้ใหม่สูงสุด 2 รอบ"""
    try:
        before = opening_issues(plan)
        if not before:
            return plan
        segs = plan["segments"]
        base = len(check_plan(plan))
        for attempt in range(1, 3):
            got = ask_ai(OPENING_FIX_PROMPT.format(issues="; ".join(before), title=plan.get("title", ""),
                                                   answer=(plan.get("reveal") or {}).get("answer", ""),
                                                   photos=json.dumps([s.get("photo", "") for s in segs[:3]], ensure_ascii=False),
                                                   lines=json.dumps([l for s in segs for l in s.get("lines", [])], ensure_ascii=False)), ai, log=log)
            new = got.get("lines") if isinstance(got, dict) else None
            if not (isinstance(new, list) and len(new) == 3 and all(isinstance(l, str) and l.strip() and len(l.strip()) <= OPEN_MAX and not re.search(r"[A-Za-z]", l) for l in new)):
                continue
            out = json.loads(json.dumps(plan))
            for s, l in zip(out["segments"][:3], new):
                s["lines"] = [l.strip()] + list(s.get("lines", []))[1:]
            after = opening_issues(out)
            if len(after) < len(before) and len(check_plan(out)) < base and len(spoiler_issues(out)) <= len(spoiler_issues(plan)):
                out["opening_fix"] = {"ai": recap.LAST_AI or ai, "tries": attempt, "before": before, "after": after}
                log(f"แก้ 3 ประโยคเปิด ({out['opening_fix']['ai']}): " + " / ".join(new))
                if not after:
                    return out
                plan, before, base = out, after, len(check_plan(out))
        return plan
    except Exception as e:
        log(f"แก้ประโยคเปิดไม่ได้ ({e}) ใช้บทเดิม")
        return plan


GENRE_CHECK_PROMPT = """แนวที่ผู้ใช้สั่ง: "{genre}" (ถ้ามี / ให้ยึดคำแรกเป็นหลัก)
เรื่องที่ได้: ชื่อ "{title}" · เฉลย "{answer}" · บท: {lines}
เนื้อหาหลักของเรื่องนี้อยู่ในแนวนี้จริงไหม (ต้องเป็นแก่นของเรื่อง ไม่ใช่แค่เอ่ยถึง เช่น แนวอวกาศ ต้องเป็นเรื่องอวกาศ ดาราศาสตร์ ดาว ดาวเคราะห์ ยานอวกาศ ไม่ใช่ประวัติศาสตร์หรือโบราณคดี)
ตอบ JSON: {{"match": true, "why": "เหตุผลสั้นๆ"}}"""


def genre_check(plan, genre, writer, log):
    """คืน (match, why, judge) · ตรวจไม่ได้ = (None, error, judge)"""
    judge = second_ai(writer)
    try:
        got = ask_ai(GENRE_CHECK_PROMPT.format(genre=genre, title=plan.get("title", ""), answer=(plan.get("reveal") or {}).get("answer", ""),
                                               lines=json.dumps([l for s in plan.get("segments", []) for l in s.get("lines", [])][:10], ensure_ascii=False)), judge, log=log)
        judge = recap.LAST_AI or judge
        match = got.get("match") if isinstance(got, dict) else None
        return (match if type(match) is bool else None), str((got or {}).get("why", ""))[:160] if isinstance(got, dict) else "", judge
    except Exception as e:
        return None, str(e)[:120], judge


def ensure_genre(plan, genre, prompt, writer, web, log):
    """2026-11-01b: เรื่องไม่ตรงแนวที่สั่ง ให้คนเขียนเดิมเลือกเรื่องใหม่สูงสุด 2 ครั้ง"""
    tries = []
    for attempt in range(3):
        match, why, judge = genre_check(plan, genre, writer, log)
        tries.append({"title": plan.get("title", ""), "match": match, "why": why, "judge": judge})
        if match is not False or attempt == 2:
            break
        log(f'เรื่อง "{plan.get("title", "")}" ไม่ตรงแนว {genre} ({why}) ให้เลือกเรื่องใหม่')
        try:
            plan = clean_plan(ask_ai(prompt + f'\n\nเรื่องก่อนหน้า "{plan.get("title", "")}" ไม่ตรงแนว "{genre}" ({why}) ต้องเลือกเรื่องใหม่ที่เป็นแนว "{genre}" จริงๆ', writer, web=web, log=log))
        except Exception as e:
            log(f"เลือกเรื่องใหม่ไม่ได้ ({e}) ใช้เรื่องเดิม")
            break
    plan["genre_check"] = {"genre": genre, "match": tries[-1]["match"], "tries": tries}
    return plan


def pick_title(plan, ai, log):
    # 2026-11-01a: ทำงานบนสำเนา คืนบทเดิมทั้งก้อนเมื่อ AI ตอบผิดรูปแบบ
    try:
        context = {k: plan.get(k) for k in ("angle", "reveal", "title")}
        context["lines"] = [l for s in plan["segments"] for l in s.get("lines", [])][:6]
        answer = (plan.get("reveal") or {}).get("answer", "")
        keys = spoiler_keys(answer)
        writer, judge, records, best = None, None, [], None
        feedback = "-"
        for round_no in range(1, 4):
            if round_no == 3 and best:  # 2026-11-01b: รอบ 3 เฉพาะเมื่อยังไม่มีชื่อผ่านเลย
                round_no = 2
                break
            generated = ask_ai(TITLE_GEN_PROMPT.format(context=json.dumps(context, ensure_ascii=False), feedback=feedback), ai, log=log)
            if not isinstance(generated, dict) or not isinstance(generated.get("candidates"), list) or not generated["candidates"]:
                raise ValueError("AI ไม่ได้ส่ง candidates")
            if writer is None:
                writer = (recap.LAST_AI if ai in ("auto", "collab") else ai) or recap.AI_NAMES[0]
                names = list(recap.AI_NAMES)
                start = names.index(writer) + 1 if writer in names else 0
                order = names[start:] + names[:start]
                judge = second_ai(writer)
            batch = generated["candidates"][:5] + ([{"formula": "draft", "title": plan["title"], "hook": plan.get("hook", "")}] if round_no == 1 else [])
            rows = []
            for c in batch:
                if not isinstance(c, dict) or not isinstance(c.get("title"), str) or not c["title"].strip():
                    continue  # ข้ามตัวที่รูปแบบผิด ไม่ทิ้งทั้งขั้น
                raw = c["title"]
                tmp = clean_meta({**plan, "title": raw})
                title = tmp["title"]
                reason = "spoiler" if any(k in _flat(title) for k in keys) else "vague: " + title_clarity_issues(title)[0] if title_clarity_issues(title) else "length" if not 25 <= len(title) <= 45 else "stiff" if STIFF.search(title) else "spam" if FAKE_NEWS.search(raw) or TITLE_SPAM.search(raw) else None
                rows.append({"formula": str(c.get("formula", "")), "title": title, "hook": norm_hook(no_emoji(str(c.get("hook") or ""))), "rejected": reason})
            if not rows:
                raise ValueError("ไม่มีชื่อที่อ่านได้")
            jp = TITLE_JUDGE_PROMPT.format(answer=answer, candidates=json.dumps(rows, ensure_ascii=False))
            try:
                result = ask_ai(jp, judge, log=log)
            except Exception as e:  # คนให้คะแนนใช้ไม่ได้ = ให้ auto เลือกตัวที่ใช้ได้แทน
                log(f"{judge} ให้คะแนนชื่อไม่ได้ ({str(e)[:80]}) ใช้ AI ตัวอื่น")
                result = ask_ai(jp, "auto", log=log)
                judge = recap.LAST_AI or judge
            scores = result.get("candidates") if isinstance(result, dict) else None
            if not isinstance(scores, list):
                raise ValueError("AI ไม่ได้ส่งคะแนนชื่อคลิป")
            by_index = {r["i"]: r for r in scores if isinstance(r, dict) and type(r.get("i")) is int}
            for i, row in enumerate(rows):
                score = by_index.get(i, {})
                values = {k: score.get(k) for k in ("stop", "relatable", "natural", "clarity")}
                valid = all(type(v) is int and 1 <= v <= 5 for v in values.values()) and type(score.get("spoils")) is bool and type(score.get("grammar_ok")) is bool
                row.update(values)
                row.update(spoils=score.get("spoils"), grammar_ok=score.get("grammar_ok"), what_happened=str(score.get("what_happened", "")), total=sum(values.values()) if valid else 0)
                row["rejected"] = row["rejected"] or ("invalid scores" if not valid else "spoiler" if score["spoils"] else "ungrammatical" if not score["grammar_ok"] else "clarity < 4" if score["clarity"] < 4 else "natural < 4" if score["natural"] < 4 else "vague paraphrase" if vague_paraphrase(row["what_happened"]) else None)
                if not row["rejected"] and (best is None or row["total"] > best["total"]):
                    best = row
            records.extend(rows)
            if best and best["total"] >= 15:
                break
            feedback = json.dumps(records, ensure_ascii=False)
        out = dict(plan)
        if best:
            out["title"] = best["title"]
            if hook_ok(best["hook"], best["title"]) and not any(k in _flat(best["hook"]) for k in keys):
                out["hook"] = best["hook"]
            clean_meta(out)
        else:
            log("คำเตือน: ไม่มีชื่อคลิปผ่านเกณฑ์ ใช้ชื่อเดิม")
        out["title_pick"] = {"writer": writer, "judge": judge, "rounds": round_no, "chosen": best, "candidates": records[:12]}
        log(f'เลือกชื่อคลิป (เขียน {writer} · ให้คะแนน {judge}): "{out["title"]}" {best["total"] if best else 0}/20')
        return out
    except Exception as e:
        log(f"เลือกชื่อคลิปไม่ได้ ({e}) ใช้บทเดิม")
        return plan


def write_plan(work, task, seconds, ai, log, web, anime_length=None, genre=""):
    """บทน้องหมอ (เก็บใน plan.json: มีอยู่แล้ว = รอบก่อนพังกลางทาง ทำต่อโดยไม่เรียก AI ซ้ำ)
    seconds ว่าง/0 = อัตโนมัติ 45-75 วิ · ตัวเลขที่ผู้ใช้ตั้ง = ตามนั้นจริง (2026-10-31e)"""
    plan_file = work / "plan.json"
    if not plan_file.exists():
        log("เขียนบทน้องหมอ...")
        anime = anime_length is not None
        collab = ai == "collab"
        mode, lo, hi = length_target(seconds, collab=collab)
        style = pick_style(work.name)
        lead = recap.next_writer(ai) if ai in ("auto", "collab") and not collab else ai  # auto: สลับคนเขียนบททีละคลิป
        if ai == "auto":
            log(f"AI คิวนี้: {lead}")
        opens, closes = boardplan.recent_poses(SKETCH_LIB / "history.json")
        prompt = DOCTOR_PROMPT.format(
            today=datetime.now(ZoneInfo("Asia/Bangkok")).date().isoformat(), task=task, done=", ".join(history_titles()[-100:]) or "-",
            poses="\n".join(f"  {k} = {v}" for k, v in POSES.items()), outro=random_outro(),
            hook_rules=HOOK_RULES.format(open_style=OPEN_STYLES[style["open"]]), length_rule=length_rule(mode, lo, hi),
            min_segs=max(8, lo // 4), max_segs=max(16, hi // 3),
            open_poses=", ".join(dict.fromkeys(opens)) or "-", close_poses=", ".join(dict.fromkeys(closes)) or "-",
            image_rule=ANIME_RULE.format(max_start=int(max(0, anime_length - 3))) if anime else PHOTO_RULE,
            example='"start": 12, ' if anime else '"photo": "", ')
        roles = None
        if collab:
            recap.AUTO_LEAD = None
            plan, roles = collab_write(prompt, task, log, web, done=", ".join(history_titles()[-100:]) or "-", seconds=hi)
            writer = "รวมพลัง:" + ",".join(f"{k}={roles[k]}" for k in ("research", "write", "critic", "merge") if roles.get(k)) if roles.get("mode") == "collab" else str(roles.get("write") or "auto")
        else:
            plan = clean_plan(ask_ai(prompt, ai, web=web, log=log))
            writer = (recap.LAST_AI if ai == "auto" else ai) or ai
            if genre and not anime:  # 2026-11-01b: เรื่องต้องตรงแนวที่สั่ง
                plan = ensure_genre(plan, genre, prompt, writer, web, log)
        plan["narrative"] = anime or task.startswith(STORY_TASK.split("{")[0][:30])  # 2026-11-01c: เล่าเรื่อง/สปอย ไม่บังคับฉากสรุป
        plan = fix_hook(plan, ai, log)  # 2026-10-31f: hook เกิน 22 ตัว ย่อทันทีที่ได้บท
        plan = fit_script(plan, mode, lo, hi, ai, log)
        plan, _ = review_plan(plan, ai, log)
        if not anime:  # 2026-11-01a: เฉพาะบทน้องหมอ ไม่เลือกชื่อสปอยอนิเมะ
            plan = pick_title(plan, ai, log)
        plan = fix_hook(plan, ai, log)  # ตรวจ hook/ชื่ออาจได้ hook ใหม่ที่ยาวเกิน
        plan = enforce_length(plan, mode, lo, hi, ai, log)  # ความยาวหลังขั้นสุดท้าย ±5%
        if not anime:
            plan = fix_opening(plan, ai, log)  # 2026-11-01b: แก้เฉพาะ 3 ประโยคแรกหลังปรับความยาว
        left = check_plan(plan)
        if isinstance(plan.get("review"), dict):
            plan["review"]["issues_final"] = left
        plan["length"] = {"mode": mode, "min": lo, "max": hi, "chars": recap.script_chars(plan), "est_seconds": est_seconds(plan)}
        plan["style"] = style
        plan["writer"] = writer
        if roles:
            plan["ai_roles"] = roles
        log(f"AI เขียนบท: {writer}")
        if plan.get("series"):
            log(f"AI เสนอแบ่งภาค: ภาค {plan['series']['part']} · ต่อภาคหน้า: {plan['series']['next']} (แค่ข้อเสนอ ยังไม่ได้ทำภาคต่อ)")
        if plan.get("topic_pick"):
            log("AI เลือกเรื่อง: " + str(plan["topic_pick"].get("picked", ""))[:120] + " · " + str(plan["topic_pick"].get("why", ""))[:160])
        save_json(plan_file, clean_plan(plan))
    plan = clean_plan(json.loads(plan_file.read_text(encoding="utf-8")))
    plan.setdefault("style", pick_style(work.name))  # บทจากรุ่นก่อน
    return plan


def _photo_line(i, s, cands):
    rows = [f'ฉาก {i} ({"มีคำค้น" if s.get("photo") else "ไม่มีคำค้น"}): "{s.get("text") or " ".join(map(str, s.get("lines", [])))}"']
    rows += [f"  [{k}] {'(รูปที่ค้นมาให้ฉากอื่น) ' if c.get('pool') else ''}{c['title'][:90]} | {c.get('desc', '')[:160]} | {c.get('cats', '')[:120]}" for k, c in enumerate(cands)] or ["  (ยังไม่มีรูป)"]
    return "\n".join(rows)


def _gather(queries, log, seen_q):
    cands, pages = [], set()
    for q in queries:
        if q.lower() in seen_q:
            cands += [c for c in seen_q[q.lower()] if c["page"] not in pages]
        else:
            found = recap.photo_candidates(q, log=log, n=3)
            seen_q[q.lower()] = found
            cands += [c for c in found if c["page"] not in pages]
        pages = {c["page"] for c in cands}
        if len(cands) >= 3:  # พอแล้ว ไม่ค้นคำถัดไป (ประหยัดโควตาคำขอ Wikimedia)
            break
    return cands[:6]


SHORT_BOARD = 5.5  # ช่วงวาดสั้นกว่านี้ที่อยู่โดดๆ ระหว่างภาพจริง วาดอะไรก็ไม่ทัน (เร่งเกิน 1.3 เท่า)


QUERY_PROMPT = """คลิปเรื่อง: [[TITLE]]
ฉากด้านล่างยังไม่มีภาพจริง คลิปต้องมีภาพจริงเพิ่มอีกอย่างน้อย [[NEED]] ฉาก เลือกฉากที่ประโยคพูดถึงสิ่งที่ถ่ายรูปได้จริง
(สถานที่ บุคคลในเรื่อง สิ่งของ สัตว์ พืช อุปกรณ์ เหตุการณ์ แผนที่ ภาพถ่ายดาวเทียม) แล้วเสนอคำค้นภาษาอังกฤษ 2-3 แบบต่อฉาก
(ชื่อเจาะจง ชื่อบทความ Wikipedia ภาษาอังกฤษ ชื่อสถานที่ + ปี) ห้ามเปลี่ยนสถานที่ บุคคล หรือเหตุการณ์เพื่อให้หารูปได้ ประโยคนามธรรม/ชวนกดติดตามข้ามไป
ฉาก:
[[SCENES]]
ตอบเป็น JSON อย่างเดียว: {"retry": [{"scene": 3, "queries": ["...", "..."]}]}"""


def _more_queries(idx, segs, title, need, ai, log):
    """รอบสามของภาพจริง: ขอคำค้นใหม่ให้ฉากที่ยังไม่มีรูปทั้งหมด คืน {ฉาก: [คำค้น]} (ไม่เกิน need x 3 ฉาก)"""
    if not idx or need <= 0:
        return {}
    rows = "\n".join(f'ฉาก {i}: "{segs[i].get("text") or " ".join(map(str, segs[i].get("lines", [])))}"' for i in idx)
    try:
        res = ask_ai(QUERY_PROMPT.replace("[[TITLE]]", title).replace("[[NEED]]", str(need)).replace("[[SCENES]]", rows), ai, web=False, log=log)
    except Exception as e:
        log(f"ขอคำค้นภาพเพิ่มไม่ได้ ({str(e)[:100]})")
        return {}
    out = {}
    for r in res.get("retry", []) if isinstance(res, dict) else []:
        try:
            i = int(r.get("scene"))
        except (TypeError, ValueError, AttributeError):
            continue
        qs = [str(q).strip() for q in r.get("queries", []) if isinstance(q, str) and q.strip()][:3] if isinstance(r.get("queries"), list) else []
        if i in idx and qs and i not in out:
            out[i] = qs
    return dict(list(out.items())[:max(4, need * 3)])


def _photo_run_span(chosen, segs, k, extra=()):
    """เวลาที่ภาพของฉาก k ค้างบนจอ (ฉากติดกันที่ใช้รูปเดียวกัน + ฉาก extra ที่จะให้ค้างต่อ)"""
    page, run = chosen[k]["page"], {k, *extra}
    j = min(run) - 1
    while j >= 0 and j in chosen and chosen[j]["page"] == page:
        run.add(j); j -= 1
    j = max(run) + 1
    while j < len(segs) and j in chosen and chosen[j]["page"] == page:
        run.add(j); j += 1
    return segs[max(run)]["end"] - segs[min(run)]["t"]


def _cap_photo_holds(chosen, segs, log=print):
    """รูปเดียวกันในฉากติดกันรวมแล้วเกิน 8 วิ: ถอดรูปฉากหลังออก (เป็นกระดานวาดแทน) ภาพบนจอจะเปลี่ยนทุก ≤8 วิ"""
    for i in sorted(chosen):
        j = i + 1
        while j in chosen and chosen[j]["page"] == chosen[i]["page"]:
            if segs[j]["end"] - segs[i]["t"] > MAX_HOLD:
                log(f"รูปเดียวกันค้างฉาก {i + 1}-{j + 1} เกิน {MAX_HOLD:.0f} วิ · ฉาก {j + 1} เปลี่ยนเป็นกระดานวาด")
                chosen.pop(j)
                break
            j += 1


def visual_holds(segs):
    """[(ฉากแรก, ฉากสุดท้าย, วินาที)] ช่วงที่ภาพบนจอไม่เปลี่ยน (ภาพจริงเดียวกัน หรือกระดาน beat เดียวกัน)"""
    units, cur = [], None
    for i, s in enumerate(segs):
        vis = ("img", s["image"]) if s.get("image") else ("board", s.get("beat") or f"#{i}")
        if units and vis == cur:
            units[-1][1] = i
        else:
            units.append([i, i]); cur = vis
    return [(a, b, round(segs[b]["end"] - segs[a]["t"], 2)) for a, b in units]


def _split_hold(g, segs):
    """กระดานที่ค้างเกิน 8 วิ (หลายฉาก) แบ่งเป็น 2 กระดาน ตรงจุดที่สองฝั่งยาวใกล้กันที่สุด (แบ่งซ้ำจนไม่เกิน)"""
    span = lambda x: segs[x[-1]]["end"] - segs[x[0]]["t"]
    if len(g) < 2 or span(g) <= MAX_HOLD:
        return [g]
    c = min(range(1, len(g)), key=lambda c: max(span(g[:c]), span(g[c:])))
    return _split_hold(g[:c], segs) + _split_hold(g[c:], segs)


def _fix_short_runs(chosen, segs, reserve, lo, hi, log=print):
    """ช่วงไม่มีภาพจริงที่สั้นและติดภาพจริงทั้งสองข้าง: (1) ถอดภาพข้างๆ ออก 1 ภาพให้ช่วงวาดยาวขึ้น ถ้ายังมีภาพจริงไม่ต่ำกว่าเป้า
    (2) ไม่งั้นให้ภาพข้างๆ ค้างต่อในช่วงนั้น (รูปเดียวกัน ฉากต่อเนื่อง) (3) เต็มเพดานแล้ว ถอดภาพข้างๆ แม้ต่ำกว่าเป้า (เวลาวาดสำคัญกว่า)"""
    n = len(segs)
    span = lambda r: segs[r[-1]]["end"] - segs[r[0]]["t"]
    for _ in range(n):
        runs, cur = [], []
        for i in range(n):
            if i in chosen:
                runs += [cur] if cur else []
                cur = []
            else:
                cur.append(i)
        runs += [cur] if cur else []
        short = [r for r in runs if span(r) < SHORT_BOARD and not set(r) & reserve]
        if not short:
            return
        r = min(short, key=span)
        nb = [k for k in (r[0] - 1, r[-1] + 1) if k in chosen and k != 0]

        def after_drop(k):
            run = set(r) | {k}
            j = k - 1
            while j >= 0 and j not in chosen:
                run.add(j); j -= 1
            j = k + 1
            while j < n and j not in chosen:
                run.add(j); j += 1
            return segs[max(run)]["end"] - segs[min(run)]["t"]

        drop = sorted((k for k in nb if len(chosen) - 1 >= lo and after_drop(k) >= SHORT_BOARD), key=lambda k: (chosen[k].get("sure", 2), segs[k]["end"] - segs[k]["t"]))
        src = [k for k in (r[0] - 1, r[-1] + 1) if k in chosen]
        if drop:
            log(f"ฉาก {r[0] + 1}-{r[-1] + 1} วาดได้แค่ {span(r):.1f} วิ · ถอดภาพฉาก {drop[0] + 1} ให้กระดานยาวขึ้น")
            chosen.pop(drop[0])
        elif (src := [k for k in src if _photo_run_span(chosen, segs, k, r) <= MAX_HOLD]) and len(chosen) + len(r) <= hi + 1:  # ค้างต่อได้ถ้ารวมแล้วไม่เกิน 8 วิ
            k = max(src, key=lambda k: chosen[k].get("sure", 2))
            log(f"ฉาก {r[0] + 1}-{r[-1] + 1} สั้น ({span(r):.1f} วิ) · ให้ภาพฉาก {k + 1} ค้างต่อ")
            for i in r:
                chosen[i] = {**chosen[k], "hold": k}
        elif nb:
            log(f"ฉาก {r[0] + 1}-{r[-1] + 1} สั้น ({span(r):.1f} วิ) · ถอดภาพฉาก {nb[0] + 1} (ภาพจริงจะต่ำกว่าเป้า)")
            chosen.pop(nb[0])
        else:
            return


def load_photos(work, segs, log=print, progress=None, title="", ai="auto", sources=(), news=True):
    """ภาพจริงฟรี (2026-10-31d): ค้นหลายคลัง (Wikipedia, Commons, iNaturalist, NASA, Openverse) -> AI ตรวจว่ารูปตรงประโยคจริง
    (ดูชื่อ/คำอธิบาย/หมวดของรูป) -> ฉากที่ยังไม่มีรูปให้ AI เสนอคำค้นใหม่แล้วค้นอีกรอบ -> คุมสัดส่วนภาพจริง 40-55%
    ผลเลือกเก็บใน photo-picks.json (ทำต่อได้โดยไม่เรียก AI ซ้ำ)"""
    from PIL import Image
    credits_file, picks_file = work / "photo-credits.json", work / "photo-picks.json"
    credits = json.loads(credits_file.read_text()) if credits_file.is_file() else {}
    n = len(segs)
    lo, hi = max(1, math.ceil(n * PHOTO_LO - 1e-9)), max(1, int(n * PHOTO_HI))  # ceil: 46 ฉาก = อย่างน้อย 19 ภาพ (≥40%)
    picks = json.loads(picks_file.read_text()) if picks_file.is_file() else None
    # ฉากปิดท้ายสั้น: ฉากก่อนหน้าเว้นไว้เป็นกระดานวาด (รวมกับฉากปิดท้ายเป็นกระดาน icons 3 ช่องที่วาดทันไม่ต้องเร่ง)
    reserve = set()
    if n >= 3 and OUTRO.search(segs[-1]["text"]):
        reserve.add(n - 1)
        if segs[-1]["end"] - segs[-1]["t"] < 7:
            reserve.add(n - 2)
    if picks is None:
        seen_q, cands, chosen = {}, {}, {}
        report(progress, title, 40, "ค้นภาพจากเว็บข่าว" if news else "ค้นภาพประกอบ")
        # เรื่องเล่า/เรื่องแต่ง (plan["narrative"]) ไม่ใช้ภาพข่าว: กันภาพคนจริงมาแทนตัวละคร
        news, news_all = news_pool(segs, title, sources, reserve, ai, log) if news else ({}, [])
        for i, s in enumerate(segs):
            if i in reserve:
                cands[i] = []
                continue
            alts = s.get("photo_alt") if isinstance(s.get("photo_alt"), list) else []
            qs = [q for q in [s.get("photo"), *alts[:2]] if isinstance(q, str) and q.strip()] if s.get("photo") else []
            first = [{**c, "query": s.get("photo") or title} for c in news.get(i, [])[:NEWS_PER_SCENE]]  # ภาพข่าวก่อน (ผู้ใช้สั่ง)
            free = _gather(list(dict.fromkeys(q.strip() for q in qs)), log, seen_q) if qs else []
            cands[i] = list({c["page"]: c for c in first + free[:4]}.values())  # ข่าวไม่เกิน 3 + คลังฟรีไม่เกิน 4
            report(progress, title, 40 + int(5 * (i + 1) / n), f"ค้นภาพประกอบ {i + 1}/{n} ฉาก")
        # รูปที่ค้นได้ทั้งคลิป (เรื่องเดียวกัน) เสนอให้ฉากที่ค้นเองไม่ได้/ไม่มีคำค้นด้วย AI เลือกเฉพาะที่ตรงประโยค
        pool = list({c["page"]: c for c in news_all + [c for i in sorted(cands) for c in cands[i]]}.values())  # ภาพข่าวทั้งเรื่องขึ้นก่อน
        for i in range(n):
            if i not in reserve and not cands.get(i):
                cands[i] = [{**c, "pool": True} for c in pool[:4]]

        def ask(idx, round_no):
            prompt = (PHOTO_PICK_PROMPT.replace("[[TITLE]]", title).replace("[[LO]]", str(lo)).replace("[[HI]]", str(hi)).replace("[[N]]", str(n))
                      .replace("[[SCENES]]", "\n".join(_photo_line(i, segs[i], cands[i]) for i in idx)))
            try:
                res = ask_ai(prompt, ai, web=False, log=log)
            except Exception as e:  # AI ตรวจรูปไม่ได้: ใช้เฉพาะรูปที่คำค้นตรงชื่อ/คำอธิบายเกือบทุกคำ
                log(f"AI ตรวจรูปไม่ได้ ({str(e)[:100]}) · ใช้รูปที่ชื่อตรงคำค้นเท่านั้น")
                for i in idx:
                    c = next((c for c in cands[i] if not c.get("news") and recap._relevant(c.get("query", ""), c["title"] + " " + c.get("desc", ""), 0.99)), None)
                    if c:
                        chosen[i] = {**c, "sure": 2, "round": round_no}
                return []
            for p in res.get("picks", []) if isinstance(res, dict) else []:
                try:
                    i, k, sure = int(p.get("scene")), int(p.get("pick")), int(p.get("sure") or 2)
                except (TypeError, ValueError, AttributeError):
                    continue
                if i in idx and 0 <= k < len(cands.get(i, [])) and sure >= 2:
                    chosen[i] = {**cands[i][k], "sure": sure, "round": round_no}
            return [r for r in (res.get("retry", []) if isinstance(res, dict) else []) if isinstance(r, dict)]

        retry = ask(range(n), 1)
        again = []
        for r in retry:
            try:
                i = int(r.get("scene"))
            except (TypeError, ValueError):
                continue
            qs = [str(q).strip() for q in r.get("queries", []) if isinstance(q, str) and q.strip()][:3] if isinstance(r.get("queries"), list) else []
            if 0 <= i < n and i not in chosen and i not in reserve and qs:
                found = _gather(qs, log, seen_q)
                cands[i] = list({c["page"]: c for c in found + cands[i]}.values())[:6]
                if found:
                    again.append(i)
        if again and len(chosen) < hi:
            log(f"ค้นภาพรอบสอง {len(again)} ฉาก (คำค้นใหม่จาก AI)")
            ask(again, 2)
        def prune():  # รูปเดียวกันไม่เกิน 2 ฉาก · ฉากปิดท้ายเว้นไว้ · ภาพเดียวค้างไม่เกิน 8 วิ
            used = {}
            for i in sorted(chosen):
                used[chosen[i]["page"]] = used.get(chosen[i]["page"], 0) + 1
                if used[chosen[i]["page"]] > PHOTO_REUSE:
                    chosen.pop(i)
            for i in reserve:
                chosen.pop(i, None)
            _cap_photo_holds(chosen, segs, log)

        prune()  # 2026-10-31f: ตัดรูปซ้ำ/ค้างนานก่อน แล้วค่อยดูว่าถึง 40% ไหม (เดิมตัดทีหลัง = ต่ำกว่าเป้าโดยไม่ได้ค้นเพิ่ม)
        if len(chosen) < lo:  # 2026-10-31f: ยังต่ำกว่า 40% = ขอคำค้นใหม่ให้ "ทุกฉาก" ที่ยังไม่มีรูป (ไม่ใช่แค่ฉากที่ AI เสนอเอง) แล้วตรวจอีกรอบ
            more = _more_queries([i for i in range(n) if i not in chosen and i not in reserve], segs, title, lo - len(chosen), ai, log)
            third = []
            for i, qs in more.items():
                found = _gather(qs, log, seen_q)
                if found:
                    cands[i] = list({c["page"]: c for c in found + [c for c in cands.get(i, []) if not c.get("pool")]}.values())[:6]
                    third.append(i)
            if third:
                had = len(chosen)
                log(f"ค้นภาพรอบสาม {len(third)} ฉาก (ภาพจริงยัง {had}/{n} ต่ำกว่าเป้า {lo})")
                ask(third, 3)
                prune()
                log(f"ค้นภาพรอบสาม: ได้เพิ่ม {len(chosen) - had} ฉาก")
            else:
                log(f"ค้นภาพรอบสาม: คำค้นใหม่ {len(more)} ฉาก ไม่เจอรูปเพิ่ม")
        # คุมสัดส่วน: เกิน 55% ตัดรูปที่ตรงน้อยสุด (เก็บฉากแรกไว้เสมอ = ภาพจริงมาก่อน), รูปเดียวกันไม่เกิน 2 ฉาก (prune ด้านบน)
        if 0 not in chosen and 0 not in reserve and chosen:  # cold open (2026-10-31e): ฉากแรกต้องเป็นภาพจริงที่สะดุดตาที่สุดของเรื่อง
            used = {}
            for c in chosen.values():
                used[c["page"]] = used.get(c["page"], 0) + 1
            best = max((i for i in chosen if used[chosen[i]["page"]] < PHOTO_REUSE), key=lambda i: (chosen[i]["sure"], -i), default=None)
            if best is not None:
                chosen[0] = {**chosen[best], "round": "opener"}
                log(f"ฉากแรกยังไม่มีภาพจริง · ใช้ภาพที่ตรงเรื่องที่สุด (ฉาก {best + 1}) เปิดคลิป")
        while len(chosen) > hi:
            drop = min((i for i in chosen if i != 0), key=lambda i: (chosen[i]["sure"], -i))
            chosen.pop(drop)
        _cap_photo_holds(chosen, segs, log)
        _fix_short_runs(chosen, segs, reserve, lo, hi, log)
        picks = {str(i): c for i, c in sorted(chosen.items())}
        save_json(picks_file, picks)
    for i, s in enumerate(segs):
        s["image"], s["photo_info"] = "", None
        c = picks.get(str(i))
        if not c:
            continue
        name = f"photo-{hashlib.sha1(c['page'].encode()).hexdigest()[:10]}" + (".png" if re.search(r"\.png($|\?)", c["url"], re.I) else ".jpg")
        path = work / name
        try:
            if not (name in credits and path.is_file()):
                path.write_bytes(recap.fetch_bytes(c["url"], 60, bool(c.get("news"))))
                with Image.open(path) as image:
                    image.verify()
                if c.get("news"):  # 2026-11-03: ภาพข่าวบางเว็บเป็นภาพย่อเล็ก ขยายแล้วแตก (คลังฟรีกรองขนาดจากข้อมูลคลังแล้ว)
                    with Image.open(path) as image:
                        if min(image.size) < 300:
                            raise ValueError(f"ภาพเล็กเกินไป {image.size}")
                credits[name] = {k: c[k] for k in ("url", "title", "author", "license", "license_url", "page", "source", "news") if k in c}
                save_json(credits_file, credits)
            s["image"] = name
            s["photo_info"] = {"title": c["title"], "source": c.get("source", ""), "license": c["license"], "sure": c.get("sure"), "query": c.get("query", ""),
                               "page": c["page"], "round": c.get("round")}
            log(f"ภาพฉาก {i + 1}/{n}: {c['title']} ({c.get('source', 'Wikimedia Commons')} · {c['license']} · ตรง {c.get('sure')}/3)")
        except Exception as e:
            path.unlink(missing_ok=True)
            log(f"ภาพฉาก {i + 1}: โหลดรูปไม่สำเร็จ ({type(e).__name__}) · ใช้กระดานวาดแทน")
        if not s["image"] and s.get("draw") in PHOTO_DRAWS:
            s["draw"] = ""
        report(progress, title, 45 + int(5 * (i + 1) / n), f"หาภาพประกอบ {i + 1}/{n} ฉาก")
    count = sum(bool(s["image"]) for s in segs)
    log(f"ได้ภาพประกอบ {count}/{n} ฉาก ({round(100 * count / max(1, n))}%)" + (" · ต่ำกว่าเป้า 40%" if count < lo else ""))
    return credits


ICON_SET = set(" ".join(ICONS.values()).split())


def _compose(cands, text, lines=()):
    """ตัวสำรองที่ไม่โล่ง (แทนการให้ sketch.js เดาไอคอนเดียว): รวมไอคอน+ป้ายจากแบบที่ AI ให้มาเป็น icons 3 ช่อง หรือ list 3 ข้อ"""
    items = [x for _, t in cands for x in t if isinstance(x, str)]
    icons = list(dict.fromkeys(x for x in items if ":" in x and x.split(":")[0].strip().lower() in ICON_SET))
    if OUTRO.search(text) and len(icons) < 3:
        icons = list(dict.fromkeys(icons + ["love:กดไลก์", "bell:กดติดตาม", "cat:ค่าอาหารแมว"]))
    out = []
    if len(icons) >= 3:
        out.append(("icons", icons[:3]))
    if len(icons) >= 2:
        out.append(("icons", icons[:2]))  # ตัวเลือกเบา: 2 ไอคอนใหญ่ (ชื่อแบบซ้ำกันได้ใน candidates แต่ draw_text ต่าง)
    labels = list(dict.fromkeys(x.split(":")[-1].strip() for x in items if x.split(":")[-1].strip() and len(x.split(":")[-1].strip()) <= 18))
    if len(labels) >= 2:
        out.append(("list", labels[:3]))
    elif len(lines) >= 2:  # ไม่มีแบบจาก AI: ประโยคของกระดานเป็น list (ตัดยาวไม่เกิน 26 ตัว)
        out.append(("list", [l if len(l) <= 26 else l[:25] + "…" for l in lines][:3]))
    return out


def _board_runs(segs):
    runs, cur = [], []
    for i, s in enumerate(segs):
        if s.get("image"):
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(i)
    return runs + ([cur] if cur else [])


def ask_boards(segs, title, ai="auto", log=print, work=None):
    """AI จัดกระดานวาดเฉพาะฉากที่ไม่มีภาพจริง (เรียกครั้งที่สอง หลังรู้ว่าฉากไหนมีรูป และรู้ความยาวเสียงแต่ละฉาก)
    คืน [(segments, options, custom)] ที่ผ่านการตรวจแล้ว เก็บผลดิบใน boards.json (ทำต่อได้โดยไม่เรียก AI ซ้ำ)"""
    runs = _board_runs(segs)
    if not runs:
        return []
    cache = work / "boards.json" if work else None
    if cache and cache.is_file():
        res = json.loads(cache.read_text(encoding="utf-8"))
    else:
        txt = "\n".join(f"--- ช่วงที่ {r + 1} ---\n" + "\n".join(f'ฉาก {i} ({segs[i]["end"] - segs[i]["t"]:.1f} วิ): "{segs[i]["text"]}"' for i in run)
                        for r, run in enumerate(runs))
        prompt = (BOARD_PROMPT.replace("[[TITLE]]", title).replace("[[RUNS]]", txt)
                  .replace("[[GROUPS]]", "\n".join(f"  {k}: {v}" for k, v in DRAW_GROUPS.items() if k != "ภาพจริง"))
                  .replace("[[ICONS]]", "\n".join(f"  {k}: {v}" for k, v in ICONS.items()))
                  .replace("[[EXAMPLE]]", json.dumps(CUSTOM_EXAMPLE, ensure_ascii=False, separators=(",", ":"))))
        log("จัดกระดานวาดและภาพวาดเฉพาะเรื่อง (AI)...")
        res = ask_ai(prompt, ai, web=False, log=log)
        if cache:
            save_json(cache, res)
    run_of = {i: r for r, run in enumerate(runs) for i in run}
    taken, out = set(), []
    for b in res.get("boards", []) if isinstance(res, dict) else []:
        if not isinstance(b, dict) or not isinstance(b.get("segments"), list):
            continue
        try:
            idx = sorted({int(x) for x in b["segments"]})
        except (TypeError, ValueError):
            continue
        if (not idx or len(idx) > 3 or any(i not in run_of or i in taken for i in idx) or len({run_of[i] for i in idx}) > 1
                or idx != list(range(idx[0], idx[-1] + 1))):
            continue
        taken.update(idx)
        out.append((idx, norm_boards(b.get("options")), b.get("custom") if isinstance(b.get("custom"), dict) else None))
    return out


def ask_customs(boards, title, ai="auto", log=print, work=None, need=2, budgets=None, fix="", cache_name="customs.json"):
    """AI รอบภาพวาดเฉพาะเรื่อง (เรียกเมื่อบท/รอบกระดานให้ custom มาไม่ถึง 2 ภาพ): boards = [(n, dur, text)] คืน {n: custom} ที่ผ่าน validate
    ไม่ผ่านตรวจ -> ส่งเหตุผลให้ AI แก้อีก 1 รอบ ผลดิบเก็บใน customs.json"""
    cache = work / cache_name if work else None
    if cache and cache.is_file():
        rounds = json.loads(cache.read_text(encoding="utf-8"))
    else:
        rounds = []
    ok, budgets = {}, budgets or {}
    valid_n = {n for n, _, _ in boards}
    for r in range(2):
        if r < len(rounds):
            res = rounds[r]
        else:
            prompt = (CUSTOM_PROMPT.replace("[[TITLE]]", title).replace("[[NEED]]", f"{need}-4")
                      .replace("[[BOARDS]]", "\n".join(f'กระดาน {n} ({d:.1f} วิ · วาดทันไม่เกิน {budgets.get(n, max(6, int(d * 1.5)))} เส้น): "{t}"' for n, d, t in boards))
                      .replace("[[EXAMPLE]]", json.dumps(CUSTOM_EXAMPLE, ensure_ascii=False, separators=(",", ":"))).replace("[[FIX]]", fix))
            log("ออกแบบภาพวาดเฉพาะเรื่อง (AI)..." if r == 0 else "ให้ AI แก้ภาพวาดที่ไม่ผ่านตรวจ...")
            res = ask_ai(prompt, ai, web=False, log=log)
            rounds.append(res)
            if cache:
                save_json(cache, rounds)
        bad = []
        for c in res.get("customs", []) if isinstance(res, dict) else []:
            try:
                n, d = int(c.get("board")), c.get("custom")
            except (TypeError, ValueError, AttributeError):
                continue
            if n not in valid_n or n in ok or not isinstance(d, dict):
                continue
            why = boardplan.validate_custom(d)
            if why is None:
                ok[n] = d
            else:
                bad.append(f'กระดาน {n} ({d.get("id")}): {why}')
        if len(ok) >= need or r == 1:
            break
        fix = "รอบก่อนไม่ผ่านตรวจ แก้ให้ผ่าน: " + "; ".join(bad[:4]) + f" (ผ่านแล้ว {len(ok)} ภาพ ต้องการอีก {need - len(ok)} ภาพจากกระดานที่ยังไม่มี)\n" if bad else f"รอบก่อนได้ {len(ok)} ภาพ ต้องการอีก {need - len(ok)} ภาพ\n"
        boards = [b for b in boards if b[0] not in ok]
    return ok


def plan_boards(segs, title, log=print, work=None, ai="auto"):
    """จัดกระดานวาด (2026-10-31d): ฉากไม่มีภาพที่ต่อกัน 1-3 ฉาก = กระดานเดียว แบบวาดจาก AI (เรียกรอบสองเฉพาะกระดานถ้าบทหลักให้มาไม่ครบ)
    แล้วให้ boardplan เลือกแบบที่วาดทัน (เร่งไม่เกิน 1.3 เท่า) + ไม่ซ้ำคลิปก่อน กระดานที่วาดไม่ทันรวมกับกระดานข้างๆ ให้มีเวลามากขึ้น
    คืนรายงาน (เขียนลง doctor-kid/out/last-boardplan.json ด้วย)"""
    for s in segs:
        s.pop("fallback", None)
    nophoto = [i for i, s in enumerate(segs) if not s.get("image")]
    main_ok = (sum(bool(segs[i].get("boards")) for i in nophoto) >= 0.7 * len(nophoto) and sum(isinstance(segs[i].get("custom"), dict) for i in nophoto) >= 2
               and sum(bool(segs[i].get("beat")) for i in nophoto) >= 0.5 * len(nophoto))
    asked, source = [], "บทหลัก"
    if nophoto and not main_ok:
        try:
            asked = ask_boards(segs, title, ai, log, work)
            source = "AI รอบกระดาน"
        except Exception as e:
            log(f"AI จัดกระดานรอบสองไม่ได้ ({str(e)[:120]}) · ใช้แบบจากบทหลัก")
    groups, meta = [], {}
    covered = {i for g, _, _ in asked for i in g}
    for g, opts, custom in asked:
        groups.append(g); meta[g[0]] = (opts, custom)
    for i in nophoto:  # ฉากที่ AI รอบสองไม่ได้จัด: จัดตาม beat ของบทหลัก (ติดกัน beat เดียวกัน ไม่เกิน 3 ฉาก)
        if i in covered:
            continue
        s = segs[i]
        last = next((g for g in groups if g[-1] == i - 1 and g[0] not in {x[0] for x, _, _ in asked}), None)
        if last and s.get("beat") and segs[last[0]].get("beat") == s["beat"] and len(last) < 3:
            last.append(i)
        else:
            groups.append([i])
    groups.sort(key=lambda g: g[0])
    merges, splits = [], []
    span = lambda g: segs[g[-1]]["end"] - segs[g[0]]["t"]
    for g in list(groups):  # 2026-10-31f: กระดานเดียวค้างเกิน 8 วิ = แบ่งเป็น 2 beat (ตัวเลือก/ภาพวาดเฉพาะเรื่องอยู่กับครึ่งแรก)
        parts = _split_hold(g, segs)
        if len(parts) > 1:
            k = groups.index(g)
            groups[k:k + 1] = parts
            splits.append([list(p) for p in parts])
            log(f"กระดานฉาก {g[0] + 1}-{g[-1] + 1} ค้าง {span(g):.1f} วิ เกิน {MAX_HOLD:.0f} วิ · แบ่งเป็น {len(parts)} กระดาน")

    def joinable(a, b):
        return (0 <= a < b < len(groups) and groups[a][-1] + 1 == groups[b][0] and len(groups[a]) + len(groups[b]) <= 3
                and span(groups[a] + groups[b]) <= MAX_HOLD)  # รวมแล้วต้องไม่ค้างเกิน 8 วิ

    def join(a, b):  # รวมกระดาน a กับ b (ติดกัน) ตัวเลือก/ภาพวาดของกระดานแรกมาก่อน
        ma, mb = meta.get(groups[a][0]), meta.get(groups[b][0])
        if ma or mb:
            oa, ca = ma or (None, None); ob, cb = mb or (None, None)
            meta[groups[a][0]] = ((oa or []) + (ob or []), ca or cb)
        merges.append(groups[a] + groups[b])
        groups[a:b + 1] = [groups[a] + groups[b]]

    while True:  # กระดานสั้นกว่า 5.5 วิ วาดอะไรได้น้อย: รวมกับกระดานข้างๆ ที่ติดกันก่อน (ฉากรวมไม่เกิน 3)
        short = [(span(g), j) for j, g in enumerate(groups) if span(g) < 5.5 and (joinable(j - 1, j) or joinable(j, j + 1))]
        if not short:
            break
        _, j = min(short)
        k = min([k for k in (j - 1, j + 1) if joinable(min(j, k), max(j, k))], key=lambda k: span(groups[k]))
        join(min(j, k), max(j, k))

    def custom_of(g):
        c = (meta.get(g[0]) or (None, None))[1]
        return c if isinstance(c, dict) else next((segs[k]["custom"] for k in g if isinstance(segs[k].get("custom"), dict)), None)

    have = sum(1 for g in groups if custom_of(g) and boardplan.validate_custom(custom_of(g)) is None)
    if have < 2 and groups:  # ภาพวาดเฉพาะเรื่องไม่ถึง 2: เรียก AI เฉพาะภาพวาด สำหรับกระดานยาวที่ยังไม่มี (ยาวสุดก่อน)
        free = sorted((j for j, g in enumerate(groups) if not custom_of(g) and not (OUTRO.search(" ".join(segs[k]["text"] for k in g)) and g[-1] == len(segs) - 1)),
                      key=lambda j: -span(groups[j]))[:5]
        if free:
            try:
                got = ask_customs([(j, span(groups[j]), " ".join(segs[k]["text"] for k in groups[j])) for j in sorted(free)], title, ai, log, work, need=2 - have)
            except Exception as e:
                got = {}
                log(f"AI ออกแบบภาพวาดเฉพาะเรื่องไม่ได้ ({str(e)[:120]})")
            for j, d in got.items():
                opts = (meta.get(groups[j][0]) or (None, None))[0]
                meta[groups[j][0]] = (opts, d)

    def make_board(g):
        opts, custom = meta.get(g[0], (None, None))
        cands = [tuple(b) for b in opts] if opts else []
        cands += [tuple(b) for k in g for b in segs[k].get("boards", [])]
        cands = [(d, json.loads(t)) for d, t in dict.fromkeys((d, json.dumps(t, ensure_ascii=False)) for d, t in cands)]
        if custom is None:
            custom = next((segs[k]["custom"] for k in g if isinstance(segs[k].get("custom"), dict)), None)
        text = " ".join(segs[k]["text"] for k in g)
        dur = round(segs[g[-1]]["end"] - segs[g[0]]["t"], 3)
        light = [c for c in cands if c[0] not in HEAVY]
        if dur < 5 and light:  # กระดานสั้น: แบบเบาก่อน (แบบหนักยังอยู่ท้ายรายการ ถ้าเช็กเวลาแล้วทันก็ใช้ได้)
            cands = light + [c for c in cands if c[0] in HEAVY]
        if OUTRO.search(text) and g[-1] == len(segs) - 1:  # กระดานปิดท้าย: icons 3 ช่องเต็มกระดานก่อน
            cands = sorted(cands, key=lambda c: not (c[0] == "icons" and len(c[1]) >= 3))
        for c in _compose(cands, text, [segs[k]["text"].strip() for k in g]):
            if c not in cands:
                cands.append(c)
        return {"dur": dur, "text": text, "i": g[0], "candidates": cands, "word": segs[g[0]].get("word", ""),
                "tags": [str(t).lower() for t in (custom or {}).get("tags", [])] if custom else [], **({"custom": custom} if custom else {})}

    hist = boardplan.load(SKETCH_LIB / "history.json", {"clips": []})
    lib = boardplan.load(SKETCH_LIB / "custom.json", {"drawings": []})
    seed = int(hashlib.sha1(title.encode()).hexdigest()[:8], 16)
    fits = boardplan.node_fits(STUDIO)
    def run_plan(first):
        for attempt in range(5):
            boards = [{**make_board(g), "beat": f"b{n + 1}"} for n, g in enumerate(groups)]
            picks, rep = boardplan.plan(boards, hist, lib, seed=seed, fits=fits, log=log if first and attempt == 0 else (lambda *_: None))
            slow = [j for j, p in enumerate(picks) if (p.get("speed") or 0) > boardplan.MAX_SPEED or p.get("custom_slow")] if attempt < 4 else []
            merged = False
            for j in slow:  # วาดไม่ทัน: รวมกับกระดานข้างๆ ที่ติดกัน (ฉากรวมไม่เกิน 3) ให้เวลาวาดมากขึ้น
                k = next((k for k in (j + 1, j - 1) if joinable(min(j, k), max(j, k))), None)
                if k is not None:
                    join(min(j, k), max(j, k))
                    merged = True
                    break
            if not merged:
                break
        return boards, picks, rep

    boards, picks, rep = run_plan(True)
    slowc = [j for j, p in enumerate(picks) if p.get("custom_slow")]
    if len(rep["accepted"]) + len(rep.get("reused", [])) < 2 and slowc:  # ภาพวาดเฉพาะเรื่องวาดไม่ทัน: ให้ AI วาดใหม่ให้เส้นน้อย/สั้นลงตามงบเวลาจริง 1 รอบ
        budgets = {j: max(6, int(picks[j]["custom_strokes"] / picks[j]["custom_speed"] * 0.8)) for j in slowc}
        fix = "รอบก่อนวาดไม่ทันเวลา ต้องวาดใหม่ให้ง่ายลง (เส้นน้อยลง เส้นสั้นลง ไม่ต้องแรเงา): " + "; ".join(
            f'กระดาน {j} ({boards[j]["custom"].get("id")}) มี {picks[j]["custom_strokes"]} เส้น ต้องเร่ง {picks[j]["custom_speed"]:.1f} เท่า -> ไม่เกิน {budgets[j]} เส้น' for j in slowc) + "\n"
        try:
            got = ask_customs([(j, boards[j]["dur"], boards[j]["text"]) for j in slowc], title, ai, log, work, need=min(len(slowc), 2 - len(rep["accepted"]) - len(rep.get("reused", []))),
                              budgets=budgets, fix=fix, cache_name="customs-simple.json")
        except Exception as e:
            got = {}
            log(f"AI วาดภาพเฉพาะเรื่องแบบง่ายไม่ได้ ({str(e)[:120]})")
        if got:
            gone = {str(boards[j]["custom"].get("id")) for j in got}
            for j, d in got.items():
                meta[groups[j][0]] = ((meta.get(groups[j][0]) or (None, None))[0], d)
                for k in groups[j]:
                    segs[k].pop("custom", None)
            old_rej = [r for r in rep["rejected"] if r[0] not in gone]
            boards, picks, rep = run_plan(False)
            rep["rejected"] = old_rej + [r for r in rep["rejected"] if r not in old_rej]
    for name, why in rep["rejected"]:
        log(f"ภาพวาดเฉพาะเรื่อง {name} ไม่ผ่าน ({why}) · ใช้แบบสำเร็จรูปแทน")
    for g, b, pick in zip(groups, boards, picks):
        for k in g:
            s = segs[k]
            s.update(beat=b["beat"] if len(g) > 1 or pick["draw"] == "custom" else "", draw=pick["draw"], draw_text=pick.get("draw_text", []))
            if pick["draw"] == "custom":
                s.update(custom=pick["custom"], fallback=pick.get("fallback", "word"))
            else:
                s.pop("custom", None)
    for name in rep["accepted"]:
        custom = next(b["custom"] for b in boards if b.get("custom") and str(b["custom"].get("id")) == name)
        boardplan.save_custom(SKETCH_LIB / "custom.json", custom, clip=title)
    log("กระดานวาด: " + ", ".join(f"{p['draw'] or '(เดาเอง)'}×{p.get('speed') or 0:.2f}" for p in picks)
        + (f" · ภาพวาดเฉพาะเรื่อง {len(rep['accepted'])} ภาพ" if rep["accepted"] else "") + (f" · รวมกระดาน {len(merges)} ครั้ง" if merges else ""))
    info = {"title": title, "source": source, "boards": [{"beat": b["beat"], "segments": g, "dur": b["dur"], "draw": p["draw"], "speed": p.get("speed"),
                                                          "custom": (p.get("custom") or {}).get("id") if p["draw"] == "custom" else None,
                                                          "options": [c[0] for c in b["candidates"]]} for g, b, p in zip(groups, boards, picks)], **rep,
            "merges": merges, "splits": splits, "photos": sum(bool(s.get("image")) for s in segs), "segments": len(segs),
            "holds_over": [h for h in visual_holds(segs) if h[2] > MAX_HOLD],
            "photo_list": [{"scene": i, "line": s["text"], **(s.get("photo_info") or {})} for i, s in enumerate(segs) if s.get("image")]}
    (STUDIO / "out").mkdir(exist_ok=True)
    save_json(STUDIO / "out" / "last-boardplan.json", info)
    return info


def classic_clip(work, plan, log=print, progress=None, video=None, ai="auto"):
    """ภาพแบบเดิม: เสียงทีละประโยค -> รูปจริง/ภาพนิ่งจากคลิปการ์ตูน -> กระดานวาด -> doctor-kid วาดเฟรม คืน (recap.mp4, เครดิตรูป)"""
    title, segs = plan["title"], plan["segments"]
    log("พากย์เสียงน้องหมอ (ElevenLabs)...")
    t = LEAD
    for i, s in enumerate(segs, 1):
        text = no_emoji(" ".join(str(l).strip() for l in s["lines"]))
        s["spoken"] = tts_text(text)  # แก้คำอ่านผิดแล้ว = ไฟล์เสียงใหม่ (ประโยคที่ไม่เปลี่ยนใช้ไฟล์เดิม ไม่เสียเครดิตซ้ำ)
        audio = work / f"voice-{hashlib.sha1(s['spoken'].encode()).hexdigest()[:10]}.mp3"
        if not audio.exists():  # มีแล้ว = รอบก่อนพังกลางทาง ไม่เสียเครดิตซ้ำ
            near = lambda k: no_emoji(" ".join(str(l).strip() for l in segs[k]["lines"])) if 0 <= k < len(segs) else ""
            speak(text, audio, VOICE_LOOKS.get((plan.get("style") or {}).get("voice")), near(i - 2), near(i))
        s.update(text=text, voice=audio.name, t=round(t, 3), end=round(t + duration(audio), 3))
        t = s["end"] + GAP
        report(progress, title, 5 + int(35 * i / len(segs)), f"พากย์เสียง {i}/{len(segs)} ประโยค")

    log("หาภาพประกอบ...")
    credits = {} if video else load_photos(work, segs, log, progress, title, ai=ai, sources=plan.get("sources") or [], news=not plan.get("narrative"))
    if video:
        for i, s in enumerate(segs, 1):
            try:
                at = max(0.0, float(s.get("start", 0))) + 1  # +1 วิ: ภาพตอนต้นฉากมักยังเป็นภาพตัดเปลี่ยน
            except (TypeError, ValueError):
                at = 0.0
            name = f"frame-{int(at * 10)}.jpg"
            if not (work / name).exists():
                run([FFMPEG, "-y", "-v", "error", "-ss", f"{at:.1f}", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(work / name)])
            s["image"] = name if (work / name).is_file() else ""
            report(progress, title, 40 + int(10 * i / len(segs)), f"หาภาพประกอบ {i}/{len(segs)} ฉาก")

    try:
        plan_boards(segs, title, log, work=work, ai=ai)
    except Exception as e:  # จัดกระดานพลาด: ใช้แบบแรกที่ AI ให้ (หรือให้ film.js เดาเอง) คลิปยังทำต่อได้
        log(f"จัดกระดานวาดไม่สำเร็จ ({type(e).__name__}: {e}) · ใช้แบบที่ AI เลือก")
        for s in segs:
            s.update(beat="", draw=(s.get("boards") or [[s.get("draw", ""), s.get("draw_text", [])]])[0][0] if not s.get("image") else "",
                     draw_text=(s.get("boards") or [["", s.get("draw_text", [])]])[0][1])
            s.pop("custom", None)
    log("วาดเฟรมและตัดต่อ...")
    report(progress, title, 50, "วาดเฟรมคลิป (ราว 3-5 นาที)")
    # ล้างของคลิปก่อนหน้าใน doctor-kid/clip เท่านั้น ลบแค่ของข้างใน ไม่ลบตัวโฟลเดอร์
    # (Windows ไม่ให้ลบโฟลเดอร์ที่ Explorer/โปรแกรมอื่นเปิดค้าง → WinError 5)
    CLIP.mkdir(parents=True, exist_ok=True)
    for p in CLIP.iterdir():
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    for s in segs:
        for f in (s["voice"], s["image"]):
            if f:
                shutil.copy(work / f, CLIP / f)
    poses = STUDIO / "assets" / "poses"
    scene = {"title": title, "duration": round(t + 1.4, 3), "hook": plan.get("hook", ""), "style": plan.get("style") or {},
             # ท่าที่มีคู่ปากปิด ใช้สลับตอนเงียบระหว่างคำ = ขยับปาก
             "closed": sorted(p.stem[:-7] for p in poses.glob("*-closed.png") if p.stem[:-7] in {s["pose"] for s in segs}),
             "segments": [{k: s[k] for k in ("text", "pose", "word", "draw", "draw_text", "image", "voice", "t", "end", "beat", "point", "custom", "fallback")
                           if k in s and (k in ("text", "pose", "word", "draw", "draw_text", "image", "voice", "t", "end") or s[k] not in (None, ""))} for s in segs]}
    (STUDIO / "scene.js").write_text("(function(){const S=" + json.dumps(scene, ensure_ascii=False) +
                                     ";if(typeof module!=='undefined')module.exports=S;else globalThis.SCENE=S;})();\n", encoding="utf-8")
    env = {**os.environ, "CHROME_PATH": chrome(), "FFMPEG": FFMPEG}
    for step in (["song.js"], ["engine/render.js", "video"], ["engine/render.js", "mux"]):
        run(["node", *step], cwd=STUDIO, env=env)
    clip = work / "recap.mp4"
    shutil.move(STUDIO / "out" / "doctor-kid.mp4", clip)
    try:  # จดแบบที่ใช้ไว้กันซ้ำในคลิปถัดไป
        boardplan.record(SKETCH_LIB / "history.json", work.name, segs)
        record_style(work.name, title, plan.get("style") or {})
    except Exception as e:
        log(f"จดประวัติกระดานวาดไม่ได้ ({e})")
    return clip, credits


def produce(work, plan, kind, topic, link, log=print, progress=None, video=None, ai="auto"):
    """บท -> เสียง -> ภาพ -> คลิปใน final/ (video = คลิปการ์ตูนต้นฉบับ: ดึงภาพนิ่งตาม "start" แทนรูปจาก Wikimedia)"""
    title, segs = plan["title"], plan["segments"]
    clip, credits, live = None, {}, False
    if STICKMAN and not video:  # 2026-12-05 ผู้ใช้ให้ผ่านสไตล์สติ๊กแมน B5: AI เขียนโค้ดภาพใหม่ทุกคลิป
        import stickman  # นำเข้าตรงนี้ (stickman นำเข้า nongmor)
        try:
            clip, live = stickman.doctor_clip(work, plan, log, progress, ai), True
        except Exception as e:
            log(f"ภาพสติ๊กแมนวาดสดไม่สำเร็จ ({type(e).__name__}: {str(e)[:200]}) · ใช้ภาพจริง+กระดานวาดแบบเดิม")
    if clip is None:
        clip, credits = classic_clip(work, plan, log, progress, video, ai)
    report(progress, title, 98, "ทำปกคลิป แล้วย้ายไปโฟลเดอร์ final")
    cover = make_cover(work, plan, segs, log)
    if cover:  # finalize ลบโฟลเดอร์งานทิ้ง ย้ายปกออกมาพักใน out/ ก่อน
        cover = Path(shutil.move(cover, OUT / f"{work.name}.cover.png"))
    out = finalize(clip, plan, work.name, kind, topic or title, link)
    if cover:
        cover.replace(out.with_name(out.stem + ".cover.png"))  # <ชื่อคลิป>.cover.png คู่คลิปใน final/
    recap.record_writer(out, title, plan.get("writer") or ai, plan.get("ai_roles"), work.name)
    notes = [f"เสียงพากย์: ElevenLabs (เสียงน้องหมอ, {VOICE_MODEL})", f"AI เขียนบท: {plan.get('writer') or ai}"]
    if live:
        notes.append("ภาพ: สติ๊กแมนวาดสด (AI เขียนโค้ดภาพใหม่ทั้งคลิป สไตล์ B5 Character Explainer) · เสียงประกอบ CC0 ไม่ต้องใส่เครดิต")
    used = {s["image"] for s in segs}
    if any(name in used for name in credits):  # เครดิตเฉพาะรูปที่อยู่ในคลิปจริง
        free = {n: p for n, p in credits.items() if n in used and not p.get("news")}
        news = {n: p for n, p in credits.items() if n in used and p.get("news")}
        if free:
            notes.append("ภาพประกอบ (ไลเซนส์ใช้เชิงพาณิชย์ได้ ต้องใส่เครดิต):\n" + "\n".join(
                f"- \"{p['title']}\" โดย {p['author']} | {p['license']} {p.get('license_url', '')} | {p.get('source', 'Wikimedia Commons')} {p['page']}"
                for p in free.values()))
        if news:  # 2026-11-03: ภาพข่าวเป็นลิขสิทธิ์ของแหล่งข่าว ไม่ใช่ไลเซนส์เปิด
            notes.append("ภาพจากเว็บข่าว (ลิขสิทธิ์ของแหล่งข่าว ใส่เครดิตแหล่งข่าวทุกภาพ):\n" + "\n".join(
                f"- ภาพ: {p['author']} | {p['title'].removeprefix('ข่าว: ')} | {p['page']}" for p in news.values()))
    if video:
        notes.append(f"ภาพฉากจากคลิปการ์ตูนต้นฉบับ: {link}")
    # ไว้ดูว่าคำที่เพี้ยนเป็นเพราะข้อความที่ส่ง หรือเพราะตัวเสียงเอง (เจอคำเพี้ยนให้เพิ่มใน คำอ่านผิด.txt)
    notes.append("บทพากย์ที่ส่งให้เสียงอ่านจริง (ไม่ต้องโพสต์):\n" + "\n".join(f"{i}. {s.get('spoken', s['text'])}" for i, s in enumerate(segs, 1)))
    sources = [str(x) for x in plan.get("sources") or [] if str(x).strip()]
    txt = out.with_suffix(".txt")
    rest = txt.read_text(encoding="utf-8").split("\n", 1)[1] if txt.is_file() else ""  # บรรทัดแรกที่ finalize เขียน = ชื่อคลิป
    txt.write_text(post_text(plan) + "\n\n----- ข้างล่างนี้ไม่ต้องโพสต์ (เครดิตภาพใส่ในคำอธิบายด้วยถ้ามีรูปจริง) -----\n" + rest.lstrip("\n")
                   + "\n" + "\n\n".join(notes) + ("\n\nที่มา:\n" + "\n".join(sources) if sources else "") + "\n", encoding="utf-8")
    report(progress, title, 98, 'คลิปพร้อมแล้ว · เพิ่มในรายการล่าสุด', path=out)
    try:
        report(progress, title, 99, 'อัปคลิปขึ้น Google Drive', path=out)
        link = upload_clip(out, work.name, log=log)
        with txt.open('a', encoding='utf-8') as f:
            f.write('\n' + LINK_MARK + link + '\n')
    except Exception as e:
        log(f'อัปคลิปขึ้นที่ฝากไม่ได้ ({e})')
    report(progress, title, 100, "เสร็จแล้ว", path=out)
    return out, plan


def make_doctor(topic="", seconds=0, log=print, ai="auto", progress=None, genre="", **_):
    """น้องหมออธิบายหัวข้อ (เว้นว่าง = AI หาเรื่องตามแนว genre เอง) คืน (path ของไฟล์ final, plan)"""
    topic = topic.strip()
    report(progress, topic or "น้องหมอกำลังหาเรื่อง", 0, "เขียนบท")
    # ไม่ใส่หัวข้อ: มีงานค้างของแนวเดิมให้ทำต่อก่อน
    resume = [p.parent for p in sorted(OUT.glob("nongmor-*/plan.json"))
              if not topic and (p.parent / "genre.txt").is_file() and (p.parent / "genre.txt").read_text(encoding="utf-8") == genre]
    work = resume[0] if resume else OUT / ("nongmor-" + hashlib.sha1((topic or datetime.now().isoformat()).encode()).hexdigest()[:10])
    work.mkdir(parents=True, exist_ok=True)
    (work / "genre.txt").write_text(genre, encoding="utf-8")
    task = TOPIC_TASK.format(topic=topic or "ไม่ได้ให้มา เลือกเอง", genre=genre or "สาระ วิทยาศาสตร์ เรื่องแปลก หรือข่าวน่าสนใจ", angle=random_angle())
    task += "" if topic else "\n" + TOPIC_BIAS  # ไม่ได้ให้หัวข้อ: เอนไปทางเรื่องใกล้ตัว/เหตุการณ์จริงที่ช็อก (2026-10-31e)
    plan = write_plan(work, task, seconds, ai, log, web=True, genre="" if topic else genre)
    return produce(work, plan, "น้องหมอ", topic or genre, (plan.get("sources") or ["-"])[0], log, progress, ai=ai)


def make_doctor_auto(count, seconds=0, log=print, ai="auto", progress=None, genre="", auto_post=True, **_):
    """AI หาเรื่อง/ข่าวเองทีละคลิป คืน ([(final, plan)], [ข้อผิดพลาด])
    auto_post (ค่าเริ่มต้นเปิด 2026-10-31e) = คลิปไหนเสร็จ ตั้งเวลาโพสต์ผ่าน Buffer ทั้ง 3 ที่ทันที ในช่วงคนดูเยอะ 19:30-21:30 น. วันละไม่เกิน 2 คลิป"""
    made, errors = [], []
    for n in range(1, count + 1):
        step = lambda m: log(f"คลิป {n}/{count}: {m}")
        try:
            out, plan = make_doctor("", seconds, log=step, ai=ai, genre=genre, progress=lambda t, percent, stage, **info: report(
                progress, t, percent, stage, index=n, total=count, **info))
            made.append((out, plan))
        except (Exception, SystemExit) as e:  # เก็บบทและเสียงไว้ทำต่อ แล้วไปคลิปถัดไป
            errors.append(f"คลิป {n}: {e}")
            report(progress, f"คลิป {n}", None, str(e), index=n, total=count, error=True)
            continue
        if auto_post:
            try:
                kind = "shorts" if (plan.get("length") or {}).get("max", 0) <= 175 else "regular"
                try:
                    import youtube_publisher
                    kind = "shorts" if youtube_publisher.video_info(out)[0] <= 180 else "regular"
                except Exception:
                    pass
                posted = publish_pending("prime", log=step, progress=progress, selected_paths=[out.name], services=None, youtube_kind=kind)
                if not posted:
                    errors.append(f"คลิป {n}: ตั้งเวลาโพสต์ไม่สำเร็จ (ดูข้อความด้านบน กดโพสต์เองในหน้าคลังได้)")
            except Exception as e:  # คลิปทำเสร็จแล้ว แค่ตั้งเวลาไม่ได้ ไม่ทำให้งานล้ม
                step(f"ตั้งเวลาโพสต์อัตโนมัติไม่สำเร็จ ({e}) · กดโพสต์เองในหน้าคลังได้")
                errors.append(f"คลิป {n}: ตั้งเวลาโพสต์ไม่สำเร็จ ({e})")
    return made, errors


def make_doctor_story(text, seconds=0, log=print, ai="auto", progress=None, **_):
    text = text.strip()
    if not text:
        sys.exit("ยังไม่ได้ใส่เนื้อเรื่อง")
    if len(text) > recap.MAX_STORY_CHARS:
        sys.exit(f"เนื้อเรื่องยาว {len(text):,} ตัวอักษร เกิน {recap.MAX_STORY_CHARS:,} แบ่งเป็นตอนๆ แล้วทำทีละตอน")
    topic = text.splitlines()[0][:100]
    report(progress, topic, 0, "เขียนบท")
    work = OUT / ("nongmor-" + story_key(text))
    work.mkdir(parents=True, exist_ok=True)
    plan = write_plan(work, STORY_TASK.format(text=text), seconds, ai, log, web=False)
    return produce(work, plan, "เรื่องเล่า", topic, "-", log, progress, ai=ai)


def make_doctor_anime(url, seconds=0, voice=None, log=print, ai="auto", progress=None, **_):
    """voice ไม่ใช้ (เสียงน้องหมอเสมอ) มีไว้ให้ recap.make_anime ส่งอาร์กิวเมนต์ตามลำดับเดิมได้"""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/)([\w-]{11})", url)
    if not m:
        sys.exit("ลิงก์ YouTube ไม่ถูกต้อง")
    report(progress, "กำลังอ่านข้อมูลการ์ตูน", 0, "กำลังโหลดคลิปและซับ")
    work = OUT / ("nongmor-" + m.group(1))
    work.mkdir(parents=True, exist_ok=True)
    info, transcript = download(url, work)
    length = duration(work / "video.mp4")
    report(progress, info.get("title", "การ์ตูน"), 3, "เขียนบท")
    task = ANIME_TASK.format(length=int(length), title=info.get("title", ""), description=(info.get("description") or "")[:1500],
                             transcript=transcript)
    plan = write_plan(work, task, seconds, ai, log, web=False, anime_length=length)
    return produce(work, plan, "การ์ตูน", info.get("title", ""), url, log, progress, video=work / "video.mp4", ai=ai)


# ---------- โพสต์ลง YouTube / TikTok / เพจ Facebook ผ่าน Buffer ----------
PRIME_SLOTS = ((19, 30), (21, 0))  # ช่วงคนไทยดูคลิปเยอะ 19:30-21:30 น. · วันละไม่เกิน 2 คลิปต่อปลายทาง (ทุกคลิปไปครบ 3 ที่)


def prime_taken(state=None):
    """เวลาที่แอปนี้ตั้งโพสต์ไว้แล้ว (จาก buffer-posts.json) ไม่นับโพสต์ที่ตั้งเองในเว็บ Buffer"""
    state = state or buffer_publisher.read_json(buffer_publisher.STATE, {"jobs": {}})
    out = []
    for job in state.get("jobs", {}).values():
        try:
            when = datetime.fromisoformat(job["when"])
        except (KeyError, TypeError, ValueError):
            continue
        out.append(when if when.tzinfo else when.replace(tzinfo=ZoneInfo("Asia/Bangkok")))
    return out


def next_prime_slot(taken, now=None, per_day=len(PRIME_SLOTS)):
    """ช่องเวลาว่างถัดไปในช่วง 19:30-21:30 น. (ห่างจากตอนนี้อย่างน้อย 10 นาที) วันไหนเต็ม per_day คลิปแล้วข้ามไปวันถัดไป"""
    tz = ZoneInfo("Asia/Bangkok")
    now = (now or datetime.now(tz)).astimezone(tz)
    local = [w.astimezone(tz) for w in taken]
    for d in range(0, 400):
        day = (now + timedelta(days=d)).date()
        used = [w for w in local if w.date() == day and 19 <= w.hour < 22]
        if len(used) >= per_day:
            continue
        for h, m in PRIME_SLOTS:
            slot = datetime(day.year, day.month, day.day, h, m, tzinfo=tz)
            if slot >= now + timedelta(minutes=10) and all(abs((slot - w).total_seconds()) >= 3600 for w in used):
                return slot
    raise RuntimeError("หาช่องเวลาโพสต์ไม่ได้")

POSTED = ROOT / "posted.txt"  # เก็บประวัติเดิมไว้ด้วยเพื่อกันโพสต์ซ้ำข้ามบริการ
LINK_MARK = "ลิงก์คลิปสำหรับ Buffer: "
LEGACY_LINK_MARK = "ลิงก์คลิปสำหรับ Metricool: "


def pending_clips(services=None):
    """คลิปน้องหมอที่เสร็จแล้วและยังไม่โพสต์ รวมคลิปที่ต้องลองอัปขึ้น Drive ใหม่"""
    done = set(POSTED.read_text(encoding="utf-8").split()) if POSTED.is_file() else set()
    state = buffer_publisher.read_json(buffer_publisher.STATE, {'jobs': {}})
    requested = set(buffer_publisher.SERVICES if services is None else services)
    clips = []
    for txt in sorted(recap.FINAL.glob("*.txt"), key=lambda p: p.stat().st_mtime):
        body = txt.read_text(encoding="utf-8")
        link = next((l[len(mark):].strip() for mark in (LINK_MARK, LEGACY_LINK_MARK)
                     for l in body.splitlines() if l.startswith(mark)), "")
        key = re.search(r"\(((?:nongmor|long)-[\w-]+)\)$", txt.stem)  # long- = โหมดเรื่องยาว สติ๊กแมน
        if not key or not requested or not txt.with_suffix(".mp4").is_file():
            continue
        clip_key = key.group(1)
        if clip_key in done and clip_key not in state['jobs']:
            continue  # ประวัติยุคก่อนแยกปลายทางถือว่าโพสต์ครบแล้ว
        if requested <= buffer_publisher.accepted_services(clip_key, state):
            continue
        if clip_key not in done or clip_key in state['jobs']:
            head = body.split("\n-----", 1)[0].strip().split("\n\n")
            tags = next((p for p in head[1:] if p.lstrip().startswith("#")), "")
            # กฎผู้ใช้ 2026-12-03: โพสต์แค่ชื่อ คำอธิบาย แฮชแท็ก ตัดย่อหน้าหลังแฮชแท็ก (เครดิตในไฟล์เก่า) ทิ้ง
            desc = "\n\n".join(head[1:head.index(tags)] if tags else [p for p in head[1:] if not p.startswith("เพลงและเสียงประกอบ")])
            clips.append({"key": key.group(1), "title": head[0], "text": "\n\n".join(x for x in (desc, tags) if x),
                          "tags": [t.lstrip("#") for t in tags.split()], "link": link, "path": txt.with_suffix(".mp4")})
    return clips


def schedule(clip, when, mode, channels, counts, progress=None):
    """ส่ง Buffer โดยตรง บันทึกรหัสแยกแต่ละช่องเพื่อทำต่อโดยไม่ส่งซ้ำ"""
    buffer_publisher.enqueue(clip, when, mode, channels)
    return buffer_publisher.submit(clip['key'], counts, progress)


REEL_SECONDS = 80  # Reels รับไม่เกิน 90 วิ เผื่อไว้ (Buffer เคยปฏิเสธ 84.6 วิ ว่าเกิน)


def highlight_video(path, out):
    """ไฮไลต์ช่วงต้นคลิป (hook อยู่ต้นเรื่อง) แนวตั้ง 1080x1920 พื้นเบลอ ภาพเต็มไม่ครอป จางออกท้าย"""
    # shortcut: ใช้ช่วงต้นคลิปตายตัว ถ้าอยากให้ AI เลือกช่วงเด่นค่อยเพิ่มทีหลัง
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp, end = out.with_suffix(".tmp.mp4"), REEL_SECONDS - 1.5
    try:
        run([FFMPEG, "-y", "-v", "error", "-t", str(REEL_SECONDS), "-i", str(path), "-filter_complex",
             "[0:v]split=2[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[b];"
             f"[fg]scale=1080:1920:force_original_aspect_ratio=decrease[f];[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1,fade=t=out:st={end}:d=1.5[v];"
             f"[0:a]afade=t=out:st={end}:d=1.5[a]",
             "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac",
             "-movflags", "+faststart", str(tmp)])
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return out


def queue_reel(clip, mode, channel, counts, log=print, progress=None):
    """คลิปเต็มยาวเกิน 90 วิไป Facebook เป็นวิดีโอปกติ: ส่ง Reel ไฮไลต์ตามหลัง คอมเมนต์แรกเป็นลิงก์คลิปเต็ม
    Reel ส่งได้หลัง Facebook เผยแพร่คลิปเต็มแล้วเท่านั้น (ต้องมีลิงก์) ถ้ายังไม่มี worker ลองใหม่ทุก 30 นาที"""
    key = clip["key"] + "-reel"
    if key not in buffer_publisher.read_json(buffer_publisher.STATE, {'jobs': {}})['jobs']:
        out = recap.FINAL / ".reels" / (key + ".mp4")
        if not out.is_file():
            progress and progress("ตัดไฮไลต์ " + str(REEL_SECONDS) + " วินาทีแรกเป็น Reel แนวตั้ง")
            highlight_video(clip["path"], out)
        link = buffer_publisher.media_url(upload_clip(out, key, log=log))
        text = "ดูคลิปเต็มได้ที่ลิงก์ในคอมเมนต์แรก\n\n" + (clip.get("text") or "")
        reel = {"key": key, "title": clip["title"], "text": text.strip(), "tags": clip.get("tags", []),
                "link": link, "path": out, "parent": clip["key"]}
        # mode instant: ส่งทันทีที่คลิปเต็มขึ้นแล้ว (เวลาเดิมของคลิปเต็มผ่านไปแล้วตอนนั้น)
        buffer_publisher.enqueue(reel, datetime.now(ZoneInfo("Asia/Bangkok")), "instant", [channel])
    return buffer_publisher.submit(key, counts, progress)


def publish_pending(mode="instant", log=print, progress=None, interval_minutes=15, selected_paths=None, services=None, youtube_kind='shorts', **_):
    """ส่งทันทีทุกคลิป / เว้นช่วงตั้งแต่ 5 นาที / วันละคลิป 19:00 น. / ช่วงคนดูเยอะ 19:30-21:30 น. วันละไม่เกิน 2 คลิป (prime)"""
    if mode not in {"instant", "now", "daily", "prime"}:
        raise ValueError("รูปแบบเวลาโพสต์ไม่ถูกต้อง")
    if mode == "now" and (not isinstance(interval_minutes, (int, float)) or not 5 <= interval_minutes < float('inf')):
        raise ValueError("ช่วงห่างต้องเป็นตัวเลขตั้งแต่ 5 นาทีขึ้นไป")
    if services is not None and (not services or any(s not in buffer_publisher.SERVICES for s in services)):
        raise ValueError('เลือกปลายทางที่จะโพสต์อย่างน้อยหนึ่งที่ครับ')
    if youtube_kind not in {'shorts', 'regular'}:
        raise ValueError('เลือกรูปแบบ YouTube ให้ถูกต้อง')
    clips = pending_clips(services)
    if selected_paths is not None:
        clips = [clip for clip in clips if clip["path"].name in selected_paths]
    if not clips:
        report(progress, "ไม่มีคลิปใหม่ให้โพสต์", 100, "คลิปที่เสร็จแล้วโพสต์ไปครบแล้ว")
        return []
    report(progress, 'ตรวจปลายทาง', None, 'กำลังตรวจบัญชีและคิวของปลายทางที่เลือก', indeterminate=True)
    needed = set().union(*(set(buffer_publisher.SERVICES if services is None else services)
                           - buffer_publisher.accepted_services(c['key']) for c in clips))
    channels = buffer_publisher.targets([s for s in buffer_publisher.SERVICES if s in needed], youtube_kind)
    counts = buffer_publisher.queued_counts(channels)
    log('ตรวจปลายทางสำเร็จ · ' + ', '.join(f"{buffer_publisher.SERVICES[c['service']]}: " +
        ('อัปโหลดตรง · คลิปทั่วไป' if c.get('provider') == 'youtube-direct' else f"{counts[c['id']]} โพสต์ในคิว Buffer") for c in channels))
    now = datetime.now(ZoneInfo("Asia/Bangkok")).replace(second=0, microsecond=0)
    first = now + timedelta(minutes=5)  # เผื่อเวลาส่งโพสต์ล่วงหน้า เผื่อเวลาส่งไว้ 5 นาที
    if mode == "daily":
        first = now.replace(hour=19, minute=0)
        first += timedelta(days=1) if first <= now + timedelta(minutes=5) else timedelta()
    step = timedelta(days=1) if mode == "daily" else timedelta(minutes=interval_minutes if mode == "now" else 0)
    done = []
    taken = prime_taken() if mode == "prime" else []
    for i, clip in enumerate(clips):
        when = first + step * i
        if mode == "prime":
            when = next_prime_slot(taken, now)
            taken.append(when)
        timing = 'เผยแพร่ทันที' if mode == 'instant' else f'โพสต์ {when:%d/%m %H:%M} น.'
        report(progress, clip["title"], int(100 * i / len(clips)), f"เตรียมส่งคลิป {i + 1}/{len(clips)} ({timing})",
               index=i + 1, total=len(clips))
        try:
            clip_channels = [c for c in channels if c['service'] not in buffer_publisher.accepted_services(clip['key'])]
            skipped = ''
            if any(c['service'] == 'youtube' and c.get('provider') != 'youtube-direct' for c in clip_channels):
                import youtube_publisher
                length, width, height = youtube_publisher.video_info(clip['path'])
                if length > 180 or width > height:
                    skipped = 'ข้าม YouTube Shorts: ต้องเป็นคลิปแนวตั้งหรือสี่เหลี่ยมและไม่เกิน 3 นาที · เลือกคลิปทั่วไปเพื่อส่งไฟล์นี้'
                    log(skipped)
                    clip_channels = [c for c in clip_channels if c['service'] != 'youtube']
            if not clip_channels:
                report(progress, clip['title'], None, skipped or 'ปลายทางที่เลือกได้รับคลิปนี้แล้ว', index=i + 1, total=len(clips), error=bool(skipped))
                continue
            needs_link = any(c.get('provider') != 'youtube-direct' for c in clip_channels)
            if needs_link and not clip["link"]:
                report(progress, clip["title"], int(100 * i / len(clips)), "กำลังอัปคลิปที่ตกค้างขึ้น Google Drive",
                       index=i + 1, total=len(clips), indeterminate=True)
                clip["link"] = upload_clip(clip["path"], clip["key"], log=log, progress=lambda percent, stage: report(
                    progress, clip["title"], int(percent * 0.9) if percent is not None else None, stage,
                    index=i + 1, total=len(clips), indeterminate=percent is None))
                if not clip["link"]:
                    raise RuntimeError("Google Drive ไม่ส่งลิงก์คลิปกลับมา กรุณาลองใหม่")
                with clip["path"].with_suffix(".txt").open("a", encoding="utf-8") as f:
                    f.write("\n" + LINK_MARK + clip["link"] + "\n")
            # โหมดกำหนดเวลารับเวลาล่วงหน้า: ส่งคลิปที่พร้อมแล้วเข้าคิวใกล้ที่สุด เผื่อเวลารับคำขอหนึ่งนาที
            earliest = datetime.now(ZoneInfo("Asia/Bangkok")) + timedelta(minutes=1)
            when = earliest if mode == "instant" else max(when, earliest)
            if needs_link:
                report(progress, clip["title"], None, 'กำลังตรวจลิงก์วิดีโอก่อนส่งให้ Buffer', index=i + 1, total=len(clips), indeterminate=True)
                clip["link"] = buffer_publisher.media_url(clip["link"])
            schedule(clip, when, mode, clip_channels, counts, progress=lambda stage: report(
                progress, clip["title"], None, stage, index=i + 1, total=len(clips), indeterminate=True))
        except buffer_publisher.BufferWaiting as e:
            report(progress, clip["title"], None, str(e), index=i + 1, total=len(clips), waiting=True)
            continue
        except Exception as e:  # คลิปนี้ไม่ผ่าน ไปคลิปถัดไป ไม่จดว่าโพสต์แล้ว กดใหม่จะลองอีก
            log(f"{clip['title']}: {e}")
            report(progress, clip["title"], None, str(e), index=i + 1, total=len(clips), error=True)
            continue
        if set(buffer_publisher.SERVICES) <= buffer_publisher.accepted_services(clip['key']):
            with POSTED.open("a", encoding="utf-8") as f:
                f.write(clip["key"] + "\n")
        facebook = next((c for c in clip_channels if c['service'] == 'facebook'), None)
        if facebook:
            try:
                if duration(clip["path"]) > 90:
                    queue_reel(clip, mode, facebook, counts, log=log, progress=lambda stage: report(
                        progress, clip["title"], None, stage, index=i + 1, total=len(clips), indeterminate=True))
                    log("Facebook: ส่ง Reel ไฮไลต์แล้ว คอมเมนต์แรกลิงก์ไปคลิปเต็ม")
            except buffer_publisher.BufferWaiting as e:
                log(str(e))
            except Exception as e:  # คลิปเต็มส่งสำเร็จแล้ว Reel พังไม่ทำให้คลิปเต็มนับว่าล้ม
                log(f"Reel ไฮไลต์ยังไม่สำเร็จ: {e}")
        done.append(clip)
        stage = 'ปลายทางรับคำสั่งเผยแพร่แล้ว' if mode == 'instant' else f'ตั้งโพสต์แล้ว {when:%d/%m %H:%M} น.'
        report(progress, clip["title"], 100, stage + ' (' + ', '.join(buffer_publisher.SERVICES[c['service']] for c in clip_channels) + ')'
               + (' · ' + skipped if skipped else ''), index=i + 1, total=len(clips), posted=True)
    return done


if __name__ == "__main__":
    recap.STATE_WRITES = False  # self-test ไม่เขียน ai-rotation.json
    assert clean_plan({"title": "t", "segments": [{"lines": ["ก"], "pose": "fly"}] * 3})["segments"][0]["pose"] == "base"
    _p = clean_plan({"title": "t", "segments": [{"lines": ["ก"], "draw": d, "draw_text": "x", "photo": "lake"} for d in ("Steps", "steps", "nope", "photo")]})["segments"]
    assert [s["draw"] for s in _p] == ["steps", "", "", "photo"] and _p[0]["photo"] == "lake" and _p[0]["boards"] == [["steps", ["x"]]] and _p[3]["photo"] == "lake" and _p[0]["draw_text"] == ["x"]  # ภาพจริงมาก่อน: draw = แบบสำรอง
    assert clean_plan({"title": "t", "segments": [{"lines": ["ก"], "draw": d} for d in ("XRay", "map", "pie")]})["segments"][0]["draw"] == "body"
    assert len(DRAWS) == len(set(DRAWS)) >= 50 and "{" not in DRAW_RULE.replace("{{", "").replace("}}", "")
    _b = clean_plan({"title": "t", "segments": [{"lines": ["ก"], "beat": "b 1", "boards": [{"draw": "Steps", "draw_text": "x"}, {"draw": "photo"}, "bad",
                     {"draw": "pie", "draw_text": ["1", "a"]}], "point": [2, 0.3], "custom": "no"} for _ in range(3)]})["segments"][0]
    assert clean_plan({"title": "t", "segments": [dict(_b) for _ in range(3)]})["segments"][0]["boards"] == _b["boards"]  # ผ่านซ้ำได้ผลเดิม
    assert _b["beat"] == "b1" and _b["boards"] == [["steps", ["x"]], ["percent", ["1", "a"]]] and _b["point"] == [1.0, 0.3] and "custom" not in _b
    assert post_text({"title": "ชื่อ", "description": "อธิบาย", "hashtags": ["สาระ น่ารู้", "#ข่าว", "#ข่าว"]}) == "ชื่อ\n\nอธิบาย\n\n#สาระน่ารู้ #ข่าว #น้องหมอ"
    assert post_text({"title": "ชื่อ", "hashtags": "#a #b"}) == "ชื่อ\n\n#a #b #น้องหมอ"  # AI ส่งเป็นข้อความเดียว / ไม่มีคำอธิบาย
    assert post_text({"title": "ชื่อ", "description": "ลึกลับมาก", "comment_q": "คุณกล้ากินไหม?", "hashtags": ["#fyp", "#Viral", "#รู้หรือไม่", "#สาระน่ารู้", "#ปลาปักเป้า", "#พิษ", "#ทะเล", "#น้องหมอ"]}) \
        == "ชื่อ\n\nลึกลับมาก\nคุณกล้ากินไหม?\n\n#รู้หรือไม่ #สาระน่ารู้ #ปลาปักเป้า #พิษ #น้องหมอ"  # ตัดแท็กสแปม ไม่เกิน 5 + คำถามชวนคอมเมนต์
    for task in (TOPIC_TASK.format(topic="x", genre="x", angle="x") + "\n" + TOPIC_BIAS, TOPIC_TASK.format(topic="x", genre="x", angle="x"),
                 STORY_TASK.format(text="x"), ANIME_TASK.format(length=1, title="x", description="x", transcript="x")):
        for sec in (0, 170, 15):
            m, lo, hi = length_target(sec)
            filled = DOCTOR_PROMPT.format(today="x", task=task, done="x", poses="x", outro="มุก", open_poses="wave", close_poses="plush",
                                          hook_rules=HOOK_RULES.format(open_style=OPEN_STYLES["fact"]), length_rule=length_rule(m, lo, hi),
                                          image_rule=PHOTO_RULE, example="", min_segs=8, max_segs=16)
            assert "ล่ะ" in filled and "มุก" in filled and not re.search(r"\{[a-z_]+\}", filled) and "point-down, heart หรือ plush" not in filled
            assert "cold open" in filled and "comment_q" in filled and "25-45" in filled and "ฝนตกแค่ 4 ชั่วโมง ทำไมทั้งเมืองจมน้ำ?" in filled and '"reveal"' in filled and ("45-75" in filled if sec == 0 else f"{lo} วินาที" in filled)
    assert "{{" not in TOPIC_BIAS + SERIES_RULE and "topic_pick" in TOPIC_BIAS
    assert length_target(None) == ("auto", 45, 75) and length_target("") == ("auto", 45, 75) and length_target(170) == ("explicit", 170, 170)
    assert length_target(5) == ("explicit", 15, 15) and length_target(170.0) == ("explicit", 170, 170) and "20-30" in length_rule("explicit", 170, 170)
    _segs = [{"lines": [f"ประโยค {i}"], "pose": "think", "photo": "cat" if i == 0 else ""} for i in range(12)]
    _segs[-1]["lines"] = ["คุณเคยเห็นไหม?", "กดติดตามเป็นค่าอาหารแมวหน่อยนะ"]
    # 2026-11-01a: fixture เปิดตามกฎสามประโยค
    _segs[1]["lines"] = ["แต่มันเป็นไปได้ยังไง?"]
    _segs[2]["lines"] = ["เดี๋ยวเฉลยครับ"]
    _segs[5]["lines"] = ["ตลอด 10 ปีเลยนะ"]
    _m = clean_plan({"title": "ข่าวด่วน! ช็อก! แมวตัวนี้ไม่เคยหลับเลยจริงเหรอ!?", "hook": "แมวไม่เคยหลับ!? 😱 wow", "reveal": {"answer": "10 ปี", "scene": 6},
                     "structure": {"twist": "7", "question": 99}, "hashtags": ["#a", "#b"], "segments": _segs})
    assert _m["title"] == "แมวตัวนี้ไม่เคยหลับเลยจริงเหรอ!?" and _m["hook"] == "แมวไม่เคยหลับ!?" and _m["comment_q"] == "คุณเคยเห็นไหม?", _m["title"]
    assert _m["reveal"] == {"answer": "10 ปี", "scene": 6}
    assert _m["structure"] == {"teaser": 2, "twist": 7, "payoff": 5, "loop": 11, "question": 12} and _m["series"] is None  # 2026-11-01c: เฉลยเริ่มต้น 45%
    assert clean_meta(dict(_m)) == _m and check_plan(_m) == [], check_plan(_m)
    # 2026-11-01c: ประโยคเกริ่นว่าง / คำเตือนซ้ำ / ไม่มีสรุป (บทปูนโรมันที่ผู้ใช้ว่างง)
    _t = clean_plan({**_m, "segments": _segs[:6] + [{**_segs[6], "lines": ["ฟังดีๆ ครับ ประเด็นพลิกอยู่ตรงนี้"]},
                                                     {**_segs[7], "lines": ["จุดหักมุมมาแล้วครับ อย่าเพิ่งกระพริบตา"]}] + _segs[8:]})
    assert any("ประโยคเกริ่น" in x for x in check_plan(_t)) and not content_issues(_m)
    assert not content_issues({"segments": [{"lines": ["เดี๋ยวเฉลยครับ"]}] * 3 + [{"lines": ["แต่เดี๋ยวก่อน มันมีเลือดสีฟ้า"]}]})  # เกริ่นครั้งเดียวยังได้
    _hd = {"segments": [{"lines": [x]} for x in ("ยังไม่มีใครการันตี", "ห้ามเหมาว่าทุกที่", "ยังไม่ได้ทดสอบจริง")]}
    assert any("คำเตือน" in x for x in content_issues(_hd)) and not content_issues({"segments": _hd["segments"][:2]})
    _lg = {"segments": [{"lines": [f"ข้อมูลจริงข้อที่ {i} ของเรื่องนี้ที่ยาวพอสมควร"]} for i in range(20)]}
    assert est_seconds(_lg) >= SUMMARY_MIN_SECONDS and any("ฉากสรุป" in x for x in content_issues(_lg))
    assert not content_issues({"segments": _lg["segments"][:8]})  # คลิปสั้นไม่บังคับฉากสรุป
    assert not content_issues({**_lg, "narrative": True})  # เล่าเรื่อง/สปอยไม่บังคับฉากสรุป
    import tempfile
    from PIL import Image
    with tempfile.TemporaryDirectory() as _d:  # key_white: พื้นขาวรอบตัวหาย เหลือแค่กรอบตัวละคร
        _im = Image.new("RGB", (200, 100), "white"); _im.paste((30, 60, 200), (80, 20, 120, 90)); _im.save(Path(_d) / "a.png")
        with Image.open(key_white(Path(_d) / "a.png", Path(_d) / "b.png")) as _k:
            assert _k.size == (40, 70) and _k.getpixel((5, 5))[3] == 255
    _cv = cover_html("หินเดิน!?", "หิน <เลื่อน> เอง", "photo-a.jpg", "gasp.png")
    assert "font-size:190px" in _cv and "<span>&lt;เลื่อน&gt;</span>" in _cv and "photo-a.jpg" in _cv and "gasp.png" in _cv
    assert "linear-gradient(#1b2a3a" in cover_html("ก" * 20, "t", "", "gasp.png") and "font-size:120px" in cover_html("ก" * 20, "t", "", "gasp.png")
    assert SOFT_END.search("ฝากกดติดตามเป็นค่าอาหารแมวหน่อยน้า") and SOFT_END.search("น้องหมอขอบคุณครับ") and not SOFT_END.search("ใช้ลิ้นหรือนิ้วก่อน? กดไลก์ค่าอาหารแมวด้วย")
    _lg["segments"][-1] = {"lines": ["สรุปแล้วคุณว่าไง?", "กดติดตามเป็นค่าอาหารแมวด้วย"]}
    assert any("ฉากสรุป" in x for x in content_issues(_lg))  # คำถามปิดท้ายไม่นับเป็นฉากสรุป
    _lg["segments"][-3] = {"lines": ["ง่ายๆคือปูนโรมันอุดรอยร้าวเล็กๆ ได้เอง"]}
    assert not content_issues(_lg)
    assert not is_teaser("หักมุมคือมันไม่ได้แข็งเพราะน้ำ") and not is_teaser("แต่เดี๋ยวก่อน แมวหลับวันละ 16 ชั่วโมง")  # มีข้อมูลในประโยค
    assert is_teaser("ฟังดีๆ ครับ ประเด็นพลิกอยู่ตรงก้อนนี้") and is_teaser("แต่ช้าก่อนครับ") and is_teaser("จุดหักมุมมาแล้วครับ อย่าเพิ่งกระพริบตา")
    assert not content_issues({"narrative": True, "segments": [{"lines": ["ก"]}] * 3 + [{"lines": ["ผีบอกว่าเดี๋ยวก่อน"]}, {"lines": ["แต่แล้วเรื่องก็หักมุม"]}]})
    _m2 = clean_plan({**_m, "title": "สั้น", "segments": [{**_segs[0], "lines": ["สวัสดีครับทุกคน"], "photo": ""}] + _segs[1:]})
    _iss = check_plan(_m2)
    assert any("25-45" in x for x in _iss) and any("ทักทาย" in x for x in _iss) and any("ฉาก 1" in x for x in _iss)
    # 2026-10-31g: ห้ามเฉลยในชื่อ/hook/2 ประโยคแรก
    _sp = lambda **k: check_plan(clean_plan({**_m, **k}))
    assert any("ชื่อคลิปเฉลย" in x for x in _sp(title="ช็อก! สายฟ้าครั้งเดียวพาดไกล 829 กิโลเมตร", reveal={"answer": "829 กิโลเมตร", "scene": 8}))
    assert not any("ชื่อคลิปเฉลย" in x for x in _sp(title="ฟ้าผ่าครั้งเดียว ทำไมยาวได้หลายร้อยกิโล?", reveal={"answer": "829 กิโลเมตร", "scene": 8}))
    assert any("hook" in x and "เฉลย" in x for x in _sp(hook="สายฟ้ายาว 829 กม.", reveal={"answer": "829 กิโลเมตร", "scene": 8}))
    assert any("ประโยคแรกเฉลย" in x for x in _sp(reveal={"answer": "829 กิโลเมตร", "scene": 8}, segments=[{**_segs[0], "lines": ["สายฟ้าพาดไกลถึง 8,29 0กิโลเมตร!"]}] + _segs[1:]))
    assert any("ประโยคที่ 2เฉลย" in x for x in _sp(reveal={"answer": "30 ปี", "scene": 8}, segments=[_segs[0], {**_segs[1], "lines": ["ใช้เวลาตั้ง 30 ปี"]}] + _segs[2:]))
    assert any("บทไม่ได้เฉลย 829" in x for x in _sp(reveal={"answer": "829 กิโลเมตร", "scene": 8}))
    assert any("หลังฉาก 3" in x for x in _sp(reveal={"answer": "10 ปี", "scene": 2})) and any("ไม่ได้ระบุ reveal" in x for x in _sp(reveal=None))
    assert spoiler_keys("1,200 ปี") == ["1200", "1200ปี"] and spoiler_keys("เมืองลับ") == ["เมืองลับ"]
    # 2026-11-01a: self-check กฎใหม่โดยไม่เรียก AI
    assert opening_issues(_m) == [] and number_issues(_m) == []
    assert hook_ok("ลิ้นปลาหายไปไหน!?") and not hook_ok("ลิ้นปลาหายไปไหน")
    assert not hook_ok("ลิ้นปลาหายไปไหน!?", "ลิ้นปลาหายไปไหน!?")
    assert opening_issues({"segments": [{"lines": [l]} for l in ("เมื่อปี 2010 ที่รัสเซีย...", "แต่มันจริงเหรอ?", "เดี๋ยวเฉลยครับ", "จบ")]})
    assert number_issues({"title": "ฝน 90 มม.", "segments": [{"lines": ["ฝนตก"]}]})
    assert not number_issues({"title": "ฝน 1,200 มม.", "segments": [{"lines": ["ฝนตก 1200 มม."]}]})
    import tempfile
    _h = Path(tempfile.mkdtemp()) / "style.json"
    _st = [pick_style(f"nongmor-{k}", _h) for k in range(2)]
    assert pick_style("nongmor-0", _h) == _st[0] and set(_st[0]) >= {"open", "hook_look", "music", "bpm", "voice"}
    for k in range(6):  # 3 คลิปติดกันไม่ใช้เพลง/แบบเปิด/เสียงซ้ำกัน
        record_style(f"k{k}", "t", pick_style(f"k{k}", _h), _h)
    _hist = json.loads(_h.read_text(encoding="utf-8"))["clips"]
    for a, b in zip(_hist, _hist[1:]):
        assert a["music"] != b["music"] and a["open"] != b["open"] and a["voice"] != b["voice"] and a["hook_look"] != b["hook_look"]
    assert json.loads(speak_body("ทำไมนะ?", VOICE_LOOKS["calm"]))["voice_settings"]["speed"] == 0.98 and "voice_settings" not in json.loads(speak_body("ก"))
    assert tts_text("เมื่อปี พ.ศ. 2567 นกหายไป") == "เมื่อปีพุทธศักราชสองพันห้าร้อยหกสิบเจ็ดนกหายไป" and tts_text("อีก 1,746 ตัว!") == "อีกหนึ่งพันเจ็ดร้อยสี่สิบหกตัว!" and tts_text("ค.ศ.1986") == "คริสต์ศักราชหนึ่งพันเก้าร้อยแปดสิบหก"
    assert tts_text("นกแก้วกับนก", {"นกแก้ว": "นกแก๊ว", "นก": "น๊ก"}) == "นกแก๊วกับน๊ก" and tts_text("ปี 5", {}) == "ปีห้า"
    with tempfile.TemporaryDirectory() as _d:
        (Path(_d) / "f.txt").write_text("# นก = x\nนก = น๊ก\nเสีย=\n ตัวผู้ = ตั๊วผู้ \n", encoding="utf-8")
        assert read_fixes(Path(_d) / "f.txt") == {"ตัวผู้": "ตั๊วผู้", "นก": "น๊ก"}
    _b = json.loads(speak_body("ข", None, "ก", "ค"))
    assert _b["previous_text"] == "ก" and _b["next_text"] == "ค" and "previous_text" not in json.loads(speak_body("ข"))
    _tz = ZoneInfo("Asia/Bangkok")
    _now = datetime(2026, 11, 1, 20, 0, tzinfo=_tz)
    _sl = []
    for _ in range(5):
        _sl.append(next_prime_slot(_sl, _now))
    assert [f"{w:%d %H:%M}" for w in _sl] == ["01 21:00", "02 19:30", "02 21:00", "03 19:30", "03 21:00"], _sl
    assert next_prime_slot([datetime(2026, 11, 1, 21, 0, tzinfo=_tz)], _now) == datetime(2026, 11, 2, 19, 30, tzinfo=_tz)
    assert next_prime_slot([], datetime(2026, 11, 1, 21, 55, tzinfo=_tz)) == datetime(2026, 11, 2, 19, 30, tzinfo=_tz)
    assert all(19 * 60 + 30 <= w.hour * 60 + w.minute <= 21 * 60 + 30 for w in _sl)

    # 2026-10-31f: คำถามท้ายคลิป / hook / ความยาว ±5% / ภาพค้างไม่เกิน 8 วิ (mock ไม่เรียก AI จริง)
    assert is_question("ฝนหนักจนท่วม จะรีบไปที่สูงหรือกลับบ้านก่อน? กดไลก์กดติดตามเป็นค่าอาหารแมวนะครับ") and is_question("คุณคิดว่าแบบไหนดีกว่ากัน")
    assert is_question("ถ้าเป็นคุณจะเลือกอะไรครับ") and not is_question("กดติดตามเป็นค่าอาหารแมวนะครับ") and not is_question("บ้านไฟไหม้ทั้งหลัง")
    _q = [dict(s) for s in _segs]
    _q[-1] = {**_q[-1], "lines": ["ฝนหนักจนท่วม จะรีบไปที่สูงหรือกลับบ้านก่อน? กดไลก์กดติดตามเป็นค่าอาหารแมวนะครับ"]}
    _mq = clean_plan({**_m, "comment_q": "ถ้าฝนตกหนักจนน้ำเริ่มท่วม คุณจะรีบไปที่สูงหรือหาทางกลับบ้านก่อน?", "segments": _q})
    assert not any("ท้ายคลิป" in x for x in check_plan(_mq)), check_plan(_mq)  # เคสจริงจาก dry run s170 (เคยแจ้งผิด)
    assert spoken_question(_q) == "ฝนหนักจนท่วม จะรีบไปที่สูงหรือกลับบ้านก่อน?"
    _q[-1] = {**_q[-1], "lines": ["คุณคิดว่าแบบไหนดีกว่ากัน", "กดติดตามเป็นค่าอาหารแมวนะครับ"]}
    assert not any("ท้ายคลิป" in x for x in check_plan(clean_plan({**_mq, "segments": _q})))
    _q[-1] = {**_q[-1], "lines": ["ฝนตกหนักมาก", "กดติดตามเป็นค่าอาหารแมวนะครับ"]}
    _q[-2] = {**_q[-2], "lines": ["คุณเคยเจอไหม?"]}  # คำถามอยู่นอก 2 บรรทัดสุดท้าย = ยังต้องแจ้ง
    assert any("ท้ายคลิป" in x for x in check_plan(clean_plan({**_mq, "segments": _q})))
    assert hook_ok(short_hook("ฝนกว่า 90 มม. ถล่มเมือง")) and hook_ok(short_hook("ก" * 30)) and short_hook("สั้นพอ") == "สั้นพอ!?"  # 2026-11-01a
    assert norm_hook("ห้าง นึกว่า  แก๊สรั่ว !?") == "ห้างนึกว่าแก๊สรั่ว!?" and norm_hook("ใครสร้างได้? กินอะไร!?") == "ใครสร้างได้? กินอะไร!?"
    assert norm_hook("พืชผลพัง ฝนช่วยทันไหม!?") == "พืชผลพัง ฝนช่วยทันไหม!?" and norm_hook("ฝนกว่า 90 มม. ถล่มเมือง") == "ฝนกว่า 90 มม. ถล่มเมือง"
    _tt = thai_trim("พืชผลพังยับ ฝนช่วยทันไหมนะ!?", 22)  # ไม่ตัดกลางคำ: ตัดที่เว้นวรรค
    assert _tt == "พืชผลพังยับ…" or (len(_tt) <= 22 and _tt.endswith("…")), _tt
    _cut = thai_trim("ไม่" * 20, 22)[:-1]  # ไม่มีขอบคำเลย: ตัดหลังตัวที่ครบพยางค์ (ไม่แยกวรรณยุกต์ ไม่ทิ้งสระหน้า)
    assert len(thai_trim("ก" * 30, 22)) == 22 and _cut.endswith("ไม่") and len(_cut) <= 21
    assert STIFF.search("ส่งผลให้พืชพัง") and not STIFF.search("ทำให้พืชพัง")
    assert any("ภาษาแข็ง" in x for x in stiff_issues({"title": "ดังกล่าวนี้", "hook": "", "segments": []}))
    _real_ai = ask_ai
    globals()["ask_ai"] = lambda p, ai="auto", web=False, log=print, images=(): {"hooks": ["ยาวเกินไปมากเลยนะครับแบบนี้ไม่ผ่าน", "ฝน 90 มม. ถล่มเมือง"]}
    _hp = fix_hook({"hook": "ฝนกว่า 90 มม. ถล่มเมือง", "title": "t", "segments": [{"lines": ["ฝน"]}]}, "auto", lambda m: None)
    assert _hp["hook"] == short_hook("ฝนกว่า 90 มม. ถล่มเมือง")
    _hc = []
    globals()["ask_ai"] = lambda p, ai="auto", web=False, log=print, images=(): (_hc.append(p), {"hooks": ["ยาวเกินไปมากเลยนะครับแบบนี้ไม่ผ่าน"]} if len(_hc) == 1 else {"hooks": ["ฝนถล่มเมือง!?"]})[1]
    assert fix_hook({"hook": "ฝนกว่า 90 มม. ถล่มเมือง", "title": "t", "segments": [{"lines": ["ฝน"]}]}, "auto", lambda m: None)["hook"] == "ฝนถล่มเมือง!?" and len(_hc) == 2 and "รอบก่อน" in _hc[1]
    globals()["ask_ai"] = lambda *a, **k: 1 / 0  # AI ย่อไม่ได้ = ตัวสำรอง
    assert fix_hook({"hook": "ฝนกว่า 90 มม. ถล่มเมือง", "title": "t", "segments": [{"lines": ["ฝน"]}]}, "auto", lambda m: None)["hook"] == short_hook("ฝนกว่า 90 มม. ถล่มเมือง")
    _seg = lambda k, L=34: [{"lines": ["ก" * L], "pose": "base", "photo": "x" if i == 0 else ""} for i in range(k)] + [{"lines": ["คุณว่าไหม?", "ค่าอาหารแมวด้วยนะ"], "pose": "base"}]
    _lp = clean_plan({**_m, "segments": _seg(40)})
    _short = est_seconds(_lp)
    assert abs(_short - (LEAD + 40 * seg_seconds("ก" * 34) + seg_seconds("คุณว่าไหม? ค่าอาหารแมวด้วยนะ") + GAP * 40)) < 0.2
    _calls = []
    globals()["ask_ai"] = lambda p, ai="auto", web=False, log=print, images=(): (_calls.append(p), {"segments": _seg(48), "title": "เปลี่ยน"})[1]
    _ok = enforce_length(clean_plan({**_m, "segments": _seg(40)}), "explicit", 170, 170, "auto", lambda m: None)
    assert _short < 170 * 0.95 and 170 * 0.95 <= est_seconds(_ok) <= 170 * 1.05 and _ok["length_check"]["pass"] == "expand" and _ok["title"] == _m["title"], (_short, est_seconds(_ok))
    assert "170 วินาที (ผู้ใช้กำหนดเอง)" in _calls[0] and "เพิ่มฉาก" in _calls[0]
    _same = enforce_length(_ok, "explicit", 170, 170, "auto", lambda m: None)  # อยู่ในช่วงแล้ว = ไม่เรียก AI อีก
    assert len(_calls) == 1 and _same["length_check"]["pass"] is None
    globals()["ask_ai"] = lambda p, ai="auto", web=False, log=print, images=(): {"segments": _seg(80)}  # ตัดแล้วยาวขึ้น = ไม่รับ
    _big = enforce_length(clean_plan({**_m, "segments": _seg(60)}), "explicit", 170, 170, "auto", lambda m: None)
    assert _big["length_check"]["pass"] == "trim-rejected" and len(_big["segments"]) == 61
    globals()["ask_ai"] = lambda p, ai="auto", web=False, log=print, images=(): {"segments": _seg(47)[:-1] + [{"lines": ["จบแล้ว"], "pose": "base"}]}  # ยาวพอแต่ทำคำถาม/ค่าอาหารแมวหาย = ไม่รับ
    assert enforce_length(clean_plan({**_m, "segments": _seg(40)}), "explicit", 170, 170, "auto", lambda m: None)["length_check"]["pass"] == "expand-rejected"
    globals()["ask_ai"] = _real_ai
    _ts = [{"t": round(0.6 + 3.3 * i, 2), "end": round(0.6 + 3.3 * i + 3.15, 2)} for i in range(6)]
    assert _split_hold([0, 1, 2], _ts) == [[0], [1, 2]] and _split_hold([0, 1], _ts) == [[0, 1]]
    _ch = {0: {"page": "a"}, 1: {"page": "a"}, 2: {"page": "a", "hold": 1}, 4: {"page": "b"}}
    _cap_photo_holds(_ch, _ts, lambda m: None)
    assert sorted(_ch) == [0, 1, 4] and _photo_run_span(_ch, _ts, 1) < MAX_HOLD and _photo_run_span(_ch, _ts, 1, [2]) > MAX_HOLD
    _vs = [{**t, "image": im, "beat": b} for t, im, b in zip(_ts, ["p", "p", "", "", "", "q"], ["", "", "b1", "b1", "b2", ""])]
    assert [h[2] for h in visual_holds(_vs)] == [6.45, 6.45, 3.15, 3.15]

    # 2026-10-31e: Grok + รวมพลัง (mock ไม่เรียก AI จริง)
    assert length_target(None, collab=True) == ("auto", 90, 150) and length_target(170, collab=True) == ("explicit", 170, 170)
    assert "รวมพลัง" in length_rule("auto", 90, 150) and "45-55" in length_rule("auto", 45, 75)
    _real = (ask_ai, recap.ai_ready, recap._rotation)
    _calls, _scores = [], [6]  # 2026-11-01c: วิจารณ์รอบแรกได้ 6 (ไม่ผ่าน) รอบต่อไป 8
    def _fake(prompt, ai="auto", web=False, log=print, images=()):
        _calls.append((ai, web, prompt[:30]))
        if prompt.startswith("รวมพลัง AI ขั้นที่ 1"):
            assert "13 ข้อ" in prompt or "7 ข้อ" in prompt, prompt[:400]  # จำนวนข้อเท็จจริงขั้นต่ำตามความยาว
            return {"topic": "ปลาหมึก", "facts": [{"fact": "หัวใจ 3 ดวง", "source": "https://example.org/o"}], "numbers": ["3 ดวง"]}
        if prompt.startswith("ข้อมูลค้นคว้าเรื่อง"):
            return {"facts": [{"fact": "หัวใจ 3 ดวง", "source": "https://example.org/o"}, {"fact": "เลือดสีฟ้า", "source": "https://example.org/b"}],
                    "mechanism": ["หัวใจ 2 ดวงสูบผ่านเหงือก", "ดวงที่ 3 สูบไปทั้งตัว"]}
        if prompt.startswith("รวมพลัง AI ขั้นที่ 3"):
            score = _scores.pop(0) if _scores else 8
            return {"honest": True, "score": score, "clear": True, "filler": [], "problems": ["hook อ่อน"], "fixes": ["ฉาก 1 เปิดด้วยตัวเลข"], "hook": "หัวใจ 3 ดวง"}
        n = 6 if prompt.startswith("รวมพลัง AI ขั้นสุดท้าย") else 5
        return {"title": "ปลาหมึกมีหัวใจ 3 ดวง จริงหรือ", "segments": [{"lines": ["ประโยคยาวพอสมควรเลยนะ"], "pose": "base", "photo": "octopus"} for _ in range(n)]}
    globals()["ask_ai"] = _fake
    recap.ai_ready = lambda n: True
    recap._rotation = lambda bump=True: 1
    _r = collab_roles()
    assert (_r["research"], _r["write"], _r["critic"], _r["merge"]) == ("codex", "grok", "claude", "grok")
    _plan, _info = collab_write("PROMPT", "task", lambda m: None, True)
    # ค้นคว้า -> ค้นเพิ่ม (ได้ 1 ข้อ ต่ำกว่า 7) -> เขียน -> วิจารณ์ (6 ไม่ผ่าน) -> รวมร่าง -> ตรวจซ้ำ (8 ผ่าน จบ)
    assert [c[0] for c in _calls] == ["codex", "codex", "grok", "claude", "grok", "claude"], _calls
    assert [c[1] for c in _calls] == [True, True, False, False, False, False]
    assert len(_plan["segments"]) == 6 and _plan["sources"] == ["https://example.org/o", "https://example.org/b"] and _info["critique"]["score"] == 6 and _info["critique_after"]["score"] == 8
    assert [f["fact"] for f in _plan["research"]["facts"]] == ["หัวใจ 3 ดวง", "เลือดสีฟ้า"] and _plan["research"]["mechanism"] and _info["facts"] == 2 and _info["facts_wanted"] == 7
    recap.ai_ready = lambda n: n != "grok"  # มี 2 ตัวก็ทำได้ (คนค้นคว้าเป็นคนวิจารณ์)
    _calls.clear()
    _scores[:] = [5, 5]  # ไม่ผ่านทั้ง 2 รอบ = รวมร่างเพิ่มอีก 1 รอบแล้วหยุด (ไม่วนไม่จบ)
    _r = collab_roles()
    assert (_r["research"], _r["write"], _r["critic"], _r["merge"]) == ("codex", "claude", "codex", "claude")
    _plan, _info = collab_write("PROMPT", "task", lambda m: None, True, seconds=170)
    assert [c[0] for c in _calls] == ["codex", "codex", "claude", "codex", "claude", "codex", "claude"], _calls
    assert fact_quota(170) == 13 and fact_quota(0) == 5 and fact_quota(90) == 7
    assert critic_failed({"score": 5, "honest": True}) and critic_failed({"score": 8, "honest": False}) and critic_failed({"score": 9, "clear": False})
    assert not critic_failed({"score": 8, "honest": True, "clear": True}) and critic_failed({})
    assert not critic_failed({"score": "7.5"}) and not critic_failed({"score": "8/10"}) and critic_failed({"score": "6.5"})
    assert [f["fact"] for f in merge_facts({"facts": None}, {"facts": [{"fact": "ค"}]})["facts"]] == ["ค"] and merge_facts({"facts": "x"}, {"facts": None})["facts"] == []
    assert yes_no(True) == "ใช่" and yes_no(None) == "ไม่ระบุ"
    assert not (_issue_kinds([SUMMARY_ISSUE]) - _issue_kinds([SUMMARY_ISSUE]))  # enforce_length ตัดชนิดนี้ออกจาก "ทำกฎพัง"
    _mf = merge_facts({"facts": [{"fact": "ก ข"}], "answer": "เดิม"}, {"facts": [{"fact": "กข"}, {"fact": "ค"}, "x"], "answer": "ใหม่", "mechanism": ["1"]})
    assert [f["fact"] for f in _mf["facts"]] == ["ก ข", "ค"] and _mf["answer"] == "เดิม" and _mf["mechanism"] == ["1"]
    for _p in (RESEARCH_PROMPT.format(today="x", task="x", done="x", seconds=170, min_facts=13),
               MORE_FACTS_PROMPT.format(topic="x", got=1, seconds=170, want=13, facts="{}"),
               CRITIC_PROMPT.format(facts="x", plan="x"), MERGE_PROMPT.format(critique="x", facts="x", plan="x")):
        assert '"facts"' in _p or "filler" in _p
    recap.ai_ready = lambda n: n == "claude"  # ตัวเดียว = auto ปกติ
    assert collab_roles() is None and collab_write("PROMPT", "t", lambda m: None, True)[1]["mode"] == "auto-fallback"
    def _flaky(prompt, ai="auto", web=False, log=print, images=()):  # ตัวที่ได้หน้าที่พัง = ตัวอื่นทำแทน
        if ai == "codex":
            raise RuntimeError("usage limit")
        return _fake(prompt, ai, web, log)
    globals()["ask_ai"] = _flaky
    recap.ai_ready = lambda n: True
    _calls.clear()
    _plan, _info = collab_write("PROMPT", "task", lambda m: None, True)
    assert _info["research"] == "grok" and _info["write"] == "grok" and _info["critic"] == "claude" and len(_plan["segments"]) == 6
    globals()["ask_ai"], recap.ai_ready, recap._rotation = _real
    if "--selftest" in sys.argv:
        print("nongmor self-test ok")
        sys.exit(0)
    out, plan = make_doctor(" ".join(sys.argv[1:]))
    print(f"\nเสร็จแล้ว: {out}\nชื่อคลิป: {plan['title']}")
