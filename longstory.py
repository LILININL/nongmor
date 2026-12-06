"""โหมด "เรื่องยาว สติ๊กแมน" (ผู้ใช้สั่ง 2026-11-09): คลิปแนวนอน 16:9 หลายนาที น้องหมอ (เด็กผู้หญิง) เล่าเรื่องแต่ง/ละครซึ้ง
บท (AI) -> รูปหลักตัวละคร (Codex) -> ภาพทุกฉากแนวสติ๊กแมนพื้นเรียบ (Codex หลายตัวพร้อมกัน แนบรูปหลักให้หน้าเหมือนเดิม)
-> เสียงน้องหมอ (ElevenLabs) -> ภาพนิ่งซูมช้า + เพลงตามอารมณ์ (หลบตอนพูด) + เสียงประกอบ -> final/ + Drive

ทดลองแล้ว (series/ละครซึ้ง-ตัวอย่าง): Codex วาดทีละภาพต่อกัน ~3 นาที/ภาพ แบ่งหลายตัวพร้อมกันเร็วกว่ามาก
ภาพอ้างอิงที่แนบต้องย่อเหลือ ~100 KB ไม่งั้น Codex เชื่อมต่อหลุดแล้วค้าง · ไม่ใส่เสียงฝน/ถนน (ผู้ใช้ว่ารำคาญจนปวดหัว)
"""
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import nongmor
from recap import CHECK_EFFORT, FFMPEG, OUT, STORY_EFFORT, STORY_MODEL, USER_AGENT, ask_ai, duration, finalize, no_emoji, random_outro, report, run, save_json

ASSETS = nongmor.STUDIO / "assets"
AUDIO = ASSETS / "story-audio"
NONGMOR_REF = ASSETS / "nongmor-girl.jpg"  # น้องหมอเด็กผู้หญิง แบบที่ผู้ใช้เลือก (ต้นฉบับ nongmor-girl.png)
STEMS = nongmor.ROOT / "final" / ".longstory"  # คลิปไม่มีเพลง + บท ของแต่ละเรื่อง (โฟลเดอร์ซ่อน ไม่ขึ้นในคลังคลิป)
W, H, FPS = 1920, 1080, 30
AUTO_SECONDS = 300  # ไม่ตั้งความยาว = ราว 5 นาที
CHARS_PER_SEC = 12
SCENE_SECONDS = 17  # ภาพละ 1-3 ประโยค
BRAIN_SECONDS, BRAIN_SCENE_SECONDS = 45, 7  # ถอดสมอง: คลิปสั้น ภาพเปลี่ยนเร็ว มุกถี่
# ห้ามสั่ง "วางไว้ตรงกลาง": คลิปแรกตัวละครเล็กกองกลางจอ บน-ล่างโล่ง (2026-11-09)
VERTICAL = ("Portrait 9:16 vertical phone video (1024x1536 canvas): draw the characters BIG, filling most of the frame height, "
            "close-up framing, no large empty areas at the top or bottom")
GAP, TAIL = 0.45, 1.0
WORKERS = 4  # Codex วาดพร้อมกันกี่ตัว
# รุ่นที่ใช้วาด (ผู้ใช้ 2026-12-01 เลือก luna xhigh: ประหยัดกว่า และ config ผู้ใช้ตั้ง gpt-6.2-sol ที่บัญชี ChatGPT ใช้ไม่ได้)
DRAW_MODEL = ("-m", "gpt-6-luna", "-c", "model_reasoning_effort=xhigh")
DRAW_TIMEOUT = 1500
# เพลงตามอารมณ์ของเนื้อเรื่อง (ผู้ใช้ 2026-11-09: บางเพลงดีแต่อารมณ์ไม่เข้าเรื่อง) คัดจากป้าย feel/คำอธิบายของ incompetech.com/pieces.json
# เพลงละ 3 ต่อตัวเลือก สลับกันไม่ให้ทุกคลิปเหมือนกัน · โหลดจาก incompetech ครั้งแรกที่ใช้แล้วเก็บไว้ (CC BY 4.0 ต้องใส่เครดิต)
MOODS = {
    "everyday": ("ชีวิตประจำวัน สบายๆ สดใส แนะนำตัวละคร", ["Easy Lemon", "Somewhere Sunny (ver 2)", "Clear Air"]),
    "funny": ("ตลก ขี้เล่น วุ่นวายน่ารัก", ["Monkeys Spinning Monkeys", "Fluffing a Duck", "Mister Exposition"]),
    "curious": ("สงสัย แอบๆ ย่องๆ สืบหาความจริง", ["Investigations", "Sneaky Snitch", "Scheming Weasel (faster version)"]),
    "mystery": ("ลึกลับ ปริศนา เงียบๆ ชวนคิด", ["Frost Waltz", "Comfortable Mystery", "Ghost Story"]),
    "tense": ("ลุ้น กังวล ตึงเครียด อันตราย", ["Apprehension", "SCP-x7x (6th Floor)", "Satiate - only strings"]),
    "sad": ("เศร้า สูญเสีย เสียใจ ร้องไห้", ["Touching Moments Two - Higher", "Sad Trio", "On the Passing of Time"]),
    "touching": ("ซึ้ง อบอุ่นหัวใจ ความรัก ครอบครัว คืนดี", ["Reawakening", "Promises to Keep", "There is Romance"]),
    "hopeful": ("คลี่คลาย มีความหวัง ตอนจบดี ข้อคิด", ["Eternal Hope", "Fretless", "Healing"]),
    "scary": ("น่ากลัว หลอน ผี", ["Penumbra", "Darkest Child", "This House"]),
}
OLD_MOODS = {"warm": "touching"}  # บทที่เขียนก่อนเปลี่ยนชุดอารมณ์ (2026-11-09)
MUSIC = AUDIO / "music"  # แคชเพลงที่โหลดแล้ว (.gitignore)
PIECES = "https://incompetech.com/music/royalty-free/pieces.json"
MUSIC_LEVEL = -24  # ความดังเฉลี่ยของเพลงตอนไม่มีคนพูด (เสียงพากย์ ~-21) ผู้ใช้ว่าเดิม (-29) เบาจนแทบไม่ได้ยิน
BRAIN_MUSIC_DB = -4  # ถอดสมอง: ผู้ใช้ว่าเพลง "ดังไปหน่อย" (2026-11-10) เสียงน้องหมอแบบตื่นเต้น + เสียงหลังมุกแน่นอยู่แล้ว
# เรื่องยาว/เรื่องซึ้ง (ผู้ใช้ 2026-12-03): เพลงคนละเพลงตามอารมณ์ "เปลี่ยนโทนแบบงงๆ เข้าไม่ถึงอารมณ์"
# -> ElevenLabs Music แต่งเปียโนเบาๆ ใหม่ทุกเรื่อง เพลงเดียวต่อเนื่อง แต่ละท่อนไล่อารมณ์ตามช่วงของเรื่อง (แบบเดียวกับเปียโนของโมจิ)
PIANO_NAME = "piano"
PIANO = nongmor.ROOT / "mochi-anime" / "library" / "music" / "piano.m4a"  # สำรองตอนแต่งเพลงไม่ได้ (ElevenLabs แต่ง -16 LUFS)
VOICE_DB = -8  # ผู้ใช้ 2026-12-03: เสียงเล่าดังไปนิด (-3 แล้วขอลดอีกนิด = -5) แล้ว "ดังมากทุกส่วน ลดสัก 30%" อีก -3 ลดเฉพาะเรื่องยาว/ซึ้ง
PIANO_DB = -15  # (-12 แล้วผู้ใช้ว่าดังทุกส่วน) ราว -31 LUFS ตอนไม่มีคนพูด แล้วยังหลบลงอีกตอนน้องหมอพูด (เสียงพากย์ ~-21)
PIANO_MOODS = {  # อารมณ์ของฉาก -> สไตล์เปียโนของท่อนนั้น
    "everyday": ["gentle warm piano", "simple tender melody", "calm"],
    "funny": ["light playful piano", "soft staccato", "warm smile"],
    "curious": ["curious light piano", "tiptoe staccato notes", "wondering"],
    "mystery": ["mysterious sparse piano", "soft suspended chords", "quiet"],
    "tense": ["uneasy quiet piano", "low register", "slow pulse", "unresolved"],
    "sad": ["slow sad piano", "sparse melancholic notes", "lots of space"],
    "touching": ["tender emotional piano", "heartfelt slow build", "warm"],
    "hopeful": ["hopeful soft piano", "gentle uplifting resolution", "warm major chords"],
    "scary": ["dark quiet piano", "low sparse notes", "eerie"],
}
# ผู้ใช้ 2026-12-03: เพลง "ยังไม่คล้อยตามอารมณ์" เดิมสไตล์รวม soft/slow tempo กดทุกท่อนให้เหมือนกัน -> ให้แต่ละท่อนตามคำบรรยายเพลงของฉาก
PIANO_GLOBAL = ["solo piano", "cinematic film score for an emotional short drama", "expressive dynamics",
                "each section clearly changes to match the story moment", "instrumental"]
PIANO_AVOID = ["drums", "percussion", "vocals", "singing", "strings", "synth", "electronic"]
MUSIC_CUE = """- ทุกฉากใส่ "music" = เปียโนช่วงนั้นควรให้ความรู้สึกแบบไหน เป็นภาษาอังกฤษ 4-8 คำ ตามสิ่งที่คนดูควรรู้สึกตอนนั้นจริงๆ
  รวมความเข้มและจังหวะ (เช่น "sparse hesitant single notes, almost silent" / "warm flowing medium tempo, gentle smile"
  / "building fuller chords, rising toward climax" / "quiet aftermath, slow resolving chords") ช่วงพีคต้องเข้มที่สุดของเรื่อง
"""


def piano_sections(scenes, starts, total):
    """ท่อนเพลงทีละฉาก [(ชื่อ, สไตล์, ยาว)] สไตล์ = อารมณ์ + คำบรรยายเพลงของฉาก ฉากสั้นกว่า 4 วิ หรือสไตล์ซ้ำฉากก่อน รวมกัน"""
    out = []
    for i, s in enumerate(scenes):
        length = (starts[i + 1] if i + 1 < len(scenes) else total) - starts[i]
        styles = PIANO_MOODS.get(s["mood"], PIANO_MOODS["everyday"]) + ([s["music"]] if s.get("music") else [])
        if out and (length < 4 or styles == out[-1][1]):
            out[-1][2] += length
        else:
            out.append([s["mood"], styles, length])
    return [tuple(x) for x in out]


def piano_plan(sections, total):
    """ท่อนเพลง [(ชื่อ, สไตล์, ยาว)] -> composition_plan ของ ElevenLabs Music (ท่อนละ 3-120 วิ เพลงรวมไม่เกิน 300 วิ)"""
    scale = min(1.0, 300 / total)  # เรื่องยาวกว่า 5 นาที: แต่งสั้นลงตามสัดส่วนแล้วยืดจังหวะทีหลัง
    out = []
    for name, styles, length in sections:
        ms = int(length * scale * 1000)
        while ms > 0:
            part = min(ms, 120_000)
            if ms - part and ms - part < 3000:  # เศษท้ายต้องไม่สั้นกว่า 3 วิ
                part = ms - 3000
            out.append({"section_name": f"{name} {len(out) + 1}", "positive_local_styles": styles,
                        "negative_local_styles": [], "duration_ms": max(3000, part), "lines": []})
            ms -= part
    return {"positive_global_styles": PIANO_GLOBAL, "negative_global_styles": PIANO_AVOID, "sections": out}, scale


def tempo_filter(scale):
    """ยืดเพลงให้ยาวเท่าเรื่อง · atempo ตัวเดียวช้าได้ไม่ต่ำกว่า 0.5 (เรื่องเกิน 10 นาที) จึงต่อหลายตัวคูณกัน"""
    if scale >= 1:
        return ""
    n = math.ceil(math.log(scale) / math.log(0.5))
    return f"atempo={scale ** (1 / n):.4f}," * n


def compose_piano(scenes, starts, total, path, log=print):
    """แต่งเปียโนตามอารมณ์ของเรื่องเก็บที่ path (มีแล้วใช้เดิม ไม่เสียเครดิตซ้ำ) พัง = เปียโนของโมจิ"""
    if path.is_file():
        return path
    plan, scale = piano_plan(piano_sections(scenes, starts, total), total)
    mp3 = path.with_suffix(".mp3")
    if not mp3.is_file():  # แต่งแล้วแต่แปลงไฟล์พัง = ใช้เพลงเดิม ไม่เสียเครดิตเพลงซ้ำ
        log(f"ElevenLabs แต่งเพลงเปียโนตามอารมณ์เรื่อง {len(plan['sections'])} ท่อน...")
        body = json.dumps({"composition_plan": plan}).encode()  # ไม่มีเนื้อร้อง (lines ว่าง) · force_instrumental ใช้กับ plan ไม่ได้ (API ตอบ 422)
        req = urllib.request.Request("https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128", body,
                                     headers={"xi-api-key": nongmor.api_key(), "Content-Type": "application/json"}, method="POST")
        try:
            data = urllib.request.urlopen(req, timeout=900).read()
        except Exception as e:
            detail = e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else str(e)[:300]
            log(f"แต่งเพลงเปียโนไม่สำเร็จ ({detail}) · ใช้เปียโนเพลงเดิมของโมจิแทน")
            return PIANO
        mp3.write_bytes(data)
    run([FFMPEG, "-y", "-v", "error", "-i", str(mp3), "-af", f"{tempo_filter(scale)}loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-c:a", "aac", "-b:a", "192k", str(path)])
    mp3.unlink()
    return path
