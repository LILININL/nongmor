"""โหมด "โมจิ" (ผู้ใช้สั่ง 2026-12-01/02): การ์ตูนแนวนอนตอนละ ~5 นาที จบในตอนแบบการ์ตูนตลกคลาสสิก ไม่มีเสียงพากย์ เสร็จในไม่เกินชั่วโมง
แบบน้องหมอ: ทุกอย่างมาจากคลังที่ทำครั้งเดียว ไม่ใช้ Wan/Codex ทุกตอน
  mochi-anime/loops/   ท่าโมจิวนลูป (make_loops.py: Wan ภาพต้น=ภาพจบ ตัดพื้นแล้ว)
  mochi-anime/library/ ห้องเปล่า + ของเล่นตัดพื้น (make_library.py: Codex)
บท (AI + บรรณาธิการ) = ลำดับท่าจากคลัง -> โค้ดวาดทุกเฟรม (เดิน เด้งดึ๋ง กระโดด ยืด-หด เงา ของขยับ ซูม) -> เพลง piano เบาๆ + เสียงโมจิบอกอารมณ์ (ElevenLabs ทำครั้งเดียว)

ทดสอบแล้วไม่ผ่าน (2026-12-01): Wan ทุกช็อต ตอน 5 นาทีใช้ ~13 ชม. (ผู้ใช้ว่านานไป) และให้ Codex วาดทุกช็อตเปลือง
ลิขสิทธิ์ YouTube: ตัวละคร/เรื่องของช่องเอง, Wan 2.2 = Apache-2.0,
เพลง/เสียงโมจิ ElevenLabs แพ็กเกจเสียเงิน · ห้ามอ้างชื่อการ์ตูนดัง
"""
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import nongmor
from recap import FFMPEG, OUT, ask_ai, finalize, no_emoji, report, run, save_json

ANIME = nongmor.ROOT / "mochi-anime"
LOOPS, LIB = ANIME / "loops", ANIME / "library"
AUTO_SECONDS = 300
W, H, FPS = 1280, 720, 60  # 60 fps ตามที่ผู้ใช้เลือก (ภาพ 16 fps ว่ากระตุก)
MOCHI_H = 190  # ความสูงโมจิบนจอ (พิกเซล) ท่าในลูปสูง 300 จาก 512
LOOP_FOOT = 472  # เท้าโมจิในเฟรมลูป (make_loops วางภาพห่างขอบล่าง 40)
WALK_SPEED = 260  # พิกเซล/วินาที
# ชื่อการ์ตูน/ค่ายที่มีลิขสิทธิ์ ห้ามโผล่ในชื่อ คำอธิบาย แฮชแท็ก (ใช้ชื่อเขาเรียกคนดู = เสี่ยงโดนแจ้งและหลอกคนดู)
BANNED = re.compile(r"ทอม|เจอร์รี่|เจอรี่|tom|jerry|disney|ดิสนีย์|pixar|พิกซาร์|ghibli|จิบลิ|doraemon|โดราเอมอน|garfield|การ์ฟิลด์", re.I)
OUTRO = "ถ้าชอบโมจิ ฝากกดไลก์กดติดตามเป็นค่าอาหารแมวของเจ้าของช่องด้วยนะ"
# ท่าในคลัง: คำบรรยายให้ AI เลือก (ไฟล์อยู่ใน loops/ เฉพาะที่ทำแล้วจึงใช้ได้)
POSES = {
    "idle": "นั่งเฉยๆ หายใจ ตาง่วง", "look": "มองซ้ายขวา สงสัย", "happy": "ดีใจ เด้งดึ๋งอยู่กับที่", "excited": "ตาวิ้ง ตื่นเต้น ดุ๊กดิ๊ก",
    "surprised": "ตกใจสะดุ้ง ขนพอง", "pout": "งอน หงุดหงิด กระทืบเท้า", "cry": "ร้องไห้ สะอื้น", "yawn": "หาวยืดตัว",
    "walk": "เดิน (หันข้าง)", "side": "นั่งหันข้าง มองไปข้างหน้า", "crouch": "หมอบส่ายก้น เตรียมตะครุบ (หันข้าง)",
    "back": "หันหลัง กระดิกหาง", "sleep": "หลับ หายใจช้าๆ",
}
SIDE = {"walk", "side", "crouch"}  # ท่าที่วาดหันขวา (ท่าอื่นหันหน้าตรง)
MOVES = {"stay": "อยู่กับที่", "walk": "เดินไปที่ to", "hop": "เด้งดึ๋งๆ หลายทีไปที่ to", "jump": "กระโดดโค้งทีเดียวไปที่ to (ขึ้นไปบน/ลงไปในของได้)",
         "tumble": "กลิ้งหลุนๆ ไปที่ to (พลาด ล้ม)", "enter": "เดินเข้าฉากจากขอบจอมาที่ to", "exit": "เดินออกนอกจอ"}
