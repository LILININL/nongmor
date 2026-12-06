"""สติ๊กแมนวาดสด (สไตล์ B5 Character Explainer จากสกิล stickman-video-director · ผู้ใช้ให้ผ่าน 2026-12-05 "AI เขียนภาพใหม่ทุกคลิป")
เสียง ElevenLabs พร้อมเวลาคำ -> AI (Sonnet) เขียนโค้ดภาพเวทีทีละช่วง ~45 วิ -> stickman/render.cjs ตรวจ/วาดทุกเฟรมใน sandbox -> ffmpeg
ใช้กับโหมดน้องหมอ (แนวตั้ง น้องหมอมุมขวาล่าง) และเรื่องเล่า (แนวนอน ผู้เล่าคือตัวเอก)"""
import array
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import nongmor
from recap import FFMPEG, STORY_EFFORT, STORY_MODEL, ask_ai, no_emoji, report

ROOT = Path(__file__).parent
KIT = ROOT / "stickman"  # ตัววาด Node (kit.cjs = เครื่องมือวาดที่ AI ใช้, render.cjs = sandbox + sharp)
POSES = KIT / "poses"  # ท่าน้องหมอตัดพื้นกรอบเดียวกัน (สร้างเองครั้งแรก, gitignore)
SFX = KIT / "sfx"  # เสียงประกอบ CC0 ไม่ต้องใส่เครดิต (ดู sfx/LICENSE.txt)
FONT = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "LeelaUIb.ttf"
FPS = 30
CHUNK = 45  # วินาทีต่อโค้ดภาพ 1 ช่วง (ยาวกว่านี้ AI เขียนรายละเอียดไม่ทั่ว)
SFX_DB = {"whoosh": -12, "pop": -10, "boing": -14, "click": -6, "ding": -14}
LAYOUT = {
    "doctor": {"width": 1080, "height": 1920, "stage": {"x": 40, "y": 300, "w": 1000, "h": 940}, "ground": 1215,
               "title": {"x": 60, "y": 215, "size": 82, "align": "left", "maxw": 960},
               "caption": {"x": 60, "y": 1450, "size": 62, "lineh": 96, "align": "left", "width": 560, "lines": 3},
               "presenter": {"x": 630, "y": 1290, "w": 420, "h": 610}},
    "story": {"width": 1920, "height": 1080, "stage": {"x": 60, "y": 150, "w": 1800, "h": 710}, "ground": 830,
              "title": {"x": 960, "y": 100, "size": 62, "align": "center", "maxw": 1400},
              "caption": {"cx": 960, "y": 950, "size": 54, "lineh": 78, "align": "center", "width": 1640, "lines": 2}},
}


# ---------- ตัววาด Node ----------
def node_cmd(args, job_dir):
    """render.cjs อ่านได้แค่โฟลเดอร์ตัววาดกับโฟลเดอร์งาน เขียนไฟล์/เปิดโปรแกรม/สร้างโค้ดจากสตริงไม่ได้ (โค้ดภาพมาจาก AI)"""
    if not (KIT / "node_modules" / "sharp").is_dir():
        subprocess.run([shutil.which("npm") or "npm", "install", "--no-audit", "--no-fund"], cwd=KIT, check=True, capture_output=True)
    return [shutil.which("node") or "node", "--no-warnings", "--permission", f"--allow-fs-read={KIT}{os.sep}*",
            f"--allow-fs-read={Path(job_dir).resolve()}{os.sep}*", "--allow-addons", "--disallow-code-generation-from-strings",
            "--max-old-space-size=2048", str(KIT / "render.cjs"), *map(str, args)]


def poses():
    """ทุกท่าน้องหมอ (มีคู่ปากปิด = ขยับปากได้) ตัดพื้น ครอปกรอบเดียวกัน สลับท่าแล้วตัวไม่กระโดด ทำครั้งเดียว"""
    meta = POSES / "poses.json"
    if meta.is_file():
        return json.loads(meta.read_text(encoding="utf-8"))
    from PIL import Image, ImageChops, ImageDraw
    keyed = {}
    for p in sorted((nongmor.STUDIO / "assets" / "poses").glob("*.png")):
        img = Image.open(p).convert("RGB")
        for xy in ((0, 0), (img.width - 1, 0), (0, img.height - 1), (img.width - 1, img.height - 1)):
            if img.getpixel(xy) != (255, 0, 255):
                ImageDraw.floodfill(img, xy, (255, 0, 255), thresh=40)
        alpha = ImageChops.difference(img, Image.new("RGB", img.size, (255, 0, 255))).convert("L").point(lambda v: 255 if v else 0)
        out = Image.new("RGB", img.size, "white")
        out.paste(img, mask=alpha)
        out = out.convert("RGBA")
        out.putalpha(alpha)
        keyed[p.stem] = out
    size = max({im.size for im in keyed.values()}, key=lambda s: sum(im.size == s for im in keyed.values()))
    keyed = {k: im for k, im in keyed.items() if im.size == size and im.getbbox()}  # ภาพขนาดแปลก = ครอปร่วมไม่ได้ ข้าม
    boxes = [im.getbbox() for im in keyed.values()]
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    POSES.mkdir(parents=True, exist_ok=True)
    for name, im in keyed.items():
        im.crop(box).save(POSES / f"{name}.png")
    info = {"width": box[2] - box[0], "height": box[3] - box[1], "names": sorted(keyed)}
    meta.write_text(json.dumps(info), encoding="utf-8")
    return info


# ---------- เสียงพร้อมเวลาคำ ----------
def speak_timed(text, cache, voice=None, settings=None, prev="", nxt=""):
    """ElevenLabs /with-timestamps (เครดิตเท่าเสียงปกติ) เก็บ JSON ไว้ รันซ้ำไม่เสียเครดิต · รุ่นไม่รับค่า = ตัดออกทีละขั้นแบบ nongmor.speak"""
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    bodies = list(dict.fromkeys([nongmor.speak_body(text, settings, prev, nxt), nongmor.speak_body(text, None, prev, nxt), nongmor.speak_body(text)])) + [nongmor.speak_body(text)]  # ท้ายสุดส่งซ้ำอีกครั้ง: ElevenLabs บล็อกข้อความ (403 content_against_policy) แบบสุ่ม ส่งข้อความเดิมรอบหลังผ่าน (คลิปลุงตัดผม 2026-12-06)
    for i, body in enumerate(bodies):
        req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{voice or nongmor.VOICE_ID}/with-timestamps?output_format=mp3_44100_128",
                                     body, headers={"xi-api-key": nongmor.api_key(), "Content-Type": "application/json"})
        try:
            got = json.loads(urllib.request.urlopen(req, timeout=180).read())
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode('utf-8', 'replace')
            if (e.code in (400, 422) or 'content_against_policy' in msg) and i < len(bodies) - 1:
                continue
            raise RuntimeError(f"ElevenLabs ทำเสียงไม่ได้ ({e.code}): {msg[:300]}") from None
    cache.write_text(json.dumps(got), encoding="utf-8")
    return got