MIN_ACT = 12  # ช่วงเพลงสั้นกว่านี้รวมกับช่วงก่อนหน้า กันเพลงสลับถี่ (20 กว้างไป: ฉากละ 15-20 วิ ฉากเศร้าฉากเดียวโดนเพลงตลกฉากก่อนกลืน)
FX = {"meow": ("fx-meow", 0.5, -8), "knock": ("fx-knock", 0.5, -4), "siren": ("fx-siren", 0.3, 0), "thunder": ("fx-thunder", 0, -2),
      # เสียงหลังปล่อยมุก (ถอดสมอง 2026-11-09: ผู้ใช้ว่าไม่มีเสียงตอนปล่อยมุก ฟังแป้ก) วางตอนจบประโยคมุกของฉาก
      "badum": ("fx-badum", 0, -4), "hit": ("fx-hit", 0, 6), "crickets": ("fx-crickets", 0, -10), "gong": ("fx-gong", 0, -6),
      "boing": ("fx-boing", 0, -3)}
PUNCH_FX = ("badum", "hit", "crickets", "gong", "boing")
PUNCH_TAIL = 1.4  # ฉากที่มีเสียงหลังมุก ค้างภาพต่ออีกนิดให้เสียงมุกได้เล่น
# เสียงน้องหมอโหมดถอดสมอง: ออกอารมณ์ ตื่นเต้น เร็วขึ้น (ผู้ใช้ว่าเดิมเนือยเหมือนอ่านนิทาน)
HYPE_VOICE = {"stability": 0.3, "similarity_boost": 0.75, "style": 0.55, "speed": 1.12}

# ลายภาพ 2 แบบ (ผู้ใช้ 2026-11-09: "มีสองโหมด คือรูปการ์ตูนแบบนี้ (แมวส้ม) กับสติ๊กแมน") ชื่อไทย, ภาพต้นแบบลายเส้น, คำสั่งลายภาพ
STYLES = {
    "stick": ("สติ๊กแมน", ASSETS / "stick-style.jpg",
              "Art style for EVERY image (match the attached style-ref.jpg): popular stick-figure story-video style, big round white heads, "
              "simple expressive faces, thick clean black outlines, characters drawn as simple stick figures wearing a few colored clothing "
              "items, flat colors, SIMPLE plain off-white or very light background with only a few line-drawn props and lots of empty space. "
              "Landscape 16:9. No text, no letters, no speech bubbles anywhere."),
    "cartoon": ("การ์ตูน", ASSETS / "cartoon-style.jpg",
                "Art style for EVERY image (match the attached style-ref.jpg): warm 2D illustrated storybook / animated-film look, soft "
                "painterly detailed backgrounds, clean outlines, gentle cinematic lighting, slightly muted nostalgic colors, emotional and "
                "heartfelt (not cutesy, not bright saturated anime). Landscape 16:9. No text, no letters, no speech bubbles anywhere "
                "(signs and labels stay blank)."),
    # เรื่องซึ้ง (ผู้ใช้ 2026-11-23 เลือกจากภาพตัวอย่าง previews/drama-style-20261123: เบื่อสติ๊กแมน อยากได้ตัวคนน่ารัก)
    "watercolor": ("สีน้ำ", ASSETS / "watercolor-style.jpg",
                   "Art style for EVERY image (match the attached style-ref.jpg): soft watercolor and colored-pencil children's picture "
                   "book, cute round-faced people with big heads and small bodies, rosy cheeks, gentle expressive faces, warm paper "
                   "texture, simple light backgrounds with plenty of white space, warm nostalgic light. Landscape 16:9. "
                   "No text, no letters, no speech bubbles anywhere (signs and labels stay blank)."),
    "clay": ("ดินปั้น", ASSETS / "clay-style.jpg",
             "Art style for EVERY image (match the attached style-ref.jpg): cute 3D claymation / plasticine figures, chibi people "
             "with big heads, visible fingerprint clay texture, handmade miniature sets, soft warm studio lighting, shallow depth "
             "of field, cinematic and heartfelt. Landscape 16:9. No text, no letters, no speech bubbles anywhere "
             "(signs and labels stay blank)."),
}
# 2026-12-05 สติ๊กแมนวาดสด (สไตล์ B5): AI เขียนโค้ดภาพใหม่ทุกเรื่อง ไม่ใช้ Codex วาดรูป (stickman.py)
STYLES["live"] = ("สติ๊กแมนวาดสด", None, "")
# เรื่องซึ้ง: ลายภาพที่ใช้ได้ ชื่อแท็บ
DRAMA_STYLES = ("watercolor", "clay", "live")
STYLE = STYLES["stick"][2]
NONGMOR_LOOK = ("nongmor = the channel mascot Nong Mor, a little GIRL doctor (attached nongmor-girl.jpg, keep her EXACTLY): fluffy silver-white "
                "bob hair with one ahoge curl and a pink clip, round gold glasses, doctor's head mirror on a black headband, white lab coat, "
                "black stethoscope, orange bow tie, mint shirt, navy shorts, white sneakers")
NARRATOR_OFF = ("The narrator (nongmor, the silver-haired doctor girl) is NOT part of the story: never draw her in any image, "
                "even if a description mentions her - leave her out and draw only the story characters.")
# ผู้ใช้ 2026-12-03: "เลิกเอาน้องหมอมาเป็นคนเล่า หาตัวเอกในเรื่องแล้วเล่นตัวนั้น ไม่ต้องใช้สไตล์น้อง มันเล่าดราม่าไม่ได้"
NARRATOR_RULE = """ผู้เล่า (สำคัญ): ตัวเอกของเรื่องเล่าเรื่องของตัวเองเป็นบุรุษที่หนึ่ง ("ผม" "ฉัน" "หนู" "ยาย" ตามตัวละคร) เหมือนเล่าให้คนดูฟังตรงหน้า
- ไม่มีผู้บรรยายคนนอก ไม่มีน้องหมอหรือตัวการ์ตูนประจำช่อง ห้ามพูดถึงช่องหรือผู้เล่าแบบคนนอกระหว่างเรื่อง ("cast" ห้ามมี "nongmor")
- เล่าความคิด ความลังเล และความรู้สึกในใจของตัวเอกเอง บทพูดของคนอื่นเล่าผ่านปากตัวเอก เช่น แม่บอกผมว่า "..."
- หางเสียงตามเพศตัวเอก: ชาย "ครับ" หญิง "ค่ะ" ในประโยคบอกเล่า "คะ" เฉพาะคำถาม ไม่ต้องลงทุกประโยค ช่วงที่เป็นความคิดในใจไม่ต้องมีหางเสียง
- น้ำเสียงจริงจังแบบคนที่ผ่านเรื่องนั้นมาเอง ไม่ร่าเริงแบบรายการเด็ก ไม่ตื่นเต้นเกิน ไม่ถามคนดูถี่ๆ
- ใส่ "narrator" = id ของตัวเอกที่เป็นคนเล่า (ต้องอยู่ใน "characters"), "narrator_gender" = "male" หรือ "female",
  "narrator_age" = "young" (เด็ก/วัยรุ่น) หรือ "adult" หรือ "old" (คนแก่) ไว้เลือกเสียงพากย์ให้ตรงตัวเอก
"""

PLAN_PROMPT = """เขียนบทคลิปเรื่องยาวแนวนอน ภาษาไทย ยาวประมาณ {seconds} วินาที (บทพากย์รวมประมาณ {chars} ตัวอักษร) ภาพประกอบเป็นการ์ตูน{look}
ผู้เล่าคือตัวเอกของเรื่อง เล่าเรื่องของตัวเองเป็นบุรุษที่หนึ่ง (ดูกฎผู้เล่าด้านล่าง)
เรื่อง: {idea}
- เรื่องแต่งได้ แนวละครซึ้ง กินใจ ครอบครัว มิตรภาพ ลุ้น หรือเรื่องที่คนอยากฟังจนจบ (ไม่เอาแนวเอาชีวิตรอดในโลกซอมบี้) ไม่ซ้ำเรื่องเหล่านี้: {used}
- ห้ามอ้างว่าเป็นเรื่องจริงถ้าแต่งขึ้น
- ฉากแรกเปิดเรื่องด้วยปมหรือคำถามที่ทำให้อยากฟังต่อ (ไม่ทักทาย) ฉากสุดท้ายตัวเอกปิดเรื่องด้วยข้อคิดสั้นๆ จากสิ่งที่ตัวเองเจอมา
- ต้องมีจุดพลิก และจุดพีคทางอารมณ์ก่อนจบ เล่าเห็นภาพ มีรายละเอียดเล็กๆ ที่ทำให้ซึ้ง
- ภาษาพูดเป็นกันเอง ไม่มีอีโมจิ ไม่มีตัวอังกฤษในบท เขียนตัวเลขเป็นคำ ใช้ "ล่ะ" ไม่ใช้ "ละ"
- ฉากละ 1-3 ประโยค ประโยคละไม่เกิน 120 ตัวอักษร จำนวนฉากประมาณ {scenes} ฉาก
- ประโยคสุดท้ายของเรื่อง: {outro} ลงท้ายอ้อนๆ มีหางเสียง
""" + (PLAN_TAIL := """- "characters" = ตัวละครหลักในเรื่อง (ไม่รวมน้องหมอ) 1-5 ตัว สัตว์ก็นับ: "id" ภาษาอังกฤษตัวเล็กสั้นๆ, "name" ชื่อไทย,
  "look" = หน้าตาและชุดเป็นภาษาอังกฤษแบบละเอียดพอวาดซ้ำให้เหมือนเดิมทุกภาพ (เพศ อายุ ทรงผม สีและแบบเสื้อผ้า ของประจำตัว)
- "scenes"[]: "image" = ภาพของฉากเป็นภาษาอังกฤษ ใครอยู่ในภาพ (เรียกด้วย id) กำลังทำอะไร สีหน้า สถานที่ (พื้นหลังเรียบๆ),
  ใส่เฉพาะตัวละครที่อยู่ตรงนั้นจริงตามเนื้อเรื่องตอนนั้น; "cast" = รายการ id ที่อยู่ในภาพ (น้องหมอ = "nongmor");
  "mood" = อารมณ์ของเนื้อเรื่องฉากนั้น ใช้เลือกเพลงพื้นหลัง เลือกจาก: {moods}
  (อ่านจากสิ่งที่เกิดในฉากจริงๆ ฉากติดกันที่อารมณ์เดียวกันใช้ค่าเดียวกัน เพลงจะได้ไม่สลับถี่); "fx" = "" หรือเสียงประกอบหนึ่งอย่างจาก meow, knock, siren, thunder (ใช้น้อยๆ เฉพาะจังหวะสำคัญ);
  "lines" = บทพากย์ของฉาก
- "description" = คำอธิบายคลิปน่ากด 2-3 ประโยค จบด้วยคำถามชวนคอมเมนต์, "hashtags" = แฮชแท็กไทย 3-5 อัน
ตอบเป็น JSON อย่างเดียว:
{{"title": "ชื่อคลิปน่ากด", "description": "", "hashtags": [], "characters": [{{"id": "", "name": "", "look": ""}}],
 "scenes": [{{"image": "", "cast": [], "mood": "everyday", "fx": "", "lines": [""]}}]}}""")

# โหมด "ถอดสมอง" (ผู้ใช้ 2026-11-09): คลิปสั้นแนวตั้ง ตลกไร้สาระ ไม่ต้องมีเหตุผล เรื่อยเปื่อย สุ่มแนวทีละคลิป
# ถอดสมอง: หามุกจริงจากเน็ต (ผู้ใช้ 2026-11-10: "มุกไม่ฮาเลย ออกไปหามุกเองในเน็ตเถอะ" มุกที่ AI แต่งเองแป้กทุกรอบ)
# รูปแบบละคลิป สุ่มสลับ: ชื่อ, สั่งค้นอะไร, เล่ายังไง
JOKE_FORMATS = {
    "jokes": ("มุกตลกไทยที่คนแชร์กันเยอะ",
              "มุกตลกไทยที่คนแชร์ต่อกันเยอะจริงในโซเชียล/เว็บรวมมุก (มุกเสี่ยว มุกพ่อ คำผวน ถามกวนตอบกวน ทายปัญหากวนๆ) ที่คนขำจริง",
              "ปล่อยมุกติดกันเร็วๆ 4-6 มุก น้องหมอถามหรือปูแล้วเฉลยมุกตบ ภาพละมุก"),
    "news": ("ข่าวแปลกจริงที่ตลก",
             "ข่าวแปลกที่เกิดขึ้นจริงและตลก จากทั่วโลกหรือไทย (สำนักข่าวที่เชื่อถือได้) ไม่ใช่ข่าวเศร้า ไม่มีคนเจ็บหนัก ไม่ล้อเหยื่อ",
             "เล่าข่าวเดียวแบบหน้าตาย จริงจังเหมือนอ่านข่าวใหญ่ ไล่รายละเอียดที่แปลกทีละจุด จบด้วยจุดที่ฮาที่สุดของข่าว ห้ามแต่งเพิ่มจากข่าวจริง"),
    "posts": ("เรื่องฮาจากกระทู้และโซเชียล",
              "เรื่องเล่าฮาๆ ที่คนโพสต์แล้วมีคนกดไลก์/แชร์เยอะ (พันทิป Reddit X เพจรวมเรื่องฮา) เช่น เรื่องเปิ่นในชีวิตจริง เหตุการณ์บังเอิญสุดๆ",
              "เล่าเรื่องเดียวใหม่ด้วยคำของน้องหมอ ไม่ระบุชื่อหรือข้อมูลของเจ้าของโพสต์ คงมุกตบเดิมไว้"),
}
JOKE_HUNT_PROMPT = """ค้นเว็บหา{what}
- ค้นเว็บจริง 3-5 ครั้ง ทั้งภาษาไทยและภาษาอังกฤษ อ่านหลายแหล่ง เลือกเฉพาะที่ฮาจริงๆ สำหรับคนไทย (คนแชร์/กดไลก์เยอะ) ไม่ใช่มุกที่ AI แต่งเอง
- ไม่ซ้ำเรื่องเหล่านี้: {used}
- หัวข้อที่ผู้ใช้อยากได้ (ถ้ามี): {idea}
- ห้ามมุกหยาบโลน เหยียดเพศ ศาสนา ชาติพันธุ์ ปมด้อย การเมือง หรือล้อคนจริงที่ไม่ใช่บุคคลสาธารณะ
ตอบเป็น JSON อย่างเดียว: {{"items": [{{"title": "ชื่อสั้นๆ", "content": "เนื้อหาครบทั้งมุก/เรื่อง รวมมุกตบ เป็นภาษาไทย",
 "source": "ลิงก์ที่มา", "score": ความฮา 1-10}}]}} 5-8 รายการ เรียงจากฮาสุด"""


