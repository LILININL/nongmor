"""สร้างฉากซีรีส์ใน Dreamina จากไฟล์คำสั่ง พรอมต์-ตอนNN*.md ทีละขั้น ทุกขั้นแค่บันทึก + ขอราคา ไม่สั่งสร้าง
uv run series/dreamina_shots.py check <ตอน>   = ตรวจคำสั่งทุกฉาก (ไม่ต่อเน็ต)
uv run series/dreamina_shots.py voice <ตอน>   = สร้างโหนดเสียง Omni ทุกช็อตจากตารางบท แล้วขอราคา
uv run series/dreamina_shots.py start <ตอน>   = สร้างโหนดภาพตั้งต้นของฉากที่ต้องทำภาพใหม่ แล้วขอราคา
uv run series/dreamina_shots.py redo <ตอน> <ฉาก...> = แก้คำสั่งภาพตั้งต้นของฉากที่ระบุตามไฟล์ล่าสุด แล้วขอราคา
uv run series/dreamina_shots.py video <ตอน>   = สร้างโหนดวิดีโอจากภาพตั้งต้นที่เสร็จแล้ว แล้วขอราคา
การกดสร้างจริงต้องอนุมัติเครดิตก่อน (node confirm + node run) ไม่ทำในสคริปต์นี้
โหมดฉาก: frame = ภาพเริ่ม, speak = ภาพ + เสียงให้ปากขยับ, reuse = ใช้คลิปเดิม (· คลิป: <path ใต้โฟลเดอร์เรื่อง>)
"· ภาพ: <node_id>" = ใช้ภาพตั้งต้นที่มีอยู่แล้ว ไม่ต้องมีบล็อก start
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SERIES = Path(__file__).resolve().parent / "หมอหลวงทะลุมิติ"
CLI = r"C:\Users\INFR\bin\dreamina-canvas.exe"
PROJECT = "68809c1c-e38e-4589-bbab-2b815315d6c2"
# รูปอ้างอิงตัวละครที่อัปโหลดไว้ในแคนวาสแล้ว (LIN = ภาพแนวตั้งหน้าตรงที่สร้างใน Dreamina)
REFS = {"MOR": "res:fe98437d-fe1b-497d-a887-bd8c192fb0f8", "CAT": "res:9b806c58-f92c-4c99-823f-7667b8539b81",
        "CHEN": "res:5a190c40-1a8e-4256-bbd3-75f432516122", "PRINCE": "res:eff9963c-f224-4b15-91f1-3238c0293e15",
        "YANG": "res:c5f2fa29-061c-4313-8e98-6f1c50310cbb", "LIN": "node:node_x81zzzyzh2"}
# Omni เลียนเสียงจากเสียงตัวละครชุด PV ตอน 0 (ElevenLabs ที่อัปโหลดไว้) เสียงจะได้เหมือนเดิมทุกตอน
OMNI_REF = {"น้องหมอ": "res:7f918131-9abc-4a6d-9a1f-f6f913029a36", "พระสนม": "res:2b6305f4-e868-4a76-a744-8db6b38a2550",
            "หมอเฉิน": "res:49cc02a1-c1ce-4ae1-a568-dfe69558e9ae", "องค์ชาย": "res:2dd621f6-86bf-4913-936b-11486c708ab8"}  # Omni ต้องใช้เสียงตัวอย่างอย่างน้อย 3 วิ
BANNED = re.compile(r"\b(poison\w*|blood\w*|kill\w*|execut\w*|corpse|gore)\b", re.I)


def prompt_file(ep):
    return sorted(SERIES.glob(f"พรอมต์-ตอน{ep:02d}*.md"))[0]


def block(name, body):
    m = re.search(rf"```{name}\n(.*?)```", body, re.S)
    return m.group(1).strip() if m else None


def load(ep):
    text = prompt_file(ep).read_text(encoding="utf-8")
    raw = block("anchors", text) or block("anchors", prompt_file(0).read_text(encoding="utf-8"))
    anchors = dict(re.findall(r"^([A-Z]+): (.+)$", raw, re.M))
    shots = []
    for m in re.finditer(r"^### ฉาก (\d+) · (.+?)\n(.*?)(?=^### |^---|\Z)", text, re.M | re.S):
        body = m.group(3)
        meta = re.search(r"โหมด: (\w+) · ยาว: (\d+) · ตัวละคร: ([A-Z, ]+?)(?: · ภาพ: (node_\w+))?(?: · คลิป: (\S+))?$", body, re.M)
        shots.append({"n": int(m.group(1)), "title": m.group(2).strip(), "mode": meta.group(1), "dur": int(meta.group(2)),
                      "chars": [c.strip() for c in meta.group(3).split(",")], "image": meta.group(4), "clip": meta.group(5),
                      "start": block("start", body), "video": block("video", body)})
    return anchors, shots


def lines(ep):
    """{ช็อต: (ผู้พูด, บท)} จากตาราง "## ตอนที่ N" ในไฟล์ บท-*.md (ตัดแท็กน้ำเสียง เพราะ Omni อ่านออกเสียง)"""
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(SERIES.glob("บท-*.md")))
    part = re.search(rf"^## ตอนที่ {ep} .*?(?=^## |\Z)", text, re.M | re.S)
    out = {}
    for row in re.findall(r"^\| \d+ \|.*\|$", part.group(0) if part else "", re.M):
        cells = [c.strip() for c in row.strip("|").split("|")]
        out[int(cells[0])] = (cells[-2], re.sub(r"\[[^\]]*\]\s*", "", cells[-1]).strip())
    return out


def expand(prompt, anchors, refs=REFS, extra=None):
    """{MOR} → {{res:id}} (คำบรรยายตัวละคร), {STYLE}/{AVOID} → ข้อความกลาง, {START}/{AUDIO} → อ้างอิงของฉาก"""
    def sub(m):
        key = m.group(1)
        if extra and key in extra:
            return "{{" + extra[key] + "}}"
        if key in refs:
            return "{{" + refs[key] + "}} (" + anchors[key] + ")"
        return anchors[key]
    return re.sub(r"\{([A-Z]+)\}", sub, prompt)


def check(ep):
    anchors, shots = load(ep)
    said = lines(ep)
    problems = []
    for s in shots:
        n = s["n"]
        if n not in said or said[n][0] not in OMNI_REF:
            problems.append(f"ฉาก {n}: ไม่มีบทในตาราง หรือผู้พูดไม่มีเสียง Omni")
        if s["mode"] == "reuse":
            if not s["clip"] or not (SERIES / s["clip"]).is_file():
                problems.append(f"ฉาก {n}: ไม่เจอคลิปที่จะใช้ซ้ำ {s['clip']}")
            continue
        if s["mode"] not in ("frame", "speak") or not s["video"]:
            problems.append(f"ฉาก {n}: โหมดไม่ถูกต้องหรือไม่มีคำสั่งวิดีโอ")
            continue
        if not s["image"]:
            if not s["start"]:
                problems.append(f"ฉาก {n}: ไม่มีคำสั่งภาพตั้งต้น และไม่ได้ระบุภาพเดิม")
                continue
            used = set(re.findall(r"\{([A-Z]+)\}", s["start"])) & set(REFS)
            if used != set(s["chars"]):
                problems.append(f"ฉาก {n}: ตัวละครในภาพ {sorted(used)} ไม่ตรงกับที่ประกาศ {s['chars']}")
        if set(re.findall(r"\{([A-Z]+)\}", s["video"])) & set(REFS):
            problems.append(f"ฉาก {n}: คำสั่งวิดีโอไม่ควรอ้างรูปตัวละครซ้ำ (ใช้ภาพตั้งต้นแทน)")
        if (s["mode"] == "speak") != ("{AUDIO}" in s["video"]):
            problems.append(f"ฉาก {n}: ฉากพูดต้องมี {{AUDIO}} ในคำสั่งวิดีโอ (และฉากไม่พูดห้ามมี)")
        for kind in ("start", "video"):
            if not s[kind]:
                continue
            full = expand(s[kind], anchors, extra={"START": "node:x", "AUDIO": "node:x"})
            if BANNED.search(full):
                problems.append(f"ฉาก {n} ({kind}): มีคำต้องห้าม {BANNED.search(full).group()}")
            if len(full) > 4000:
                problems.append(f"ฉาก {n} ({kind}): ยาว {len(full)} เกิน 4000 ตัวอักษร")
        if not 4 <= s["dur"] <= 15:
            problems.append(f"ฉาก {n}: ความยาว {s['dur']} วิ อยู่นอกช่วง 4–15")
    return shots, problems


def cli(*args):
    out = subprocess.run([CLI, "--format", "json", *args], capture_output=True, text=True, encoding="utf-8")
    if not out.stdout.strip():
        sys.exit(f"Dreamina ไม่ตอบกลับ (รันใหม่ได้ งานที่บันทึกแล้วไม่ซ้ำ): {out.stderr.strip()[:400]}")
    data = json.loads(out.stdout.strip().splitlines()[-1])
    if not data.get("ok"):
        sys.exit(f"Dreamina ตอบกลับไม่สำเร็จ: {json.dumps(data, ensure_ascii=False)[:600]}")
    return data["data"]


def state_path(ep):
    return SERIES / f"ep{ep:02d}" / "dreamina.json"


def create(ep, stage, only=None):
    anchors, shots = load(ep)
    path = state_path(ep)
    path.parent.mkdir(exist_ok=True)
    state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    said = lines(ep)
    if only:
        shots = [s for s in shots if s["n"] in only]
    if stage != "voice":
        shots = [s for s in shots if s["mode"] != "reuse"]  # คลิปเดิม ไม่ต้องทำภาพ/วิดีโอใหม่
    if stage in ("start", "redo"):
        for s in shots:
            if s["image"]:
                state[f"start{s['n']:02d}"] = s["image"]  # ภาพเดิมจาก PV
        shots = [s for s in shots if not s["image"]]
    for s in shots:
        key = f"{'start' if stage == 'redo' else stage}{s['n']:02d}"
        if stage == "redo":  # แก้โหนดภาพตั้งต้นเดิม (คงโหนดไว้ ผลใหม่จะแทนผลเก่า)
            args = ["node", "edit", "image", "--project-id", PROJECT, "--node-id", state[key],
                    "--mode", "i2i", "--model", "seedream_5.0_lite", "--ratio", "9:16", "--prompt", expand(s["start"], anchors)]
            for c in s["chars"]:
                args += ["--ref", REFS[c]]
            cli(*args)
            print(f"ฉาก {s['n']}: แก้คำสั่งภาพตั้งต้นแล้ว")
            continue
        if key in state:  # สร้างแล้ว ไม่สร้างซ้ำ
            continue
        if stage == "voice":
            who, text = said[s["n"]]
            args = ["node", "create", "audio", "--project-id", PROJECT, "--title", f"ตอน{ep}-ฉาก{s['n']}-เสียง-{who}",
                    "--mode", "tts", "--model", "seed_audio_v1", "--scenario", "omni-dubbing",
                    "--ref", OMNI_REF[who], "--prompt", text]
        elif stage == "start":
            args = ["node", "create", "image", "--project-id", PROJECT, "--title", f"ตอน{ep}-ฉาก{s['n']}-ภาพตั้งต้น",
                    "--mode", "i2i", "--model", "seedream_5.0_lite", "--ratio", "9:16", "--prompt", expand(s["start"], anchors)]
            for c in s["chars"]:
                args += ["--ref", REFS[c]]
        else:
            img = "node:" + state[f"start{s['n']:02d}"]
            extra = {"START": img}
            args = ["node", "create", "video", "--project-id", PROJECT, "--title", f"ตอน{ep}-ฉาก{s['n']}",
                    "--model", "seedance_2.0_mini", "--ratio", "9:16", "--resolution", "720p", "--duration", str(s["dur"]),
                    "--ref", img]
            if s["mode"] == "speak":  # ปากขยับตามจังหวะเสียง Omni ของฉากนี้
                extra["AUDIO"] = "node:" + state[f"voice{s['n']:02d}"]
                args += ["--mode", "m2v", "--ref", extra["AUDIO"]]
            else:
                args += ["--mode", "first_last_frame"]
            args += ["--prompt", expand(s["video"], anchors, extra=extra)]
        state[key] = cli(*args)["node"]["nodeId"]
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"ฉาก {s['n']}: บันทึกโหนด {state[key]}")
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    ids = [state[f"{'start' if stage == 'redo' else stage}{s['n']:02d}"] for s in shots]
    if not ids:
        return print("ไม่มีโหนดใหม่ให้ขอราคา")
    quote = cli("node", "quote", "--project-id", PROJECT, *[x for i in ids for x in ("--node-id", i)])
    for item in quote["items"]:
        print(item["nodeId"], item.get("maxCredits"), (item.get("error") or {}).get("message", ""))
    print(f"รวม {quote['totalMaxCredits']} เครดิต (ยังไม่ได้สร้าง ต้องอนุมัติก่อน)")


if __name__ == "__main__":
    anchors_t = {"MOR": "boy", "STYLE": "style"}
    assert expand("{MOR} at {START}. {STYLE}", anchors_t, refs={"MOR": "res:1"}, extra={"START": "node:a"}) == \
        "{{res:1}} (boy) at {{node:a}}. style"
    if len(sys.argv) < 3 or sys.argv[1] not in ("check", "voice", "start", "redo", "video"):
        sys.exit(__doc__)
    ep = int(sys.argv[2])
    shots, problems = check(ep)
    print(f"ตรวจ {len(shots)} ฉาก รวม {sum(s['dur'] for s in shots)} วินาที")
    if problems:
        sys.exit("\n".join(problems))
    print("ผ่านทุกข้อ")
    if sys.argv[1] != "check":
        create(ep, sys.argv[1], only={int(x) for x in sys.argv[3:]} or None)