PROP_DO = {"bounce": "เด้งขึ้นลง", "roll": "กลิ้งไปที่ to", "tip": "ล้มคว่ำ", "shake": "สั่น", "slide": "ไถลไปที่ to", "fly": "กระเด็นลอยออกนอกจอ",
           "up": "ตั้งกลับ"}
# เสียง (ผู้ใช้ 2026-12-02): เสียงแมว Wikimedia/boing "ไม่ผ่านอย่างแรง" -> เพลง Kevin MacLeod "กากจัด" -> เลือกเพลง piano ที่ ElevenLabs แต่ง
# (make_music.py) เปิดเบาๆ + เสียงประจำตัวโมจิตัวเดียวกันทุกตอน (make_voice.py) บอกอารมณ์ตอนเปลี่ยนท่า
MUSIC = LIB / "music" / "piano.m4a"
MUSIC_GAIN = -14  # ไฟล์เพลงปรับไว้ -16 LUFS -> ราว -30 ("เบาๆ ก็พอ ไม่ต้องดังมาก")
VOICE_DIR = LIB / "voice"  # <อารมณ์>-<n>.m4a
# ท่า -> อารมณ์ของเสียงโมจิ (ท่าที่ไม่มีในนี้ = เงียบ)
POSE_VOICE = {"look": "curious", "happy": "happy", "excited": "excited", "surprised": "surprised", "pout": "pout", "cry": "cry",
              "yawn": "yawn", "crouch": "focus", "sleep": "sleep"}
VOICE_GAP, QUIET_START = 3.0, 1.5  # วินาที: เสียงโมจิห่างกันอย่างน้อย, ต้นคลิปเงียบ (ผู้ใช้ว่าเสียงมาตั้งแต่วิแรก)

PLAN_PROMPT = """เขียนบทการ์ตูนตลก 1 ตอนจบในตอน ยาวประมาณ {seconds} วินาที นำแสดงโดย "โมจิ" แมวก้อนกลมสีลาเวนเดอร์ใส่ผ้าพันคอสีมิ้นต์ของช่อง
นิสัย: หน้าตาง่วงๆ แต่จริงจังสุดๆ กับเรื่องเล็กๆ แบบแมว ดื้อ ไม่ยอมแพ้ ขี้อ้อน
ไอเดีย: {idea}
หลักการ (การ์ตูนตลกคลาสสิกไม่มีบทพูด ดูภาพอย่างเดียวแล้วเข้าใจ):
- เป้าหมายเดียวชัดตั้งแต่ต้น -> ลองวิธีที่ 1 พลาด -> วิธีที่ 2 ใหญ่ขึ้น พังหนักขึ้น -> วิธีที่ 3 บ้าที่สุด -> จุดพลิกที่คาดไม่ถึง -> ตอนจบน่ารักหรือหักมุมให้ยิ้ม
- ทุกมุกมีเหตุและผลที่เห็นด้วยตา: โมจิทำอะไร -> ของเป็นอะไร -> โมจิทำหน้าแบบไหน (ท่า) จังหวะ ตั้งมุก-ปล่อยมุก-รีแอกชัน
- ไม่มีเสียงพูดและเสียงประกอบ มีแค่เพลงเบาๆ: เล่าด้วยการเล่นหน้าและท่าทางล้วน เปลี่ยนท่าให้ตรงอารมณ์ทุกจังหวะ รีแอกชันชัดๆ ค้างหน้าให้คนดูขำทัน
- มีตัวละครแค่โมจิ คู่กรณีคือของในคลังเท่านั้น แต่งใหม่เอง ห้ามใช้ชื่อ/ตัวละคร/มุกเด่นจากการ์ตูนที่มีลิขสิทธิ์ ห้ามเอ่ยชื่อการ์ตูนดังในชื่อ คำอธิบาย แฮชแท็ก
- ไม่ซ้ำเรื่องเหล่านี้: {used}
ของที่มีให้ใช้ (ใช้ได้เฉพาะในคลังนี้ เพราะภาพทำไว้แล้ว):
- ห้อง "room": {rooms}
- ของ "props" (id: คำบรรยาย [in = มุดเข้าได้, on = ขึ้นไปนั่ง/ยืนได้]): {props}
- ท่าโมจิ "pose": {poses}
- การเคลื่อนที่ "move": {moves}
- ของขยับ "prop.do": {prop_do}
ตำแหน่งแนวนอน "x"/"to" = ตัวเลข 5-95 (ร้อยละของความกว้างจอ ซ้ายไปขวา) หรือ id ของที่อยู่ในฉาก (ไปหาของนั้น ถ้าของเป็น in/on และ move=jump จะลงไปใน/ขึ้นไปบน)
ส่งเป็น JSON:
- "premise" = เรื่องย่อภาษาไทย 1 ประโยค, "title" = ชื่อตอนน่ากด, "description" = คำอธิบาย 2-3 ประโยค จบด้วยคำถามชวนคอมเมนต์, "hashtags" = แฮชแท็กไทย 3-5 อัน
- "scenes" ประมาณ {scenes} ฉาก แต่ละฉาก: "room",
  "props" = ของในฉาก 1-3 ชิ้น [{{"id": "", "x": 50}}] (ห่างกันอย่างน้อย 15), "start" = ตำแหน่งเริ่มของโมจิ (ตัวเลข 5-95),
  "beats"[] ประมาณ {per} จังหวะ: {{"pose": "", "move": "", "to": 50, "face": "left"|"right"|"", "dur": วินาที 1-6,
    "prop": {{"id": "", "do": "", "to": 50}} หรือ null (ของที่ขยับในจังหวะนั้น), "zoom": true เฉพาะจังหวะปล่อยมุก/รีแอกชันเด็ด}}
- รวมเวลา dur ทุกจังหวะ ≈ {seconds} วินาที
{{"premise": "", "title": "", "description": "", "hashtags": [], "scenes": [{{"room": "", "props": [], "start": 20, "beats": []}}]}}"""