MARKS = re.compile(r"[\u0E31\u0E34-\u0E3A\u0E47-\u0E4E]")  # สระบน/ล่าง วรรณยุกต์ (ไม่นับความยาว)
PUNCT = re.compile(r"[!?…,.\"'“”()]+")


def chunks(text, key=""):
    """ซับเป็นวลีสั้นๆ (ตัดคำด้วย pythainlp รวมให้ยาว ~6 ตัว) คำเด่นของประโยคเป็นก้อนเดียว"""
    parts = [(text, False)]
    if key and key in text:
        a, _, b = text.partition(key)
        parts = [(a, False), (key, True), (b, False)]
    out = []
    for part, is_key in parts:
        if is_key:
            out.append({"text": key, "key": True})
            continue
        cur = ""
        for tok in nongmor._thai_tokens(part)[0]:
            if tok.isspace():
                if cur:
                    out.append({"text": cur, "key": False})
                cur = ""
                continue
            if PUNCT.fullmatch(tok) and not cur and out:  # เครื่องหมายติดคำก่อนหน้า
                out[-1]["text"] += tok
                continue
            cur += tok
            if len(MARKS.sub("", cur)) >= 6:
                out.append({"text": cur, "key": False})
                cur = ""
        if cur:
            out.append({"text": cur, "key": False})
    return out


def timed(words, got, t0, length):
    """เวลาคำจากตัวอักษรที่ ElevenLabs อ่านจริง · คำที่หาไม่เจอ (เช่นตัวเลขที่แปลงเป็นคำอ่าน) แบ่งเวลาตามจำนวนตัวอักษร"""
    al = got.get("alignment") or {}
    chars = "".join(al.get("characters") or [])
    starts, ends = al.get("character_start_times_seconds") or [], al.get("character_end_times_seconds") or []
    cursor = 0
    for w in words:
        needle = PUNCT.sub("", w["text"])
        at = chars.find(needle, cursor) if needle else -1
        if at >= 0 and at + len(needle) - 1 < len(ends):
            w["start"], w["end"] = starts[at], ends[at + len(needle) - 1]
            cursor = at + len(needle)
        else:
            w["start"] = w["end"] = None
    first = next((s for s, c in zip(starts, chars) if not c.isspace()), 0.0)
    last = max(ends) if ends else length
    i = 0
    while i < len(words):  # เติมช่วงที่หาไม่เจอ ระหว่างคำที่รู้เวลา
        if words[i]["start"] is not None:
            i += 1
            continue
        j = i
        while j < len(words) and words[j]["start"] is None:
            j += 1
        a = words[i - 1]["end"] if i else first
        b = words[j]["start"] if j < len(words) else last
        size = [max(1, len(MARKS.sub("", w["text"]))) for w in words[i:j]]
        span, acc = max(0.05, b - a), 0
        for w, k in zip(words[i:j], size):
            w["start"] = a + span * acc / sum(size)
            acc += k
            w["end"] = a + span * acc / sum(size)
        i = j
    for w in words:
        w["start"], w["end"] = round(t0 + w["start"], 3), round(t0 + w["end"], 3)
    return words


def voice_track(work, lines, voice=None, settings=None, lead=0.4, log=print, progress=None, title="", pct=(5, 35)):
    """lines = [{"text", "key", "gap"}] -> (words, sentences, levels, wav, total)"""
    folder = work / "stick" / "voice"
    folder.mkdir(parents=True, exist_ok=True)
    pcm, words, sents = bytearray(b"\0\0" * int(44100 * lead)), [], []
    for i, line in enumerate(lines):
        text = line["text"]
        tag = nongmor.tts_text(text) + "|" + (voice or "") + "|" + json.dumps(settings or {}, sort_keys=True)
        cache = folder / f"{hashlib.sha1(tag.encode()).hexdigest()[:12]}.json"
        got = speak_timed(text, cache, voice, settings, lines[i - 1]["text"] if i else "", lines[i + 1]["text"] if i + 1 < len(lines) else "")
        mp3 = cache.with_suffix(".mp3")
        mp3.write_bytes(base64.b64decode(got["audio_base64"]))
        data = subprocess.run([FFMPEG, "-v", "error", "-i", str(mp3), "-f", "s16le", "-ac", "1", "-ar", "44100", "-"],
                              capture_output=True, check=True).stdout
        t0, length = len(pcm) / 88200, len(data) / 88200
        ws = timed(chunks(text, line.get("key") or ""), got, t0, length)
        idx = list(range(len(words), len(words) + len(ws)))
        words += ws
        sents.append({"start": ws[0]["start"] if ws else round(t0, 3), "end": ws[-1]["end"] if ws else round(t0 + length, 3),
                      "text": text, "key": line.get("key") or "", "words": idx, **{k: line[k] for k in ("mood", "scene") if k in line}})
        pcm += data + b"\0\0" * int(44100 * line.get("gap", 0.3))
        report(progress, title, pct[0] + int((pct[1] - pct[0]) * (i + 1) / len(lines)), f"พากย์เสียง {i + 1}/{len(lines)} ประโยค")
    for a, b in zip(words, words[1:]):  # เวลาคำไม่ทับกัน
        a["end"] = min(a["end"], b["start"])
    wav = work / "stick" / "voice.wav"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "s16le", "-ac", "1", "-ar", "44100", "-i", "-", str(wav)], input=bytes(pcm), check=True)
    samples, per = array.array("h", bytes(pcm)), 44100 // FPS
    rms = [(sum(s * s for s in samples[k:k + per]) / per) ** .5 for k in range(0, len(samples), per)]
    top = sorted(rms)[int(len(rms) * .95)] or 1
    return words, sents, [round(min(1, r / top), 3) for r in rms], wav, len(pcm) / 88200


def layout(words, sents, cfg):
    """ซับเป็นกลุ่มตามประโยค ไม่เกิน cfg["lines"] บรรทัด กว้างไม่เกิน cfg["width"]"""
    try:
        from PIL import ImageFont
        font = ImageFont.truetype(str(FONT), cfg["size"])
        measure = font.getlength
    except Exception:  # ไม่มีฟอนต์ (เครื่องอื่น) ประมาณความกว้าง
        measure = lambda s: len(MARKS.sub("", s)) * cfg["size"] * .68  # เผื่อกว้าง แคบไปซับทับกัน
    groups = []
    for s in sents:
        lines, cur, width = [], [], 0
        for i in s["words"]:
            w = measure(words[i]["text"]) + (24 if words[i]["key"] else 0)
            words[i]["width"] = round(w, 1)
            if cur and width + w > cfg["width"]:
                lines.append(cur)
                cur, width = [], 0
            cur.append(i)
            width += w + 10
        if cur:
            lines.append(cur)
        groups += [{"lines": lines[k:k + cfg["lines"]]} for k in range(0, len(lines), cfg["lines"])]
    return groups


