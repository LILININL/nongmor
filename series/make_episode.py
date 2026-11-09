"""ซีรีส์น้องหมอ: ทำเสียง + ตัดต่อทีละตอน จากตารางบทใน series/<เรื่อง>/บท-*.md
uv run series/make_episode.py voice <ตอน>              = เสียงตามผู้พูดทีละช็อต → ep<NN>/voice/NN.mp3
uv run series/make_episode.py cut <ตอน> "<ชื่อคลิป>"   = ต่อ ep<NN>/video/NN.mp4 + เสียง + ซับ → final/
ตารางที่มีคอลัมน์ เวลา/ผู้พูด (เช่น PV) = วิดีโอยาวเป็นช่วง ep<NN>/video/part*.mp4 แล้ววางเสียงตามเวลาเริ่มของช็อต
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import nongmor  # noqa: E402

# เรื่องอื่นตั้ง SERIES_DIR=ชื่อโฟลเดอร์ใต้ series/ (ค่าเดิม = หมอหลวงทะลุมิติ)
SERIES = Path(__file__).resolve().parent / os.environ.get("SERIES_DIR", "หมอหลวงทะลุมิติ")
# เสียง ElevenLabs ต่อตัวละคร (คลังเสียงไทย) ผู้พูดอื่นใช้เสียงน้องหมอ
OUT_FPS = os.environ.get("OUT_FPS", "30")  # คลิปที่เติมเฟรมเป็น 32 แล้ว ตั้ง OUT_FPS=32 จะได้ไม่ทิ้งเฟรม
VOICES = {"หมอเฉิน": "jucSqawHKM1rUNf78oZQ", "พระสนม": "8NwLQzLG93MiNxGxKyvC", "องค์ชาย": "wwlSjZ6z5ZVMXPlwGV6Q",
          # หลินเฟิงมี่ร้อยล้าน (2026-11-08) ป้าเหลียนใช้เสียงเดียวกับแม่ เพราะคลังเสียงหญิงไทยมีแค่ 3 เสียงและไม่อยู่ตอนเดียวกัน
          "เฟิงมี่": "7XW5JhaNn90bnFojQ5DA", "ฟางหรง": "8NwLQzLG93MiNxGxKyvC", "ป้าเหลียน": "8NwLQzLG93MiNxGxKyvC",
          "อ้ายเยว่": "MYZYcGOqrkYQcwDunXl7", "หลินเหอ": "xYmBpJREC3WfqEFpbPvO", "หลินคุน": "wwlSjZ6z5ZVMXPlwGV6Q",
          "หลินไฉ่": "ezkLs9Yt73bdKnjZ9EBR", "ซือถู": "LILq5yR811xnLoaLrdK1", "เถ้าแก่ฟาง": "weRAVUYgqjjfUEEu5BsB",
          "บริกร": "RwilAvCC3o05RLuACpAn"}


def shots(ep):
    """[(ช็อต, บท, ผู้พูด, วินาทีเริ่ม|None)] ของตอนนี้ ตัด 「」 ออก
    ตาราง 3 คอลัมน์ (ช็อต|ภาพ|บท) = น้องหมอพูดทั้งตอน, 5 คอลัมน์ (ช็อต|เวลา|ภาพ|ผู้พูด|บท) = มีเวลาเริ่มและผู้พูด"""
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(SERIES.glob("บท-*.md")))
    part = re.search(rf"^## ตอนที่ {ep} .*?(?=^## |\Z)", text, re.M | re.S)
    if not part:
        sys.exit(f"ไม่เจอตอนที่ {ep} ในไฟล์บท")
    out = []
    for row in re.findall(r"^\| \d+ \|.*\|$", part.group(0), re.M):
        cells = [c.strip() for c in row.strip("|").split("|")]
        line = re.sub(r"[「」]", "", cells[-1]).strip()
        if len(cells) >= 5:
            out.append((int(cells[0]), line, cells[-2], float(re.match(r"[\d.]+", cells[1]).group())))
        else:
            out.append((int(cells[0]), line, "น้องหมอ", None))
    return out


def voice(ep):
    out = SERIES / f"ep{ep:02d}" / "voice"
    out.mkdir(parents=True, exist_ok=True)
    rows = shots(ep)
    default = nongmor.VOICE_ID
    for i, (n, line, who, _) in enumerate(rows):
        path = out / f"{n:02d}.mp3"
        if path.is_file():  # ทำแล้วไม่ทำซ้ำ (ประหยัดเครดิต)
            continue
        prev = rows[i - 1][1] if i else ""
        nxt = rows[i + 1][1] if i + 1 < len(rows) else ""
        nongmor.VOICE_ID = VOICES.get(who, default)
        try:
            nongmor.speak(line, path, prev=prev, nxt=nxt)
        finally:
            nongmor.VOICE_ID = default
        print(f"เสียงช็อต {n} ({who}) เสร็จ")


def sub_chunks(line, limit=24):
    """ซับช่วงสั้นไม่เกิน ~24 ตัวอักษร ตัดตรงช่องว่าง (ไทยเว้นวรรคระหว่างวลี) ตัดแท็กน้ำเสียง [nervous] ออก"""
    line = re.sub(r"\[[^\]]*\]\s*", "", line).strip()
    out = []
    for word in line.split():
        if out and len(out[-1]) + 1 + len(word) <= limit:
            out[-1] += " " + word
        else:
            out.append(word)
    return out or [line]


def seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def ass_time(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


ASS_HEAD = ("[Script Info]\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginV\n"
            "Style: Sub,Leelawadee UI,64,&H00FFFFFF,&H00000000,&H80000000,1,1,5,2,2,360\n"
            "Style: Title,Leelawadee UI,92,&H0000D7FF,&H00000000,&H80000000,1,1,7,3,8,170\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def cut_timed(ep, title, rows):
    """วิดีโอยาวเป็นช่วง (part*.mp4) ต่อกัน แล้ววางเสียงแต่ละช็อตที่เวลาเริ่มของมัน (ไม่ทับเสียงก่อนหน้า)"""
    base = SERIES / f"ep{ep:02d}"
    clips = sorted((base / "video").glob("part*.mp4"))
    if not clips:
        sys.exit(f"ยังไม่มีวิดีโอ {base / 'video'}/part*.mp4")
    tmp = base / "tmp"
    tmp.mkdir(exist_ok=True)
    lengths = [seconds(c) for c in clips]
    slow, hold = [1.0] * len(clips), [0.0] * len(clips)
    if len(clips) == len(rows):  # 1 คลิปต่อ 1 ช็อต: เริ่มเสียงตามเวลาจริงของคลิป คลิปที่สั้นกว่าเสียงยืดให้พอดี
        for k, (n, *_) in enumerate(rows):
            need = seconds(base / "voice" / f"{n:02d}.mp3") + 0.3
            if need > lengths[k]:  # ภาพช้าลงไม่เกิน 1.25 เท่า ที่เหลือค้างภาพสุดท้าย
                slow[k] = min(need / lengths[k], 1.25)
                hold[k] = need - lengths[k] * slow[k]
                lengths[k] = need
        rows = [(n, line, who, sum(lengths[:k]) + 0.1) for k, (n, line, who, _) in enumerate(rows)]
    total = sum(lengths)
    ins, delays, events, free = [], [], [], 0.0
    for k, (n, line, who, start) in enumerate(rows):
        audio = base / "voice" / f"{n:02d}.mp3"
        if not audio.is_file():
            sys.exit(f"ยังไม่มีเสียงช็อต {n}")
        at = max(start, free)
        dur = seconds(audio)
        free = at + dur + 0.15
        ins += ["-i", str(audio)]
        delays.append(f"[{k + len(clips)}:a]aresample=44100,adelay={int(at * 1000)}:all=1[a{k}]")
        chunks = sub_chunks(line)
        for j, c in enumerate(chunks):
            events.append(f"Dialogue: 0,{ass_time(at + j * dur / len(chunks))},{ass_time(at + (j + 1) * dur / len(chunks))},Sub,,0,0,0,,{c}")
    end = max(total, free)
    events.append(f"Dialogue: 0,{ass_time(0)},{ass_time(end)},Title,,0,0,0,,{title.split(' ตอน')[0]}")
    ass = tmp / "sub.ass"
    ass.write_text(ASS_HEAD + "\n".join(events) + "\n", encoding="utf-8-sig")
    sub = ass.as_posix().replace(":", r"\:")
    # delogo = ลบป้าย "AI" มุมซ้ายบนที่ติดมาจากภาพตั้งต้นของ Dreamina
    vids = "".join(f"[{i}:v]setpts={slow[i]:.4f}*PTS,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                   f"delogo=x=8:y=8:w=68:h=56,fps={OUT_FPS},setsar=1,"
                   f"tpad=stop_mode=clone:stop_duration={hold[i]:.3f}[v{i}];" for i in range(len(clips)))
    graph = (vids + "".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0,tpad=stop_mode=clone:stop_duration={max(end - total, 0):.2f},"
             f"ass='{sub}',format=yuv420p[v];" + ";".join(delays) + ";"
             + "".join(f"[a{k}]" for k in range(len(rows))) + f"amix=inputs={len(rows)}:normalize=0,apad[a]")
    final = ROOT / "final" / f"{title}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *[x for c in clips for x in ("-i", str(c))], *ins,
                    "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{end:.3f}",
                    "-c:v", "libx264", "-crf", "20", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(final)], check=True)
    print(f"เสร็จ: {final} ยาว {end:.1f} วินาที")


def cut(ep, title):
    base = SERIES / f"ep{ep:02d}"
    rows = shots(ep)
    if rows and rows[0][3] is not None:
        return cut_timed(ep, title, rows)
    parts, events, t = [], [], 0.0
    for n, line, *_ in rows:
        clip, audio = base / "video" / f"{n:02d}.mp4", base / "voice" / f"{n:02d}.mp3"
        if not clip.is_file() or not audio.is_file():
            sys.exit(f"ยังไม่มีวิดีโอหรือเสียงช็อต {n}")
        # ช็อตยาวเท่าเสียง + พัก 0.3 วิ ถ้าเสียงยาวกว่าวิดีโอ ยืดวิดีโอช้าลง (ไม่ตัดเสียง)
        length = max(seconds(audio) + 0.3, 2.0)
        part = base / "tmp" / f"{n:02d}.mp4"
        part.parent.mkdir(exist_ok=True)
        stretch = max(length / seconds(clip), 1.0)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(clip), "-i", str(audio),
                        "-filter_complex", f"[0:v]setpts={stretch:.4f}*PTS,scale=1080:1920:force_original_aspect_ratio=increase,"
                        "crop=1080:1920,fps=30,format=yuv420p[v];[1:a]apad,aresample=44100[a]",
                        "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}", "-c:v", "libx264", "-crf", "20",
                        "-c:a", "aac", "-ar", "44100", "-ac", "2", str(part)], check=True)
        # ซับแบ่งช่วงสั้น ตามกติกาเดิมของน้องหมอ
        chunks = sub_chunks(line)
        step = (length - 0.3) / len(chunks)
        for k, c in enumerate(chunks):
            events.append(f"Dialogue: 0,{ass_time(t + k * step)},{ass_time(t + (k + 1) * step)},Sub,,0,0,0,,{c}")
        parts.append(part)
        t += length
    lst = base / "tmp" / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    ass = base / "tmp" / "sub.ass"
    ass.write_text(ASS_HEAD + "\n".join(events) + "\n", encoding="utf-8-sig")
    final = ROOT / "final" / f"{title}.mp4"
    sub = ass.as_posix().replace(":", r"\:")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-vf", f"ass='{sub}'", "-c:v", "libx264", "-crf", "20", "-c:a", "copy", str(final)], check=True)
    print(f"เสร็จ: {final} ยาว {t:.1f} วินาที")


if __name__ == "__main__":
    assert ass_time(65.5) == "0:01:05.50"
    assert sub_chunks("ก ข ค", limit=3) == ["ก ข", "ค"]
    assert sub_chunks("[nervous] ก ข", limit=3) == ["ก ข"]
    if SERIES.name == "หมอหลวงทะลุมิติ":
        assert len(shots(1)) == 14 and shots(1)[4][2:] == ("หมอเฉิน", 22.0)
        assert len(shots(0)) == 12 and shots(0)[4][2:] == ("หมอเฉิน", 22.0)
    if len(sys.argv) < 3 or sys.argv[1] not in ("voice", "cut"):
        sys.exit(__doc__)
    if sys.argv[1] == "voice":
        voice(int(sys.argv[2]))
    else:
        cut(int(sys.argv[2]), sys.argv[3])