def hunt_jokes(idea, used, ai, log):
    """หามุกจริงจากเน็ต คืน (รูปแบบ, วัตถุดิบมุกเป็นข้อความ, ลิงก์ที่มา) หาไม่ได้ = โยน RuntimeError (ไม่ย้อนไปให้ AI แต่งมุกเองเพราะแป้ก)"""
    key = random.choice(list(JOKE_FORMATS))
    name, what, _ = JOKE_FORMATS[key]
    log(f"ค้นหามุกจากเน็ต: {name}...")
    items = ask_ai(JOKE_HUNT_PROMPT.format(what=what, used=used, idea=idea or "-"), ai, web=True, log=log).get("items") or []
    items = [i for i in items if str(i.get("content") or "").strip()]
    items.sort(key=lambda i: -float(i.get("score") or 0) if str(i.get("score") or "").replace(".", "", 1).isdigit() else 0)
    if not items:
        raise RuntimeError(f"ค้นหามุกจากเน็ตไม่เจอ ({name}) ลองกดใหม่อีกครั้ง")
    picked = items[:5] if key == "jokes" else items[:1]  # มุกสั้นใช้หลายมุก เรื่อง/ข่าวใช้เรื่องเดียวที่ฮาสุด
    log("ได้มุกจากเน็ต: " + " · ".join(str(i.get("title") or "")[:40] for i in picked))
    material = "\n".join(f"- {i.get('title', '')}: {i['content']}" for i in picked)
    return key, material, [str(i["source"]) for i in picked if str(i.get("source") or "").startswith("http")]


BRAIN_PROMPT = """เขียนบทคลิปสั้นแนวตั้ง (TikTok/Shorts) ภาษาไทย ยาวประมาณ {seconds} วินาที (บทพากย์รวมประมาณ {chars} ตัวอักษร) ภาพประกอบเป็นการ์ตูนสติ๊กแมน
แนว "ถอดสมอง": ตลก ไร้สาระ ไม่ต้องมีสาระ ไม่ต้องมีเหตุผล เรื่อยเปื่อย ดูแล้วขำ
ผู้เล่าคือ "น้องหมอ" ตัวการ์ตูนประจำช่อง เป็นเด็กผู้หญิงหมอผมสีเงิน ใส่แว่น พูดลงท้าย "ค่ะ" ในประโยคบอกเล่า "คะ" เฉพาะประโยคคำถาม (ห้ามใช้ "คะ" ท้ายประโยคบอกเล่า) ไม่ต้องลงหางเสียงทุกประโยค
รูปแบบคลิปนี้: {flavor}
วัตถุดิบมุกจากเน็ต (ของจริงที่คนขำมาแล้ว เล่าให้กระชับเป็นภาษาพูด ห้ามเปลี่ยนมุกตบ ห้ามแต่งมุกใหม่แทน):
{idea}
- ไม่ซ้ำเรื่องเหล่านี้: {used}
- ห้ามใช้ตัวละครซ้ำกับคลิปก่อนๆ: {cast}
- ประโยคแรกต้องดึงคนดูทันทีด้วยมุกหรือภาพที่แปลกที่สุด ห้ามทักทาย
""" + (COMEDY_RULES := """วิธีทำให้ฮาจริง (คลิปก่อนผู้ใช้ว่า "เหมือนเล่นมุกแป้ก" เพราะแค่มั่วลอยๆ):
- มุกมาจากรายละเอียดเฉพาะเจาะจงที่คาดไม่ถึง ไม่ใช่ "มั่วๆ" ลอยๆ (บอกให้เห็นภาพชัดว่าแปลกตรงไหน เพราะอะไร มากกว่าแค่ "สิ่งนี้พูดได้")
- ทุกมุกมีโครง ปู แล้วตบ: ปูให้คนดูคาดอย่างหนึ่ง แล้วหักไปอีกอย่าง คำที่ทำให้ขำต้องอยู่ท้ายสุดของประโยค ห้ามมีอะไรต่อท้ายมุก
- เล่าเรื่องไร้สาระด้วยท่าทีจริงจังสุดๆ เหมือนเล่าข่าวใหญ่ (ยิ่งจริงจังยิ่งฮา)
- กฎสาม: สองอย่างแรกปกติ อย่างที่สามหลุดโลก
- มุกต้องแรงขึ้นเรื่อยๆ ฉากก่อนจบต้องฮาสุด และวนกลับไปเล่นมุกจากฉากแรก (callback)
- ห้ามอธิบายมุก ห้ามบอกคนดูว่าตลกหรือมั่ว (ห้ามคำว่า "มั่วมาก" "ตลกไหม" "เรื่องนี้ไร้สาระ")
- มุกต้องถี่ ทุก 5-8 วินาทีมีเรื่องพลิกหรือมุกใหม่ เล่าต่อเนื่องให้ฟังรู้เรื่อง
- ภาษาวัยรุ่นไทยแบบที่เล่นกันในโซเชียล (เช่น "คือแบบ" "พีคคือ" "เอ๊ะ" "ตึงมาก") ใส่พอดีๆ ไม่ยัดทุกประโยค
- ไม่หยาบ ไม่ล้อปมด้อย เพศ ศาสนา การเมือง หรือคนจริง ไม่มีอีโมจิ ไม่มีตัวอังกฤษในบท เขียนตัวเลขเป็นคำ ใช้ "ล่ะ" ไม่ใช้ "ละ"
- ทุกฉากที่ปล่อยมุกใส่ "punch" = เสียงหลังจบประโยคมุก: badum (มุกตบแบบกลองบา-ดุม), crickets (มุกแป้กแบบตั้งใจ เงียบกริบ),
  boing (ล้ม เด้ง โดนฟาด), hit (เปิดเผยเรื่องช็อก), gong (ประกาศผลยิ่งใหญ่) ฉากไม่มีมุกใส่ "" (อย่าใส่ติดกันทุกฉาก)
""") + """- ฉากละ 1-2 ประโยคสั้นๆ จำนวนฉากประมาณ {scenes} ฉาก
- ประโยคสุดท้าย: {outro} ลงท้ายอ้อนๆ มีหางเสียง
""" + PLAN_TAIL

# บรรณาธิการตลก: AI อีกรอบให้คะแนนความฮาทีละฉากแล้วเขียนมุกที่แป้กใหม่ (ผู้ใช้ว่าคลิปแรกมุกแป้ก)
PUNCHUP_PROMPT = """คุณคือนักเขียนมุกตลกมือฉมังของรายการตลกไทย อ่านบทคลิปสั้นแนวถอดสมองด้านล่าง (JSON)
ให้คะแนนความฮาของแต่ละฉาก 1-10 แบบโหดๆ ฉากไหนต่ำกว่า 7 เขียน "lines" ใหม่ให้ฮาขึ้นจริง (ไม่ใช่แค่ใส่คำว่าตลก) ตามหลักนี้:
""" + COMEDY_RULES + """ห้ามเปลี่ยน "characters" ห้ามเปลี่ยน "image" "cast" ของฉาก (ภาพจะวาดตามนี้) ปรับ "punch" ได้ จำนวนฉากเท่าเดิม
ห้ามยาวขึ้น: ฉากละ 1-2 ประโยคสั้นๆ บทรวมทุกฉากไม่เกิน {limit} ตัวอักษร (มุกสั้นฮากว่ามุกยาว ตัดคำฟุ่มเฟือยทิ้ง)
ประโยคสุดท้ายที่ขอค่าอาหารแมวต้องคงไว้
ตอบเป็น JSON อย่างเดียว รูปแบบเดิมทั้งก้อน เพิ่ม "scores": [คะแนนเดิมทีละฉาก]:
{plan}"""


# โหมด "เรื่องซึ้ง" (ผู้ใช้ 2026-11-23): ละครสะท้อนชีวิต จิตวิทยา การแพทย์ what if แนวโฆษณาไวรัลไทย/ต่างประเทศที่คนดูเยอะ
# ผู้ใช้เลือก "แต่งใหม่ตามแนวเรื่องฮิต" = ค้นว่าเรื่องแนวไหนกำลังฮิตแล้วแต่งเรื่องใหม่ ไม่เล่าพล็อตโฆษณาเดิมซ้ำ (ลิขสิทธิ์/โดนเคลม)
DRAMA_GENRES = {
    "family": "ซึ้ง ครอบครัว พ่อแม่ลูก ปู่ย่าตายาย ความเสียสละที่ไม่มีใครเห็น",
    "life": "สะท้อนชีวิต ความใจดีเล็กๆ ที่ย้อนกลับมา คนแปลกหน้า ความอดทน",
    "mind": "จิตวิทยา ความเหงา ความกดดัน การให้อภัย การเข้าใจคนอื่น ตัดสินคนจากภายนอก",
    "medical": "การแพทย์ หมอ พยาบาล คนไข้ โรคร้าย การดูแลกันในโรงพยาบาล",
    "whatif": "what if ถ้า... ชีวิตเปลี่ยนไปถ้าเลือกอีกทาง ย้อนเวลาได้ เห็นอนาคต",
}
DRAMA_HUNT_PROMPT = """ค้นเว็บหาเรื่องเล่า/โฆษณาแนว {genre} ที่ไวรัลจริง คนดูเยอะ คนแชร์และคอมเมนต์ว่าร้องไห้หรือกินใจ
- ค้นเว็บจริง 3-5 ครั้ง ทั้งโฆษณาไทย (เช่น ประกันชีวิต สสส. ธนาคาร) และต่างประเทศ (ญี่ปุ่น เกาหลี จีน ไต้หวัน ตะวันตก) รวมเรื่องเล่าที่คนแชร์ในโซเชียล
- หัวข้อที่ผู้ใช้อยากได้ (ถ้ามี): {idea}
- ไม่ซ้ำเรื่องเหล่านี้: {used}
- สรุปเฉพาะ "เทคนิคการเล่า" ที่ทำให้คนอิน แบบไม่ผูกกับเนื้อเรื่อง (เช่น ซ่อนรายละเอียดเล็กๆ ไว้ต้นเรื่องแล้วให้มีความหมายตอนเฉลย,
  ให้คนดูตัดสินตัวละครผิดก่อนเฉลย) ห้ามเล่าว่าเรื่องเกิดอะไรขึ้น ใครเป็นใคร เพราะจะเอาไปแต่งเรื่องใหม่ที่ไม่ซ้ำ
ตอบเป็น JSON อย่างเดียว: {{"items": [{{"title": "ชื่อโฆษณา/เรื่อง", "why": "เทคนิคการเล่าที่ทำให้คนอิน (ไม่ใช่เนื้อเรื่อง)",
 "source": "ลิงก์ที่มา", "score": ความไวรัล 1-10}}]}} 4-6 รายการ เรียงจากไวรัลสุด"""