# ---------- AI เขียนโค้ดภาพ ----------
API_DOC = """Colors: INK PAPER WHITE RED PINK GLASS GRAY YELLOW BLUE GREEN BROWN SKIN
Timing: q(t,a,b,ease='out') -> 0..1 progress between times a and b (ease: 'linear','in','out','io','back' = overshoot pop)
  pulse(t,c,w=.12) -> bump 0..1 around time c · wave(t,freq,amp) -> sine · clamp(x,a=0,b=1) · mix(a,b,u) · rnd(i) -> fixed pseudo-random 0..1 · shake(t,at,amp=8,dur=.2) -> x offset
Placing: G(x,y,scale,rotateDeg,body,opacity=1) translate+rotate+scale a drawing made around 0,0 (returns '' when scale or opacity <= 0) · FLIP(body) mirror left-right
Shapes: P(d,w=8,fill='none',stroke=INK) path · C(x,y,r,fill=INK,strokeW=0,stroke=INK) · R(x,y,w,h,fill=WHITE,strokeW=8,stroke=INK,radius=12) · L([[x,y],...],w=18,color=INK) polyline
  T(text,x,y,size=44,color=INK,anchor='middle') bold Thai text (escaped for you)
Scenery: backdrop(kind,x,y,w,h,groundY,t,seed=1) -> a soft painted-looking scene filling the box (draw it FIRST, before people; with a backdrop do not draw ground())
  kind: town (street of houses, paved) | park (hills, trees, grass path) | room (home: window, picture, plant, wooden floor) | night (houses with lit windows, stars, moon) | sea (beach, waves) | class (blackboard, clock)
  pass the stage box (left, top, width, height) and the ground line: backdrop('town',stageLeft,stageTop,stageWidth,stageHeight,groundY,t)
People: actor({who,pose,x,y,s,t,flip,lift,rot,opacity}) -> one cute watercolor chibi character drawn as a COMPLETE painting in that pose (arms and legs are part of the picture: you choose a pose, you never bend limbs)
  x,y = the point between the FEET on the ground: put y = groundY. An adult at s=1 is about 400 px tall (kids ~0.7 of that, old people ~0.95); the head is about 40% of the height.
  pose: 'stand' (relaxed, smiling) | 'talk' (one open hand explaining, mouth open) | 'point' (arm stretched to the RIGHT) | 'hips' (hands on hips, confident) | 'cross' (arms crossed, frowning) |
        'wave' (waving high, laughing) | 'heart' (hand on the heart, sad touched) | 'cover' (both hands over the face, crying) | 'sit' (sitting on a low seat, hands on knees) |
        'walk' (walking to the right; steps animate by themselves) | 'hold' (both hands holding something small in front of the chest, looking at it) | 'crouch' (down on one knee reaching to the ground at the LEFT) |
        'hug' (arms opened to the RIGHT to hug) | 'sad' (slumped, head down, tired) | 'jump' (jumps for joy by itself: rises and lands within ~0.8 s after the pose starts)
        plus the story's extra poses listed under Cast (an action with its object already drawn in the hands, e.g. 'phone', 'carrypot'): only for that who.
  Faces come with the pose (stand smiles, cover cries, cross frowns, sad droops): pick the pose that shows the feeling of the moment.
  flip:true mirrors the character (point/hug/walk/crouch then face the other way). Two people talking face each other: the one on the left faces right (default), the one on the right uses flip:true.
  t: ALWAYS pass the current time (breathing, the little bounce when the pose changes, walking steps).
  KEYFRAMES: pose, x, y, s and lift may be [[time,value],...]: pose:[[2.1,'stand'],[3.4,'wave']] switches pose on the word (with a small springy bounce); x:[[4,300],[6,900]] with pose 'walk' walks there (faces the walking direction by itself).
  lift = px above the ground (being lifted, floating); rot = whole body tilt around the feet in degrees (falling, slipping); opacity 0..1 (fading in/out).
  actorPoint(sameOpts,'hand'|'neck'|'top'|'seat') -> [x,y] on screen: 'hand' = the holding hand of hold/heart/point/hug/crouch (put the held prop THERE), 'neck' = under the chin (a person WEARING the barber cape: actor({...,wear:'cape'}) - never place prop('cape') over a head), 'top' = above the head (bubbles, marks), 'seat' = under the bottom (put a stool there for 'sit').
  close-ups: a larger s (keep the whole character inside the stage).
Props: prop(name,x,y,s=1,{rot,flip,opacity,center,top}) -> a watercolor object painted in the SAME style as the characters, real size next to a person of the same s; x,y = bottom-center of the object (center:true = its middle, for things held in the hand; top:true = its top edge, for things hanging).
  name: stool chair table bed sofa door lamp plant scissors bowl cup phone letter gift box bag book umbrella coin frame flowers cape heart cat
  Size is fixed by the real object (s is clamped to 0.2-2.5): a heart or coin stays small, a door is taller than a person. propSize(name,s) -> [w,h] px.
  Furniture stands on the ground line behind people (draw it BEFORE the actor who sits/stands at it). Use ONLY these props for physical things: never draw objects yourself with P/R/C/L.
Acting timing: track(t, [[time, value, ease], ...]) keyframes (absolute times; value = number or array such as an angle preset or a hand point; ease of a row = how it moves INTO that row: 'out' fast start, 'in' accelerate, 'back' overshoot, 'io', 'linear')
  spring(t,t0,f=2.2,d=6) -> 1 at t0 decaying wobble to 0 (use after an impact: sy=1-.25*spring(...), props that keep shaking) · hop(t,t0,dur) -> 0..1..0 arc for jumps and throws
Effects (drawn around 0,0, place with G; keep them small, they are accents, not objects): burst(r,color=RED,k=10) impact lines · sparkle(r) · ring(r,u,color) expanding ring · speed(len,k) speed lines
  qmark() · exclaim() · tear() · sweat() · zz(t) · arrow(x1,y1,x2,y2,u,color=RED,w=9,bend=0) absolute coords, drawn out by u, bend = sideways curve in px
  bubble(text,w=260,h=110,tail='down'|'left'|'right') speech bubble · sign(text,w=320,h=120,fill=YELLOW)"""

