"""กระดานวาดของน้องหมอ (2026-10-31c, ปรับ 2026-10-31d: เช็กเวลาวาดภาพวาดเฉพาะเรื่องด้วย): เลือกแบบวาดต่อกระดาน + ภาพวาดเฉพาะเรื่อง (custom) + กันซ้ำข้ามคลิป
- ชั้น 1: แบบสำเร็จรูปใน doctor-kid/sketch.js ที่ AI จัดอันดับมาให้ตามเนื้อหา เลือกแบบที่วาดทันเวลา (เร่งไม่เกิน 1.3 เท่า)
  และไม่เพิ่งใช้ในคลิปก่อนๆ (น้ำหนักลดลง ไม่ห้ามเด็ดขาด)
- ชั้น 2: ภาพวาดเส้นที่ AI วาดเองเฉพาะเรื่อง ตรวจรูปทรงก่อนใช้ ไม่เกิน 4 ภาพต่อคลิป ผ่านแล้วเก็บเข้าคลัง assets/sketch-lib/custom.json
"""
import hashlib, json, math, random, subprocess, tempfile
from pathlib import Path

HIST_N = 4            # จำกี่คลิปล่าสุด
MAX_PER_CLIP = 2      # แบบเดียวกันไม่เกิน 2 กระดานต่อคลิป
MAX_CUSTOM = 4        # ภาพวาดเฉพาะเรื่องไม่เกิน 4 ภาพต่อคลิป
MAX_SPEED = 1.3       # ต้องวาดเร็วกว่าปกติไม่เกินเท่านี้ถึงจะนับว่าทัน (เท่ากับ MAX_SPEEDUP ใน sketch.js)
MAX_SPEED_CUSTOM = 1.3  # ภาพวาดเฉพาะเรื่อง: เกิน 1.3 ได้นิดหน่อย (sketch.js ข้ามเส้นรายละเอียดที่ติด opt ได้) เกินนี้ไม่ใช้
GENERIC = {"word", "question", "cross", "check"}  # แบบกว้างๆ ใช้เมื่อไม่มีแบบอื่นเท่านั้น


def load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def validate_custom(d):
    """คืนเหตุผลที่ไม่ผ่าน หรือ None ถ้าใช้ได้: 6-60 เส้น จุดอยู่ใน 0-1 กินพื้นที่พอ เส้นยาวพอ กระจายทั่วกรอบ ป้ายไม่ว่าง"""
    if not isinstance(d, dict) or not isinstance(d.get("strokes"), list):
        return "no strokes"
    S = d["strokes"]
    if not 6 <= len(S) <= 60:
        return f"stroke count {len(S)}"
    xs, ys, ink = [], [], 0.0
    for s in S:
        p = s.get("p") if isinstance(s, dict) else None
        if not isinstance(p, list) or not 2 <= len(p) <= 200:
            return "bad stroke"
        for q in p:
            if not (isinstance(q, list) and len(q) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and -0.02 <= v <= 1.02 for v in q)):
                return "bad point"
            xs.append(q[0]); ys.append(q[1])
        ink += sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
    if max(xs) - min(xs) < 0.35 or max(ys) - min(ys) < 0.3:
        return "too small"
    if ink < 1.5:
        return "too little ink"
    cells = set()  # ช่องตาราง 6x6 ที่เส้นผ่าน (เดินตามเส้น ไม่ใช่แค่จุดปลาย) = ภาพกระจายเต็มกรอบ ไม่กองอยู่มุมเดียว
    for s in S:
        p = s["p"]
        for a, b in zip(p, p[1:] + ([p[0]] if s.get("closed") else [])):
            k = max(1, int(math.dist(a, b) / 0.04))
            for j in range(k + 1):
                x, y = a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k
                cells.add((min(5, max(0, int(x * 6))), min(5, max(0, int(y * 6)))))
    if len(cells) < 12:
        return f"coverage {len(cells)}/36"
    labels = d.get("labels", [])
    if not isinstance(labels, list) or len(labels) > 4:
        return "bad labels"
    for l in labels:
        if not isinstance(l, dict) or not str(l.get("t", "")).strip() or len(str(l.get("t"))) > 24:
            return "bad label"
    return None


def save_custom(lib_path, d, clip=""):
    lib = load(lib_path, {"drawings": []})
    h = hashlib.sha1(json.dumps(d["strokes"]).encode()).hexdigest()[:10]
    if not any(x.get("hash") == h for x in lib["drawings"]):
        lib["drawings"].append({"id": str(d.get("id") or h), "tags": [str(t).lower() for t in d.get("tags", []) if str(t).strip()][:8],
                                "strokes": d["strokes"], "labels": d.get("labels", []), "hash": h, "clip": clip})
        save(lib_path, lib)
    return h