DRAMA_PROMPT = """เขียนบทคลิปเรื่องยาวแนวนอน ภาษาไทย ยาวประมาณ {seconds} วินาที (บทพากย์รวมประมาณ {chars} ตัวอักษร) ภาพประกอบเป็นตัวคนน่ารักลาย{look}
ผู้เล่าคือตัวเอกของเรื่อง เล่าเรื่องของตัวเองเป็นบุรุษที่หนึ่ง (ดูกฎผู้เล่าด้านล่าง)
แนวเรื่อง: {genre}
เทคนิคจากเรื่องที่ไวรัลจริงในแนวนี้ (ใช้แค่เทคนิคการเล่า แต่งเรื่องใหม่ทั้งหมด):
{idea}
- ตัวละครหลัก ความสัมพันธ์หลัก อาชีพ สถานที่ ปม และจุดหักมุม ต้องต่างจากเรื่องในรายการข้างบนทุกเรื่อง
  (เช่น ถ้าเรื่องต้นแบบคือพ่อแอบตามดูแลลูกที่อายพ่อ ห้ามใช้ปมแบบนั้น) ห้ามใช้ชื่อตัวละคร แบรนด์ หรือฉากเด่นของเรื่องเหล่านั้น
- เรื่องแต่งใหม่ ห้ามอ้างว่าเป็นเรื่องจริง ห้ามบอกว่ามาจากโฆษณา ไม่ซ้ำเรื่องเหล่านี้: {used}
- ห้ามใช้ตัวละครซ้ำกับคลิปก่อนๆ: {cast}
- โครงแบบโฆษณาไวรัล: ฉากแรกปมหรือภาพที่ชวนสงสัยทันที (ไม่ทักทาย) → ชีวิตธรรมดาที่มีรายละเอียดเล็กๆ ซ่อนไว้ → คนดูเข้าใจผิดหรือตัดสินตัวละคร
  → จุดหักมุมเฉลยความจริง (รายละเอียดที่ซ่อนไว้กลับมามีความหมาย) → จุดพีคทางอารมณ์ → ปิดด้วยข้อคิดสั้นๆ ที่จำได้ ไม่เทศนายาว
- เล่าเห็นภาพ ใช้การกระทำเล็กๆ แทนการบอกความรู้สึกตรงๆ มีบทพูดของตัวละครสั้นๆ ได้ ภาษาพูดเป็นกันเอง
- เรื่องการแพทย์ต้องถูกต้องตามจริง ไม่ให้ข้อมูลรักษาผิดๆ
- ไม่มีอีโมจิ ไม่มีตัวอังกฤษในบท เขียนตัวเลขเป็นคำ ใช้ "ล่ะ" ไม่ใช้ "ละ"
- ฉากละ 1-3 ประโยค ประโยคละไม่เกิน 120 ตัวอักษร จำนวนฉากประมาณ {scenes} ฉาก
- ประโยคสุดท้ายของเรื่อง: {outro} ลงท้ายอ้อนๆ มีหางเสียง
""" + PLAN_TAIL


# ผู้ใช้ 2026-12-03: "ไม่มีอารมณ์ร่วม สิ่งที่ขาดคือจิตวิญญาณของเนื้อเรื่องและอารมณ์ร่วมของผู้ฟัง"
HEART_RULES = """หัวใจของเรื่อง (สำคัญที่สุด คนดูต้องอินและรู้สึกตาม ไม่ใช่แค่ฟังเหตุการณ์):
- เรื่องมีแก่นเดียวชัดๆ ว่าอยากให้คนดูรู้สึกอะไรตอนจบ ทุกฉากพาไปหาความรู้สึกนั้น
- ให้คนดูรู้จักและรักตัวละครก่อนเจอปม: นิสัยน่ารัก ความฝันเล็กๆ ความกลัว และของ/ท่าทาง/คำพูดติดปากเฉพาะตัว
- รายละเอียดเฉพาะเจาะจงที่จับต้องได้ (กลิ่นมะลิติดมือ รองเท้าข้างที่ซ่อมด้วยลวด) ดีกว่าคำกว้างๆ (ยากจน น่าสงสาร)
- แสดงด้วยการกระทำและบทพูดสั้นๆ ของตัวละคร ไม่บอกคนดูว่าต้องรู้สึกอะไร ห้ามคำว่า "ซึ้งมาก" "น่าสงสาร" "ใครฟังก็ต้องร้องไห้"
- รายละเอียดที่ปูไว้ต้นเรื่องต้องกลับมามีความหมายตอนพีค (คนดูต่อจุดเองแล้วน้ำตาซึม)
- มีจังหวะช้าลงก่อนจุดพีค ประโยคสั้นลง ให้คนดูได้หายใจและรู้สึก
- จบแบบค้างในใจ ตัวเอกปิดด้วยข้อคิดหนึ่งประโยคที่โยงกับชีวิตคนดู ไม่เทศนา
- กลิ่นอายไทยที่มีอยู่จริง: สถานที่ เสียง กลิ่น อากาศ ของกิน ที่คนไทยเคยเจอ (ตลาดเช้า ซอยในชุมชน ฝนตกกะทันหันตอนเลิกเรียน
  ป้ายรถเมล์ใต้ทางด่วน เสียงหม้อหุงข้าวดีด) เลือกให้เข้ากับเรื่อง ไม่ใช่ใส่ทุกฉาก
- ห้ามคำกว้างแบบที่ AI ชอบใช้ ("น่าทึ่งมาก" "ในยุคสมัยที่เปลี่ยนแปลง" "ความรักที่ยิ่งใหญ่" "หัวใจพองโต" "ช่วงเวลาอันล้ำค่า")
  เปลี่ยนเป็นภาพ เสียง สัมผัส ที่เห็นได้จริงแทน
- ตัวละครหลักต้องมีสิ่งที่อยากได้ แต่ติดอะไรบางอย่าง มีช่วงลังเล และมีจุดที่ใจเปลี่ยน เล่าความคิดและความลังเลในใจ
  มากกว่าเล่าแค่ลำดับเหตุการณ์ว่าเกิดอะไรขึ้นบ้าง
- อ่านออกเสียงได้ลื่นเหมือนคนเล่าให้เพื่อนฟังจริงๆ ประโยคไหนแข็งหรือเหมือนหุ่นยนต์ให้เปลี่ยนเป็นภาษาพูดที่คนไทยใช้คุยกัน
- ถ้าดัดแปลงจากนิทาน/วรรณกรรมหมดลิขสิทธิ์ (เช่น Aozora Bunko ของญี่ปุ่น หรือ Project Gutenberg) ห้ามใช้ศัพท์เฉพาะของต้นฉบับ
  ที่คนไทยฟังแล้วไม่รู้จัก (เช่น "เทนงุ" "คัปปะ" "โอนิ" ชื่อเทศกาล/ของใช้ญี่ปุ่น) ให้เรียกด้วยคำง่ายๆ ที่เห็นภาพ
  ("ปีศาจภูเขาจมูกยาว") หรือถ้าจำเป็นต้องใช้ชื่อ ให้อธิบายสั้นๆ ทันทีครั้งแรกที่พูดถึง
"""
# น้ำเสียงคนเล่า (ผู้ใช้ 2026-12-03): บอกให้ชัดว่าคนเล่าเป็นใคร + ตัวอย่างการเล่าที่ผู้ใช้ชอบ (ไฟล์ ผู้ใช้เติมเอง อ่านใหม่ทุกครั้ง)
NARRATOR_VOICE = """- จังหวะการเล่า: พูดช้า เว้นจังหวะก่อนประโยคสำคัญ ประโยคสั้นลงตอนใกล้พีค เหมือนคนกำลังนึกย้อนเรื่องที่ลืมไม่ลง
"""
VOICE_SAMPLES = nongmor.ROOT / "ตัวอย่างการเล่า.txt"


