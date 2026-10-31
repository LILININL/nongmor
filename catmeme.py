"""โหมดมีมแมว: รวมคลิปแมวจริงจาก YouTube ที่เจ้าของเปิดสิทธิ์ CC BY ใช้เสียงจริงของคลิปล้วน (ไม่มีพากย์ ดนตรี เอฟเฟกต์ ข้อความ)
น้องหมอยืนรีแอกต์มุมจอ (ผู้ใช้เลือกสไตล์นี้ 2026-10-30)
ขั้นตอน: ค้น YouTube กรอง Creative Commons -> AI คัดคลิปที่น่าจะเจ้าของถ่ายแมวตัวเอง + ตั้งชื่อ -> โหลด เช็กสิทธิ์ซ้ำ
-> เลือกช่วงที่มีเวลาก่อนเหตุการณ์และรีแอกต์หลังเหตุการณ์ -> ตัดต่อแนวตั้ง -> final/ + Drive"""
import hashlib, json, math, random, re, subprocess
from datetime import datetime
from pathlib import Path

from nongmor import STUDIO, LINK_MARK, post_text, upload_clip
from recap import FFMPEG, FFPROBE, OUT, SECONDS, ask_ai, duration, finalize, history_titles, report, run

ROOT = Path(__file__).parent
USED = ROOT / "cat-clips-used.txt"  # รหัสคลิป YouTube ที่ใช้ไปแล้ว กันแมวซ้ำข้ามคลิป
KEYED = STUDIO / "assets" / "keyed"
CC_FILTER = "sp=EgIwAQ%253D%253D"  # ตัวกรอง "Creative Commons" ในหน้าค้นหา YouTube
# คำค้นแนวคลิปที่เจ้าของถ่ายแมวตัวเอง (คำว่า compilation ได้ช่องรวมคลิปที่ก๊อปคนอื่นมาติดป้าย CC)
QUERIES = ["my cat funny", "cat zoomies", "kitten jump fail", "cat scared", "cat sneeze", "cat vs printer", "cat chasing laser",
           "cat knocks over", "kitten attacks", "cat talking", "cat hiss", "cat fail", "cat surprised", "kitten falls asleep",
           "cat box", "cat vs cucumber", "cat meowing loudly", "cat attacks foot", "cat in bag", "kitten playing", "cat yawn",
           "cat jumping", "cat vs dog", "cat bath", "cat stuck"]
SEG = 12.0  # เป้าหมายต่อเหตุการณ์ ให้เห็นช่วงตั้งตัว จังหวะเด่น และรีแอกต์
MIN_SEG = 8.0  # ไม่เติมท้ายด้วยเศษคลิปสั้นจนดูไม่รู้เรื่อง
POSES = sorted(p.stem for p in KEYED.glob("*.png") if p.stem != "point-down")

