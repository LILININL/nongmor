"""คลังเพลงพื้นหลังของโมจิ: ElevenLabs Music แต่งครั้งเดียวแล้วใช้ทุกตอน (ผู้ใช้ 2026-12-02: เพลง Kevin MacLeod "กากจัด ไม่น่าฟัง")
library/music/<ชื่อ>.m4a · แพ็กเกจเสียเงินใช้เชิงพาณิชย์ได้ ไม่ต้องใส่เครดิต
รัน: uv run python mochi-anime/make_music.py [ชื่อ ...]   (ทำเฉพาะที่ยังไม่มี)
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
OUT = HERE / "library" / "music"
SECONDS = 90
COMMON = ("Instrumental background music for a cute wordless 2D cartoon about a chubby lavender cat, light and gentle, "
          "plays softly under the picture, steady groove, no vocals, no singing, loopable ending.")
MUSIC = {
    "ukulele": "Cheerful bouncy ukulele and glockenspiel with soft hand claps and light shaker, sunny and playful.",
    "pizzicato": "Sneaky mischievous pizzicato strings with bassoon and light woodblock, tiptoeing comedy, playful.",
    "musicbox": "Cute kawaii music box and celesta with soft marimba and gentle pads, dreamy and sweet but upbeat.",
    "jazz": "Light whimsical cartoon jazz trio: clarinet melody, upright bass, brushed drums, playful swing.",
    "piano": "Bouncy happy piano and xylophone with pizzicato bass, cheerful Saturday morning cartoon, carefree.",
}


def make(name):
    import nongmor
    body = json.dumps({"prompt": f"{MUSIC[name]} {COMMON}", "music_length_ms": SECONDS * 1000, "force_instrumental": True}).encode()
    req = urllib.request.Request("https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128", body,
                                 headers={"xi-api-key": nongmor.api_key(), "Content-Type": "application/json"}, method="POST")
    try:
        data = urllib.request.urlopen(req, timeout=600).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs แต่งเพลงไม่ได้ ({e.code}): {e.read().decode('utf-8', 'replace')[:300]}") from None
    mp3 = OUT / f"{name}.mp3"
    mp3.write_bytes(data)
    # ความดังเท่ากันทุกเพลง (ตัวเล่นปรับเบาลงอีกที)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-c:a", "aac",
                    "-b:a", "192k", str(OUT / f"{name}.m4a")], check=True)
    mp3.unlink()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for n in sys.argv[1:] or MUSIC:
        if not (OUT / f"{n}.m4a").is_file():
            print(f"แต่งเพลง {n}...", flush=True)
            make(n)
    print("เสร็จ:", ", ".join(p.stem for p in sorted(OUT.glob("*.m4a"))))