EXAMPLE = r"""const GY=960,S=1.25;
function scold(t){ // 2.0-6.4 'Dad said nothing. That night I heard snip, snip' (setup, reaction on the key word, hold)
  if(t<2.0||t>=6.4)return '';
  let s=backdrop('room',60,150,1800,820,GY,t);
  s+=actor({who:'father',x:1250,y:GY,s:S,t,flip:true,pose:[[2.0,'cross'],[3.3,'sad']]});        // dad turns quiet on 'nothing'
  s+=actor({who:'man',x:[[2.0,520],[2.0,520],[3.6,520],[4.6,760]],y:GY,s:S,t,pose:[[2.0,'talk'],[3.6,'walk'],[4.6,'stand']]});
  if(t>4.8){const o={who:'man',x:760,y:GY,s:S,t,pose:'stand'},[hx,hy]=actorPoint(o,'top');
    s+=G(hx+60,hy-20,pop(t,4.8),0,bubble('ฉึบ',200,100,'left'));}                                 // the sound pops above his head on 'snip'
  return s;   // same room continues in the next beat: no slide, no zoom of the whole stage
}
function scissors(t){ // 6.1-9.6 close-up: the old scissors in dad's hands under the lamp
  if(t<6.1||t>=9.6)return '';
  const o={who:'father',x:960,y:GY,s:1.9,t,pose:'hold'},[hx,hy]=actorPoint(o,'hand');
  let s=backdrop('night',60,150,1800,820,GY,t)+prop('lamp',700,GY,1.9);
  s+=actor({...o,opacity:q(t,6.1,6.4)})+prop('scissors',hx,hy,1.9,{center:true,rot:-10+4*wave(t,1.2,1)});
  if(t>7.2)s+=G(hx+40,hy-60,1,0,sparkle(26),pulse(t,7.4,.3));
  return s;
}
function draw(t){ return scold(t)+scissors(t); }"""

STAGE_PROMPT = """You are the animation director of a hand-drawn explainer video (pen-and-wash sketch scenery drawn in code, cute watercolor chibi characters, each pose a complete painting, watercolor props from a library, one red accent; the people ACT like the characters of a good cartoon).
Write the JavaScript that draws the STAGE for part [[PART]] of the video. The host program already draws the paper, the big chapter title above the stage and the word-by-word captions[[PRESENTER]]; you draw only the stage.

Canvas [[W]]x[[H]] px. Stage = x [[SX]]..[[SX2]], y [[SY]]..[[SY2]] (anything outside is clipped). Suggested ground line y=[[GROUND]].
Video: [[CONTEXT]]

Timeline of this part. Times are absolute seconds; draw(t) is called for every frame from t=[[T0]] to t=[[T1]].
Word times show when each word is spoken (word@start):
[[TIMELINE]]

DIRECTING RULES (most important)
1. Lead-visual relay: at every moment exactly ONE big lead visual owns the stage and shows literally what the voice says right now. When the next idea starts (use the word times), the old lead exits (slide off or shrink, 0.25-0.35 s) while the new one enters (pop in with 'back' easing, 0.25-0.3 s). Change the lead visual at least once per sentence; long sentences get 2-3 beats.
   NEVER move, scale, slide or fade the whole stage or the backdrop (no camera zoom, no wipe): that flashes the whole picture and hurts the eyes. Inside the same place the backdrop and the people stay put and only the lead thing changes (a pose, a prop, an effect); a new place is a plain cut (the new backdrop simply starts).
2. Place: when the voice tells what happens somewhere (home, street, park, school, beach, night), stand the people in a backdrop() of that place and keep the SAME backdrop while the place stays the same (no flicker between beats); for abstract ideas (a brain, a heart, a growing box) you may use the plain paper or keep the last place.
   Concrete metaphors, not decoration: show the thing itself (a brain lighting up, a heart cracking, a clock spinning, coins flying, two people turning away). Every beat must be understandable with the sound off.
3. People ACT by changing pose ON the key word (pose keyframes): nobody keeps the same pose for more than ~3 s while things happen; the pose shows the feeling (talk when speaking, cover when crying, heart when touched, sad when hurt, wave/jump when happy, point at the thing).
   They move with intent: walk to someone (pose 'walk' + x keyframes), sit on a stool, crouch to pick something up, hold the object in the 'hold' pose with prop(...) at actorPoint(o,'hand').
   Each event: setup -> a clear pose change on the key word -> a readable hold -> exit. Always pass t.
4. Big and readable on a phone: the lead person should use 55-85% of the stage height (an adult at s=1 is about 400 px from head top to feet: choose s from the stage height). Never tiny scattered icons. At most 3-4 things on stage at once.
   Never overlap: people stand apart (at least ~0.35*400*s px between their feet), nothing ever covers a face (a cape hangs from actorPoint(o,'neck'), never over the head), effects and bubbles go beside or above heads, held props go exactly at actorPoint(...,'hand'); furniture fits the place (a bed only in a room).
5. Motion with intent, synced to the stressed words: things land exactly on the key word time, with burst / ring / squash / shake accents; idle things breathe with a small wave() bob. No constant random jitter.
6. Color: the painted people over the soft backdrop or paper; RED only for the one thing that matters in a beat; YELLOW/BLUE/GREEN/PINK sparingly for props.
   Fit: every person, prop, bubble and effect stays fully inside the stage (check its width and height against the stage box, e.g. head top = y-400*s); zoom with s, never past the edges.
7. Text on the stage only rarely: at most 1-3 Thai words via T(), sign() or bubble(). Never English letters, never emoji, never repeat the caption sentence.
8. [[TONE]]
9. The stage is never empty: the last beat holds until t=[[T1]].

HELPER API (already in scope; every function returns an SVG string):
[[API]]

EXAMPLE (two beats of a family story; 1920x1080 canvas, stage x 60..1860, y 150..970, ground y=960; use YOUR canvas, stage and cast):
[[EXAMPLE]]

CODE RULES
- Define: function draw(t){ ... return svgString; } You may add helper functions and constants above it.
- Pure function of t: no Math.random (use rnd(i)), no Date, no state that changes between frames, no loops over more than ~200 items.
- Every beat helper starts with if(t<START||t>=END)return ''; (BOTH bounds) or it stays on screen for the whole part (track() before its first row returns the first value, so a forgotten start bound shows the prop from t=0).
- Use ONLY single quotes or backticks for JS strings, never double quotes (the code travels inside JSON). Use single quotes for SVG attributes inside strings too.
- No require, import, fetch, eval, Function, process, setTimeout. Under ~220 lines.

Answer with JSON only:
{"titles": [[start, end, "short Thai chapter headline"]], "sfx": [[time, "whoosh"]], "shakes": [time], "code": "function draw(t){...}"}
- titles: 1-3 Thai headlines (max 18 characters each) covering [[T0]]-[[T1]] with no gaps; they name the idea of that stretch like a chapter title, never copy the caption
- sfx: [[SFX]]
- shakes: 0-2 times of the hardest hits"""