PICK_PROMPT = """คุณเป็นคนตัดต่อช่องมีมแมวภาษาไทย ด้านล่างคือคลิปแมวบน YouTube ที่ติดสิทธิ์ CC BY (id | วินาที | ชื่อคลิป | ช่อง)
เลือก {n} คลิปที่ตลกหรือน่ารักที่สุดสำหรับคลิปรวมแมวสั้น 9:16 เรียงจากเปิดคลิปแรงสุดไปจนปิดท้ายน่ารัก
เลือกเหตุการณ์ที่เข้าใจได้ในช่วงต่อเนื่องประมาณ 10-15 วินาที เช่น เล็งก่อนกระโดด -> พลาด -> รีแอกต์
จัดให้คลิปรวมมีแนวเรื่องเดียวกัน เช่น แมวกับเครื่องใช้ หรือแมวพลาดแล้วทำเนียน ไม่เอาเหตุการณ์ไม่เกี่ยวกันมาต่อให้ครบจำนวน
ห้ามเลือก: คลิปรวม/compilation/top 10, ช่องที่ดูเป็นช่องรวมคลิปคนอื่น (reupload, funny videos, viral), คลิปสอน/รีวิวสินค้า/เพลง/เกม/การ์ตูน/เสียงเอฟเฟกต์,
คลิปที่ไม่ใช่แมวจริง, คลิปเศร้าหรือแมวเจ็บป่วย ให้เลือกคลิปที่เจ้าของถ่ายแมวตัวเองเป็นหลัก
ชื่อคลิปที่เคยทำแล้ว (ห้ามซ้ำ): {done}

คลิป:
{clips}

ตอบเป็น JSON อย่างเดียว:
{{"title": "ชื่อคลิปภาษาไทยน่ากด ไม่เกิน 60 ตัวอักษร ไม่มีอีโมจิ ไม่ใส่จำนวนคลิป (บางคลิปโหลดไม่ได้ จำนวนจริงอาจน้อยกว่า)", "description": "คำอธิบาย 1-2 ประโยค ชวนคอมเมนต์ ภาษาวัยรุ่น ไม่มีอีโมจิ",
 "hashtags": ["แมว", "มีมแมว", "แมวตลก", "ทาสแมว", "shorts"],
 "picks": [{{"id": "รหัสคลิป", "pose": "ท่ารีแอกต์ของน้องหมอ: {poses}"}}]}}"""


def search(query, limit=20):
    """[(id, วินาที, ชื่อคลิป, ช่อง)] จากหน้าค้นหา YouTube ที่กรองเฉพาะ Creative Commons"""
    url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}&{CC_FILTER}"
    r = subprocess.run(["yt-dlp", "--flat-playlist", "--playlist-end", str(limit), "--print", "%(id)s|%(duration)s|%(title)s|%(channel)s", url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    found = []
    for line in r.stdout.splitlines():
        vid, secs, title, channel = (line.split("|", 3) + ["", "", ""])[:4]
        if re.fullmatch(r"[\w-]{11}", vid) and secs.replace(".", "").isdigit():
            found.append((vid, float(secs), title, channel))
    return found


def candidates(used, want=40):
    """คลิปสั้น 8-180 วิ ที่ยังไม่เคยใช้ ชื่อไม่ใช่คลิปรวม"""
    seen, out = set(used), []
    for q in random.sample(QUERIES, len(QUERIES)):
        for vid, secs, title, channel in search(q):
            if vid not in seen and 8 <= secs <= 180 and not re.search(r"compilation|top \d|best of|\bvs\.? .*compil|#\d+|reupload", title, re.I):
                seen.add(vid)
                out.append((vid, secs, title, channel))
        if len(out) >= want:
            break
    return out


def fetch(vid, work):
    """โหลดคลิป (ไม่เกิน 720p) + ข้อมูล คืน info ถ้าเช็กแล้วยังเป็น CC จริง ไม่งั้น None"""
    video = work / f"{vid}.mp4"
    info_file = work / f"{vid}.info.json"
    if not video.exists():
        r = subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]", "--merge-output-format", "mp4",
                            "--write-info-json", "-o", str(work / "%(id)s.%(ext)s"), "--", vid], capture_output=True, text=True, timeout=600)
        if r.returncode or not video.exists():
            return None
    info = json.loads(info_file.read_text(encoding="utf-8")) if info_file.is_file() else {}
    return info if "creative commons" in str(info.get("license", "")).lower() else None


def has_audio(path):
    return bool(subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
                               capture_output=True, text=True).stdout.strip())


def reviewed_window(review, length, total):
    if review.get('usable') is not True or review.get('has_payoff') is not True:
        return None
    try:
        setup, payoff, reaction = (float(review[k]) for k in ('setup', 'payoff', 'reaction'))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(t) for t in (setup, payoff, reaction)) or not 0 <= setup <= payoff <= reaction <= total:
        return None
    length = min(length, total)
    if length < MIN_SEG or reaction - setup > length:
        return None
    start = max(0.0, min(setup - 1, total - length))
    start = max(start, reaction - length)
    return start, length