def weight(name, hist):
    """ใช้ไปในคลิปล่าสุด (HIST_N คลิป) = น้ำหนักลดลง ยิ่งใหม่ยิ่งลด"""
    w = 1.0
    for age, clip in enumerate(reversed(hist.get("clips", [])[-HIST_N:])):
        if name in clip.get("layouts", []) or name in clip.get("icons", []) or name in clip.get("custom", []):
            w *= 0.35 + 0.15 * age
    return w


def node_fits(studio):
    """เช็กเวลาวาดจริงด้วย sketch.js (node doctor-kid/fit.js) ครั้งเดียวทั้งคลิป คืนฟังก์ชัน [(draw, draw_text, dur, text, i)] -> [speed]"""
    def fits(tries):
        if not tries:
            return []
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump([list(t) for t in tries], f, ensure_ascii=False)
        try:
            out = subprocess.run(["node", "fit.js", f.name], cwd=studio, capture_output=True, text=True, encoding="utf-8", timeout=120)
            rows = json.loads(out.stdout.strip().splitlines()[-1])
            return [float(r.get("speed", 99)) for r in rows]
        finally:
            Path(f.name).unlink(missing_ok=True)
    return fits


def plan(boards, hist, lib, seed=0, fits=None, log=print):
    """boards: [{beat, dur, text, i, candidates:[(draw, draw_text)] (ดีสุดก่อน), custom?:dict, tags:[], word}]
    คืน [{beat, draw, draw_text, custom?, fallback?}] + รายงาน {"accepted": [...], "rejected": [[id, เหตุผล]]}"""
    rnd = random.Random(seed)
    used, out, prev, ncustom, report = {}, [], None, 0, {"accepted": [], "rejected": [], "reused": []}
    cand_lists = []
    for b in boards:
        c = [(d, t) for d, t in b.get("candidates", []) if isinstance(d, str)]
        if ("", []) not in c:
            c = c + [("", [])]  # ตัวสำรองท้ายสุด: ว่าง = sketch.js เดาแบบเองจากประโยค (ใช้เมื่อแบบที่ AI ให้วาดไม่ทัน)
        cand_lists.append(c)
    tries = [(d, t, b["dur"], b.get("text", ""), b.get("i", 0)) for b, c in zip(boards, cand_lists) for d, t in c]
    ctries = [n for n, b in enumerate(boards) if isinstance(b.get("custom"), dict) and validate_custom(b["custom"]) is None]
    tries += [("custom", [], boards[n]["dur"], boards[n].get("text", ""), boards[n].get("i", 0), boards[n]["custom"]) for n in ctries]
    rtries = []  # ภาพวาดในคลัง (แท็กตรงกัน) ที่อาจหยิบมาใช้ซ้ำ: เช็กเวลาวาดด้วย (ไม่เกิน 3 ภาพต่อกระดาน)
    for n, b in enumerate(boards):
        tags = {str(t).lower() for t in b.get("tags", [])}
        for d in [d for d in lib.get("drawings", []) if tags & set(d.get("tags", [])) and validate_custom(d) is None][:3]:
            rtries.append((n, str(d.get("id"))))
            tries.append(("custom", [], b["dur"], b.get("text", ""), b.get("i", 0), d))
    try:
        speeds = fits(tries) if fits else []
    except Exception as e:
        log(f"เช็กเวลาวาดไม่ได้ ({type(e).__name__}) · เลือกตามลำดับของ AI")
        speeds = []
    speed = {(id(c), k): (speeds[n] if n < len(speeds) else 1.0) for n, (c, k) in enumerate((c, k) for c in cand_lists for k in range(len(c)))}
    base = sum(len(c) for c in cand_lists)
    cspeed = {n: (speeds[base + m] if base + m < len(speeds) else 1.0) for m, n in enumerate(ctries)}
    base += len(ctries)
    rspeed = {key: (speeds[base + m] if base + m < len(speeds) else 1.0) for m, key in enumerate(rtries)}
    for n, (b, c) in enumerate(zip(boards, cand_lists)):
        fallback = next((d for d, _ in c if d and d != "custom"), "")
        custom, slow = b.get("custom"), False
        if custom is not None:
            reason = validate_custom(custom) or ("เกิน 4 ภาพต่อคลิป" if ncustom >= MAX_CUSTOM else None)
            if reason is None and cspeed.get(n, 1.0) > MAX_SPEED_CUSTOM:
                reason, slow = f"วาดไม่ทันใน {b['dur']:.1f} วิ (ต้องเร่ง {cspeed[n]:.1f} เท่า)", True
            name = str(custom.get("id") if isinstance(custom, dict) else "?")
            if reason is None:
                out.append({"beat": b["beat"], "draw": "custom", "draw_text": [], "custom": custom, "fallback": fallback or "word", "speed": cspeed.get(n, 1.0)})
                ncustom += 1; prev = "custom"; report["accepted"].append(name)
                continue
            report["rejected"].append([name, reason])
        tags = {str(t).lower() for t in b.get("tags", [])}
        reuse = [d for d in lib.get("drawings", []) if tags & set(d.get("tags", [])) and weight("custom:" + str(d.get("id")), hist) > 0.5
                 and validate_custom(d) is None and "custom:" + str(d.get("id")) not in {"custom:" + str((o.get("custom") or {}).get("id")) for o in out}
                 and rspeed.get((n, str(d.get("id"))), 99) <= MAX_SPEED_CUSTOM]
        if reuse and ncustom < MAX_CUSTOM:
            out.append({"beat": b["beat"], "draw": "custom", "draw_text": [], "custom": reuse[0], "fallback": fallback or "word",
                        "speed": rspeed.get((n, str(reuse[0].get("id"))), 1.0)})
            ncustom += 1; prev = "custom"; report["reused"].append(str(reuse[0].get("id")))
            continue
        idx = [k for k, (d, _) in enumerate(c) if not (d and d == prev) and used.get(d, 0) < MAX_PER_CLIP] or list(range(len(c)))
        ok = [k for k in idx if speed[(id(c), k)] <= MAX_SPEED]
        idx = [k for k in ok if c[k][0]] or ok or [min(idx, key=lambda k: speed[(id(c), k)])]  # แบบที่ AI ให้และวาดทันก่อน > เดาเอง > ใกล้ทันที่สุด
        ws = [weight(c[k][0], hist) * (0.5 ** r) * (0.4 if c[k][0] in GENERIC else 1) for r, k in enumerate(idx)]
        k = rnd.choices(idx, ws)[0]
        d, t = c[k]
        used[d] = used.get(d, 0) + 1; prev = d
        out.append({"beat": b["beat"], "draw": d, "draw_text": t, "speed": speed[(id(c), k)], **({"custom_slow": True, "custom_speed": round(cspeed.get(n, 1.0), 3), "custom_strokes": len(custom["strokes"])} if slow else {})})
    return out, report