def voice_samples():
    """ตัวอย่างงานเขียน/บทพูดของผู้ใช้ 2-3 ย่อหน้า ให้ AI จับจังหวะประโยคและคำศัพท์ (บรรทัดขึ้นต้น # = คำอธิบาย ไม่ส่ง)"""
    if not VOICE_SAMPLES.is_file():
        return ""
    text = "\n".join(l for l in VOICE_SAMPLES.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")).strip()
    return f"- ตัวอย่างการเล่าที่เจ้าของช่องชอบ (เลียนจังหวะประโยคและคำศัพท์ ห้ามลอกเนื้อหา):\n{text[:3000]}\n" if text else ""
OUTLINE_MARK = "[โครงเรื่องที่อ่านแล้ว · เล่าตามนี้]"
# ต้นเรื่อง (ผู้ใช้ 2026-12-03: "เริ่มเล่าแบบไม่มีที่มาที่ไป คนปัดผ่านหมด" เรื่องพวงมาลัยเปิดด้วย "ทุกเช้าหน้าโรงพยาบาล..." คำถามโผล่ประโยคที่สี่)
HOOK_OPEN = """ต้นเรื่อง (สามวินาทีแรกตัดสินว่าคนดูจะหยุดดูหรือปัดผ่าน):
- ประโยคแรกยกช่วงที่ลุ้นหรือแปลกที่สุดของเรื่องมาก่อน (ภาพหรือบทพูดตอนใกล้พีคที่ยังไม่เฉลย) แล้วค่อย "ย้อนกลับไป..." เล่าตั้งแต่ต้น
  หรือเปิดด้วยบทพูดสั้นๆ ของตัวละครที่ชวนสงสัย / ภาพที่ขัดกันแปลกๆ / สิ่งสำคัญที่กำลังจะเสียไป
- ห้ามเปิดด้วยการปูเวลา สถานที่ หรือแนะนำตัวละคร ("ทุกเช้า..." "กาลครั้งหนึ่ง" "วันหนึ่ง" "มี...คนหนึ่ง" "ในหมู่บ้านเล็กๆ" "วันนี้จะเล่าเรื่อง")
- ภายในสองประโยคแรกคนดูต้องรู้ว่ากำลังรอคำตอบอะไร แล้วเก็บคำตอบไว้จนถึงจุดหักมุม
- ประโยคแรกสั้น ไม่เกินสี่สิบตัวอักษร ภาพฉากแรกเป็นภาพของช่วงนั้นที่ดูแล้วอยากรู้ต่อ
- ช่วงที่ยกมาเปิดต้องเกิดขึ้นจริงในเรื่องภายหลัง และเล่าเต็มๆ เมื่อถึงตอนนั้น ห้ามสัญญาไว้ตอนต้นแล้วไม่เล่า
"""
# ผู้ใช้ 2026-12-05 (เรื่องลุงซื้อนม): "เนื้อมันน้อย อธิบายไม่ชัดเจน บรรยายข้ามเนื้อหาส่วนสำคัญ เหมือนเล่าไม่สุดทาง"
# บทเดิมยัดเหตุการณ์ 18 ช่วงจนทุกช่วงเป็นสรุปรวบ ฉากเปิด "เกือบโทรแจ้งตำรวจ" ไม่เคยเกิด ลุงป่วยแล้วหายไปจากเรื่อง
FULL_STORY = """เล่าให้สุดทาง (คนดูต้องเข้าใจครบ ไม่รู้สึกว่าเล่าข้าม):
- เลือกเหตุการณ์หลักน้อยลง (ราวสี่ถึงหกช่วงทั้งเรื่อง) แล้วใช้หลายฉากเล่าแต่ละช่วงให้เห็นภาพครบ: ใครทำอะไร ที่ไหน พูดว่าอะไร ตัวเอกคิดและรู้สึกอะไร ห้ามสรุปรวบเป็นประโยคเดียว
- จุดพลิก การเฉลย และช่วงพีค ใช้อย่างน้อยสองฉากต่อกัน เล่าทีละจังหวะช้าๆ
- ฉากต้องต่อกันได้: ตัวละครโผล่มาต้องบอกว่ามาอยู่ตรงนั้นได้ยังไง ตัวเอกรู้หรือเห็นเรื่องนั้นได้ยังไง เหตุผลที่ตัวละครทำแบบนั้นต้องชัด
- ทุกปมที่เปิดต้องปิดก่อนจบ: สิ่งที่ประโยคแรกสัญญาไว้ และตัวละครสำคัญทุกคน (ป่วย หายไป ค้างหนี้ ทะเลาะกัน) ต้องบอกว่าลงเอยอย่างไร
- ก่อนตอบ ไล่อ่านบทเองอีกรอบ หาปมที่ค้างหรือฉากที่กระโดดข้าม แล้วแก้ให้เรียบร้อย
"""
WEAK_OPEN = re.compile(r"^(ทุก(เช้า|วัน|เย็น|คืน|ปี)|กาลครั้งหนึ่ง|วันหนึ่ง|ณ |ใน(หมู่บ้าน|ซอย|เมือง|ชุมชน|ตลาด|โรงเรียน)|มี\S{0,40}คนหนึ่ง|สวัสดี|วันนี้(จะ|น้องหมอ)|เรื่องนี้)")


def weak_opening(plan):
    """ประโยคแรกปูเวลา/สถานที่/แนะนำตัว หรือยาวเยิ่นเย้อ = คนปัดผ่าน (ตรวจด้วยโค้ด)"""
    first = plan["scenes"][0]["lines"][0]
    return bool(WEAK_OPEN.match(first)) or len(first) > 70


def fix_opening(prompt, plan, ai, log):
    """ต้นเรื่องไม่ดึงคน = ขอเขียนใหม่ 1 รอบ (ได้บทใช้ไม่ได้ = ใช้บทเดิม ไม่ทำให้งานล้ม)"""
    if not weak_opening(plan):
        return plan
    first = plan["scenes"][0]["lines"][0]
    log(f"ต้นเรื่องยังไม่ดึงคนดู ({first[:40]}) · ขอให้เขียนต้นเรื่องใหม่")
    try:
        return clean_plan(ask_ai(prompt + f"\n\nสำคัญ: รอบก่อนเปิดเรื่องว่า \"{first}\" ซึ่งปูเรื่องเฉยๆ คนดูปัดผ่าน "
                                 "เขียนบทเดิมใหม่ทั้งเรื่องโดยเปลี่ยนต้นเรื่องตามกฎต้นเรื่องข้างบน เนื้อเรื่องและตอนจบคงเดิม", ai, web=False, log=log,
                                 model=STORY_MODEL, effort=STORY_EFFORT))
    except Exception as e:
        log(f"เขียนต้นเรื่องใหม่ไม่สำเร็จ ({str(e)[:120]}) · ใช้บทเดิม")
        return plan


OUTLINE_PROMPT = """คุณคือนักเขียนบทละครสั้นและโฆษณาเรียกน้ำตาของไทย ช่วยคิดโครงเรื่องสำหรับคลิปยาวราว {minutes} นาที
ให้ผู้ใช้อ่านและแก้ก่อนสร้างคลิป
สิ่งที่ผู้ใช้อยากได้ (ขยายความต่อจากนี้ เคารพทุกอย่างที่ผู้ใช้เขียน ไม่เปลี่ยนแนว):
{idea}
- เรื่องแต่งใหม่ ห้ามซ้ำหรือคล้ายเรื่องที่ช่องเคยทำแล้ว ทั้งตัวละครหลัก ความสัมพันธ์ ปม และสิ่งของสำคัญ: {used}
""" + NARRATOR_RULE + HEART_RULES + HOOK_OPEN + FULL_STORY + """{voice}- เพลงพื้นหลังเป็นเปียโนเบาๆ เพลงเดียวทั้งเรื่องอยู่แล้ว ไม่ต้องเขียนเรื่องเพลงหรือเสียงประกอบ
เขียนเป็นภาษาไทยอ่านง่าย ตามหัวข้อนี้:
ชื่อเรื่อง:
ผู้เล่า (ตัวเอกคนไหน เพศ วัย):
ประโยคแรกของคลิปที่ทำให้คนหยุดปัด (ตามกฎต้นเรื่อง):
แก่นเรื่อง (คนดูควรรู้สึกอะไรตอนจบ):
ตัวละคร (ชื่อ อายุ นิสัย สิ่งที่อยากได้ สิ่งที่กลัว ของ/ท่าทางประจำตัว):
เรื่องย่อทีละช่วง (เปิดเรื่อง / ทำความรู้จัก / ปม / เข้าใจผิด / หักมุม / จุดพีค / ปิดเรื่อง) แต่ละช่วงบอกว่าเกิดอะไรขึ้น และคนดูรู้สึกอะไร:
รายละเอียดที่ปูไว้แล้วกลับมาตอนพีค:
ประโยคหรือภาพที่ทำให้คนดูน้ำตาซึม:
ข้อคิดปิดท้าย (หนึ่งประโยค):
ตอบเป็น JSON อย่างเดียว: {{"title": "ชื่อเรื่อง", "outline": "โครงเรื่องทั้งหมดตามหัวข้อข้างบน ขึ้นบรรทัดใหม่ด้วย \\n"}}"""


def similar_title(title, used):
    """ชื่อเรื่องที่ซ้ำ/คล้ายเรื่องที่เคยทำ (AI ชอบหยิบชื่อจากรายการ "ห้ามซ้ำ" มาใช้ตรงๆ เมื่อแนวที่ผู้ใช้ขอใกล้เรื่องเดิม)"""
    import difflib
    norm = lambda s: re.sub(r"[\s\W_]+", "", s)
    t = norm(title)
    for old in used:
        o = norm(old)
        if len(o) >= 8 and (t == o or o in t or t in o or difflib.SequenceMatcher(None, t, o).ratio() >= 0.6):
            return old
    return ""


CHECK_PROMPT = """ตรวจบทพากย์เรื่องเล่านี้แบบคนดูทั่วไปที่ฟังครั้งเดียว (ผู้เล่าคือตัวเอก) หาเฉพาะปัญหาเหล่านี้:
- ปมที่เปิดแล้วไม่ปิด เช่น ตัวละครป่วย หายไป หรือค้างหนี้ แล้วไม่บอกว่าลงเอยอย่างไร
- สิ่งที่ประโยคแรกสัญญาไว้แต่ไม่เคยเกิดในเรื่อง
- ฉากที่กระโดดข้าม: ตัวละครโผล่มาโดยไม่บอกที่มา ตัวเอกรู้เรื่องโดยไม่บอกว่ารู้ได้ยังไง เหตุผลของตัวละครไม่ชัด
ถ้าไม่มีปัญหา ตอบ {{"problems": [], "fixes": []}}
ถ้ามี แก้ด้วยการเขียนบทพากย์ของฉากนั้นใหม่ทั้งฉาก (เพิ่มได้ไม่เกินสองประโยคต่อฉาก ใช้น้ำเสียงและหางเสียงเดิม ห้ามเปลี่ยนตอนจบ)
ตอบ JSON เท่านั้น: {{"problems": ["ปัญหาสั้นๆ"], "fixes": [{{"scene": เลขฉาก, "lines": ["ประโยค", "..."]}}]}}

บทพากย์ (เลขฉาก: ประโยค):
{script}
"""


def check_story(plan, ai, log):
    """ตรวจง่ายๆ อีกรอบด้วยระดับความคิดต่ำ (ผู้ใช้ 2026-12-05) แก้เฉพาะบทพากย์ฉากที่มีปัญหา ภาพ/เพลงของฉากคงเดิม
    พังหรือได้คำตอบใช้ไม่ได้ = ใช้บทเดิม (ไม่ทำให้งานล้ม)"""
    script = "\n".join(f"{i}: {' '.join(s['lines'])}" for i, s in enumerate(plan["scenes"]))
    log("ตรวจบทอีกรอบ หาปมค้าง/ฉากที่เล่าข้าม...")
    try:
        got = ask_ai(CHECK_PROMPT.format(script=script), ai, web=False, log=log, model=STORY_MODEL, effort=CHECK_EFFORT)
        scenes = [dict(s) for s in plan["scenes"]]
        for f in got.get("fixes") or []:
            i, lines = f.get("scene"), [str(x).strip() for x in f.get("lines") or [] if str(x).strip()]
            if isinstance(i, int) and 0 <= i < len(scenes) and lines:
                scenes[i]["lines"] = lines
        fixed = clean_plan({**plan, "scenes": scenes})
    except Exception as e:
        log(f"ตรวจบทไม่สำเร็จ ({str(e)[:120]}) · ใช้บทเดิม")
        return plan
    problems = [str(p) for p in got.get("problems") or []]
    log("ตรวจบทแล้วไม่พบปัญหา" if not problems else "แก้บท: " + " · ".join(problems)[:300])
    return fixed


def avoid_repeat(prompt, title, idea, used, ai, log, model=None, effort=None):
    """ได้เรื่องซ้ำของเดิม = ขอแต่งใหม่ 1 รอบ (ยกเว้นผู้ใช้พิมพ์ชื่อเรื่องเดิมเองเพราะอยากทำซ้ำ) คืนผลใหม่ หรือ None ถ้าไม่ซ้ำ"""
    old = similar_title(title, used)
    if not old or similar_title(old, [idea or ""]) or old in (idea or ""):
        return None
    log(f"เรื่องที่ได้ซ้ำกับที่เคยทำ ({old[:50]}) · ขอให้แต่งเรื่องใหม่")
    return ask_ai(prompt + f"\n\nสำคัญ: รอบก่อนได้เรื่อง \"{old}\" ซึ่งช่องทำไปแล้ว ห้ามใช้เรื่องนี้หรือเรื่องคล้ายกัน "
                  "แต่งเรื่องใหม่ทั้งหมด ตัวละคร ความสัมพันธ์ สถานที่ ปม และสิ่งของสำคัญต้องต่างไป แต่ยังตรงแนวที่ผู้ใช้ขอ", ai, web=False, log=log,
                  model=model, effort=effort)


def draft_outline(idea, seconds=0, ai="auto", log=print):
    """ปุ่ม "คิดโครงเรื่องให้อ่านก่อน": ขยายแนวของผู้ใช้เป็นโครงเรื่องพร้อมอารมณ์แต่ละช่วง ผู้ใช้แก้แล้วค่อยกดสร้างคลิป"""
    idea = (idea or "").replace(OUTLINE_MARK, "").strip()
    used_list = nongmor.history_titles()[-40:]
    prompt = OUTLINE_PROMPT.format(minutes=round((seconds or AUTO_SECONDS) / 60), idea=idea or "ไม่ได้ให้มา คิดเรื่องซึ้งกินใจใหม่เอง",
                                   used=", ".join(used_list) or "-", voice=NARRATOR_VOICE + voice_samples())
    got = ask_ai(prompt, ai, web=False, log=log, model=STORY_MODEL, effort=STORY_EFFORT)
    got = avoid_repeat(prompt, str(got.get("title") or ""), idea, used_list, ai, log, model=STORY_MODEL, effort=STORY_EFFORT) or got
    outline = str(got.get("outline") or "").strip()
    if not outline:
        raise RuntimeError("AI ยังคิดโครงเรื่องไม่สำเร็จ ลองกดใหม่อีกครั้ง")
    note = f"\n\nแนวที่ผู้ใช้ขอ: {idea}" if idea else ""
    return f"{OUTLINE_MARK}\n{outline}{note}"


def hunt_drama(idea, used, ai, log):
    """หาเรื่อง/โฆษณาซึ้งที่ไวรัลจริง คืน (แนวเรื่อง, สรุปว่าทำไมคนอิน, ลิงก์ที่มา) ค้นไม่เจอ = แต่งจากแนวอย่างเดียว (ไม่ล้ม)"""
    genre = DRAMA_GENRES[random.choice(list(DRAMA_GENRES))]
    log(f"ค้นหาเรื่องซึ้งที่ไวรัล: {genre.split(' ', 1)[0]}...")
    try:
        items = ask_ai(DRAMA_HUNT_PROMPT.format(genre=genre, idea=idea or "-", used=used), ai, web=True, log=log).get("items") or []
    except Exception as e:
        log(f"ค้นเรื่องไวรัลไม่สำเร็จ ({str(e)[:120]}) · แต่งจากแนวเรื่องอย่างเดียว")
        items = []
    items = [i for i in items if str(i.get("why") or "").strip()][:4]
    if items:
        log("เรื่องไวรัลที่ใช้ดูแนว: " + " · ".join(str(i.get("title") or "")[:40] for i in items))
    material = "\n".join(f"- {i.get('title', '')}: {i['why']}" for i in items) or "-"
    if idea:
        material = f"ผู้ใช้อยากได้: {idea}\n{material}"
    return genre, material, [str(i["source"]) for i in items if str(i.get("source") or "").startswith("http")]


def clean_plan(plan):
    """ตรวจ/เกลาบทจาก AI (โค้ดล้วน ไม่ใช้เครดิต) คืน plan ที่ใช้ทำคลิปได้ หรือโยน RuntimeError"""
    title = no_emoji(str(plan.get("title") or "")).strip()
    chars, ids = [], {"nongmor"}
    for c in plan.get("characters") or []:
        cid = re.sub(r"[^a-z0-9]", "", str(c.get("id", "")).lower())[:20]
        if cid and cid not in ids and str(c.get("look", "")).strip():
            ids.add(cid)
            chars.append({"id": cid, "name": str(c.get("name") or cid), "look": str(c["look"]).strip()})
    scenes = []
    for s in plan.get("scenes") or []:
        lines = [no_emoji(str(x)).strip() for x in s.get("lines") or [] if str(x).strip()]
        if not lines or not str(s.get("image") or s.get("picture") or "").strip():
            continue
        cast = [x for x in (re.sub(r"[^a-z0-9]", "", str(x).lower()) for x in s.get("cast") or []) if x in ids]
        mood = OLD_MOODS.get(s.get("mood"), s.get("mood"))
        mood = mood if mood in MOODS else (scenes[-1]["mood"] if scenes else "everyday")
        scenes.append({"picture": str(s.get("image") or s.get("picture")).strip(), "cast": cast, "mood": mood,
                       "fx": s.get("fx") if s.get("fx") in FX else "", "lines": lines, "music": str(s.get("music") or "").strip()[:80],
                       "punch": s.get("punch") if s.get("punch") in PUNCH_FX else ""})
    if not title or len(scenes) < 4:
        raise RuntimeError(f"บทจาก AI ใช้ไม่ได้ (ชื่อ: {title or '-'} · {len(scenes)} ฉาก)")
    if not nongmor.OUTRO.search(" ".join(scenes[-1]["lines"])):  # ทุกคลิปต้องขอค่าอาหารแมว (ผู้ใช้สั่ง)
        end = "ครับ" if plan.get("narrator_gender") == "male" else "คะ"
        scenes[-1]["lines"].append(f"ถ้าชอบเรื่องนี้ ฝากกดไลก์กดติดตามด้วยนะ{end} เป็นค่าอาหารแมวของเจ้าของช่องด้วย")
    tags = plan.get("hashtags") or []
    return {**plan, "title": title, "characters": chars, "scenes": scenes, "segments": scenes,
            "hashtags": tags.split() if isinstance(tags, str) else [str(t) for t in tags]}


def punch_up(plan, ai, log, limit=10**6):
    """บรรณาธิการตลกเกลามุกที่แป้ก พังหรือได้บทที่ใช้ไม่ได้/ยาวเกิน limit ตัวอักษร = ใช้บทเดิม (ไม่ทำให้งานล้ม)
    (ครั้งแรกบรรณาธิการยืดบท 45 วิ เป็นฉากละ 3-4 ประโยค)"""
    draft = {k: plan.get(k, "") for k in ("title", "description", "hashtags", "characters")}
    draft["scenes"] = [{"image": s["picture"], "cast": s["cast"], "mood": s["mood"], "fx": s["fx"], "punch": s["punch"],
                        "lines": s["lines"]} for s in plan["scenes"]]
    log("บรรณาธิการตลกให้คะแนนและเกลามุก...")
    try:
        got = ask_ai(PUNCHUP_PROMPT.format(plan=json.dumps(draft, ensure_ascii=False), limit=limit), ai, web=False, log=log)
        scores = [float(x) for x in got.get("scores") or [] if str(x).replace(".", "", 1).isdigit()]
        better = clean_plan({**draft, **{k: got[k] for k in ("title", "description", "hashtags", "scenes") if got.get(k)},
                             "characters": draft["characters"]})
    except Exception as e:
        log(f"เกลามุกไม่สำเร็จ ({str(e)[:120]}) · ใช้บทเดิม")
        return plan
    size = sum(len(l) for s in better["scenes"] for l in s["lines"])
    if size > limit * 1.15:
        log(f"บทที่เกลาแล้วยาวเกิน ({size} ตัวอักษร เกิน {limit}) · ใช้บทเดิม")
        return plan
    if scores:
        log(f"คะแนนความฮาเดิมเฉลี่ย {sum(scores) / len(scores):.1f}/10 · เขียนใหม่ {sum(s < 7 for s in scores)} ฉาก")
    return {**plan, **better, "scores": scores}


def past_cast(n=30):
    """ชื่อตัวละครจากคลิปก่อนๆ (บทที่เก็บใน final/.longstory) ไว้บอก AI ให้เลี่ยง (คลิปตู้เย็นกับคลิปถุงเท้าได้ถุงเท้าข้างซ้ายซ้ำ)"""
    names = []
    for f in sorted(STEMS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            names += [c.get("name") or c.get("id") for c in json.loads(f.read_text(encoding="utf-8")).get("characters") or []]
        except (OSError, ValueError):
            continue
    return ", ".join(dict.fromkeys(n for n in names if n))[:600] or "-"


def write_plan(work, idea, seconds, ai, log, style="stick", kind="story"):
    path = work / "plan.json"
    if path.is_file():  # งานค้างจากรอบก่อน ใช้บทเดิม ไม่เสียเครดิตเขียนบท/เสียงซ้ำ
        log("พบบทเดิมของงานนี้ ทำต่อจากเดิม")
        return json.loads(path.read_text(encoding="utf-8"))
    used_list = nongmor.history_titles()[-40:]
    used = ", ".join(used_list) or "-"
    user_idea = idea
    outline = OUTLINE_MARK in (idea or "")  # ผู้ใช้อ่าน/แก้โครงเรื่องแล้ว: เล่าตามนั้น ไม่ไปค้นแนวใหม่ทับ
    brain, drama = kind == "brainrot", kind == "drama" and not outline
    fmt, sources, genre = "", [], ""
    if brain:  # มุกจริงจากเน็ตเป็นวัตถุดิบ (แทนให้ AI แต่งเอง)
        fmt, idea, sources = hunt_jokes(idea, used, ai, log)
    if drama:  # ดูแนวจากเรื่องซึ้งที่ไวรัลจริง แล้วแต่งใหม่
        genre, idea, sources = hunt_drama(idea, used, ai, log)
    if outline:
        idea = (idea.replace(OUTLINE_MARK, "").strip() + "\n- เล่าตามโครงเรื่องนี้ครบทุกช่วง ห้ามเปลี่ยนตัวละคร ปม หักมุม หรือตอนจบ "
                "ใช้รายละเอียดและประโยคเด็ดในโครงเรื่องจริงๆ")
    prompt = (BRAIN_PROMPT if brain else DRAMA_PROMPT if drama else PLAN_PROMPT).format(
        look={"stick": "สติ๊กแมน", "live": "สติ๊กแมน", "cartoon": "ลายเส้นนิทาน"}.get(style, STYLES[style][0]), genre=genre,
        moods=", ".join(f"{k} ({v[0]})" for k, v in MOODS.items()),
        seconds=seconds, chars=seconds * CHARS_PER_SEC, idea=idea or "ไม่ได้ให้มา คิดเรื่องใหม่เอง", used=used,
        scenes=max(5 if brain else 6, round(seconds / (BRAIN_SCENE_SECONDS if brain else SCENE_SECONDS))),
        outro=random_outro(), flavor=JOKE_FORMATS[fmt][2] if brain else "", cast=past_cast())
    log("เขียนบทจากมุกที่หามา..." if brain else "เขียนบทเรื่องซึ้ง..." if drama else "เขียนบทเรื่องยาว...")
    if not brain:
        prompt += "\n" + NARRATOR_RULE + HEART_RULES + HOOK_OPEN + FULL_STORY + NARRATOR_VOICE + MUSIC_CUE + voice_samples()
    model, effort = (None, None) if brain else (STORY_MODEL, STORY_EFFORT)  # ถอดสมองสั้นใช้ haiku ต่อ
    got = ask_ai(prompt, ai, web=False, log=log, model=model, effort=effort)
    if not outline:
        got = avoid_repeat(prompt, str(got.get("title") or ""), user_idea, used_list, ai, log, model=model, effort=effort) or got
    plan = clean_plan(got)
    if not brain:
        plan = check_story(fix_opening(prompt, plan, ai, log), ai, log)
    if not brain:  # น้องหมอเป็นแค่คนเล่า: ไม่ส่งรูปน้องหมอให้คนวาด (คำสั่งวาดก็สั่งไม่ให้วาดน้องหมอ)
        for s in plan["scenes"]:
            s["cast"] = [c for c in s["cast"] if c != "nongmor"]
    # ไม่ส่งให้บรรณาธิการตลกเขียนทับ: มุกจริงฮากว่ามุกที่ AI แต่งใหม่ (punch_up เก็บไว้เผื่อใช้กับบทที่ AI แต่งเอง)
    plan.update(vertical=brain, sources=sources, joke_format=JOKE_FORMATS[fmt][0] if brain else "",  # ถอดสมอง = แนวตั้ง 9:16
                drama_genre=genre)
    save_json(path, plan)
    return plan


def small_ref(src, dst, width=640):
    """ภาพอ้างอิงที่แนบให้ Codex ต้องเล็ก (ไฟล์ใหญ่ทำให้ Codex เชื่อมต่อหลุดแล้วค้าง)"""
    run([FFMPEG, "-y", "-v", "error", "-i", str(src), "-vf", f"scale={width}:-1", "-q:v", "4", str(dst)])
    return dst


def _kill(proc):
    if os.name == "nt":  # codex.exe เปิดโปรเซสลูกต่อ ต้องปิดทั้งต้นไม้
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.kill()


def drawn(path):
    """รูปที่วาดเสร็จจริง: ไฟล์ที่ Codex เพิ่งสร้าง/ยังเขียนไม่จบ (0 ไบต์ หรือ PNG ขาดท้าย) ไม่นับ
    (2026-12-03 นับไฟล์เปล่าว่าเสร็จ แล้วปิด Codex ระหว่างบันทึก ได้ char-vendor.png 0 ไบต์ ffmpeg พังทั้งงาน)"""
    from PIL import Image
    try:
        with Image.open(path) as im:
            im.load()
        return True
    except Exception:
        return False


def codex_batches(folder, jobs, refs, intro, log, workers=WORKERS, timeout=DRAW_TIMEOUT):
    """jobs = [(ชื่อไฟล์, คำอธิบายภาพ)] แบ่งให้ Codex หลายตัววาดพร้อมกัน คืนชื่อไฟล์ที่ยังไม่ได้"""
    todo = [j for j in jobs if not drawn(folder / j[0])]
    for n, _ in todo:  # ไฟล์เสียค้างจากรอบก่อน: ลบก่อน (Codex ไม่ยอมเขียนทับไฟล์ที่มีอยู่)
        (folder / n).unlink(missing_ok=True)
    if not todo:
        return []
    groups = [todo[k::workers] for k in range(min(workers, len(todo)))]
    procs = []
    for k, group in enumerate(groups):
        names = ", ".join(n for n, _ in group)
        prompt = (f"Use your image generation tool to draw {len(group)} image(s) and save them in the current directory as: {names}. "
                  "Draw and save them one after another. Do not write any other files.\n" + intro + "\nImages:\n"
                  + "\n".join(f"- {n}: {d}" for n, d in group))
        cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "workspace-write", "-C", str(folder), *DRAW_MODEL]
        for r in refs:
            cmd += ["-i", r.name]
        logf = (folder / f"codex-{k}.log").open("w", encoding="utf-8", errors="replace")
        procs.append((subprocess.Popen(cmd + ["--", prompt], cwd=folder, stdin=subprocess.DEVNULL, stdout=logf,
                                       stderr=subprocess.STDOUT), logf))
    end = time.monotonic() + timeout
    total, last = len(todo), -1
    while any(p.poll() is None for p, _ in procs) and time.monotonic() < end:
        done = sum(drawn(folder / n) for n, _ in todo)
        if done != last:
            log(f"Codex วาดแล้ว {done}/{total} ภาพ")
            last = done
        if done == total:
            break
        time.sleep(5)
    for p, f in procs:
        if p.poll() is None:
            _kill(p)
        f.close()
    missing = [n for n, _ in todo if not drawn(folder / n)]
    if missing:  # โควตา Codex หมด: บอกตรงๆ ว่าลองใหม่ได้เมื่อไหร่ (งานค้างทำต่อได้ ไม่เสียบท/เสียงซ้ำ)
        for k in range(len(procs)):
            m = re.search(r"usage limit.*?try again at ([^.\n]+)", (folder / f"codex-{k}.log").read_text(encoding="utf-8", errors="replace"))
            if m:
                raise RuntimeError(f"โควตา Codex หมด วาดภาพไม่ได้ · ลองกดใหม่ได้ตอน {m.group(1).strip()} (งานนี้จะทำต่อจากเดิม)")
    return missing


def draw(work, plan, log, progress, style="stick", ai="auto"):
    """ภาพทุกฉากวาดด้วย Codex เท่านั้น (ผู้ใช้ 2026-11-09: ภาพที่ Claude วาดเป็น SVG "กาก" ห้ามใช้) โควตาหมด = หยุดแล้วบอกเวลาลองใหม่"""
    codex_draw(work, plan, log, progress, style)


def codex_draw(work, plan, log, progress, style="stick"):
    """รูปหลักตัวละคร แล้วภาพทุกฉาก (ภาพที่วาดแล้วไม่วาดซ้ำ) style = stick | cartoon"""
    title, img = plan["title"], work / "img"
    _, style_ref, STYLE = STYLES[style]
    if plan.get("vertical"):
        STYLE = STYLE.replace("Landscape 16:9", VERTICAL)
    img.mkdir(exist_ok=True)
    shutil.copy(NONGMOR_REF, img / "nongmor-girl.jpg")
    shutil.copy(style_ref, img / "style-ref.jpg")
    # เรื่องยาว/ซึ้ง (ผู้ใช้ 2026-12-03): น้องหมอเป็นแค่คนเล่า ไม่อยู่ในภาพ · ถอดสมอง (แนวตั้ง) น้องหมอยังอยู่ในภาพได้
    narrator_only = not plan.get("vertical")
    look_rule = NARRATOR_OFF if narrator_only else NONGMOR_LOOK
    base = ([] if narrator_only else [img / "nongmor-girl.jpg"]) + [img / "style-ref.jpg"]
    looks = "\n".join(f"- {c['id']} = {c['look']}" for c in plan["characters"])
    report(progress, title, 8, f"วาดรูปหลักตัวละคร {len(plan['characters'])} ตัว")
    jobs = [(f"char-{c['id']}.png", f"Character reference sheet of {c['id']}: {c['look']}. Full body, standing, friendly neutral pose, "
             "centered, plain white background, nothing else.") for c in plan["characters"]]
    missing = codex_batches(img, jobs, base, STYLE + "\n" + look_rule, log)
    if missing:
        missing = codex_batches(img, jobs, base, STYLE + "\n" + look_rule, log)
    refs = list(base)
    for c in plan["characters"]:
        if drawn(img / f"char-{c['id']}.png"):
            refs.append(small_ref(img / f"char-{c['id']}.png", img / f"ref-{c['id']}.jpg", 480))
    if missing:
        log(f"วาดรูปหลักไม่ครบ ({', '.join(missing)}) · ฉากที่มีตัวละครนั้นจะอิงจากคำบรรยายแทน")
    intro = (STYLE + "\nCharacters - keep each one EXACTLY like its attached reference image (file ref-<id>.jpg) in every image:\n"
             + look_rule + "\n" + looks + "\nOnly the characters named in each image description may appear.")
    jobs = [(f"{i:02d}.png", s["picture"]) for i, s in enumerate(plan["scenes"], 1)]
    report(progress, title, 15, f"วาดภาพ {len(jobs)} ฉาก (Codex {WORKERS} ตัวพร้อมกัน)")
    missing = codex_batches(img, jobs, refs, intro, log)
    if missing:  # รอบสองเฉพาะภาพที่ขาด (มักเป็นการเชื่อมต่อหลุด)
        log(f"ภาพยังขาด {len(missing)} ภาพ · ลองวาดใหม่อีกรอบ")
        missing = codex_batches(img, jobs, refs, intro, log)
    if len(missing) > len(jobs) // 2:
        raise RuntimeError(f"Codex วาดภาพไม่สำเร็จ {len(missing)}/{len(jobs)} ภาพ (ดู out/{work.name}/img/codex-*.log)")
    if missing:
        log(f"ภาพที่วาดไม่ได้ {', '.join(missing)} · ใช้ภาพฉากก่อนหน้าแทน")


# เสียงตัวเอก (เพศ, วัย) -> เสียง ElevenLabs · หญิง = "Mind" เสียงคนไทยจริงจากคลัง ElevenLabs (ผู้ใช้เลือก 2026-12-03
# จาก previews/narrator-library-20261203/ หลังเสียงที่ออกแบบใหม่ "ทุ้ม ดัง แตก") · ชาย = "Thanid" จากคลังเดียวกัน (2026-12-05)
FEMALE_VOICE = "gbZNaSxK771GgOTJIKRB"
MALE_VOICE = "3SQTl9c6zS9vh1r8maCI"


def narrator_voice(plan):
    """ถอดสมอง/บทเก่าที่ไม่มีผู้เล่า = เสียงน้องหมอ · เรื่องยาว/ซึ้ง = เสียงตามเพศและวัยของตัวเอก"""
    if plan.get("vertical"):
        return nongmor.VOICE_ID
    return {"female": FEMALE_VOICE, "male": MALE_VOICE}.get(plan.get("narrator_gender"), nongmor.VOICE_ID)


def voices(work, plan, log, progress):
    (work / "voice").mkdir(exist_ok=True)
    voice = narrator_voice(plan)
    flat = [(i, line) for i, s in enumerate(plan["scenes"]) for line in s["lines"]]
    settings = HYPE_VOICE if plan.get("vertical") else None
    for k, (i, line) in enumerate(flat):
        spoken = nongmor.tts_text(line) + ("|hype" if settings else "") + ("" if voice == nongmor.VOICE_ID else "|" + voice)  # ค่า/เสียงต่างกัน = ไฟล์คนละไฟล์
        path = work / "voice" / f"{hashlib.sha1(spoken.encode()).hexdigest()[:10]}.mp3"
        if not path.is_file():
            nongmor.speak(line, path, settings, prev=flat[k - 1][1] if k else "", nxt=flat[k + 1][1] if k + 1 < len(flat) else "", voice=voice)
        plan["scenes"][i].setdefault("voices", []).append(path.name)
        report(progress, plan["title"], 55 + int(15 * (k + 1) / len(flat)), f"พากย์เสียง {k + 1}/{len(flat)} ประโยค")


def pieces():
    """ชื่อเพลง -> ชื่อไฟล์บน incompetech (บางเพลงชื่อไฟล์ไม่ตรงชื่อเพลง เช่น SCP-x7x.mp3)"""
    cache = MUSIC / "pieces.json"
    if not cache.is_file():
        MUSIC.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(urllib.request.urlopen(urllib.request.Request(PIECES, headers={"User-Agent": USER_AGENT}), timeout=60).read())
    return {p["title"]: p["filename"] for p in json.loads(cache.read_text(encoding="utf-8"))}


def track(title):
    """โหลดเพลงครั้งแรกแล้วเก็บไว้ คืน (ไฟล์, dB ที่ต้องปรับให้ดังเท่ากับ MUSIC_LEVEL)"""
    MUSIC.mkdir(parents=True, exist_ok=True)
    path = MUSIC / (re.sub(r'[\\/:*?"<>|]', "", title) + ".m4a")
    if not path.is_file():
        raw = path.with_suffix(".mp3")
        url = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + urllib.parse.quote(pieces()[title])
        raw.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=120).read())
        run([FFMPEG, "-y", "-v", "error", "-i", str(raw), "-vn", "-t", "300", "-ac", "2", "-ar", "44100", "-b:a", "160k", str(path)])
        raw.unlink()
    levels_file = MUSIC / "levels.json"
    levels = json.loads(levels_file.read_text(encoding="utf-8")) if levels_file.is_file() else {}
    if title not in levels:
        r = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        levels[title] = float(re.search(r"mean_volume: (-?[\d.]+)", r.stderr).group(1))
        save_json(levels_file, levels)
    return path, MUSIC_LEVEL - levels[title]