def review_window(path, length, ai='auto', log=print, theme=''):
    """ดูภาพจากต้นฉบับก่อนตัด ไม่ให้ความเคลื่อนไหวของกล้องแทนเหตุการณ์แมว"""
    from PIL import Image, ImageDraw
    total = duration(path)
    step = max(1.0, total / 36)
    frames = path.parent / (path.stem + '-review')
    frames.mkdir(exist_ok=True)
    run([FFMPEG, '-v', 'error', '-y', '-i', str(path), '-vf',
         f'fps={1 / step:.8f},scale=256:144:force_original_aspect_ratio=decrease,pad=256:144:(ow-iw)/2:(oh-ih)/2',
         '-frames:v', '36', str(frames / '%02d.jpg')])
    pictures = sorted(frames.glob('*.jpg'))
    if not pictures:
        raise RuntimeError('อ่านภาพจากคลิปแมวไม่ได้')
    sheet = Image.new('RGB', (256 * 6, 168 * math.ceil(len(pictures) / 6)), '#0b1220')
    draw = ImageDraw.Draw(sheet)
    for i, picture in enumerate(pictures):
        x, y = (i % 6) * 256, (i // 6) * 168
        with Image.open(picture) as image:
            sheet.paste(image, (x, y))
        draw.text((x + 5, y + 146), f'~{i * step:.1f}s', fill='white')
    contact = frames / 'timeline.jpg'
    sheet.save(contact, quality=92)
    log('ให้ AI ดูภาพจริงเพื่อเลือกเหตุการณ์แมวที่มีต้นเหตุและรีแอกต์')
    prompt = f'''ตรวจภาพตามเวลาจากวิดีโอแมวจริง ยาว {total:.1f} วินาที ภาพเรียงซ้ายไปขวา บนลงล่าง
เวลาบนภาพเป็นเวลาโดยประมาณ ห่างกัน {step:.1f} วินาที ธีมคลิปรวมคือ {theme}
เลือกเหตุการณ์เดียวที่ดูรู้เรื่องและมีจังหวะขำหรือเหตุการณ์ผิดคาดชัดเจน ต้องเห็นแมวจริงในเหตุการณ์
แมวแค่เดินผ่าน นั่งนิ่ง มองกล้อง หรือเจ้าของลูบตัวเฉยๆ ยังไม่ใช่มุก ให้ข้าม แม้จะดูน่ารักก็ตาม
ห้ามเลือกแค่คนจับของ กล้องสั่น ตัวหนังสือ หรือเครื่องพิมพ์โดยไม่มีแมว
ให้มีช่วงตั้งตัวก่อนเหตุการณ์ จุดพลาด/จังหวะเด่น และปฏิกิริยาหลังเหตุการณ์ ครบในช่วงไม่เกิน {length:.1f} วินาที
ถ้าไม่เห็นเหตุการณ์ครบ หรือไม่เห็นแมวที่เป็นตัวหลัก ให้ usable=false และข้ามคลิป อย่าเดาเรื่องที่ไม่ปรากฏในภาพ
ตอบ JSON เท่านั้น: {{"usable":true,"has_payoff":true,"setup":วินาทีเริ่มเหตุการณ์,"payoff":วินาทีจังหวะเด่น,"reaction":วินาทีปฏิกิริยาจบ,"reason":"บอกว่ามุกหรือเหตุการณ์ผิดคาดคืออะไรจากที่เห็นจริง ถ้าไม่เห็นให้ usable=false,has_payoff=false"}}'''
    review = ask_ai(prompt, ai, log=log, images=[contact])
    log('ผลดูภาพจริง: ' + str(review.get('reason', 'ไม่ระบุเหตุผล')))
    return reviewed_window(review, length, total)


def cut(src, start, length, pose, out):
    """ช่วงเดียว: พื้นหลังเบลอเต็มจอ คลิปชัดกลางจอ น้องหมอมุมขวาล่าง เสียงจริงของคลิป (ไม่มีเสียงก็เงียบ)"""
    audio = "[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,afade=t=in:d=0.08[a]" if has_audio(src) else "[2:a]anull[a]"
    graph = ("[0:v]split[a][b];"
             "[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:4,eq=brightness=-0.12[bg];"
             "[b]scale=1040:1300:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2-60[v1];"
             f"[1:v]scale=-1:430[r];[v1][r]overlay=W-w-30:H-h-170:enable='gte(t,0.15)'[v];{audio}")
    run([FFMPEG, "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", str(src), "-loop", "1", "-i", str(KEYED / f"{pose}.png"),
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{length:.2f}",
         "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", str(out)])


def make_meme(seconds=SECONDS, log=print, ai="auto", progress=None, **_):
    """คลิปมีมแมว 1 คลิป คืน path ใน final/"""
    want = max(1, round(seconds / SEG))
    segment_length = seconds / want
    used = set(USED.read_text(encoding="utf-8").split()) if USED.is_file() else set()
    report(progress, "มีมแมว", 2, "ค้นคลิปแมวบน YouTube (เฉพาะที่เปิดสิทธิ์ CC BY)")
    pool = candidates(used)
    if len(pool) < want:
        raise RuntimeError(f"เจอคลิปแมว CC ใหม่แค่ {len(pool)} คลิป ไม่พอทำ 1 คลิป (ใช้ไปแล้ว {len(used)} คลิป)")
    report(progress, "มีมแมว", 10, "AI คัดคลิปและตั้งชื่อ")
    plan = ask_ai(PICK_PROMPT.format(n=want + 4, done=", ".join(history_titles()[-60:]) or "-", poses=", ".join(POSES),
                                     clips="\n".join(f"{v} | {int(s)} | {t} | {c}" for v, s, t, c in pool)), ai, log=log)
    known = {v for v, *_ in pool}
    picks = list({p['id']: p for p in plan.get("picks", []) if isinstance(p, dict) and p.get("id") in known}.values())
    if not str(plan.get("title", "")).strip() or len(picks) < 3:
        raise RuntimeError("AI เลือกคลิปไม่ครบ")
    title = plan["title"].strip()
    work = OUT / ("nongmor-meme-" + hashlib.sha1(datetime.now().isoformat().encode()).hexdigest()[:10])
    work.mkdir(parents=True, exist_ok=True)

    parts, credits, used_seconds = [], [], 0.0
    for i, p in enumerate(picks):
        remaining = seconds - used_seconds
        if remaining < MIN_SEG:
            break
        report(progress, title, 15 + int(70 * used_seconds / seconds), f"โหลดและเลือกเหตุการณ์แมวช่วงที่ {len(parts) + 1}")
        info = fetch(p["id"], work)
        if not info:  # โหลดไม่ได้ หรือเจ้าของเปลี่ยนสิทธิ์แล้ว ข้ามไปคลิปถัดไป
            log(f"ข้ามคลิป {p['id']} (โหลดไม่ได้หรือไม่ใช่ CC แล้ว)")
            continue
        src = work / f"{p['id']}.mp4"
        report(progress, title, 15 + int(70 * used_seconds / seconds), f"ดูภาพจริงและเลือกเหตุการณ์แมวช่วงที่ {len(parts) + 1}")
        window = review_window(src, min(segment_length, remaining), ai=ai, log=log, theme=title)
        if window is None:
            log(f"ข้ามคลิป {p['id']} เพราะไม่เห็นเหตุการณ์แมวที่ครบและดูรู้เรื่องในช่วงที่กำหนด")
            continue
        start, length = window
        if length < MIN_SEG:
            log(f"ข้ามคลิป {p['id']} เพราะเหตุการณ์สั้นกว่า {MIN_SEG:g} วินาที")
            continue
        log(f"เหตุการณ์ที่ {len(parts) + 1}: {info.get('title', p['id'])} · ช่วง {start:.1f}–{start + length:.1f} วินาที (ยาว {length:.1f} วินาที)")
        part = work / f"p{len(parts):02d}.mov"
        cut(src, start, length, p.get("pose") if p.get("pose") in POSES else random.choice(POSES), part)
        parts.append(part)
        used_seconds += length
        credits.append(f"- \"{info.get('title', '')}\" โดย {info.get('channel') or info.get('uploader', '')} "
                       f"https://www.youtube.com/watch?v={p['id']} (CC BY)")
    if len(parts) < min(3, want) or used_seconds < seconds * 0.7:
        raise RuntimeError("โหลดเหตุการณ์แมวได้ไม่พอต่อคลิปที่ดูรู้เรื่อง ลองใหม่อีกครั้ง")

    report(progress, title, 88, "รวมคลิปและปรับเสียง")
    (work / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"), "-c", "copy", str(work / "video.mov")])
    clip = work / "recap.mp4"  # เสียงแมวแต่ละคลิปดังไม่เท่ากัน ปรับให้ใกล้กัน
    run([FFMPEG, "-v", "error", "-y", "-i", str(work / "video.mov"), "-af", "dynaudnorm=f=150:g=15,loudnorm=I=-15:TP=-1.5",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(clip)])
    with USED.open("a", encoding="utf-8") as f:
        f.write("".join(c.split("watch?v=")[1][:11] + "\n" for c in credits))

    plan = {"title": title, "description": plan.get("description", ""), "hashtags": plan.get("hashtags") or [], "segments": []}
    out = finalize(clip, plan, work.name, "มีมแมว", title, "-")
    notes = ["คลิปแมวจาก YouTube สัญญาอนุญาต Creative Commons Attribution (CC BY) ดัดแปลง: ตัดบางช่วง จัดภาพแนวตั้ง ใส่ตัวละครน้องหมอ "
             "เสียงเป็นเสียงจริงจากคลิปต้นฉบับ:\n" + "\n".join(credits)]
    try:  # อัปไม่ได้คลิปก็ยังเสร็จ และลองใหม่ตอนกดโพสต์ได้
        report(progress, title, 99, "อัปคลิปขึ้น Google Drive")
        notes.append(f"{LINK_MARK}{upload_clip(out, work.name, log=log)}")
    except Exception as e:
        log(f"อัปคลิปขึ้นที่ฝากไม่ได้ ({e})")
    out.with_suffix(".txt").write_text(post_text(plan) + "\n\n----- ข้างล่างนี้ไม่ต้องโพสต์ (เครดิตเจ้าของคลิปแมว ใส่ในคำอธิบายด้วยถ้ามีที่) -----\n"
                                       + "\n\n".join(notes) + "\n", encoding="utf-8")
    report(progress, title, 100, "เสร็จแล้ว", path=out)
    return out


def make_memes(count, seconds=SECONDS, log=print, ai="auto", progress=None, **_):
    """ทำมีมแมวทีละคลิปจนครบ คืน ([final], [ข้อผิดพลาด])"""
    made, errors = [], []
    for n in range(1, count + 1):
        try:
            made.append(make_meme(seconds, log=lambda m: log(f"คลิป {n}/{count}: {m}"), ai=ai, progress=lambda t, percent, stage, **info: report(
                progress, t, percent, stage, index=n, total=count, **info)))
        except (Exception, SystemExit) as e:
            errors.append(f"คลิป {n}: {e}")
            report(progress, f"คลิป {n}", None, str(e), index=n, total=count, error=True)
    return made, errors


if __name__ == "__main__":
    sample = {"usable": True, "has_payoff": True, "setup": 20, "payoff": 24, "reaction": 29}
    start, length = reviewed_window(sample, 12, 60)
    assert start <= 20 and start + length >= 29
    assert reviewed_window({"usable": False}, 12, 60) is None
    print("ok")