FIX_PROMPT = """The stage code below (part of a stickman explainer video) failed the automatic check:
ERROR: [[ERROR]]

Rules recap: define function draw(t) returning an SVG string for every t from [[T0]] to [[T1]]; only the helper API shown below is in scope;
use only single quotes or backticks for strings (no double quotes); pure function of t; the stage must never be empty.
HELPER API:
[[API]]

CODE:
[[CODE]]

Fix the problem (keep the same visuals and timing) and answer with JSON only: {"code": "function draw(t){...}"}"""

TONE = {"doctor": "Tone: a curious, playful, fast-paced explainer for kids and teens; comic exaggeration is welcome.",
        "story": ("Tone: an emotional FIRST-PERSON story told by its protagonist. Gentle, readable motion; no comic bounces or pancake gags in sad "
                  "moments, but people still act: feelings shown by the pose (cover, heart, sad, hug, sit, crouch, slow walk away). The protagonist appears in "
                  "most beats and always looks the same (see cast). Use the scene mood given in the timeline.")}
SFX_RULE = {"doctor": "4-10 short accents exactly on visual hits: pop = something appears, whoosh = big entrance/exit, boing = funny bounce, click = a press/tap, ding = a reveal",
            "story": "always [] (this video has piano music only)"}


def cast_looks(plan):
    """ตัวละครเรื่องเล่า -> ตัวการ์ตูนหุ่นเชิดคงที่ทุกช่วง (ช่วงต่างๆ ให้ AI เขียนพร้อมกัน ต้องหน้าตาเดียวกัน)
    เลือกตัวในคลัง stickman/cast/ ตามเพศ+วัย ไม่ซ้ำกันจนกว่าตัวในกลุ่มนั้นจะหมด"""
    chars = list(plan.get("characters") or [])
    lead = plan.get("narrator")
    chars.sort(key=lambda c: c["id"] != lead)
    out, used = [], set()
    pool = {(True, "old"): ["grandma"], (False, "old"): ["grandpa"], (True, "kid"): ["girl"], (False, "kid"): ["boy"],
            (True, "adult"): ["woman", "mother"], (False, "adult"): ["man", "father"]}
    parent = re.compile(r"\b(mother|mom|mum|aunt|wife|father|dad|uncle|husband|parent)\b")
    for c in chars:
        look = (c.get("look") or "").lower()
        if re.search(r"\b(cat|kitten)\b", look):
            out.append(f"- {c['id']} ({c['name']}): a cat -> prop('cat',x,groundY,s)  // look: {look[:120]}")
            continue
        # อายุจากตัวเลขก่อน ("15-year-old" / "middle-aged" เคยถูกอ่านเป็นคนแก่ ทั้งเรื่องกลายเป็นปู่หมด)
        n = re.search(r"(\d{1,2})[- ]years?[- ]old|\bin (?:his|her) (\d)0s\b|\babout (\d{1,2})\b", look)
        n = next(int(g) * (10 if i == 1 else 1) for i, g in enumerate(n.groups()) if g) if n else None
        old = n >= 60 if n else bool(re.search(r"\b(elderly|grand\w*|senior|old (?:man|woman|lady)|white-haired)\b", look))
        kid = n < 13 if n else bool(re.search(r"\b(child|kid|toddler|little (?:boy|girl))\b", look)) or (
            bool(re.search(r"\b(boy|girl|son|daughter)\b", look)) and not re.search(r"\b(man|woman|adult|teen\w*)\b", look))
        if c["id"] == lead and plan.get("narrator_age") in ("old", "young", "adult"):  # ผู้เล่า: ใช้วัยที่บทระบุ
            old, kid = plan["narrator_age"] == "old", plan["narrator_age"] == "young"
        female = bool(re.search(r"\b(woman|girl|female|mother|mom|grandma|grandmother|lady|aunt|sister|daughter|wife)\b", look)) or (
            c["id"] == lead and plan.get("narrator_gender") == "female")
        age = "old" if old else "kid" if kid else "adult"
        # ผู้ใหญ่วัยกลางคน (40+/ลุง/ป้า/พ่อ/แม่/ผมหงอก) = father/mother ก่อน, หนุ่มสาว = man/woman ก่อน (ลุงเอก 55 ปีเคยได้ตัวหนุ่ม ส่วนภูอายุ 25 ได้ตัวพ่อ)
        mature = n >= 40 if n else bool(parent.search(look) or re.search(r"middle-aged|gray|grey", look) or re.search(r"ลุง|ป้า|พ่อ|แม่", c.get("name") or ""))
        names = pool[female, age][::-1] if age == "adult" and mature else pool[female, age]
        who = next((w for w in names if w not in used), names[0])
        used.add(who)
        opts = f"who:'{who}'"
        out.append(f"- {c['id']} ({c['name']}){' = the narrator, I' if c['id'] == lead else ''}: actor({{...,{opts}}})  // look: {look[:120]}")
    return "\n".join(out) or "- (no fixed cast)"


BASIC_POSES = "stand talk point hips cross wave heart cover sit walk walk1 walk2 hold crouch hug sad jump".split()
MAX_NEW_POSES = 4  # ท่าใหม่ต่อเรื่อง (Codex แผ่นละตัวละคร) คุมค่าใช้จ่าย คลังโตขึ้นทุกเรื่องจนแทบไม่ต้องวาดเพิ่ม
POSE_PICK = """You direct a cartoon of this Thai first-person story. Every character is a ready-made full-body drawing: the animator can only show poses that exist as drawings.
Story lines in order:
[[LINES]]
Characters (id -> drawing who):
[[CAST]]
Basic poses every character has: stand talk point hips cross wave heart cover sit walk hold crouch hug sad jump.
Extra poses already drawn (who: name = description):
[[EXTRA]]
Find the moments where the narration describes a concrete physical action that no basic pose shows (examples: staring at a phone screen, lifting a rice pot, sweeping the floor, eating with a spoon, writing a letter, washing dishes). For each action:
- if an extra pose of that who already fits, put it in "use";
- otherwise put it in "new": at most [[MAX]] in total (the most visible, story-important actions first), for at most 2 different who.
Return JSON only: {"use":[{"who":"man","pose":"phone"}],"new":[{"who":"man","name":"carrypot","desc":"..."}]}
name: 3-12 lowercase English letters, a short verb-object such as phone, carrypot, sweep, eatrice.
desc: one English sentence for an illustrator describing the full-body pose, with the object drawn in the hands as part of the pose, e.g. "standing slightly bent, lifting a large aluminium rice pot with both hands in front of the belly, looking down at it". No furniture, vehicles or other people in the pose; the object stays within the figure's width."""