def acts(scenes, starts, total, seed=0):
    """ฉากติดกันที่อารมณ์เดียวกัน = เพลงเดียวกัน ช่วงสั้นกว่า MIN_ACT รวมกับช่วงก่อนหน้า (ช่วงแรกรวมกับช่วงถัดไป)
    อารมณ์เดียวกันหลายช่วงใช้เพลงคนละเพลงวนไป seed ต่างกันได้เพลงต่างกัน คืน [(ชื่อเพลง, เริ่ม, ยาว)]"""
    groups = []
    for i, s in enumerate(scenes):
        if not groups or groups[-1][0] != s["mood"]:
            groups.append([s["mood"], starts[i]])
    groups = [[m, a, (groups[k + 1][1] if k + 1 < len(groups) else total) - a] for k, (m, a) in enumerate(groups)]
    merged = []
    for g in groups:
        if merged and (g[2] < MIN_ACT or g[0] == merged[-1][0]):
            merged[-1][2] += g[2]
        elif merged and merged[-1][2] < MIN_ACT:  # ช่วงแรกสั้นเกิน: ให้ช่วงนี้กินพื้นที่ช่วงแรกไปด้วย
            g[1], g[2] = merged[-1][1], g[2] + merged[-1][2]
            merged[-1] = g
        else:
            merged.append(g)
    used, out = {}, []
    for mood, a, length in merged:
        titles = MOODS[mood][1]
        out.append((titles[(seed + used.get(mood, 0)) % len(titles)], a, length))
        used[mood] = used.get(mood, 0) + 1
    return out


