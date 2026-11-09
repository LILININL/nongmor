"""โหมด "เรื่องยาว สติ๊กแมน" (ผู้ใช้สั่ง 2026-11-09): คลิปแนวนอน 16:9 หลายนาที น้องหมอ (เด็กผู้หญิง) เล่าเรื่องแต่ง/ละครซึ้ง
บท (AI) -> รูปหลักตัวละคร (Codex) -> ภาพทุกฉากแนวสติ๊กแมนพื้นเรียบ (Codex หลายตัวพร้อมกัน แนบรูปหลักให้หน้าเหมือนเดิม)
-> เสียงน้องหมอ (ElevenLabs) -> ภาพนิ่งซูมช้า + เพลงตามอารมณ์ (หลบตอนพูด) + เสียงประกอบ -> final/ + Drive

ทดลองแล้ว (series/ละครซึ้ง-ตัวอย่าง): Codex วาดทีละภาพต่อกัน ~3 นาที/ภาพ แบ่งหลายตัวพร้อมกันเร็วกว่ามาก
ภาพอ้างอิงที่แนบต้องย่อเหลือ ~100 KB ไม่งั้น Codex เชื่อมต่อหลุดแล้วค้าง · ไม่ใส่เสียงฝน/ถนน (ผู้ใช้ว่ารำคาญจนปวดหัว)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import nongmor
from recap import FFMPEG, OUT, ask_ai, duration, finalize, no_emoji, random_outro, report, run, save_json

ASSETS = nongmor.STUDIO / "assets"
AUDIO = ASSETS / "story-audio"
NONGMOR_REF = ASSETS / "nongmor-girl.jpg"  # น้องหมอเด็กผู้หญิง แบบที่ผู้ใช้เลือก (ต้นฉบับ nongmor-girl.png)
STYLE_REF = ASSETS / "stick-style.jpg"  # ลายเส้นสติ๊กแมนพื้นเรียบที่ผู้ใช้ชอบ (ลุงขายก๋วยเตี๋ยวกับแมว)
W, H, FPS = 1920, 1080, 30
AUTO_SECONDS = 300  # ไม่ตั้งความยาว = ราว 5 นาที
CHARS_PER_SEC = 12
SCENE_SECONDS = 17  # ภาพละ 1-3 ประโยค
GAP, TAIL = 0.45, 1.0
WORKERS = 4  # Codex วาดพร้อมกันกี่ตัว
DRAW_TIMEOUT = 1500
MOODS = {"warm": ("m1-warm", 0), "tense": ("m2-worry", -2), "sad": ("m3-sad", 12), "hopeful": ("m4-end", -2)}  # ปรับให้ดังเท่ากัน
MUSIC_DB = -9  # เพลงตอนไม่มีคนพูด แล้วหลบลงเองตอนพูด (sidechain)
FX = {"meow": ("fx-meow", 0.5, -8), "knock": ("fx-knock", 0.5, -4), "siren": ("fx-siren", 0.3, 0), "thunder": ("fx-thunder", 0, -2)}

STYLE = ("Art style for EVERY image (match the attached stick-style.jpg): popular stick-figure story-video style, big round white heads, "
         "simple expressive faces, thick clean black outlines, characters drawn as simple stick figures wearing a few colored clothing "
         "items, flat colors, SIMPLE plain off-white or very light background with only a few line-drawn props and lots of empty space. "
         "Landscape 16:9. No text, no letters, no speech bubbles anywhere.")
NONGMOR_LOOK = ("nongmor = the channel mascot Nong Mor, a little GIRL doctor (attached nongmor-girl.jpg, keep her EXACTLY): fluffy silver-white "
                "bob hair with one ahoge curl and a pink clip, round gold glasses, doctor's head mirror on a black headband, white lab coat, "
                "black stethoscope, orange bow tie, mint shirt, navy shorts, white sneakers")

PLAN_PROMPT = """เขียนบทคลิปเรื่องยาวแนวนอน ภาษาไทย ยาวประมาณ {seconds} วินาที (บทพากย์รวมประมาณ {chars} ตัวอักษร) ภาพประกอบเป็นการ์ตูนสติ๊กแมน
ผู้เล่าคือ "น้องหมอ" ตัวการ์ตูนประจำช่อง เป็นเด็กผู้หญิงหมอผมสีเงิน ใส่แว่น พูดลงท้าย ค่ะ/คะ/นะคะ
เรื่อง: {idea}
- เรื่องแต่งได้ แนวละครซึ้ง กินใจ ครอบครัว มิตรภาพ ลุ้น หรือเรื่องที่คนอยากฟังจนจบ (ไม่เอาแนวเอาชีวิตรอดในโลกซอมบี้) ไม่ซ้ำเรื่องเหล่านี้: {used}
- ห้ามอ้างว่าเป็นเรื่องจริงถ้าแต่งขึ้น
- ฉากแรกน้องหมอเปิดเรื่องด้วยปมหรือคำถามที่ทำให้อยากฟังต่อ (ไม่ทักทายยาว) ฉากสุดท้ายน้องหมอปิดเรื่องด้วยข้อคิดสั้นๆ ระหว่างกลางเล่าแบบผู้บรรยาย
- ต้องมีจุดพลิก และจุดพีคทางอารมณ์ก่อนจบ เล่าเห็นภาพ มีรายละเอียดเล็กๆ ที่ทำให้ซึ้ง
- ภาษาพูดเป็นกันเอง ไม่มีอีโมจิ ไม่มีตัวอังกฤษในบท เขียนตัวเลขเป็นคำ ใช้ "ล่ะ" ไม่ใช้ "ละ"
- ฉากละ 1-3 ประโยค ประโยคละไม่เกิน 120 ตัวอักษร จำนวนฉากประมาณ {scenes} ฉาก
- ประโยคสุดท้ายของเรื่อง: {outro} ลงท้ายอ้อนๆ มีหางเสียง
- "characters" = ตัวละครหลักในเรื่อง (ไม่รวมน้องหมอ) 1-5 ตัว สัตว์ก็นับ: "id" ภาษาอังกฤษตัวเล็กสั้นๆ, "name" ชื่อไทย,
  "look" = หน้าตาและชุดเป็นภาษาอังกฤษแบบละเอียดพอวาดซ้ำให้เหมือนเดิมทุกภาพ (เพศ อายุ ทรงผม สีและแบบเสื้อผ้า ของประจำตัว)
