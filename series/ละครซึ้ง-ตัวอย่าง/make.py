"""ละครซึ้งเล่าโดยน้องหมอ: ภาพนิ่ง 16:9 + เสียงน้องหมอ + เสียงบรรยากาศตามฉาก + เปียโนเบาๆ ทั้งเรื่อง
uv run --no-project make.py voice   = เสียงน้องหมอทีละประโยค → voice/NN-K.mp3 (ทำแล้วไม่ทำซ้ำ ประหยัดเครดิต)
uv run --no-project make.py cut     = img/NN.png + เสียง + sfx/ → ละครซึ้ง.mp4
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import nongmor  # noqa: E402

W, H, FPS = 1920, 1080, 30
GAP, TAIL = 0.45, 1.0  # เว้นระหว่างประโยค / ท้ายฉากก่อนเปลี่ยนภาพ
AMB_VOL = 0  # ปิดเสียงฝน/ถนน: ผู้ใช้ฟังแล้วรำคาญจนปวดหัว (ฝนเร่ง 34 dB มีเสียงซ่า ถนนมีรถวิ่งตลอด) เดิม 0.22
# เพลงเปลี่ยนตามอารมณ์เรื่อง (ฉากเริ่ม, ไฟล์, ปรับดัง dB ให้ทุกเพลงดังเท่ากัน) ผู้ใช้ว่าเปียโนเบาๆ ทั้งเรื่องฟังแล้วง่วง
ACTS = [("01", "m1-warm", 0), ("08", "m2-worry", -2), ("14", "m3-sad", 12), ("17", "m4-end", -2)]
MUSIC_DB = -9  # เพลงเต็มเสียงตอนไม่มีคนพูด แล้วหลบลงเองตอนน้องหมอพูด (sidechain)
# เสียงประกอบ: ฉาก -> [(ไฟล์, วินาทีหลังเริ่มฉาก, ปรับดัง dB)]
FX = {"04": [("fx-thunder", 0, -2)], "05": [("fx-meow", 6.5, -8)], "06": [("fx-meow", 0.5, -10)],
      "10": [("fx-meow", 4, -12)], "12": [("fx-meow", 0.3, -6), ("fx-knock", 7, -4), ("fx-knock", 8.6, -4)],
      "13": [("fx-siren", -4.5, 0)]}  # วินาทีติดลบ = นับถอยจากท้ายฉาก


def scenes():
    rows = re.findall(r"^\| (\d\d) \|([^|]*)\|([^|]*)\|([^|]*)\|$", (HERE / "บท.md").read_text(encoding="utf-8"), re.M)
    return [dict(n=n, sound=s.strip(), lines=[x.strip() for x in t.split(" / ") if x.strip()]) for n, _, s, t in rows]


def voice():
    (HERE / "voice").mkdir(exist_ok=True)
    flat = [(s["n"], k, line) for s in scenes() for k, line in enumerate(s["lines"])]
    for i, (n, k, line) in enumerate(flat):
        path = HERE / "voice" / f"{n}-{k}.mp3"
        if not path.is_file():
            nongmor.speak(line, path, prev=flat[i - 1][2] if i else "", nxt=flat[i + 1][2] if i + 1 < len(flat) else "")
            print("เสียง", path.name)


def seconds(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                capture_output=True, text=True).stdout)


def ff(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *map(str, args)], check=True)


def cut():
    tmp = HERE / "tmp"
    tmp.mkdir(exist_ok=True)
    parts, pos, starts, durs = [], {"rain": 0.0, "street": 0.0}, {}, {}
    for s in scenes():
        mp3s = [HERE / "voice" / f"{s['n']}-{k}.mp3" for k in range(len(s["lines"]))]
        # เสียงพากย์ของฉาก: ประโยคต่อกัน เว้นช่วงหายใจ
        ins = [a for m in mp3s for a in ("-i", m)]
        chain = "".join(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={GAP}[a{i}];" for i in range(len(mp3s)))
        wav = tmp / f"v{s['n']}.wav"
        if not wav.is_file() or wav.stat().st_mtime < max(m.stat().st_mtime for m in mp3s):
            ff(*ins, "-filter_complex", chain + "".join(f"[a{i}]" for i in range(len(mp3s))) + f"concat=n={len(mp3s)}:v=0:a=1[o]",
               "-map", "[o]", "-c:a", "pcm_s16le", wav)
        dur = seconds(tmp / f"v{s['n']}.wav") + TAIL
        frames = int(dur * FPS)
        img = HERE / "img" / f"{s['n']}.png"
        if not img.is_file():  # Codex ยังวาดไม่ครบ ใช้ภาพก่อนหน้า
            img = parts[-1][1]
        # ซูมสลับเข้า/ออกทีละฉาก ให้ไม่จำเจ (ขยาย 2 เท่าก่อน zoompan กันภาพสั่น)
        z = f"1+0.07*on/{frames}" if int(s["n"]) % 2 else f"1.07-0.07*on/{frames}"
        vf = (f"[0:v]scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
              f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS},"
              f"fade=in:d=0.4,fade=out:st={dur-0.4:.2f}:d=0.4,format=yuv420p[v]")
        if AMB_VOL and s["sound"] in pos:  # เสียงบรรยากาศเล่นต่อจากจุดเดิมของไฟล์ ไม่วนต้นใหม่ทุกฉาก
            amb = ["-ss", f"{pos[s['sound']]:.2f}", "-stream_loop", "-1", "-i", HERE / "sfx" / f"{s['sound']}.m4a"]
            pos[s["sound"]] += dur
            af = (f"[1:a]apad[vo];[2:a]volume={AMB_VOL},afade=in:d=0.6,afade=out:st={dur-0.6:.2f}:d=0.6[bg];"
                  f"[vo][bg]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            amb, af = [], "[1:a]apad[a]"
        out = tmp / f"{s['n']}.mp4"
        starts[s["n"]] = sum(seconds(p) for p, _ in parts)
        durs[s["n"]] = dur
        if out.is_file() and out.stat().st_mtime > max(img.stat().st_mtime, wav.stat().st_mtime):
            parts.append((out, img))  # ภาพและเสียงไม่เปลี่ยน ไม่ต้องเข้ารหัสวิดีโอฉากนี้ใหม่
            continue
        ff("-loop", "1", "-i", img, "-i", tmp / f"v{s['n']}.wav", *amb, "-filter_complex", vf + ";" + af,
           "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
           "-c:a", "aac", "-b:a", "192k", "-ar", "44100", out)
        parts.append((out, img))
        print("ฉาก", s["n"], f"{dur:.1f} วิ")
    (tmp / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p, _ in parts), encoding="utf-8")
    ff("-f", "concat", "-safe", "0", "-i", tmp / "list.txt", "-c", "copy", tmp / "story.mp4")
    total = seconds(tmp / "story.mp4")
    # เพลงตามอารมณ์แต่ละช่วง วนเพลงจนจบช่วง จางออกก่อนเปลี่ยนเพลง
    ins, chain, labels = ["-i", tmp / "story.mp4"], [], []
    for i, (first, name, db) in enumerate(ACTS):
        a = starts[first]
        b = starts[ACTS[i + 1][0]] if i + 1 < len(ACTS) else total
        ins += ["-stream_loop", "-1", "-i", HERE / "sfx" / f"{name}.m4a"]
        chain.append(f"[{len(labels) + 1}:a]atrim=0:{b - a:.2f},asetpts=PTS-STARTPTS,volume={db + MUSIC_DB}dB,"
                     f"afade=in:d=1.5,afade=out:st={b - a - 2.5:.2f}:d=2.5[m{i}]")
        labels.append(f"[m{i}]")
    chain.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[music]")
    # เสียงประกอบวางตามเวลาในเรื่อง
    fx = []
    for n, items in FX.items():
        for name, off, db in items:
            t = starts[n] + (off if off >= 0 else durs[n] + off)
            k = 1 + len(ACTS) + len(fx)  # ลำดับ input: เรื่อง, เพลงทุกช่วง, แล้วเสียงประกอบ
            ins += ["-i", HERE / "sfx" / f"{name}.m4a"]
            ms = int(t * 1000)
            chain.append(f"[{k}:a]volume={db}dB,adelay={ms}|{ms}[f{len(fx)}]")
            fx.append(f"[f{len(fx)}]")
    # เพลงหลบลงเองตอนมีเสียงพูด (sidechain) แล้วรวมกับเสียงเรื่องและเสียงประกอบ
    chain.append("[0:a]asplit=2[story][key]")
    chain.append("[music][key]sidechaincompress=threshold=0.05:ratio=8:attack=40:release=700[ducked]")
    chain.append(f"[story][ducked]{''.join(fx)}amix=inputs={2 + len(fx)}:duration=first:normalize=0,alimiter=limit=0.95[a]")
    final = HERE / "ละครซึ้ง.mp4"
    ff(*ins, "-filter_complex", ";".join(chain), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
       "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", final)
    print("เสร็จ", final, f"{total/60:.0f} นาที {total%60:.0f} วิ")


if __name__ == "__main__":
    {"voice": voice, "cut": cut}[sys.argv[1]]()