EDIT_PROMPT = """คุณคือบรรณาธิการการ์ตูนตลกไม่มีบทพูด ตรวจบทการ์ตูนแมวโมจิด้านล่าง (JSON) แล้วแก้ให้ดีขึ้น
1. ดูภาพอย่างเดียวเข้าใจไหม เป้าหมายชัดไหม มุกมีเหตุ-ผล-รีแอกชันไหม ไต่ระดับความวุ่นไหม จบแล้วยิ้มไหม
2. ต่อกันไหม: ตำแหน่ง/ของ/ท่าในจังหวะถัดไปตรงกับผลของจังหวะก่อนไหม ใช้ได้เฉพาะของ ท่า การเคลื่อนที่ที่มีในคลังเดิมเท่านั้น
3. จังหวะไม่ยืด ไม่มีช่วงนิ่งนานไม่มีอะไรเกิด ไม่มีเสียงพูด/เสียงประกอบ ท่า "pose" ต้องเล่นหน้าตรงอารมณ์ทุกจังหวะและมีรีแอกชันหลังทุกมุก
ส่งบทฉบับแก้ทั้งเรื่องกลับมาในรูปแบบ JSON เดิมทุกช่อง (รวมเวลาใกล้เดิม) และเพิ่ม "score" = คะแนนบทเดิม 1-10
{plan}"""


def library():
    """ของในคลังที่ทำเสร็จแล้ว: ท่า ห้อง ของ"""
    loops = json.loads((LOOPS / "index.json").read_text(encoding="utf-8")) if (LOOPS / "index.json").is_file() else {}
    lib = json.loads((LIB / "library.json").read_text(encoding="utf-8")) if (LIB / "library.json").is_file() else {}
    poses = {k: v for k, v in POSES.items() if k in loops}
    if not poses or not lib.get("rooms"):
        raise RuntimeError("คลังโมจิยังไม่พร้อม: รัน mochi-anime/make_loops.py และ mochi-anime/make_library.py ก่อน")
    return {"poses": poses, "loops": loops, "rooms": lib["rooms"], "props": lib.get("props", {}), "floor": lib.get("floor", 0.78)}