def record(hist_path, clip_key, segments):
    """จดว่าคลิปนี้ใช้แบบ/ไอคอน/ภาพวาด/ท่าเปิดปิดอะไร ไว้ลดน้ำหนักในคลิปถัดไป"""
    hist = load(hist_path, {"clips": []})
    lay, ic, cu, seen = [], [], [], set()
    for s in segments:
        b = s.get("beat") or id(s)
        if b in seen:
            continue
        seen.add(b)
        if s.get("draw") == "custom":
            cu.append("custom:" + str((s.get("custom") or {}).get("id")))
        elif s.get("draw") and not s.get("image"):
            lay.append(s["draw"])
        ic += [str(x).split(":")[0] for x in s.get("draw_text", []) if isinstance(x, str) and ":" in x]
    poses = [s.get("pose") for s in segments if s.get("pose")]
    entry = {"clip": clip_key, "layouts": lay, "icons": ic, "custom": cu, "open": poses[:1], "close": poses[-1:]}
    hist["clips"] = [c for c in hist.get("clips", []) if c.get("clip") != clip_key][-(HIST_N * 3):] + [entry]
    save(hist_path, hist)
    return entry


def recent_poses(hist_path, n=5):
    hist = load(hist_path, {"clips": []})
    clips = hist.get("clips", [])[-n:]
    return [p for c in clips for p in c.get("open", [])], [p for c in clips for p in c.get("close", [])]


if __name__ == "__main__":
    good = {"id": "t", "strokes": [{"p": [[x / 10, y / 10], [x / 10 + 0.1, y / 10 + 0.1]]} for x in range(0, 9, 2) for y in range(0, 9, 3)][:20]}
    assert validate_custom(good) is None, validate_custom(good)
    assert validate_custom({"strokes": [{"p": [[0.1, 0.1], [0.2, 0.2]]}] * 8}) == "too small"
    assert validate_custom({"strokes": [{"p": [[0, 0], [2, 2]]}] * 8}) == "bad point"
    bs = [{"beat": f"b{i}", "dur": 6, "text": "x", "i": i, "candidates": [("list", ["a", "b"]), ("steps", ["a", "b"])]} for i in range(4)]
    o, r = plan(bs, {"clips": []}, {"drawings": []}, fits=lambda t: [1.0] * len(t))
    assert [x["draw"] for x in o].count("list") <= 2 and all(a["draw"] != b["draw"] for a, b in zip(o, o[1:]))
    o, r = plan([{**bs[0], "custom": good}, {**bs[1], "custom": {"strokes": []}}], {"clips": []}, {"drawings": []}, fits=lambda t: [1.0] * len(t))
    assert o[0]["draw"] == "custom" and o[1]["draw"] != "custom" and r["accepted"] == ["t"] and r["rejected"][0][1] == "stroke count 0"
    o, _ = plan([bs[0]], {"clips": []}, {"drawings": []}, fits=lambda t: [2.0, 1.1, 2.0])
    assert o[0]["draw"] == "steps"
    print("boardplan ok")