def story_poses(plan, work, cast, ai, log):
    """ท่าเพิ่มตามการกระทำในบท (จ้องจอโทรศัพท์ ยกหม้อข้าว): ใช้ท่าที่คลังเคยวาดแล้วก่อน ขาดค่อยให้ Codex วาด -> บรรทัดบอก AI เขียนฉาก
    เก็บผลใน work/poses.json (กดทำต่อไม่ถามซ้ำ) · พังตรงไหนก็คืน "" ใช้ท่าพื้นฐานไป"""
    saved = work / "poses.json"
    if saved.is_file():
        return saved.read_text(encoding="utf-8")
    ids = dict(re.findall(r"^- (\w+) .*?who:'(\w+)'", cast, re.M))
    pdir = KIT / "cast" / "poses"
    lib = {w: json.loads((pdir / w / "poses.json").read_text(encoding="utf-8")) for w in set(ids.values()) if (pdir / w / "poses.json").is_file()}
    if not lib:
        return ""
    extra = "\n".join(f"{w}: {n} = {m['desc']}" for w, ms in lib.items() for n, m in ms.items() if m.get("desc")) or "(none yet)"
    lines = "\n".join(line for s in plan["scenes"] for line in s["lines"])
    try:
        got = ask_ai(fill(POSE_PICK, LINES=lines, CAST=cast, EXTRA=extra, MAX=MAX_NEW_POSES), ai, web=False, log=log)
    except Exception as e:
        log(f"เลือกท่าตามบทไม่สำเร็จ ({str(e)[:120]}) · ใช้ท่าพื้นฐาน")
        return ""
    have = {(u.get("who"), u.get("pose")) for u in got.get("use") or [] if isinstance(u, dict)}
    have = {(w, p) for w, p in have if w in lib and p in lib[w] and p not in BASIC_POSES}
    new = {}
    for it in got.get("new") or []:
        w, name, desc = (it.get("who"), str(it.get("name") or "").lower(), str(it.get("desc") or "").strip()) if isinstance(it, dict) else (None, "", "")
        if w not in lib or not re.fullmatch(r"[a-z]{3,12}", name) or not desc or name in BASIC_POSES or sum(map(len, new.values())) >= MAX_NEW_POSES:
            continue
        if name in lib[w]:  # ชื่อนี้มีแล้ว = ใช้ของเดิม
            have.add((w, name))
        elif w in new or len(new) < 2:
            new.setdefault(w, {})[name] = desc[:300]
    drew = not new
    if new:
        sys.path.insert(0, str(KIT / "cast"))
        import make_poses
        log("ให้ Codex วาดท่าใหม่ตามบท: " + " · ".join(w + ": " + ", ".join(d) for w, d in new.items()))
        with ThreadPoolExecutor(len(new)) as ex:
            for w, names in zip(new, ex.map(lambda w: make_poses.draw_extra(w, new[w], log), new)):
                have |= {(w, n) for n in names}
                lib[w] = json.loads((pdir / w / "poses.json").read_text(encoding="utf-8"))
                drew = drew or bool(names)
    out = "\n".join(f"- who:'{w}' pose:'{p}' = {lib[w][p]['desc']}" for w, p in sorted(have))
    out = ("Extra poses drawn for this story (use them as pose:'name' for that who, ON the words that describe the action; "
           "the object is already in the picture, never add a prop for it):\n" + out) if out else ""
    if drew:  # Codex วาดไม่ได้เลย (โควตาหมด) = ไม่จำผล กดทำต่อทีหลังจะลองวาดใหม่
        saved.write_text(out, encoding="utf-8")
    return out


def parts(sents, total):
    """แบ่งประโยคเป็นช่วงละ ~CHUNK วิ -> [(t0, t1, [ดัชนีประโยค])] (ช่วงแรกเริ่ม 0 ช่วงสุดท้ายจบท้ายคลิป)"""
    groups, cur = [], []
    for i, s in enumerate(sents):
        if cur and s["end"] - sents[cur[0]]["start"] > CHUNK:
            groups.append(cur)
            cur = []
        cur.append(i)
    if cur:
        groups.append(cur)
    starts = [0.0] + [max(0.0, sents[g[0]]["start"] - 0.15) for g in groups[1:]]
    return [(starts[k], starts[k + 1] if k + 1 < len(starts) else total, g) for k, g in enumerate(groups)]


def timeline(sents, words, idx):
    out = []
    for i in idx:
        s = sents[i]
        extra = (f"  key word: {s['key']}" if s.get("key") else "") + (f"  scene mood: {s['mood']}" if s.get("mood") else "")
        out.append(f"S{i} [{s['start']:.2f}-{s['end']:.2f}] {s['text']}{extra}\n   words: " +
                   " ".join(f"{words[w]['text']}@{words[w]['start']:.2f}" for w in s["words"]))
    return "\n".join(out)


def fill(template, **kv):
    for k, v in kv.items():
        template = template.replace(f"[[{k}]]", str(v))
    return template


def write_part(folder, k, prompt, ai, log):
    """โค้ดภาพ 1 ช่วง (มีไฟล์แล้ว = รอบก่อนพังกลางทาง ใช้ของเดิม ไม่เสียโควตา AI ซ้ำ)"""
    meta = folder / f"part-{k}.json"
    if meta.is_file() and (folder / f"scene-{k}.js").is_file():
        return json.loads(meta.read_text(encoding="utf-8"))
    got = ask_ai(prompt, ai, web=False, log=log, model=STORY_MODEL, effort=STORY_EFFORT)
    code = str(got.get("code") or "")
    if "function draw" not in code:
        raise RuntimeError("AI ไม่ได้ส่งโค้ดภาพมา")
    (folder / f"scene-{k}.js").write_text(code, encoding="utf-8")
    meta.write_text(json.dumps({k2: got.get(k2) or [] for k2 in ("titles", "sfx", "shakes")}, ensure_ascii=False), encoding="utf-8")
    return json.loads(meta.read_text(encoding="utf-8"))