def clean_plan(plan, lib):
    """ตรวจบทจาก AI ด้วยโค้ด (ของ/ท่าที่ไม่มีในคลังตัดทิ้งหรือแทนด้วยค่าใกล้เคียง) คืน plan ที่ใช้ได้ หรือโยน RuntimeError"""
    title = no_emoji(str(plan.get("title") or "")).strip()
    desc = no_emoji(str(plan.get("description") or "")).strip()
    if BANNED.search(title + " " + desc):
        raise RuntimeError(f"บทอ้างชื่อการ์ตูนที่มีลิขสิทธิ์ ({title})")
    if not nongmor.OUTRO.search(desc):  # ไม่มีเสียงพากย์ คำขอค่าอาหารแมว (ผู้ใช้สั่งทุกคลิป) อยู่ในคำอธิบาย
        desc = (desc + "\n" + OUTRO).strip()
    tags = plan.get("hashtags") or []
    tags = [t for t in (tags.split() if isinstance(tags, str) else map(str, tags)) if not BANNED.search(t)]
    num = lambda v, d: min(95.0, max(5.0, float(v))) if isinstance(v, (int, float)) else d
    scenes = []
    for s in plan.get("scenes") or []:
        props = [{"id": p["id"], "x": num(p.get("x"), 50.0)} for p in s.get("props") or []
                 if isinstance(p, dict) and p.get("id") in lib["props"]][:3]
        ids = {p["id"] for p in props}
        beats = []
        for b in s.get("beats") or []:
            if not isinstance(b, dict):
                continue
            to = b.get("to")
            to = to if to in ids else num(to, None)
            prop = b.get("prop") if isinstance(b.get("prop"), dict) else None
            if prop and (prop.get("id") not in ids or prop.get("do") not in PROP_DO):
                prop = None
            if prop:
                prop = {"id": prop["id"], "do": prop["do"], "to": num(prop.get("to"), None)}
            try:
                dur = min(6.0, max(0.8, float(b.get("dur") or 2)))
            except (TypeError, ValueError):
                dur = 2.0
            beats.append({"pose": b.get("pose") if b.get("pose") in lib["poses"] else "idle" if "idle" in lib["poses"] else next(iter(lib["poses"])),
                          "move": b.get("move") if b.get("move") in MOVES else "stay", "to": to,
                          "face": b.get("face") if b.get("face") in ("left", "right") else "", "dur": dur,
                          "prop": prop, "zoom": bool(b.get("zoom"))})
        if beats:
            scenes.append({"room": s.get("room") if s.get("room") in lib["rooms"] else next(iter(lib["rooms"])),
                           "props": props, "start": num(s.get("start"), 20.0), "beats": beats})
    if not title or not scenes or sum(len(s["beats"]) for s in scenes) < 4:
        raise RuntimeError(f"บทจาก AI ใช้ไม่ได้ (ชื่อ: {title or '-'} · {len(scenes)} ฉาก)")
    return {"premise": str(plan.get("premise") or "").strip(), "title": title, "description": desc, "hashtags": tags, "scenes": scenes}


def edit_plan(plan, lib, ai, log):
    """บรรณาธิการตรวจความต่อเนื่อง/ความตลก พังหรือได้บทใช้ไม่ได้ = ใช้บทเดิม"""
    log("บรรณาธิการตรวจบท (ต่อกันไหม ดูภาพแล้วเข้าใจไหม)...")
    try:
        got = ask_ai(EDIT_PROMPT.format(plan=json.dumps(plan, ensure_ascii=False)), ai, web=False, log=log)
        better = clean_plan(got, lib)
    except Exception as e:
        log(f"ตรวจบทไม่สำเร็จ ({str(e)[:120]}) · ใช้บทเดิม")
        return plan
    total = lambda p: sum(b["dur"] for s in p["scenes"] for b in s["beats"])
    if not 0.7 <= total(better) / total(plan) <= 1.3:
        log(f"บทที่แก้ยาว {total(better):.0f} วิ ต่างจากเดิม {total(plan):.0f} วิมากไป · ใช้บทเดิม")
        return plan
    log(f"บรรณาธิการให้คะแนนบทเดิม {got.get('score', '-')}/10 · ใช้ฉบับแก้")
    return better


def write_plan(work, idea, seconds, lib, ai, log):
    path = work / "plan.json"
    if path.is_file():  # งานค้าง: ใช้บทเดิม
        log("พบบทเดิมของตอนนี้ ทำต่อจากเดิม")
        return json.loads(path.read_text(encoding="utf-8"))
    scenes = max(2, round(seconds / 40))
    prompt = PLAN_PROMPT.format(
        seconds=seconds, idea=idea or "ไม่ได้ให้มา คิดเรื่องใหม่เอง", used=", ".join(nongmor.history_titles()[-40:]) or "-",
        scenes=scenes, per=max(4, round(seconds / scenes / 3)),
        rooms=", ".join(f"{k} ({v})" for k, v in lib["rooms"].items()),
        props=", ".join(f"{k} ({v['desc']}{' [' + v['use'] + ']' if v['use'] else ''})" for k, v in lib["props"].items()),
        poses=", ".join(f"{k} ({v})" for k, v in lib["poses"].items()), moves=", ".join(f"{k} ({v})" for k, v in MOVES.items()),
        prop_do=", ".join(f"{k} ({v})" for k, v in PROP_DO.items()))
    for attempt in range(2):
        log("เขียนบทตอนโมจิ..." if not attempt else "บทใช้ไม่ได้ เขียนใหม่อีกรอบ...")
        got = ask_ai(prompt, ai, web=False, log=log)  # AI ทุกตัวใช้ไม่ได้ = หยุดเลย ไม่ลองซ้ำ
        try:
            plan = clean_plan(got, lib)
            break
        except RuntimeError as e:
            if attempt:
                raise
            log(str(e))
    plan = edit_plan(plan, lib, ai, log)
    save_json(path, plan)
    return plan