def mix_filter(parts, fx_list, voice_db=0):
    """voice_db = ลดเสียงพากย์กี่ dB · parts = [(ชื่อเพลง, ปรับดัง, เริ่ม, ยาว)] fx_list = [(ปรับดัง, วินาที)] input 0 = เรื่อง, 1.. = เพลง, ต่อด้วยเสียงประกอบ"""
    chain, labels = [], []
    for k, (_, db, _, length) in enumerate(parts):
        fade = min(2.5, length / 3)
        chain.append(f"[{k + 1}:a]atrim=0:{length:.2f},asetpts=PTS-STARTPTS,volume={db:.1f}dB,"
                     f"afade=in:d={min(1.5, fade):.2f},afade=out:st={length - fade:.2f}:d={fade:.2f}[m{k}]")
        labels.append(f"[m{k}]")
    chain.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[music]")
    fx = []
    for j, (db, at) in enumerate(fx_list):
        ms = int(at * 1000)
        chain.append(f"[{len(parts) + 1 + j}:a]volume={db}dB,adelay={ms}|{ms}[f{j}]")
        fx.append(f"[f{j}]")
    chain += [f"[0:a]asplit=2[v][key];[v]volume={voice_db:.1f}dB[story]",
              "[music][key]sidechaincompress=threshold=0.05:ratio=3:attack=40:release=600[ducked]",
              f"[story][ducked]{''.join(fx)}amix=inputs={2 + len(fx)}:duration=first:normalize=0,alimiter=limit=0.95[a]"]
    return ";".join(chain)