- "scenes"[]: "image" = ภาพของฉากเป็นภาษาอังกฤษ ใครอยู่ในภาพ (เรียกด้วย id) กำลังทำอะไร สีหน้า สถานที่ (พื้นหลังเรียบๆ),
  ใส่เฉพาะตัวละครที่อยู่ตรงนั้นจริงตามเนื้อเรื่องตอนนั้น; "cast" = รายการ id ที่อยู่ในภาพ (น้องหมอ = "nongmor");
  "mood" = warm | tense | sad | hopeful (เพลงเปลี่ยนตามนี้ ให้เปลี่ยนตามอารมณ์เรื่องจริงๆ); "fx" = "" หรือเสียงประกอบหนึ่งอย่างจาก meow, knock, siren, thunder (ใช้น้อยๆ เฉพาะจังหวะสำคัญ);
  "lines" = บทพากย์ของฉาก
- "description" = คำอธิบายคลิปน่ากด 2-3 ประโยค จบด้วยคำถามชวนคอมเมนต์, "hashtags" = แฮชแท็กไทย 3-5 อัน
ตอบเป็น JSON อย่างเดียว:
{{"title": "ชื่อคลิปน่ากด", "description": "", "hashtags": [], "characters": [{{"id": "", "name": "", "look": ""}}],
 "scenes": [{{"image": "", "cast": [], "mood": "warm", "fx": "", "lines": [""]}}]}}"""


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
        if not lines or not str(s.get("image", "")).strip():
            continue
        cast = [x for x in (re.sub(r"[^a-z0-9]", "", str(x).lower()) for x in s.get("cast") or []) if x in ids]
        mood = s.get("mood") if s.get("mood") in MOODS else (scenes[-1]["mood"] if scenes else "warm")
        scenes.append({"picture": str(s["image"]).strip(), "cast": cast, "mood": mood,
                       "fx": s.get("fx") if s.get("fx") in FX else "", "lines": lines})
    if not title or len(scenes) < 4:
        raise RuntimeError(f"บทจาก AI ใช้ไม่ได้ (ชื่อ: {title or '-'} · {len(scenes)} ฉาก)")
    if not nongmor.OUTRO.search(" ".join(scenes[-1]["lines"])):  # ทุกคลิปต้องขอค่าอาหารแมว (ผู้ใช้สั่ง)
        scenes[-1]["lines"].append("ถ้าชอบเรื่องนี้ ฝากกดไลก์กดติดตามด้วยนะคะ เป็นค่าอาหารแมวของเจ้าของช่องเลยน้า")
    tags = plan.get("hashtags") or []
    return {**plan, "title": title, "characters": chars, "scenes": scenes, "segments": scenes,
            "hashtags": tags.split() if isinstance(tags, str) else [str(t) for t in tags]}


def write_plan(work, idea, seconds, ai, log):
    path = work / "plan.json"
    if path.is_file():  # งานค้างจากรอบก่อน ใช้บทเดิม ไม่เสียเครดิตเขียนบท/เสียงซ้ำ
        log("พบบทเดิมของงานนี้ ทำต่อจากเดิม")
        return json.loads(path.read_text(encoding="utf-8"))
    used = ", ".join(nongmor.history_titles()[-40:]) or "-"
    prompt = PLAN_PROMPT.format(seconds=seconds, chars=seconds * CHARS_PER_SEC, idea=idea or "ไม่ได้ให้มา คิดเรื่องใหม่เอง",
                                used=used, scenes=max(6, round(seconds / SCENE_SECONDS)), outro=random_outro())
    log("เขียนบทเรื่องยาว...")
    plan = clean_plan(ask_ai(prompt, ai, web=False, log=log))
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


def codex_batches(folder, jobs, refs, intro, log, workers=WORKERS, timeout=DRAW_TIMEOUT):
    """jobs = [(ชื่อไฟล์, คำอธิบายภาพ)] แบ่งให้ Codex หลายตัววาดพร้อมกัน คืนชื่อไฟล์ที่ยังไม่ได้"""
    todo = [j for j in jobs if not (folder / j[0]).is_file()]
    if not todo:
        return []
    groups = [todo[k::workers] for k in range(min(workers, len(todo)))]
    procs = []
    for k, group in enumerate(groups):
        names = ", ".join(n for n, _ in group)
        prompt = (f"Use your image generation tool to draw {len(group)} image(s) and save them in the current directory as: {names}. "
                  "Draw and save them one after another. Do not write any other files.\n" + intro + "\nImages:\n"
                  + "\n".join(f"- {n}: {d}" for n, d in group))
        cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "workspace-write", "-C", str(folder)]
        for r in refs:
            cmd += ["-i", r.name]
        logf = (folder / f"codex-{k}.log").open("w", encoding="utf-8", errors="replace")
        # ไม่ใส่ -m: เครื่องมือวาดรูปมากับรุ่นหลักใน config ของผู้ใช้ (เหมือน nongmor.codex_pose)
        procs.append((subprocess.Popen(cmd + ["--", prompt], cwd=folder, stdin=subprocess.DEVNULL, stdout=logf,
                                       stderr=subprocess.STDOUT), logf))
    end = time.monotonic() + timeout
    total, last = len(todo), -1
    while any(p.poll() is None for p, _ in procs) and time.monotonic() < end:
        done = sum((folder / n).is_file() for n, _ in todo)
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
    return [n for n, _ in todo if not (folder / n).is_file()]


def draw(work, plan, log, progress):
    """รูปหลักตัวละคร แล้วภาพทุกฉาก (ภาพที่วาดแล้วไม่วาดซ้ำ)"""
    title, img = plan["title"], work / "img"
    img.mkdir(exist_ok=True)
    shutil.copy(NONGMOR_REF, img / "nongmor-girl.jpg")
    shutil.copy(STYLE_REF, img / "stick-style.jpg")
    base = [img / "nongmor-girl.jpg", img / "stick-style.jpg"]
    looks = "\n".join(f"- {c['id']} = {c['look']}" for c in plan["characters"])
    report(progress, title, 8, f"วาดรูปหลักตัวละคร {len(plan['characters'])} ตัว")
    jobs = [(f"char-{c['id']}.png", f"Character reference sheet of {c['id']}: {c['look']}. Full body, standing, friendly neutral pose, "
             "centered, plain white background, nothing else.") for c in plan["characters"]]
    missing = codex_batches(img, jobs, base, STYLE + "\n" + NONGMOR_LOOK, log)
    if missing:
        missing = codex_batches(img, jobs, base, STYLE + "\n" + NONGMOR_LOOK, log)
    refs = list(base)
    for c in plan["characters"]:
        if (img / f"char-{c['id']}.png").is_file():
            refs.append(small_ref(img / f"char-{c['id']}.png", img / f"ref-{c['id']}.jpg", 480))
    if missing:
        log(f"วาดรูปหลักไม่ครบ ({', '.join(missing)}) · ฉากที่มีตัวละครนั้นจะอิงจากคำบรรยายแทน")
    intro = (STYLE + "\nCharacters - keep each one EXACTLY like its attached reference image (file ref-<id>.jpg) in every image:\n"
             + NONGMOR_LOOK + "\n" + looks + "\nOnly the characters named in each image description may appear.")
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


def voices(work, plan, log, progress):
    (work / "voice").mkdir(exist_ok=True)
    flat = [(i, line) for i, s in enumerate(plan["scenes"]) for line in s["lines"]]
    for k, (i, line) in enumerate(flat):
        spoken = nongmor.tts_text(line)
        path = work / "voice" / f"{hashlib.sha1(spoken.encode()).hexdigest()[:10]}.mp3"
        if not path.is_file():
            nongmor.speak(line, path, prev=flat[k - 1][1] if k else "", nxt=flat[k + 1][1] if k + 1 < len(flat) else "")
        plan["scenes"][i].setdefault("voices", []).append(path.name)
        report(progress, plan["title"], 55 + int(15 * (k + 1) / len(flat)), f"พากย์เสียงน้องหมอ {k + 1}/{len(flat)} ประโยค")


def acts(scenes, starts, durs, total):
    """ฉากติดกันที่อารมณ์เดียวกัน = เพลงเดียวกัน คืน [(ชื่อเพลง, ปรับดัง, เริ่ม, ยาว)]"""
    out = []
    for i, s in enumerate(scenes):
        if out and out[-1][0] == MOODS[s["mood"]][0]:
            continue
        out.append((*MOODS[s["mood"]], starts[i]))
    return [(name, db, a, (out[k + 1][2] if k + 1 < len(out) else total) - a) for k, (name, db, a) in enumerate(out)]


def mix_filter(parts, fx_list):
    """parts = [(ชื่อเพลง, ปรับดัง, เริ่ม, ยาว)] fx_list = [(ปรับดัง, วินาที)] input 0 = เรื่อง, 1.. = เพลง, ต่อด้วยเสียงประกอบ"""
    chain, labels = [], []
    for k, (_, db, _, length) in enumerate(parts):
        fade = min(2.5, length / 3)
        chain.append(f"[{k + 1}:a]atrim=0:{length:.2f},asetpts=PTS-STARTPTS,volume={db + MUSIC_DB}dB,"
                     f"afade=in:d={min(1.5, fade):.2f},afade=out:st={length - fade:.2f}:d={fade:.2f}[m{k}]")
        labels.append(f"[m{k}]")
    chain.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[music]")
    fx = []
    for j, (db, at) in enumerate(fx_list):
        ms = int(at * 1000)
        chain.append(f"[{len(parts) + 1 + j}:a]volume={db}dB,adelay={ms}|{ms}[f{j}]")
        fx.append(f"[f{j}]")
    chain += ["[0:a]asplit=2[story][key]",
              "[music][key]sidechaincompress=threshold=0.05:ratio=8:attack=40:release=700[ducked]",
              f"[story][ducked]{''.join(fx)}amix=inputs={2 + len(fx)}:duration=first:normalize=0,alimiter=limit=0.95[a]"]
    return ";".join(chain)


def cut(work, plan, log, progress):
    tmp, scenes = work / "cut", plan["scenes"]
    tmp.mkdir(exist_ok=True)
    parts, starts, durs, last_img = [], [], [], None
    for i, s in enumerate(scenes, 1):
        wav = tmp / f"v{i:02d}.wav"
        ins = [a for m in s["voices"] for a in ("-i", str(work / "voice" / m))]
        chain = "".join(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={GAP}[a{k}];" for k in range(len(s["voices"])))
        run([FFMPEG, "-y", "-v", "error", *ins, "-filter_complex",
             chain + "".join(f"[a{k}]" for k in range(len(s["voices"]))) + f"concat=n={len(s['voices'])}:v=0:a=1[o]",
             "-map", "[o]", "-c:a", "pcm_s16le", str(wav)])
        dur = duration(wav) + TAIL
        img = work / "img" / f"{i:02d}.png"
        img = img if img.is_file() else last_img
        if img is None:  # ฉากแรกไม่มีภาพ: ใช้ภาพแรกที่มี
            img = next(p for p in sorted((work / "img").glob("[0-9][0-9].png")))
        last_img, frames = img, int(dur * FPS)
        z = f"1+0.06*on/{frames}" if i % 2 else f"1.06-0.06*on/{frames}"  # ซูมเข้า/ออกสลับ (ขยาย 2 เท่าก่อน zoompan กันภาพสั่น)
        vf = (f"[0:v]scale={W*2}:{H*2}:force_original_aspect_ratio=decrease,pad={W*2}:{H*2}:(ow-iw)/2:(oh-ih)/2:color=0xFBF8F2,"
              f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS},"
              f"fade=in:d=0.4,fade=out:st={dur - 0.4:.2f}:d=0.4,format=yuv420p[v]")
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
    total = duration(story)
    music = acts(scenes, starts, durs, total)
    fx = [(FX[s["fx"]][2], starts[i] + FX[s["fx"]][1]) for i, s in enumerate(scenes) if s["fx"]]
    ins = ["-i", str(story)]
    for name, *_ in music:
        ins += ["-stream_loop", "-1", "-i", str(AUDIO / f"{name}.m4a")]
    for i, s in enumerate(scenes):
        if s["fx"]:
            ins += ["-i", str(AUDIO / f"{FX[s['fx']][0]}.m4a")]
    clip = work / "recap.mp4"
    run([FFMPEG, "-y", "-v", "error", *ins, "-filter_complex", mix_filter(music, fx), "-map", "0:v", "-map", "[a]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", str(clip)])
    used = {m[0] for m in music} | {FX[s["fx"]][0] for s in scenes if s["fx"]}
    return clip, used


def credits(used):
    names = {"m1-warm": "Heartwarming", "m2-worry": "Apprehension", "m3-sad": "Touching Moments Two", "m4-end": "Healing",
             "fx-meow": "cat meowing", "fx-siren": "Ambulance", "fx-knock": "Door knocker", "fx-thunder": "truenos"}
    lines = (AUDIO / "เครดิต.txt").read_text(encoding="utf-8").splitlines()
    return [l for l in lines if any(names[u] in l for u in used)]


def make_longstory(idea="", seconds=0, log=print, ai="auto", progress=None, **_):
    """คืน (path ของไฟล์ final, plan)"""
    idea = (idea or "").strip()
    seconds = seconds or AUTO_SECONDS
    report(progress, idea[:60] or "เรื่องยาว สติ๊กแมน", 0, "เขียนบท")
    # ไม่ใส่ไอเดีย: มีงานค้างที่ไม่ได้ใส่ไอเดียเหมือนกัน ทำต่อก่อน (ภาพ/เสียงที่ทำแล้วไม่เสียซ้ำ)
    resume = [p.parent for p in sorted(OUT.glob("long-*/plan.json"))
              if not idea and (p.parent / "idea.txt").is_file() and (p.parent / "idea.txt").read_text(encoding="utf-8") == ""]
    work = resume[0] if resume else OUT / ("long-" + hashlib.sha1((idea or datetime.now().isoformat()).encode()).hexdigest()[:10])
    work.mkdir(parents=True, exist_ok=True)
    (work / "idea.txt").write_text(idea, encoding="utf-8")
    plan = write_plan(work, idea, seconds, ai, log)
    title = plan["title"]
    report(progress, title, 5, f"ได้บทแล้ว {len(plan['scenes'])} ฉาก")
    draw(work, plan, log, progress)
    voices(work, plan, log, progress)
    clip, used = cut(work, plan, log, progress)
    report(progress, title, 95, "ย้ายไปโฟลเดอร์ final")
    first = next((work / "img" / f"{i:02d}.png" for i, s in enumerate(plan["scenes"], 1)
                  if (work / "img" / f"{i:02d}.png").is_file() and s["cast"] != ["nongmor"]), None)
    cover = Path(shutil.copy(first, OUT / f"{work.name}.cover.png")) if first else None
    keep = nongmor.STUDIO / "assets" / "story-refs" / work.name  # รูปหลักตัวละครเก็บไว้ (ทำภาคต่อ/ปกได้)
    keep.mkdir(parents=True, exist_ok=True)
    for p in (work / "img").glob("char-*.png"):
        shutil.copy(p, keep / p.name)
    out = finalize(clip, plan, work.name, "เรื่องยาว", idea or title, "-")
    if cover:
        cover.replace(out.with_name(out.stem + ".cover.png"))
    txt = out.with_suffix(".txt")
    rest = txt.read_text(encoding="utf-8").split("\n", 1)[1] if txt.is_file() else ""
    notes = [f"เสียงพากย์: ElevenLabs (เสียงน้องหมอ, {nongmor.VOICE_MODEL})", f"ภาพ: วาดด้วย Codex · รูปหลักตัวละครอยู่ที่ {keep.relative_to(nongmor.ROOT)}",
             "เพลงและเสียงประกอบ (ต้องใส่เครดิตในคำอธิบาย):\n" + "\n".join(credits(used))]
    txt.write_text(nongmor.post_text(plan) + "\n\nเพลง: Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 3.0"
                   + "\n\n----- ข้างล่างนี้ไม่ต้องโพสต์ -----\n" + rest.lstrip("\n") + "\n" + "\n\n".join(notes) + "\n", encoding="utf-8")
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