# ---------------- ตัวเล่น: บท -> ลำดับสถานะ -> วาดทีละเฟรม ----------------
def timeline(plan, lib):
    """แปลงบทเป็นรายการช่วงเวลา (แต่ละจังหวะมีจุดเริ่ม/จบของโมจิและของ) ไม่วาดอะไร ทดสอบได้"""
    floor = lib["floor"] * H
    out, t = [], 0.0
    for si, s in enumerate(plan["scenes"]):
        props = {p["id"]: {"x": p["x"] / 100 * W, "rot": 0.0, "gone": False} for p in s["props"]}
        m = {"x": s["start"] / 100 * W, "y": floor, "face": 1, "in": ""}
        for b in s["beats"]:
            a = dict(m)
            pa = {k: dict(v) for k, v in props.items()}
            to, rise, inside = b["to"], 0.0, ""
            if b["move"] == "exit":
                x = -150.0 if m["x"] < W / 2 else W + 150.0
            elif b["move"] == "enter":
                a["x"] = -150.0 if (to if isinstance(to, float) else 50) < 50 else W + 150.0
                x = (to / 100 * W) if isinstance(to, float) else W / 2
            elif isinstance(to, str):  # ไปหาของ: กระโดดขึ้น/ลงของที่ใช้ได้ ไม่งั้นไปยืนข้างๆ
                info, px = lib["props"][to], props[to]["x"]
                if b["move"] == "jump" and info["use"] in ("in", "on") and not props[to]["rot"]:
                    x, inside = px, to
                    rise = info["h"] * (0.9 if info["use"] == "on" else 0.35)
                else:
                    x = px - math.copysign(info["h"] * 0.6 + 70, px - m["x"] or 1)
            elif isinstance(to, float) and b["move"] != "stay":
                x = to / 100 * W
            else:
                x = m["x"]
            if b["move"] in ("walk", "hop", "tumble", "enter") and not inside:
                rise = 0.0
            m = {"x": x, "y": floor - rise, "in": inside,
                 "face": {"left": -1, "right": 1}.get(b["face"]) or (1 if x > a["x"] + 1 else -1 if x < a["x"] - 1 else a["face"])}
            dur = b["dur"]
            if b["move"] in ("walk", "enter", "exit"):  # เดินไม่ทันเวลาที่บทให้ = ยืดเวลาให้ไม่วาร์ป
                dur = max(dur, abs(m["x"] - a["x"]) / WALK_SPEED)
            p, ride = b["prop"], False
            if p:
                st = props[p["id"]]
                if p["do"] in ("roll", "slide") and p["to"] is not None:
                    st["x"] = p["to"] / 100 * W
                    ride = a["in"] == p["id"]  # โมจินั่ง/อยู่ในของที่เคลื่อนที่ = ไปด้วยกัน (ขี่หุ่นดูดฝุ่น)
                    if ride:
                        m = {"x": st["x"], "y": a["y"], "in": a["in"], "face": 1 if st["x"] >= a["x"] else -1}
                st["rot"] = {"tip": 90.0, "up": 0.0}.get(p["do"], st["rot"])
                st["gone"] = st["gone"] or p["do"] == "fly"
                if m["in"] == p["id"] and p["do"] in ("tip", "fly"):  # ของที่อยู่ข้างในล้ม/กระเด็น = โมจิหล่นออกมา
                    m.update(y=floor, **{"in": ""})
            out.append({"scene": si, "t": t, "dur": dur, "beat": b, "a": a, "b": dict(m), "ride": ride,
                        "pa": pa, "pb": {k: dict(v) for k, v in props.items()}})
            t += dur
    return out, t


