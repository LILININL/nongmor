"""ซีรีส์น้องหมอ: ทำเสียง + ตัดต่อทีละตอน จากตารางบทใน series/<เรื่อง>/บท-*.md
uv run series/make_episode.py voice <ตอน>              = เสียงน้องหมอทีละช็อต → ep<NN>/voice/NN.mp3
uv run series/make_episode.py cut <ตอน> "<ชื่อคลิป>"   = ต่อ ep<NN>/video/NN.mp4 + เสียง + ซับ → final/
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import nongmor  # noqa: E402

SERIES = Path(__file__).resolve().parent / "หมอหลวงทะลุมิติ"


def shots(ep):
    """[(ช็อต, บท)] ของตอนนี้ ตัด 「」 ออก (ใช้เสียงน้องหมอทั้งตอน)"""
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(SERIES.glob("บท-*.md")))
    part = re.search(rf"^## ตอนที่ {ep} .*?(?=^## |\Z)", text, re.M | re.S)
    if not part:
        sys.exit(f"ไม่เจอตอนที่ {ep} ในไฟล์บท")
    rows = re.findall(r"^\| (\d+) \|.*\| (.*) \|$", part.group(0), re.M)
    return [(int(n), re.sub(r"[「」]", "", line).strip()) for n, line in rows]


def voice(ep):
    out = SERIES / f"ep{ep:02d}" / "voice"
    out.mkdir(parents=True, exist_ok=True)
    rows = shots(ep)
    for i, (n, line) in enumerate(rows):
        path = out / f"{n:02d}.mp3"
        if path.is_file():  # ทำแล้วไม่ทำซ้ำ (ประหยัดเครดิต)
            continue
        prev = rows[i - 1][1] if i else ""
        nxt = rows[i + 1][1] if i + 1 < len(rows) else ""
        nongmor.speak(line, path, prev=prev, nxt=nxt)
        print(f"เสียงช็อต {n} เสร็จ")


def sub_chunks(line, limit=24):
    """ซับช่วงสั้นไม่เกิน ~24 ตัวอักษร ตัดตรงช่องว่าง (ไทยเว้นวรรคระหว่างวลี)"""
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


def cut(ep, title):
    base = SERIES / f"ep{ep:02d}"
    rows = shots(ep)
    parts, events, t = [], [], 0.0
    for n, line in rows:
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
    ass.write_text("[Script Info]\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
                   "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginV\n"
                   "Style: Sub,Leelawadee UI,64,&H00FFFFFF,&H00000000,&H80000000,1,1,5,2,2,360\n\n[Events]\n"
                   "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(events) + "\n",
                   encoding="utf-8-sig")
    final = ROOT / "final" / f"{title}.mp4"
    sub = ass.as_posix().replace(":", r"\:")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-vf", f"ass='{sub}'", "-c:v", "libx264", "-crf", "20", "-c:a", "copy", str(final)], check=True)
    print(f"เสร็จ: {final} ยาว {t:.1f} วินาที")


if __name__ == "__main__":
    assert ass_time(65.5) == "0:01:05.50"
    assert sub_chunks("ก ข ค", limit=3) == ["ก ข", "ค"]
    assert len(shots(1)) == 11
    if len(sys.argv) < 3 or sys.argv[1] not in ("voice", "cut"):
        sys.exit(__doc__)
    if sys.argv[1] == "voice":
        voice(int(sys.argv[2]))
    else:
        cut(int(sys.argv[2]), sys.argv[3])