def stage_code(folder, job, plist, sents, words, context, kind, ai, log):
    """ให้ AI เขียนโค้ดภาพทุกช่วงพร้อมกัน -> ตรวจใน sandbox -> พังแก้ 1 รอบ -> ยังพัง = ภาพสำรอง (คนพูด + คำเด่น)"""
    cfg = LAYOUT[kind]
    st = cfg["stage"]
    presenter = (", and Nong Mor (the channel's chibi doctor-kid presenter) standing in the bottom-right corner below the stage; "
                 "never draw her" if kind == "doctor" else "")
    prompts = [fill(STAGE_PROMPT, PART=f"{k + 1}/{len(plist)} ({t0:.1f}-{t1:.1f}s)", PRESENTER=presenter, W=cfg["width"], H=cfg["height"],
                    SX=st["x"], SX2=st["x"] + st["w"], SY=st["y"], SY2=st["y"] + st["h"], GROUND=cfg["ground"], CONTEXT=context,
                    T0=f"{t0:.2f}", T1=f"{t1:.2f}", TIMELINE=timeline(sents, words, idx), TONE=TONE[kind], API=API_DOC,
                    EXAMPLE=EXAMPLE, SFX=SFX_RULE[kind]) for k, (t0, t1, idx) in enumerate(plist)]
    log(f"ให้ AI เขียนโค้ดภาพสติ๊กแมน {len(plist)} ช่วงพร้อมกัน...")

    def one(k):
        try:
            return write_part(folder, k, prompts[k], ai, log)
        except Exception as e:
            log(f"ช่วง {k + 1}: AI เขียนโค้ดภาพไม่สำเร็จ ({str(e)[:150]}) · ใช้ภาพสำรอง")
            return None

    with ThreadPoolExecutor(min(4, len(plist))) as ex:
        metas = list(ex.map(one, range(len(plist))))
    job["scenes"] = [{"start": round(t0, 3), "file": f"scene-{k}.js" if metas[k] else None} for k, (t0, _, _) in enumerate(plist)]
    titles, sfx, shakes = [], [], []
    for k, ((t0, t1, _), meta) in enumerate(zip(plist, metas)):
        for it in (meta or {}).get("titles") or []:
            try:
                a, b, text = max(t0, float(it[0])), min(t1, float(it[1])), no_emoji(str(it[2])).strip()[:24]
            except (TypeError, ValueError, IndexError):
                continue
            if text and b > a and not re.search(r"[A-Za-z]", text):
                titles.append([round(a, 2), round(b, 2), text])
        if meta and not any(t0 <= a < t1 for a, _, _ in titles):  # AI ไม่ให้หัวข้อ: ใช้ชื่อคลิป
            titles.append([t0, t1, job["name"][:24]])
        sfx += [[float(x[0]), x[1]] for x in (meta or {}).get("sfx") or [] if isinstance(x, list) and len(x) == 2 and x[1] in SFX_DB
                and isinstance(x[0], (int, float)) and t0 <= x[0] < t1]
        shakes += [float(x) for x in (meta or {}).get("shakes") or [] if isinstance(x, (int, float)) and t0 <= x < t1][:2]
    job.update(titles=sorted(titles), shakes=shakes)
    ids = dict(re.findall(r"^- (\w+) .*?who:'(\w+)'", context, re.M))  # AI ชอบใส่รหัสตัวละคร (pat) แทนตัวการ์ตูน (man): แทนให้เลย ไม่ต้องเสีย AI แก้
    ids = {k: v for k, v in ids.items() if k not in set(ids.values())}  # รหัสที่ชนชื่อตัวการ์ตูน (id 'boy') แยกไม่ออก ไม่แทน
    for sc in job["scenes"]:
        if sc["file"] and ids:
            f = folder / sc["file"]
            f.write_text(re.sub(r"(who\s*:\s*')(\w+)'", lambda m: m[1] + ids.get(m[2], m[2]) + "'", f.read_text(encoding="utf-8")), encoding="utf-8")
    save = lambda: (folder / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    save()
    for attempt in range(2):
        out = subprocess.run(node_cmd(["check", folder / "job.json"], folder), capture_output=True, text=True, encoding="utf-8", timeout=600)
        try:
            report_ = json.loads(out.stdout)
        except ValueError:
            raise RuntimeError(f"ตัววาดสติ๊กแมนตรวจโค้ดไม่ได้: {(out.stderr or out.stdout)[-300:]}") from None
        bad = [r for r in report_ if not r["ok"] and job["scenes"][r["scene"]]["file"]]
        if attempt == 0 and (cast := set(re.findall(r"who:'(\w+)'", context))):  # AI ใช้ตัวนอกรายชื่อ = คนสองคนหน้าเหมือนกันในเรื่อง
            for k, sc in enumerate(job["scenes"]):
                used = set(re.findall(r"who\s*:\s*'(\w+)'", (folder / sc["file"]).read_text(encoding="utf-8"))) if sc["file"] else set()
                if used - cast and k not in {r["scene"] for r in bad}:
                    bad.append({"scene": k, "ok": False, "error": f"uses who {sorted(used - cast)} that is not in the cast; use ONLY these who values, one per character: {sorted(cast)}"})
        if not bad:
            break
        for r in bad:
            k = r["scene"]
            log(f"ช่วง {k + 1}: โค้ดภาพพัง ({r['error'][:150]})" + (" · ให้ AI แก้" if attempt == 0 else " · ใช้ภาพสำรอง"))
            if attempt == 0:
                t0, t1, _ = plist[k]
                try:
                    got = ask_ai(fill(FIX_PROMPT, ERROR=r["error"], T0=f"{t0:.2f}", T1=f"{t1:.2f}", API=API_DOC,
                                      CODE=(folder / f"scene-{k}.js").read_text(encoding="utf-8")), ai, web=False, log=log,
                                 model=STORY_MODEL, effort=STORY_EFFORT)
                    if "function draw" in str(got.get("code") or ""):
                        (folder / f"scene-{k}.js").write_text(got["code"], encoding="utf-8")
                except Exception as e:
                    log(f"ช่วง {k + 1}: แก้โค้ดภาพไม่สำเร็จ ({str(e)[:120]})")
            else:
                job["scenes"][k]["file"] = None
        save()
    return sfx


def render(folder, job, out, log=print):
    """วาดทุกเฟรมแบ่งหลายส่วนพร้อมกัน (node -> ffmpeg ทีละส่วน) แล้วต่อกัน"""
    frames, w, h = round(job["duration"] * FPS), job["width"], job["height"]
    n = max(1, min(6, (os.cpu_count() or 4) // 2, frames // 150 or 1))
    bounds = [round(frames * k / n) for k in range(n + 1)]
    log(f"วาดเฟรมสติ๊กแมน {frames} เฟรม แบ่ง {n} ส่วนพร้อมกัน...")

    def one(k):
        seg = folder / f"part{k}.mp4"
        p1 = subprocess.Popen(node_cmd(["frames", folder / "job.json", bounds[k], bounds[k + 1]], folder), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p2 = subprocess.Popen([FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                               "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(seg)],
                              stdin=p1.stdout, stderr=subprocess.PIPE)
        p1.stdout.close()  # ffmpeg ปิดก่อน = node ได้ EPIPE ไม่ค้าง
        err2 = p2.communicate()[1]
        err1 = p1.stderr.read()
        p1.wait()
        if p1.returncode or p2.returncode:
            raise RuntimeError(f"วาดเฟรมส่วน {k + 1} ไม่สำเร็จ: {(err1 or err2).decode('utf-8', 'replace')[-300:]}")
        return seg, err1.decode("utf-8", "replace").strip()

    with ThreadPoolExecutor(n) as ex:
        done = list(ex.map(one, range(n)))
    for _, err in done:
        if err:
            log("บางเฟรมใช้ภาพสำรอง: " + err[:200])
    (folder / "parts.txt").write_text("".join(f"file '{seg.as_posix()}'\n" for seg, _ in done), encoding="utf-8")
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(folder / "parts.txt"), "-c", "copy", str(out)], check=True)
    return out


def build(work, kind, lines, context, name, voice=None, settings=None, presenter=None, ai="auto", log=print, progress=None):
    """เสียง + โค้ดภาพ + วาด -> (ภาพไม่มีเสียง mp4, เสียงพากย์ wav, ประโยคพร้อมเวลา, เสียงประกอบ)"""
    cfg, folder = LAYOUT[kind], work / "stick"
    folder.mkdir(parents=True, exist_ok=True)
    log("พากย์เสียงพร้อมเวลาคำ (ElevenLabs)...")
    words, sents, levels, wav, talk = voice_track(work, lines, voice, settings, log=log, progress=progress, title=name)
    total = round(talk + 0.8, 3)
    job = {"name": name, "width": cfg["width"], "height": cfg["height"], "fps": FPS, "duration": total, "stage": cfg["stage"],
           "title": cfg["title"], "caption": cfg["caption"], "words": words, "groups": layout(words, sents, cfg["caption"]),
           "sentences": [{k: s[k] for k in ("start", "end", "key")} for s in sents], "levels": levels, "presenter": presenter}
    plist = parts(sents, total)
    report(progress, name, 40, f"AI เขียนโค้ดภาพ {len(plist)} ช่วง (ราว 3-6 นาที)")
    sfx = stage_code(folder, job, plist, sents, words, context, kind, ai, log)
    report(progress, name, 60, "วาดเฟรมสติ๊กแมน")
    video = render(folder, job, folder / "silent.mp4", log)
    return video, wav, sents, sfx


def mux(video, wav, out, sfx=(), loud=True):
    """ภาพ + เสียงพากย์ (+ เสียงประกอบ CC0) · loud = ปรับดังมาตรฐานคลิปสั้น -16 LUFS"""
    ins, chain = ["-i", str(video), "-i", str(wav)], []
    for k, (at, name) in enumerate(sfx):
        src = next(SFX.glob(f"{name}.*"))
        ins += ["-i", str(src)]
        chain.append(f"[{k + 2}:a]aformat=sample_rates=44100:channel_layouts=mono,volume={SFX_DB[name]}dB,adelay={int(at * 1000)}:all=1[f{k}]")
    mixin = "[1:a]" + "".join(f"[f{k}]" for k in range(len(sfx)))
    graph = ";".join(chain + [f"{mixin}amix=inputs={len(sfx) + 1}:normalize=0:duration=first" + (",loudnorm=I=-16:TP=-1.5" if loud else "") + "[a]"])
    subprocess.run([FFMPEG, "-y", "-v", "error", *ins, "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-shortest", str(out)], check=True)
    return out


def still(video, at, out):
    subprocess.run([FFMPEG, "-y", "-v", "error", "-ss", f"{max(0, at):.2f}", "-i", str(video), "-frames:v", "1", str(out)], check=True)
    return out


# ---------- ต่อเข้าโหมดต่างๆ ----------
def doctor_clip(work, plan, log=print, progress=None, ai="auto"):
    """โหมดน้องหมอ: บท (segments) -> work/recap.mp4 แนวตั้ง · ใส่ text/spoken/t/end ลงแต่ละประโยค และภาพปก (ภาพเฟรมจากคลิป)"""
    segs, title = plan["segments"], plan["title"]
    lines = [{"text": no_emoji(" ".join(str(l).strip() for l in s["lines"])), "key": str(s.get("word") or "").strip(), "gap": 0.28} for s in segs]
    info, box = poses(), LAYOUT["doctor"]["presenter"]
    scale = min(box["w"] / info["width"], box["h"] / info["height"])
    closed = {n[:-7] for n in info["names"] if n.endswith("-closed")}
    pick = lambda p: p if p in info["names"] else "base"
    presenter = {"x": box["x"], "y": box["y"], "scale": round(scale, 4), "width": info["width"], "height": info["height"],
                 # ไฟล์ท่าอยู่ในโฟลเดอร์ตัววาด (render.cjs อ่านได้)
                 "files": {n: str(POSES / f"{n}.png") for n in
                           {pick(s.get("pose")) for s in segs} | {f"{pick(s.get('pose'))}-closed" for s in segs if pick(s.get("pose")) in closed}},
                 "bySentence": [pick(s.get("pose")) for s in segs]}
    context = (f"a short vertical explainer by Nong Mor titled '{title}' (Thai voice-over, kids/teens audience). "
               "The last sentence asks viewers to follow the channel as cat-food money for the owner's cat: show a follow button press and a cat food bowl or a happy cat.")
    video, wav, sents, sfx = build(work, "doctor", lines, context, title, None, nongmor.VOICE_LOOKS.get((plan.get("style") or {}).get("voice")),
                                   presenter, ai, log, progress)
    for s, line, sent in zip(segs, lines, sents):
        s.update(text=line["text"], spoken=nongmor.tts_text(line["text"]), t=sent["start"], end=sent["end"], voice="", image="")
    segs[0]["image"] = still(video, sents[0]["end"] - 0.2, work / "cover-frame.png").name  # ปกใช้ภาพเวทีของประโยคแรก
    return mux(video, wav, work / "recap.mp4", sfx)


def story_clip(work, plan, voice, log=print, progress=None, ai="auto", gap=0.45, tail=1.0):
    """เรื่องเล่า: ฉาก -> (story.mp4 ภาพ+เสียงพากย์ล้วน, เวลาเริ่มแต่ละฉาก) ให้ longstory ใส่เปียโนต่อ"""
    lines = []
    for i, s in enumerate(plan["scenes"]):
        for k, line in enumerate(s["lines"]):
            lines.append({"text": no_emoji(line), "key": "", "gap": gap + (tail if k == len(s["lines"]) - 1 else 0), "mood": s.get("mood", ""), "scene": i})
    cast = cast_looks(plan)
    context = (f"a first-person story titled '{plan['title']}', narrated by its protagonist. Cast (draw each character EXACTLY like this every time, "
               f"so all parts match):\n{cast}\nEach character has its OWN who: two different characters never share a who, "
               f"and never use a who that is not listed here (a grown-up version of a child is a different who).\n{story_poses(plan, work, cast, ai, log)}\n"
               f"The final sentence asks viewers to like/follow as cat-food money for the channel owner's cat.")
    video, wav, sents, _ = build(work, "story", lines, context, plan["title"], voice, None, None, ai, log, progress)
    starts = [0.0]
    for i in range(1, len(plan["scenes"])):
        first = next(s for s in sents if s.get("scene") == i)
        starts.append(round(max(0.0, first["start"] - gap / 2), 3))
    story = work / "cut" / "story.mp4"
    story.parent.mkdir(exist_ok=True)
    return mux(video, wav, story, loud=False), starts