def cut(work, plan, log, progress):
    tmp, scenes = work / "cut", plan["scenes"]
    tmp.mkdir(exist_ok=True)
    parts, starts, durs, last_img, subs = [], [], [], None, []
    vertical = plan.get("vertical")
    for i, s in enumerate(scenes, 1):
        # เวลาเริ่มของแต่ละประโยคในฉาก (ใช้วางซับ ซูมกระแทก และเสียงหลังมุก)
        lens = [duration(work / "voice" / m) for m in s["voices"]]
        offs = [sum(lens[:k]) + GAP * k for k in range(len(lens))]
        s["talk"] = offs[-1] + lens[-1]  # จบประโยคสุดท้ายของฉาก = จังหวะเสียงหลังมุก
        wav = tmp / f"v{i:02d}.wav"
        ins = [a for m in s["voices"] for a in ("-i", str(work / "voice" / m))]
        chain = "".join(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={GAP}[a{k}];" for k in range(len(s["voices"])))
        run([FFMPEG, "-y", "-v", "error", *ins, "-filter_complex",
             chain + "".join(f"[a{k}]" for k in range(len(s["voices"]))) + f"concat=n={len(s['voices'])}:v=0:a=1[o]",
             "-map", "[o]", "-c:a", "pcm_s16le", str(wav)])
        dur = duration(wav) + (PUNCH_TAIL if s.get("punch") else TAIL)
        img = work / "img" / f"{i:02d}.png"
        img = img if drawn(img) else last_img
        if img is None:  # ฉากแรกไม่มีภาพ: ใช้ภาพแรกที่มี
            img = next(p for p in sorted((work / "img").glob("[0-9][0-9].png")) if drawn(p))
        last_img, frames = img, int(dur * FPS)
        z = f"1+0.06*on/{frames}" if i % 2 else f"1.06-0.06*on/{frames}"  # ซูมเข้า/ออกสลับ (ขยาย 2 เท่าก่อน zoompan กันภาพสั่น)
        if vertical and s.get("punch"):  # ซูมกระแทกตอนเริ่มประโยคมุก (ผู้ใช้ว่าภาพนิ่งเกินไป ไม่มีจังหวะ)
            z = f"if(gte(on,{int(offs[-1] * FPS)}),1.22,1+0.03*on/{frames})"
        w, h = (H, W) if vertical else (W, H)
        fade = "" if vertical else f"fade=in:d=0.4,fade=out:st={dur - 0.4:.2f}:d=0.4,"  # คลิปสั้นตัดฉับ ไม่จางดำ
        vf = (f"[0:v]scale={w*2}:{h*2}:force_original_aspect_ratio=decrease,pad={w*2}:{h*2}:(ow-iw)/2:(oh-ih)/2:color=0xFBF8F2,"
              f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={w}x{h}:fps={FPS},"
              f"{fade}format=yuv420p[v]")
        at = sum(durs)
        subs += [(at + o, at + o + n, line, s.get("punch") and k == len(lens) - 1)
                 for k, (o, n, line) in enumerate(zip(offs, lens, s["lines"]))]
        out = tmp / f"{i:02d}.mp4"
        run([FFMPEG, "-y", "-v", "error", "-loop", "1", "-i", str(img), "-i", str(wav), "-filter_complex", vf + ";[1:a]apad[a]",
             "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
             "-c:a", "aac", "-b:a", "192k", "-ar", "44100", str(out)])
        starts.append(sum(durs))
        durs.append(dur)
        parts.append(out)
        report(progress, plan["title"], 70 + int(22 * i / len(scenes)), f"ตัดต่อฉาก {i}/{len(scenes)}")
    (tmp / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    story = tmp / "story.mp4"
    run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy", str(story)])
    plan["starts"] = starts  # เก็บไว้ใส่เพลงใหม่ทีหลังจากไฟล์เสียงพากย์ล้วน
    clip = work / "recap.mp4"
    if vertical:  # คลิปสั้น: ซับตัวใหญ่เด้งทีละท่อน (ผู้ใช้ 2026-11-09)
        (tmp / "subs.ass").write_text(captions(subs), encoding="utf-8")
    piano = None if vertical else compose_piano(scenes, starts, duration(story), work / "piano.m4a", log)
    return clip, score(story, clip, scenes, starts, seed=int(hashlib.sha1(work.name.encode()).hexdigest(), 16) % 97,
                       subs=tmp / "subs.ass" if vertical else None, quieter=BRAIN_MUSIC_DB if vertical else 0, piano=piano)


CAPTION_MAX = 14  # ตัวอักษรต่อท่อนซับ (ตัวใหญ่บนจอแนวตั้ง)
CAPTION_HEAD = ("[Script Info]\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n[V4+ Styles]\n"
                "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginV\n"
                "Style: Cap,Leelawadee UI,100,&H00FFFFFF,&H00000000,&H80000000,1,1,8,3,2,430\n\n[Events]\n"
                "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def caption_chunks(text, limit=CAPTION_MAX):
    """แบ่งประโยคเป็นท่อนสั้นตามคำ (ตัดคำไทยด้วย nongmor._thai_tokens) คำเดียวยาวเกินก็อยู่ท่อนเดียว"""
    out = []
    for word in nongmor._thai_tokens(re.sub(r"\[[^\]]*\]\s*", "", text).strip())[0]:
        # คำยาวเกิน (ไม่มี pythainlp แล้วทั้งประโยคไม่เว้นวรรค = ซับล้นจอ) ตัดตามตัวอักษร สระ/วรรณยุกต์ติดตัวหน้าเสมอ
        for tok in ["".join(p) for p in _groups(re.findall(r".[ัิ-ฺ็-๎]*", word), limit)]:
            if out and len(out[-1]) + len(tok) <= limit:
                out[-1] += tok
            elif tok.strip():
                out.append(tok.lstrip())
    return [c.strip() for c in out if c.strip()]


def _groups(chars, limit):
    """แบ่งรายการตัวอักษร (รวมสระบน/ล่างแล้ว) เป็นก้อนละไม่เกิน limit ตัวอักษรจริง"""
    out, size = [[]], 0
    for ch in chars:
        if size + len(ch) > limit and out[-1]:
            out.append([])
            size = 0
        out[-1].append(ch)
        size += len(ch)
    return out


def captions(subs):
    """subs = [(เริ่ม, จบ, ประโยค, เป็นมุก)] -> ไฟล์ ASS แต่ละท่อนโผล่ตามสัดส่วนความยาวข้อความ ประโยคมุกสีเหลือง"""
    t = lambda x: f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
    rows = []
    for a, b, line, punch in subs:
        chunks = caption_chunks(line)
        total = sum(len(c) for c in chunks) or 1
        for c in chunks:
            end = a + (b - a) * len(c) / total
            color = r"\c&H0000E5FF&" if punch else ""
            rows.append(f"Dialogue: 0,{t(a)},{t(end)},Cap,,0,0,0,,{{\\fscx70\\fscy70\\t(0,90,\\fscx100\\fscy100){color}}}{c}")
            a = end
    return CAPTION_HEAD + "\n".join(rows) + "\n"


def score(story, clip, scenes, starts, seed=0, subs=None, quieter=0, piano=None):
    """ใส่เพลงตามอารมณ์ + เสียงประกอบ (+ซับ) ลงคลิปที่มีแต่เสียงพากย์ คืน (ชื่อเพลงที่ใช้, เสียงประกอบที่ใช้)
    quieter = ลดเพลงลงอีกกี่ dB (ถอดสมอง) · piano = ไฟล์เปียโนที่แต่งตามเรื่อง ใช้เพลงเดียวเบาๆ ทั้งเรื่อง ไม่มีเสียงประกอบ"""
    total = duration(story)
    if piano:
        music, sounds = [(PIANO_NAME, PIANO_DB, 0, total)], []
    else:
        music = [(t, track(t)[1] + quieter, a, length) for t, a, length in acts(scenes, starts, total, seed)]
        sounds = [(s["fx"], starts[i] + FX[s["fx"]][1]) for i, s in enumerate(scenes) if s["fx"]]
        sounds += [(s["punch"], starts[i] + s["talk"] + 0.05) for i, s in enumerate(scenes) if s.get("punch") and "talk" in s]
    fx = [(FX[name][2], at) for name, at in sounds]
    ins = ["-i", str(story)]
    for name, *_ in music:
        ins += ["-stream_loop", "-1", "-i", str(piano if name == PIANO_NAME else track(name)[0])]
    for name, _ in sounds:
        ins += ["-i", str(AUDIO / f"{FX[name][0]}.m4a")]
    # ซับต้องเข้ารหัสภาพใหม่ · รันใน cwd ของไฟล์ซับ เพราะ path Windows (C:\...) ใส่ในฟิลเตอร์ ass ตรงๆ ไม่ได้
    video = ["-vf", f"ass={subs.name}", "-c:v", "libx264", "-preset", "fast", "-crf", "20"] if subs else ["-c:v", "copy"]
    run([FFMPEG, "-y", "-v", "error", *ins, "-filter_complex", mix_filter(music, fx, VOICE_DB if piano else 0), "-map", "0:v", "-map", "[a]",
         *video, "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", str(Path(clip).resolve())],
        cwd=str(subs.parent) if subs else None)
    return list(dict.fromkeys(m[0] for m in music)), sorted({FX[name][0] for name, _ in sounds})


def credits(used):
    """used = (ชื่อเพลง, เสียงประกอบ) -> บรรทัดเครดิตที่ไลเซนส์บังคับ"""
    songs, fx = used
    names = {"fx-meow": "cat meowing", "fx-siren": "Ambulance", "fx-knock": "Door knocker", "fx-thunder": "truenos",
             "fx-badum": "Bah-dum", "fx-hit": "Orchestra hit", "fx-crickets": "Cricket", "fx-gong": "Gong", "fx-boing": "Boing"}
    lines = (AUDIO / "เครดิต.txt").read_text(encoding="utf-8").splitlines()
    # รวมเป็นบรรทัดเดียว: แคปชัน TikTok จำกัด 2,200 ตัวอักษร (เครดิตบรรทัดละเพลงเกินเมื่อมี 10 เพลงขึ้นไป)
    # เปียโนที่ ElevenLabs แต่ง (แพ็กเกจเสียเงิน) ไม่บังคับเครดิต: ไม่ใส่ในโพสต์ (ผู้ใช้ 2026-12-03 สั่งเอาออก)
    songs = [s for s in songs if s != PIANO_NAME]
    out =[f"เพลง: {', '.join(songs)} โดย Kevin MacLeod (incompetech.com) สัญญาอนุญาต CC BY 4.0 creativecommons.org/licenses/by/4.0/"] if songs else []
    sounds = [l for l in lines if any(names[f] in l for f in fx)]
    if sounds:  # "เสียง: ชื่อไฟล์ — ผู้สร้าง — สัญญา — ลิงก์" -> "ชื่อ โดย ผู้สร้าง (สัญญา)"
        parts = [l.removeprefix("เสียง: ").split(" — ") for l in sounds]
        out.append("เสียงประกอบจาก Wikimedia Commons: " + ", ".join(f"{p[0]} โดย {p[1]} ({p[2]})" for p in parts if len(p) >= 3))
    return out


def make_longstory(idea="", seconds=0, log=print, ai="auto", progress=None, style="stick", kind="story", **_):
    """style = stick | cartoon | watercolor | clay · kind = story (เรื่องยาวแนวนอน) | brainrot (ถอดสมอง สั้นแนวตั้ง) | drama (เรื่องซึ้ง แนวนอน)
    คืน (path ของไฟล์ final, plan)"""
    idea = (idea or "").strip()
    brain, drama = kind == "brainrot", kind == "drama"
    seconds = seconds or (BRAIN_SECONDS if brain else AUTO_SECONDS)
    mode = "brainrot" if brain else f"drama-{style}" if drama else style  # เก็บใน style.txt ไว้แยกงานค้างของแต่ละโหมด
    label = "ถอดสมอง" if brain else "เรื่องซึ้ง" if drama else "เรื่องยาว"
    report(progress, idea[:60] or (label if brain else f"{label} {STYLES[style][0]}"), 0, "เขียนบท")
    # ไม่ใส่ไอเดีย: มีงานค้างลายภาพเดียวกันที่ไม่ได้ใส่ไอเดีย ทำต่อก่อน (ภาพ/เสียงที่ทำแล้วไม่เสียซ้ำ)
    # งานเก่าก่อนมีลายภาพ (ไม่มี style.txt) = สติ๊กแมน
    same = lambda d: (d / "idea.txt").is_file() and (d / "idea.txt").read_text(encoding="utf-8") == "" and (
        (d / "style.txt").read_text(encoding="utf-8") if (d / "style.txt").is_file() else "stick") == mode
    resume = [p.parent for p in sorted(OUT.glob("long-*/plan.json")) if not idea and same(p.parent)]
    seed = (idea + mode) if idea else datetime.now().isoformat()
    work = resume[0] if resume else OUT / ("long-" + hashlib.sha1(seed.encode()).hexdigest()[:10])
    work.mkdir(parents=True, exist_ok=True)
    (work / "idea.txt").write_text(idea, encoding="utf-8")
    (work / "style.txt").write_text(mode, encoding="utf-8")
    plan = write_plan(work, idea, seconds, ai, log, style, kind)
    title = plan["title"]
    report(progress, title, 5, f"ได้บทแล้ว {len(plan['scenes'])} ฉาก")
    live = style == "live" and not brain
    if live:  # สติ๊กแมนวาดสด: เสียงพร้อมเวลาคำ -> AI เขียนโค้ดภาพ -> วาดทุกเฟรม แล้วใส่เปียโนแบบเดิม
        import stickman  # นำเข้าตรงนี้ (stickman นำเข้า nongmor)
        story, starts = stickman.story_clip(work, plan, narrator_voice(plan), log, progress, ai, gap=GAP, tail=TAIL)
        plan["starts"], clip = starts, work / "recap.mp4"
        report(progress, title, 90, "แต่งเพลงเปียโนแล้วใส่ลงคลิป")
        used = score(story, clip, plan["scenes"], starts, piano=compose_piano(plan["scenes"], starts, duration(story), work / "piano.m4a", log))
        first = stickman.still(story, starts[1] - 0.6 if len(starts) > 1 else 3, work / "cover-frame.png")
    else:
        draw(work, plan, log, progress, style, ai)
        voices(work, plan, log, progress)
        clip, used = cut(work, plan, log, progress)
        first = next((work / "img" / f"{i:02d}.png" for i, s in enumerate(plan["scenes"], 1)
                      if (work / "img" / f"{i:02d}.png").is_file() and s["cast"] != ["nongmor"]), None)
    report(progress, title, 95, "ย้ายไปโฟลเดอร์ final")
    cover = Path(shutil.copy(first, OUT / f"{work.name}.cover.png")) if first else None
    keep = nongmor.STUDIO / "assets" / "story-refs" / work.name  # รูปหลักตัวละครเก็บไว้ (ทำภาคต่อ/ปกได้)
    keep.mkdir(parents=True, exist_ok=True)
    for p in (work / "img").glob("char-*.png"):
        shutil.copy(p, keep / p.name)
    # เก็บภาพ+เสียงพากย์ล้วน (ยังไม่ใส่เพลง) ไว้เปลี่ยนเพลงทีหลังได้โดยไม่เสียเครดิตเสียงซ้ำ (finalize ลบโฟลเดอร์งาน)
    STEMS.mkdir(parents=True, exist_ok=True)
    shutil.copy(work / "cut" / "story.mp4", STEMS / f"{work.name}.mp4")
    if (work / "cut" / "subs.ass").is_file():  # ซับเวลาจริงต่อประโยค (ไฟล์เสียงแยกประโยคถูกลบตอน finalize)
        shutil.copy(work / "cut" / "subs.ass", STEMS / f"{work.name}.ass")
    if (work / "piano.m4a").is_file():  # เพลงเปียโนที่แต่งให้เรื่องนี้ (แต่งใหม่เสียเครดิต)
        shutil.copy(work / "piano.m4a", STEMS / f"{work.name}.piano.m4a")
    save_json(STEMS / f"{work.name}.json", plan)
    # โครงเรื่องยาวหลายร้อยตัวอักษร ไม่ลง history (รายการนี้ส่งให้ AI ทุกครั้งเป็นรายการห้ามซ้ำ)
    out = finalize(clip, plan, work.name, label, title if OUTLINE_MARK in idea else (idea or title), "-")
    if cover:
        cover.replace(out.with_name(out.stem + ".cover.png"))
    txt = out.with_suffix(".txt")
    rest = txt.read_text(encoding="utf-8").split("\n", 1)[1] if txt.is_file() else ""
    notes = [f"เสียงพากย์: ElevenLabs ({nongmor.VOICE_MODEL})", "ภาพ: สติ๊กแมนวาดสด (AI เขียนโค้ดภาพใหม่ทั้งเรื่อง สไตล์ B5)" if live else
             f"ภาพ: วาดด้วย Codex · รูปหลักตัวละครอยู่ที่ {keep.relative_to(nongmor.ROOT)}",
             f"เปลี่ยนเพลงทีหลังได้จากไฟล์เสียงพากย์ล้วน: {(STEMS / work.name).relative_to(nongmor.ROOT)}.mp4"]
    if plan.get("sources"):  # ถอดสมอง: มุกเอามาจากเน็ต เก็บที่มาไว้ตรวจ/ให้เครดิต
        notes.append((f"เรื่องไวรัลที่ใช้ดูแนว ({plan.get('drama_genre', '')}) แต่งเรื่องใหม่ ไม่ได้เล่าซ้ำ:" if drama
                      else f"ที่มามุก ({plan.get('joke_format', '')}):") + "\n" + "\n".join(plan["sources"]))
    # กฎผู้ใช้ 2026-12-03: โพสต์มีแค่ชื่อ คำอธิบาย แฮชแท็ก ไม่ใส่เครดิตใดๆ (เครดิตเก็บไว้ข้างล่างเผื่อต้องใช้)
    if PIANO_NAME in used[0]:
        notes.append("เพลง: ElevenLabs แต่งให้ช่อง (แพ็กเกจเสียเงิน ใช้เชิงพาณิชย์ได้ ไม่ต้องใส่เครดิต)")
    credit = credits(used)
    if credit:
        notes.append("เครดิตเพลง/เสียงประกอบ (ไลเซนส์ CC BY ขอให้ใส่ ผู้ใช้สั่งไม่ใส่ในโพสต์):\n" + "\n".join(credit))
    txt.write_text(nongmor.post_text(plan) + "\n\n----- ข้างล่างนี้ไม่ต้องโพสต์ -----\n" + rest.lstrip("\n") + "\n" + "\n\n".join(notes) + "\n", encoding="utf-8")
    report(progress, title, 98, "คลิปพร้อมแล้ว · เพิ่มในรายการล่าสุด", path=out)
    try:
        report(progress, title, 99, "อัปคลิปขึ้น Google Drive", path=out)
        link = nongmor.upload_clip(out, work.name, log=log)
        with txt.open("a", encoding="utf-8") as f:
            f.write("\n" + nongmor.LINK_MARK + link + "\n")
    except Exception as e:
        log(f"อัปคลิปขึ้นที่ฝากไม่ได้ ({e})")
    report(progress, title, 100, "เสร็จแล้ว", path=out)
    return out, plan


if __name__ == "__main__":
    make_longstory(" ".join(sys.argv[1:]))
