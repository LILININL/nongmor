"""เสียงประจำตัวโมจิ (ผู้ใช้ 2026-12-02: "สร้างเสียงพูดเฉพาะของโมจิ แบบเสียงบอกอารมณ์ตอนนั้นๆ")
เสียงเดียวกันทุกตอน (รอบก่อนเอาเสียงแมวจากไหนไม่รู้มาวน ผู้ใช้ว่าปวดหู) -> library/voice/<อารมณ์>-<n>.m4a
ขั้นตอน: ElevenLabs ออกแบบเสียง 3 แบบ (library/voice/design-*.mp3 + design.json) -> ผู้ใช้เลือก -> บันทึกเป็นเสียงในบัญชี -> eleven_v3 พูดทุกอารมณ์
รัน: uv run python mochi-anime/make_voice.py <แบบที่เลือก 1-3>   (ทำเฉพาะอารมณ์ที่ยังไม่มีไฟล์ · เลือกแล้วจำ voice_id ไว้ใน voice.json)
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
OUT = HERE / "library" / "voice"
VARIANTS = 2  # อารมณ์ละ 2 แบบ สลับกัน ไม่ได้ยินเสียงเดิมซ้ำ
# อารมณ์ (ชื่อตรงกับ mochi_story.POSE_VOICE): เสียงเหมียว/อุทานสั้นๆ ไม่มีคำพูดภาษาคน ใช้แท็กอารมณ์ของ eleven_v3
LINES = {
    "curious": "[curious] Mew? Hmm?",
    "happy": "[happy] Mew mew! Hehe!",
    "excited": "[excited] Wow, wow! Mew mew mew!",
    "surprised": "[gasps] Mew?!",
    "pout": "[annoyed] Hmph! Hmph!",
    "cry": "[crying] Mew... mew...",
    "yawn": "[yawns] Haaaa... mew.",
    "focus": "[whispers] Mmmm... mew.",
    "sleep": "[sighs] Zzz... mew...",
}


def call(path, body):
    import nongmor
    req = urllib.request.Request("https://api.elevenlabs.io" + path, json.dumps(body).encode(),
                                 headers={"xi-api-key": nongmor.api_key(), "Content-Type": "application/json"}, method="POST")
    try:
        return urllib.request.urlopen(req, timeout=180).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs ตอบ {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def voice_id(choice):
    """บันทึกแบบที่ผู้ใช้เลือกเป็นเสียงในบัญชี (ครั้งเดียว)"""
    saved = OUT / "voice.json"
    if saved.is_file():
        return json.loads(saved.read_text(encoding="utf-8"))["voice_id"]
    design = json.loads((OUT / "design.json").read_text(encoding="utf-8"))
    got = json.loads(call("/v1/text-to-voice", {"voice_name": "Mochi", "voice_description": design["description"],
                                               "generated_voice_id": design["ids"][str(choice)]}))
    saved.write_text(json.dumps({"voice_id": got["voice_id"], "design": choice}, indent=1), encoding="utf-8")
    return got["voice_id"]


def main(choice):
    vid = voice_id(choice)
    for emo, text in LINES.items():
        for n in range(1, VARIANTS + 1):
            dst = OUT / f"{emo}-{n}.m4a"
            if dst.is_file():
                continue
            print(f"เสียงโมจิ {emo} แบบ {n}...", flush=True)
            mp3 = dst.with_suffix(".mp3")
            mp3.write_bytes(call(f"/v1/text-to-speech/{vid}?output_format=mp3_44100_128", {"text": text, "model_id": "eleven_v3", "seed": n * 101}))
            # ตัดเงียบหัวท้าย + ความดังเท่ากันทุกไฟล์
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-af",
                            "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,"
                            "areverse,loudnorm=I=-18:TP=-2", "-ar", "44100", "-c:a", "aac", "-b:a", "160k", str(dst)], check=True)
            mp3.unlink()
    print("เสร็จ:", ", ".join(sorted(p.stem for p in OUT.glob("*-[0-9].m4a"))))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