class Player:
    """วาดเฟรมด้วย PIL (เร็วพอ: ตอน 5 นาทีที่ 60 fps ราว 18,000 เฟรม)"""

    def __init__(self, plan, lib):
        from PIL import Image, ImageDraw, ImageFilter
        self.I, self.plan, self.lib = Image, plan, lib
        self.rooms = {k: Image.open(LIB / "rooms" / f"{k}.png").convert("RGBA").resize((W, H)) for k in {s["room"] for s in plan["scenes"]}}
        self.props = {}
        for k in {p["id"] for s in plan["scenes"] for p in s["props"]}:
            im = Image.open(LIB / "props" / f"{k}.png").convert("RGBA")
            h = lib["props"][k]["h"]
            self.props[k] = im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)
        self.cache, self.order = {}, []
        sh = Image.new("RGBA", (200, 40))
        ImageDraw.Draw(sh).ellipse((10, 8, 190, 32), fill=(70, 50, 90, 70))
        self.shadow = sh.filter(ImageFilter.GaussianBlur(5))
        self.k = MOCHI_H / 300

    def frames(self, pose, face):
        """เฟรมลูปที่ย่อแล้ว (เก็บล่าสุด 6 ท่า ไม่ให้กินแรม)"""
        key = (pose, face)
        if key not in self.cache:
            meta, I = self.lib["loops"][pose], self.I
            size = round(meta["w"] * self.k)
            fr = []
            for i in range(1, meta["frames"] + 1):
                im = I.open(LOOPS / pose / f"{pose}-f{i:03d}.webp").convert("RGBA").resize((size, size), I.LANCZOS)
                # ท่าหันข้างวาดหันขวา ท่าหน้าตรงกลับด้านได้เลย
                fr.append(im.transpose(I.FLIP_LEFT_RIGHT) if face < 0 else im)
            self.cache[key] = fr
            self.order.append(key)
            if len(self.order) > 6:
                self.cache.pop(self.order.pop(0))
        return self.cache[key]

    def mochi_at(self, seg, u):
        """ตำแหน่ง/ยืด-หด/หมุนของโมจิ ณ สัดส่วน u ของจังหวะ"""
        a, b, mv = seg["a"], seg["b"], seg["beat"]["move"]
        ease = u * u * (3 - 2 * u)
        x, y, lift, sx, sy, rot = a["x"], a["y"], 0.0, 1.0, 1.0, 0.0
        if seg.get("ride"):  # เคลื่อนไปพร้อมของ (จังหวะเดียวกับ prop_at)
            x = a["x"] + (b["x"] - a["x"]) * ease
        elif mv in ("walk", "enter", "exit"):
            x, y = a["x"] + (b["x"] - a["x"]) * u, a["y"] + (b["y"] - a["y"]) * u
        elif mv == "hop":  # เด้งดึ๋งๆ ทีละ ~110 px
            n = max(2, round(abs(b["x"] - a["x"]) / 110))
            k = min(n - 1e-9, u * n)
            v = k - int(k)
            x, y = a["x"] + (b["x"] - a["x"]) * k / n, a["y"] + (b["y"] - a["y"]) * u
            lift = math.sin(math.pi * v) * 55
            sy = 1 + 0.12 * math.sin(math.pi * v) - 0.18 * max(0.0, 1 - v * 8) - 0.18 * max(0.0, v * 8 - 7)
        elif mv == "jump":  # ย่อตัว 25% -> ลอยโค้ง -> ลงยุบ
            if u < 0.25:
                x, y, sy = a["x"], a["y"], 1 - 0.22 * math.sin(math.pi * u / 0.25)
            else:
                v = min(1.0, (u - 0.25) / 0.6)
                e = v * v * (3 - 2 * v)
                x, y = a["x"] + (b["x"] - a["x"]) * e, a["y"] + (b["y"] - a["y"]) * e
                lift = math.sin(math.pi * v) * (170 + abs(b["y"] - a["y"]) * 0.6)
                sy = 1 + 0.15 * math.sin(math.pi * v) if v < 1 else 1 - 0.2 * math.sin(math.pi * min(1.0, (u - 0.85) / 0.15))
        elif mv == "tumble":
            x, y = a["x"] + (b["x"] - a["x"]) * ease, a["y"] + (b["y"] - a["y"]) * ease
            rot = -360 * ease * (1 if b["x"] >= a["x"] else -1) * max(1, round(abs(b["x"] - a["x"]) / 300))
            lift = abs(math.sin(math.pi * ease * 2)) * 25
        else:
            x, y = a["x"] + (b["x"] - a["x"]) * ease, a["y"] + (b["y"] - a["y"]) * ease
        sx = 1 / max(0.6, sy) ** 0.5  # ยืด-หดรักษาปริมาตร
        return x, y, lift, sx, sy, rot

    def prop_at(self, seg, pid, u):
        pa, pb, p = seg["pa"][pid], seg["pb"][pid], seg["beat"]["prop"]
        x, rot, dy, gone = pa["x"], pa["rot"], 0.0, pa["gone"]
        if p and p["id"] == pid:
            e = u * u * (3 - 2 * u)
            x, rot = pa["x"] + (pb["x"] - pa["x"]) * e, pa["rot"] + (pb["rot"] - pa["rot"]) * e
            if p["do"] == "roll":
                rot += (pb["x"] - pa["x"]) / 2
            elif p["do"] == "bounce":
                dy = -abs(math.sin(math.pi * u * 3)) * 60 * (1 - u)
            elif p["do"] == "shake":
                x += math.sin(u * 60) * 6
            elif p["do"] == "fly":
                x, dy, rot = pa["x"] + 700 * u * (1 if pa["x"] > W / 2 else -1), -500 * u + 300 * u * u, 720 * u
        return x, dy, rot, gone

    def frame(self, seg, t):
        I = self.I
        u = min(1.0, (t - seg["t"]) / seg["dur"])
        beat, scene = seg["beat"], self.plan["scenes"][seg["scene"]]
        img = self.rooms[scene["room"]].copy()
        floor = self.lib["floor"] * H
        x, y, lift, sx, sy, rot = self.mochi_at(seg, u)
        inside = seg["b"]["in"] if u > 0.8 else seg["a"]["in"]
        sw = max(0.3, 1 - lift / 300)
        shadow = self.shadow.resize((max(1, round(150 * sw)), max(1, round(30 * sw))))
        img.alpha_composite(shadow, (round(x - shadow.width / 2), round(y - shadow.height / 2)))
        layers = []
        for pid in seg["pa"]:
            px, dy, prot, gone = self.prop_at(seg, pid, u)
            if gone:
                continue
            im = self.props[pid]
            if prot:
                im = im.rotate(-prot, expand=True, resample=I.BICUBIC)
            layers.append((pid, im, round(px - im.width / 2), round(floor + dy - im.height)))
        face = seg["b"]["face"] if beat["move"] != "stay" or u > 0.5 else seg["a"]["face"]
        pose = beat["pose"]
        if beat["move"] in ("walk", "enter", "exit") and "walk" in self.lib["loops"] and not seg.get("ride"):
            pose = "walk"  # เดินใช้ท่าเดินเสมอ ไม่งั้นตัวไถลเหมือนตัดแปะ
        fr = self.frames(pose, face)
        loop = fr[int((t * self.lib["loops"][pose]["fps"])) % len(fr)]
        if sx != 1 or sy != 1:
            loop = loop.resize((max(1, round(loop.width * sx)), max(1, round(loop.height * sy))), I.BILINEAR)
        if rot:
            loop = loop.rotate(rot, expand=False, resample=I.BICUBIC, center=(loop.width / 2, LOOP_FOOT * self.k * sy - MOCHI_H / 2))
        mx, my = round(x - loop.width / 2), round(y - lift - LOOP_FOOT * self.k * sy)
        # ของที่โมจิอยู่ข้างใน วาดทับโมจิ (เห็นแค่หัวโผล่) ของอื่นวาดก่อน
        for pid, im, px, py in layers:
            if pid != inside:
                img.alpha_composite(im, (px, py)) if px > -im.width and px < W else None
        img.alpha_composite(loop, (mx, my)) if -loop.width < mx < W else None
        for pid, im, px, py in layers:
            if pid == inside:
                img.alpha_composite(im, (px, py))
        if beat["zoom"]:  # ซูมกระแทกเข้าหาโมจิ แล้วค่อยๆ ออก
            z = 1 + 0.18 * math.sin(math.pi * min(1.0, u * 1.6))
            cw, ch = W / z, H / z
            cx, cy = min(max(x, cw / 2), W - cw / 2), min(max(y - MOCHI_H / 2, ch / 2), H - ch / 2)
            img = img.crop((round(cx - cw / 2), round(cy - ch / 2), round(cx + cw / 2), round(cy + ch / 2))).resize((W, H), I.BILINEAR)
        if (beat["prop"] or {}).get("do") in ("tip", "fly") and u < 0.15:  # กล้องสั่นตอนของล้ม/กระเด็น (ขยาย 3% ไว้ ขอบดำไม่โผล่)
            img = img.transform((W, H), I.AFFINE, (0.97, 0, W * 0.015 + math.sin(t * 90) * 8, 0, 0.97, H * 0.015 + math.cos(t * 70) * 5))
        fade = min(1.0, (t - self.scene_t[seg["scene"]]) / 0.4, (self.scene_end[seg["scene"]] - t) / 0.4)
        out = img.convert("RGB")
        return out if fade >= 1 else I.blend(I.new("RGB", (W, H)), out, max(0.0, fade))

    def render(self, segs, total, dst, progress=None, title=""):
        self.scene_t = {s["scene"]: s["t"] for s in reversed(segs)}
        self.scene_end = {}
        for s in segs:
            self.scene_end[s["scene"]] = s["t"] + s["dur"]
        cmd = [FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a", "-shortest",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dst)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        n, k = int(total * FPS), 0
        try:
            for i in range(n):
                t = i / FPS
                while k + 1 < len(segs) and t >= segs[k + 1]["t"]:
                    k += 1
                proc.stdin.write(self.frame(segs[k], t).tobytes())
                if progress and i % (FPS * 10) == 0:
                    report(progress, title, 10 + int(80 * i / n), f"วาดเฟรม {int(t // 60)}:{int(t % 60):02d} / {int(total // 60)}:{int(total % 60):02d}")
        finally:
            proc.stdin.close()
            proc.wait()
        if proc.returncode:
            raise RuntimeError("ffmpeg ต่อเฟรมไม่สำเร็จ")


def voice_items(plan, segs):
    """[(วินาที, ไฟล์เสียงโมจิ)] ตอนเปลี่ยนเป็นท่าที่มีอารมณ์ ห่างกันอย่างน้อย VOICE_GAP สลับแบบเสียงไม่ให้ซ้ำ ไม่มีไฟล์ = เงียบ"""
    out, last, used, prev = [], -99.0, {}, None
    for seg in segs:
        pose = seg["beat"]["pose"]
        emo = POSE_VOICE.get(pose)
        changed, prev = pose != prev, pose
        files = sorted(VOICE_DIR.glob(f"{emo}-*.m4a")) if emo else []
        if not files or not changed or seg["t"] < QUIET_START or seg["t"] - last < VOICE_GAP:
            continue
        used[emo] = used.get(emo, 0) + 1
        out.append((seg["t"] + 0.1, files[(used[emo] - 1) % len(files)]))
        last = seg["t"]
    return out


def mix(story, clip, voices, total):
    """เพลง piano วนเบาๆ ทั้งตอน (จางเข้า/ออก) + เสียงโมจิ"""
    ins = ["-i", str(story), "-stream_loop", "-1", "-i", str(MUSIC)]
    chain = [f"[1:a]atrim=0:{total:.2f},asetpts=PTS-STARTPTS,volume={MUSIC_GAIN}dB,afade=in:d=1.5,"
             f"afade=out:st={max(0.0, total - 2.5):.2f}:d=2.5[m]"]
    for k, (at, path) in enumerate(voices):
        ins += ["-i", str(path)]
        ms = int(at * 1000)
        chain.append(f"[{k + 2}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[v{k}]")
    chain.append("[m]" + "".join(f"[v{k}]" for k in range(len(voices))) +
                 f"amix=inputs={1 + len(voices)}:duration=first:normalize=0,alimiter=limit=0.95[a]")
    run([FFMPEG, "-y", "-v", "error", *ins, "-filter_complex", ";".join(chain), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", str(clip)])


def make_mochi(idea="", seconds=0, log=print, ai="auto", progress=None, **_):
    """คืน (path ของไฟล์ final, plan)"""
    idea = (idea or "").strip()
    seconds = seconds or AUTO_SECONDS
    lib = library()
    report(progress, idea[:60] or "โมจิ ตอนใหม่", 0, "เขียนบท")
    same = lambda d: (d / "idea.txt").is_file() and (d / "idea.txt").read_text(encoding="utf-8") == idea
    resume = [p.parent for p in sorted(OUT.glob("long-mochi-*/plan.json")) if same(p.parent)]
    seed = idea if idea else datetime.now().isoformat()
    # ชื่อขึ้นต้น long- = คลังคลิป/pending_clips รู้จักแล้ว · style.txt = mochi กัน make_longstory หยิบไปทำต่อผิดโหมด
    work = resume[0] if resume else OUT / ("long-mochi-" + hashlib.sha1(seed.encode()).hexdigest()[:10])
    work.mkdir(parents=True, exist_ok=True)
    (work / "idea.txt").write_text(idea, encoding="utf-8")
    (work / "style.txt").write_text("mochi", encoding="utf-8")
    plan = write_plan(work, idea, seconds, lib, ai, log)
    title = plan["title"]
    segs, total = timeline(plan, lib)
    report(progress, title, 8, f"ได้บทแล้ว {len(plan['scenes'])} ฉาก {len(segs)} จังหวะ ยาว {int(total // 60)}:{int(total % 60):02d}")
    story = work / "story.mp4"
    player = Player(plan, lib)
    player.render(segs, total, story, progress, title)
    report(progress, title, 92, "ใส่เพลงและเสียงโมจิ")
    clip = work / "recap.mp4"
    mix(story, clip, voice_items(plan, segs), total)
    mid = segs[len(segs) // 3]  # ปก = เฟรมช่วงต้นเรื่องตอนโมจิอยู่ในฉาก
    player.frame(mid, mid["t"] + mid["dur"] / 2).save(OUT / f"{work.name}.cover.png")
    report(progress, title, 95, "ย้ายไปโฟลเดอร์ final")
    out = finalize(clip, plan, work.name, "โมจิ", idea or title, "-")
    (OUT / f"{work.name}.cover.png").replace(out.with_name(out.stem + ".cover.png"))
    txt = out.with_suffix(".txt")
    rest = txt.read_text(encoding="utf-8").split("\n", 1)[1] if txt.is_file() else ""
    notes = [f"เรื่องย่อ: {plan.get('premise', '')}", "ภาพ: ท่าโมจิจากคลัง mochi-anime/loops (Wan 2.2 Apache-2.0 ในเครื่อง) + ห้อง/ของจาก mochi-anime/library (Codex) ขยับด้วยโค้ด",
             "เพลงและเสียงโมจิ: ElevenLabs แต่ง/สร้างให้ช่อง (แพ็กเกจเสียเงิน ใช้เชิงพาณิชย์ได้ ไม่ต้องใส่เครดิต)"]
    txt.write_text(nongmor.post_text(plan)
                   + "\n\n----- ข้างล่างนี้ไม่ต้องโพสต์ -----\n" + rest.lstrip("\n") + "\n" + "\n".join(notes) + "\n", encoding="utf-8")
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
    make_mochi(" ".join(sys.argv[1:]))
