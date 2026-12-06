# /// script
# requires-python = "==3.12.*"
# dependencies = ["gradio>=6", "psutil==7.2.2", "google-api-python-client==2.201.0", "google-auth-oauthlib==1.5.0", "mlx-audio==0.5.2; sys_platform == 'darwin'", "torch==2.8.0; sys_platform == 'win32'", "torchaudio==2.8.0; sys_platform == 'win32'", "transformers==5.5.0; sys_platform == 'win32'", "bitsandbytes; sys_platform == 'win32'", "accelerate; sys_platform == 'win32'", "soundfile; sys_platform == 'win32'", "omnivoice; sys_platform == 'win32'", "torch; sys_platform != 'win32'", "faster-whisper>=1.1", "pythainlp>=5", "mflux>=0.23; sys_platform == 'darwin'", "pillow<13"]
# [[tool.uv.index]]
# name = "pytorch-cu128"  # การ์ดจอ RTX 50 ต้องใช้ CUDA 12.8
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# [tool.uv.sources]
# torch = { index = "pytorch-cu128", marker = "sys_platform == 'win32'" }
# torchaudio = { index = "pytorch-cu128", marker = "sys_platform == 'win32'" }
# ///
"""หน้าเว็บกดใช้ recap.py — ดับเบิลคลิก 'เปิดโปรแกรม.command' หรือ uv run app.py"""
import html
import re
import time
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo
from app_startup import restart_previous_instances

if __name__ == '__main__':
    restart_previous_instances()

from functools import partial
import os
import subprocess
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread
from urllib.parse import quote

import gradio as gr
import psutil
import clip_library
import buffer_publisher
import youtube_publisher
import nongmor

from catmeme import make_memes
import longstory
from longstory import make_longstory
from mochi_story import make_mochi
from nongmor import make_doctor, make_doctor_anime, make_doctor_auto, make_doctor_story, pending_clips, publish_pending
from recap import FINAL, MAC, SECONDS, load_text, make_anime

VOICES = {"อัตโนมัติ": "auto", **({} if MAC else {"ชาย · OmniVoice": "omni-male", "หญิง · OmniVoice": "omni-female"}),
          "ชาย · Higgs": "local-male", "หญิง · Higgs": "local-female"}
AIS = {"อัตโนมัติ (แนะนำ)": "auto", "Claude อย่างเดียว": "claude", "Codex อย่างเดียว": "codex", "Grok อย่างเดียว": "grok",
       "รวมพลัง 3 AI (เรื่องยาว)": "collab"}
CSS = """
.gradio-container { max-width: 1440px !important; margin: 0 auto !important; padding: 24px !important; }
.app-head { padding: 8px 0 20px; border-bottom: 1px solid var(--border-color-primary); margin-bottom: 12px; }
.app-head h1 { font-size: 28px; font-weight: 700; margin: 0 0 4px; color: var(--body-text-color); }
.app-head p { margin: 0; font-size: 15px; }
.app-head p, .hint, .job small, .job .stage { color: var(--body-text-color); }
.card { border: 1px solid var(--border-color-primary); border-radius: 16px; padding: 20px; background: var(--block-background-fill); }
.hint { font-size: 14px; margin: 4px 0 0; }
button.lg { min-height: 52px; font-size: 17px; font-weight: 600; }
.steps { list-style: none; padding: 0; margin: 12px 0 0; display: grid; gap: 10px; }
.steps li { display: flex; gap: 12px; align-items: center; font-size: 15px; }
.steps b { flex: 0 0 28px; height: 28px; border-radius: 50%; display: grid; place-items: center;
           background: var(--color-accent-soft); color: var(--color-accent); font-size: 14px; }
.job { border: 1px solid var(--border-color-primary); border-radius: 14px; padding: 16px; margin-bottom: 12px; overflow-wrap: anywhere; }
.job.error { border-color: #DC2626; }
.job small { font-size: 13px; }
.job h3 { margin: 4px 0 6px; font-size: 18px; line-height: 1.4; }
.job .stage { margin: 0 0 10px; font-size: 14px; }
.job.error .stage { color: #DC2626; }
.job .bar { display: flex; align-items: center; gap: 12px; }
.job progress { flex: 1; min-width: 0; height: 10px; accent-color: #6366F1; }
.job strong { font-variant-numeric: tabular-nums; }
.job a { display: inline-flex; align-items: center; min-height: 44px; margin-top: 12px; padding: 0 18px; border-radius: 10px;
         background: #059669; color: #fff !important; text-decoration: none; font-weight: 600; }
.job a:focus-visible, button:focus-visible { outline: 3px solid #6366F1; outline-offset: 2px; }
.clip-grid { display: grid !important; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px !important; }
.clip-tile { min-width: 0 !important; padding: 10px; border: 1px solid var(--border-color-primary); border-radius: 14px; background: var(--block-background-fill); transition: border-color .15s; }
.clip-tile:has(input:checked) { border-color: #818cf8; box-shadow: 0 0 0 2px #818cf833; }
.clip-tile:hover { border-color: #818cf8; }
.clip-tile label { overflow-wrap: anywhere; }
.clip-tile label span { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; min-height: 64px; text-align: left; font-size: 14px; line-height: 1.5; }
.post-toolbar { padding: 16px !important; border: 1px solid var(--border-color-primary); border-radius: 14px; background: var(--background-fill-secondary); }
.post-summary { border: 1px solid #818cf8; border-radius: 12px; padding: 16px; background: #6366f112; }
.post-summary p { margin: 6px 0 0; font-size: 14px; }
.post-summary.error { border-color: #f87171; background: #ef444412; }
#posting-status:empty { display: none; }
.procs { margin-top: 12px; padding: 14px 16px; border: 1px solid var(--border-color-primary); border-radius: 14px; background: var(--background-fill-secondary); }
.procs b { font-size: 15px; }
.procs p { margin: 6px 0 0; font-size: 14px; color: var(--body-text-color-subdued); }
.procs ul { list-style: none; margin: 8px 0 0; padding: 0; display: grid; gap: 10px; }
.procs li { display: flex; gap: 10px; align-items: flex-start; min-width: 0; }
.procs li > div { min-width: 0; display: grid; gap: 2px; font-size: 14px; }
.procs small { font-size: 13px; color: var(--body-text-color-subdued); font-variant-numeric: tabular-nums; }
.procs code { font-size: 12px; overflow-wrap: anywhere; opacity: .8; }
.procs .dot { flex: 0 0 10px; height: 10px; margin-top: 5px; border-radius: 50%; background: #10b981; animation: pulse 1.2s ease-in-out infinite; }
@keyframes pulse { 50% { opacity: .25; } }
.clock { gap: 8px !important; flex-wrap: nowrap !important; }
.clock > * { flex: 1 1 0 !important; min-width: 0 !important; }
.clock input { font-size: 20px !important; font-weight: 600; text-align: center; font-variant-numeric: tabular-nums; }
.live-console textarea { font-family: Consolas, "IBM Plex Sans Thai", monospace !important; font-size: 13px !important; line-height: 1.65 !important; background: #0b1220 !important; color: #d1fae5 !important; }
@media (max-width: 800px) { .clip-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 480px) { .clip-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
"""
THEME = gr.themes.Soft(primary_hue="indigo", secondary_hue="emerald", neutral_hue="slate", radius_size="lg",
                       font=[gr.themes.GoogleFont("IBM Plex Sans Thai"), "Sukhumvit Set", "Thonburi", "sans-serif"])
CLIP_LOCK = Lock()  # การรีเฟรชหน้าเว็บต้องไม่ทำให้งานเดิมกับงานใหม่เขียนโฟลเดอร์เดียวกันพร้อมกัน
RUN_LOG_DIR = Path(__file__).parent / 'logs'


def clean_log(message, secrets=()):
    text = str(message)
    for secret in secrets:
        if secret:
            text = text.replace(secret, '[ซ่อนคีย์]')
    return re.sub(r'(?i)(bearer\s+|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|client_secret)[\s"\x27:=]+)[^\s,}\"]+',
                  r'\1[ซ่อนคีย์]', text)


TOOL_NAMES = [('grok', 'Grok · AI เขียนบท/ค้นคว้า'), ('claude', 'Claude · AI เขียนบท/ตรวจบท'), ('codex', 'Codex · AI ค้นเว็บ/เขียนบท'),
              ('ffmpeg', 'ffmpeg · ตัดต่อและรวมไฟล์วิดีโอ'), ('ffprobe', 'ffprobe · อ่านความยาววิดีโอ'), ('chrome', 'Chrome · วาดเฟรมน้องหมอ'),
              ('node', 'Node · สั่งวาดเฟรมน้องหมอ'), ('yt-dlp', 'yt-dlp · โหลดคลิปจาก YouTube'), ('rclone', 'rclone · อัปขึ้น Google Drive'),
              ('curl', 'curl · ดาวน์โหลดไฟล์')]


def running_commands(secrets=()):
    """คำสั่งภายนอกที่โปรแกรมเปิดอยู่ตอนนี้ (2026-11-01 ผู้ใช้อยากเห็นว่างานยังเดินอยู่) รวมโปรเซสลูกชื่อเดียวกันเป็นแถวเดียว
    เวลา CPU ที่เพิ่มขึ้นเรื่อยๆ = คำสั่งยังทำงานจริง ไม่ได้ค้าง"""
    groups = {}
    try:
        children = psutil.Process().children(recursive=True)
    except psutil.Error:
        return []
    now = time.time()
    args = {}
    for child in children:
        try:
            args[child.pid] = child.cmdline()[1:]
        except psutil.Error:
            pass
    for child in children:
        try:
            with child.oneshot():
                name, command, started = child.name(), child.cmdline(), child.create_time()
                cpu = child.cpu_times()
                parent = child.ppid()
        except psutil.Error:
            continue
        # Windows: python.exe ของ venv เป็นตัวเปิดต่อ ไปเปิด python จริงด้วยอาร์กิวเมนต์เดิม = คำสั่งเดียวกัน ไม่แสดงซ้ำ
        if parent in args and args[parent] == command[1:]:
            continue
        exe = (command[0] if command else "").lower()  # Claude ตั้งชื่อไฟล์ตามเลขรุ่น (เช่น 2.1.316) ต้องดูที่อยู่ไฟล์ด้วย
        label = next((text for key, text in TOOL_NAMES if key in name.lower() or key in exe), name)
        group = groups.setdefault(label, {'label': label, 'count': 0, 'seconds': 0, 'cpu': 0.0, 'command': ''})
        group['count'] += 1
        group['cpu'] += cpu.user + cpu.system
        if now - started >= group['seconds']:  # ตัวที่เปิดนานสุด = คำสั่งหลักของกลุ่ม
            group['seconds'] = now - started
            shown = ' '.join([Path(command[0]).name, *command[1:]]) if command else name
            group['command'] = clean_log(shown if len(shown) <= 160 else shown[:157] + '…', secrets)
    return sorted(groups.values(), key=lambda g: -g['seconds'])


def commands_html(commands):
    if not commands:
        return ('<div class="procs"><b>คำสั่งที่กำลังรันอยู่</b><p>ตอนนี้ไม่มีคำสั่งภายนอก · '
                'โปรแกรมกำลังคิดเอง หรือรอเว็บตอบ (เช่น ElevenLabs ทำเสียง, Wikimedia หารูป)</p></div>')
    rows = ''.join(
        f'<li><span class="dot"></span><div><strong>{html.escape(c["label"])}</strong>'
        + (f' ×{c["count"]}' if c['count'] > 1 else '') +
        f'<small>ทำงานมา {int(c["seconds"]) // 60}:{int(c["seconds"]) % 60:02d} · ใช้ CPU ไป {c["cpu"]:.1f} วินาที</small>'
        f'<code>{html.escape(c["command"])}</code></div></li>' for c in commands)
    return f'<div class="procs"><b>คำสั่งที่กำลังรันอยู่</b><ul>{rows}</ul></div>'


def status_cards(jobs):
    if not jobs:
        return ('<p class="hint">ยังไม่มีงาน เริ่มได้ 3 ขั้นตอน:</p><ol class="steps">'
                '<li><b>1</b>เลือกวิธีหาเรื่องทางซ้าย</li><li><b>2</b>กดปุ่มสร้างคลิป</li>'
                '<li><b>3</b>รอดูความคืบหน้าตรงนี้ เสร็จแล้วกด "เปิดคลิป"</li></ol>')
    cards = []
    for index, job in jobs.items():
        percent = max(0, min(100, int(job.get("percent", 0))))
        path = Path(job["path"]).resolve() if job.get("path") else None
        ready = (percent == 100 and not job.get("error") and path is not None
                 and path.parent == FINAL.resolve() and path.is_file())
        percent = percent if ready or job.get("posted") else min(percent, 99)
        title = html.escape(str(job.get("title") or f"คลิป {index}"))
        stage = html.escape(str(job.get("stage", "เตรียมงาน")))
        total = job.get("total", 1)
        label = f"คลิป {index}/{total}" if total > 1 else "ความคืบหน้าคลิป"
        action = (f'<a href="/gradio_api/file={quote(str(path), safe="/")}" target="_blank" rel="noopener">เปิดคลิป</a>'
                  if ready else "")
        busy = job.get('indeterminate') and not any(job.get(k) for k in ('error', 'posted', 'waiting'))
        meter = f'<progress aria-label="{title}" max="100"></progress><strong>กำลังทำงาน</strong>' if busy else (
            f'<progress aria-label="{title}" value="{percent}" max="100"></progress><strong>{percent}%</strong>')
        cards.append(f'<article class="job{" error" if job.get("error") else ""}">'
                     f'<small>{label}</small><h3>{title}</h3>'
                     f'<p class="stage">{"หยุดไว้: " if job.get("error") else ""}{stage}</p>'
                     f'<div class="bar">{meter}</div>{action}</article>')
    return ''.join(cards)


def clip_seconds(fn, value):
    """ช่องความยาวคลิป (2026-10-31e): เว้นว่าง = อัตโนมัติ (น้องหมอ 45-75 วิ ตามเรื่อง ส่ง 0) · ใส่ตัวเลข = ตามนั้นจริง ต่ำสุด 15 วิ
    โหมดที่ไม่มีอัตโนมัติ (มีมแมว) ใช้ค่าเดิม SECONDS"""
    try:
        value = int(float(value)) if value not in (None, '') else 0
    except (TypeError, ValueError):
        value = 0
    if value > 0:
        return max(15, value)
    return 0 if fn in (make_doctor, make_doctor_auto, make_doctor_story, make_doctor_anime, make_anime, make_longstory, make_mochi) else SECONDS


def _run(fn, src, seconds, voice, ai, with_logs=False, repeat=1, **kwargs):
    events = Queue()
    started = last_event = last_heartbeat = time.monotonic()
    logs = deque(maxlen=400)
    secrets = [os.environ.get('BUFFER_API_KEY'), buffer_publisher.read_json(buffer_publisher.SETTINGS, {}).get('token')]
    log_file = RUN_LOG_DIR / (datetime.now(ZoneInfo('Asia/Bangkok')).strftime('%Y%m%d-%H%M%S-%f') + '.log')
    last_message = None

    def append_log(message):
        nonlocal last_message
        message = clean_log(message, secrets)
        if message == last_message:
            return
        last_message = message
        line = '[' + datetime.now(ZoneInfo('Asia/Bangkok')).strftime('%H:%M:%S') + '] ' + message
        logs.append(line)
        try:
            RUN_LOG_DIR.mkdir(exist_ok=True)
            with log_file.open('a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            pass  # บันทึกลงดิสก์ไม่ได้ยังต้องแสดง log และทำงานต่อบนหน้าเว็บ

    def frame(prefix='', finished=False):
        elapsed = int(time.monotonic() - started)
        silence = int(time.monotonic() - last_event)
        heartbeat = (f'<p class="hint">{"จบการทำงาน" if finished else "กำลังทำงาน"} · ใช้เวลา {elapsed // 60} นาที {elapsed % 60} วินาที'
                     + (f' · ยังรอผลตอบกลับ ({silence} วินาที)' if silence >= 5 and not finished else '') + '</p>')
        value = prefix + status_cards(jobs) + heartbeat + ('' if finished else commands_html(running_commands(secrets)))
        return (value, '\n'.join(logs)) if with_logs else value

    posting = fn is publish_pending
    jobs = {1: {"title": "กำลังเตรียมโพสต์" if posting else "กำลังเตรียมเรื่อง", "percent": 0,
                "stage": "รับคำสั่งแล้ว · กำลังรอคิวส่งโพสต์" if posting else "เตรียมงาน"}}

    def update(title, percent, stage, **info):
        if fn is not publish_pending and info.get("path") and not info.get("error"):
            clip_library.record_clip(info["path"])
        events.put(("progress", {"title": title, "percent": percent, "stage": stage, 'indeterminate': False, **info}))

    def work():
        result = None
        try:
            with CLIP_LOCK:
                if fn in (make_doctor, make_doctor_auto, make_doctor_story, make_doctor_anime, make_anime, make_memes, make_longstory, make_mochi):
                    clip_library.start_batch()
                # ผู้ใช้ 2026-12-06: ทุกโหมดเลือกจำนวนคลิปได้ ทำทีละคลิปต่อกันจนครบ (เรื่องสุ่มไม่ซ้ำเพราะแต่ละคลิปบันทึก history ก่อนคลิปถัดไป)
                for k in range(max(1, int(repeat))):
                    if repeat > 1:
                        events.put(('log', f'เริ่มคลิปที่ {k + 1} จาก {repeat}'))
                    prog = update if repeat <= 1 else (lambda *a, k=k, **kw: update(*a, **{**kw, 'index': k + 1}))
                    try:
                        result = fn(src, seconds=clip_seconds(fn, seconds), voice=VOICES[voice], log=lambda m: events.put(('log', m)), ai=AIS[ai], progress=prog, **kwargs)
                    except Exception as e:  # คลิปหนึ่งพังทำคลิปต่อไป ยกเว้นโควตาหมด (คลิปต่อไปก็พังเหมือนกัน เปลืองเครดิตบท/เสียงเปล่า)
                        if repeat <= 1 or 'โควตา' in str(e):
                            raise
                        events.put(('error', f'คลิปที่ {k + 1}: {e}'))
        except (SystemExit, Exception) as e:
            events.put(("error", str(e)))
        finally:
            events.put(("done", result))

    append_log('รับคำสั่งแล้ว · บันทึกการทำงานไว้ที่ logs/' + log_file.name)
    yield frame()
    Thread(target=work, daemon=True).start()
    while True:
        try:
            kind, data = events.get(timeout=1)
        except Empty:
            if time.monotonic() - last_heartbeat >= 15:
                names = ', '.join(c['label'].split(' · ')[0] for c in running_commands(secrets))
                append_log(f'ยังทำงานอยู่ · รอผลจากขั้นตอนล่าสุดมา {int(time.monotonic() - last_event)} วินาที'
                           + (f' · กำลังรัน: {names}' if names else ''))
                last_heartbeat = time.monotonic()
            yield frame()
            continue
        last_event = time.monotonic()
        if kind == "done":
            append_log('จบการทำงาน')
            if posting:
                count = len(data or [])
                failed = sum(bool(job.get("error")) for job in jobs.values())
                waiting = sum(bool(job.get("waiting")) for job in jobs.values())
                yield frame(f'<div class="post-summary"><strong>จบการส่งโพสต์ · ตั้งโพสต์สำเร็จ {count} คลิป'
                       + (f' · ไม่สำเร็จ {failed} คลิป' if failed else '')
                       + (f' · เก็บรอเติมคิว {waiting} คลิป' if waiting else '')
                       + '</strong><p>คลิปที่ไม่สำเร็จยังรอโพสต์อยู่ สามารถลองใหม่ได้</p></div>', finished=True)
            elif with_logs:
                yield frame(finished=True)
            break
        if kind == "error":
            data = clean_log(data, secrets)
            append_log('ข้อผิดพลาด: ' + data)
            jobs[max(jobs)].update(stage=data, error=True)
        elif kind == 'log':
            append_log(data)
        else:
            index = data.pop("index", 1)
            job = jobs.setdefault(index, {"percent": 0})
            if data["percent"] is None:
                data.pop("percent")
            data['stage'] = clean_log(data['stage'], secrets)
            append_log(f"คลิป {index} · {data['stage']}")
            job.update(data)
        yield frame()


# ทุกโหมดทำคลิปแบบน้องหมอ (เอกลักษณ์ของช่อง ผู้ใช้สั่ง 2026-10-30) โหมดเดิมยังเรียกได้จาก recap.py ทางคำสั่ง
def go(url, seconds, voice, ai):
    if not url.strip():
        raise gr.Error("วางลิงก์ YouTube ก่อนครับ")
    yield from _run(make_doctor_anime, url.strip(), seconds, voice, ai, with_logs=True)


def go_story(text, file, seconds, voice, ai):
    yield from _run(make_doctor_story, load_text(file) if file else text, seconds, voice, ai, with_logs=True)


def go_anime(count, seconds, voice, ai):
    yield from _run(make_anime, int(count), seconds, voice, ai, with_logs=True, maker=make_doctor_anime)


def go_auto(count, genre, seconds, voice, ai, auto_post=True):
    yield from _run(make_doctor_auto, int(count), seconds, voice, ai, with_logs=True, genre=genre, auto_post=bool(auto_post))


def go_doctor(topic, seconds, voice, ai, count=1):
    yield from _run(make_doctor, topic, seconds, voice, ai, with_logs=True, repeat=int(count))


def go_long(idea, seconds, voice, ai, count=1, style="stick", kind="story"):
    yield from _run(make_longstory, idea, seconds, voice, ai, with_logs=True, repeat=int(count), style=style, kind=kind)


def draft_outline(idea, ai):
    """ขยายแนวของผู้ใช้เป็นโครงเรื่องในช่องเดิม ให้อ่าน/แก้ก่อนกดสร้าง"""
    try:
        return longstory.draft_outline(idea, ai=AIS.get(ai, ai), log=lambda _: None)  # ช่องเลือก AI ส่งชื่อภาษาไทยมา
    except Exception as e:
        gr.Warning(f'คิดโครงเรื่องไม่สำเร็จ: {e}')
        return idea


def go_mochi(idea, seconds, voice, ai, count=1):
    yield from _run(make_mochi, idea, seconds, voice, ai, with_logs=True, repeat=int(count))


def go_meme(count, seconds, voice, ai):
    yield from _run(make_memes, int(count), seconds, voice, ai, with_logs=True)


POST_MODES = {"ปล่อยทั้งหมดเลยทันที": "instant", "กำหนดช่วงห่างเอง (นาที)": "now", "วันละคลิป 19:00 น.": "daily",
              "ช่วงคนดูเยอะ 19:30–21:30 น. (วันละ 1–2 คลิป)": "prime"}


def go_publish(mode, interval, services=None, youtube_kind='shorts'):
    yield from _run(publish_pending, POST_MODES[mode], SECONDS, list(VOICES)[0], list(AIS)[0], interval_minutes=interval,
                    services=services, youtube_kind=youtube_kind, with_logs=True)


def go_publish_selected(mode, interval, selected, services=None, youtube_kind='shorts'):
    if services == []:
        raise gr.Error('เลือกปลายทางที่จะโพสต์อย่างน้อยหนึ่งที่ครับ')
    if not selected:
        raise gr.Error("เลือกคลิปจากรายการก่อนครับ")
    if not any(c['path'].name in selected for c in pending_clips(services)):
        raise gr.Error("คลิปที่เลือกไม่มีคลิปรอโพสต์ หรือส่งไปตั้งโพสต์แล้ว")
    yield from _run(publish_pending, POST_MODES[mode], SECONDS, list(VOICES)[0], list(AIS)[0],
                    interval_minutes=interval, selected_paths=selected, services=services, youtube_kind=youtube_kind, with_logs=True)


def posting_ack():
    return ('<div class="post-summary" role="status"><strong>รับคำสั่งแล้ว กำลังตรวจคลิปและรอคิวส่งโพสต์…</strong>'
            '<p>สถานะการอัปโหลดและผลการส่งจะแสดงตรงนี้ ไม่ต้องกดซ้ำ</p></div>',
            gr.Button(interactive=False), gr.Button(interactive=False), 'รับคำสั่งแล้ว · รอเริ่มทำงาน…')


def publish_feedback(all_clips, mode, interval, selected, services=None, youtube_kind='shorts'):
    last = ''
    logs = ''
    try:
        stream = go_publish(mode, interval, services, youtube_kind) if all_clips else go_publish_selected(mode, interval, selected, services, youtube_kind)
        for item in stream:
            if isinstance(item, tuple):
                last, logs = item
            else:
                last = item
            yield last, gr.Button(interactive=False), gr.Button(interactive=False), logs
    except Exception as e:
        message = str(getattr(e, "message", str(e)))
        last = f'<div class="post-summary error" role="alert"><strong>{html.escape(message)}</strong></div>'
        logs += '\nข้อผิดพลาด: ' + clean_log(message)
    yield last, gr.Button(interactive=True), gr.Button(interactive=True), logs


def select_clip(name, checked, selected):
    selected = [item for item in selected if item != name]
    if checked:
        selected.append(name)
    return selected, f"เลือกแล้ว {len(selected)} คลิป"


def refresh_library(previous):
    current = clip_library.catalog()
    return gr.skip() if current == previous else current


def preview_clip(name):
    path = (FINAL / name).resolve()
    if path.parent != FINAL.resolve() or not path.is_file():
        raise gr.Error("ไม่พบไฟล์คลิปนี้แล้ว")
    return gr.Video(value=str(path), visible=True)


def publish_hint(services=None, youtube_kind='shorts'):
    if services == []:
        return '<p class="hint">เลือกปลายทางที่จะโพสต์อย่างน้อยหนึ่งที่ครับ</p>'
    clips = pending_clips(services)
    waiting = 0 if services == ['youtube'] and youtube_kind == 'regular' else sum(not clip["link"] for clip in clips)
    message = f"มีคลิปรอโพสต์ {len(clips)} คลิป" if clips else "ยังไม่มีคลิปใหม่รอโพสต์"
    if waiting:
        message += f" (รออัปขึ้น Google Drive {waiting} คลิป · กดโพสต์เพื่อลองอัปใหม่)"
    backlog = len(buffer_publisher.backlog_keys())
    if backlog:
        message += f" · มีคิวในเครื่อง {backlog} คลิป (เติมคิวทุก 30 นาที ต้องเปิดโปรแกรมไว้)"
    return f'<p class="hint">{message} · ส่งเฉพาะปลายทางที่เลือก และข้ามปลายทางที่รับคลิปนี้ไปแล้ว</p>'


def buffer_choices(channels, service):
    return [(f"{c.get('displayName') or c['name']}" + (' · ต้องเชื่อมใหม่' if c['isDisconnected'] else ''), c['id'])
            for c in channels if c['service'] == service]


def connect_buffer(token):
    try:
        channels, selected = buffer_publisher.save_connection(token)
        ready = any(selected.values())
        message = 'ตรวจบัญชี Buffer สำเร็จ · เลือกปลายทางที่จะโพสต์ด้านล่างได้เลย' if ready else 'ตรวจบัญชี Buffer สำเร็จ · กรุณาเลือกช่องที่จะใช้ แล้วกดบันทึก'
        return (gr.Textbox(value=''), message, *[gr.Dropdown(choices=buffer_choices(channels, s), value=selected[s]) for s in buffer_publisher.SERVICES])
    except Exception as e:
        return gr.skip(), str(e), gr.skip(), gr.skip(), gr.skip()


def save_buffer_channels(youtube, tiktok, facebook):
    try:
        buffer_publisher.select_channels([youtube, tiktok, facebook])
        buffer_publisher.targets([s for s, value in zip(buffer_publisher.SERVICES, [youtube, tiktok, facebook]) if value])
        return 'บันทึกช่อง Buffer แล้ว · เลือกปลายทางที่จะใช้ก่อนโพสต์'
    except Exception as e:
        return str(e)


def total_seconds(hours, minutes, seconds):
    """ตัวเลือกเวลา ชั่วโมง : นาที : วินาที (2026-11-01 แทนช่องพิมพ์วินาที) -> วินาทีรวม · 00:00:00 = อัตโนมัติ (0)
    ชั่วโมงพิมพ์เองเกินรายการได้ (ไม่มีเพดาน) ค่าที่อ่านไม่ออกถือเป็น 0"""
    total = 0
    for value, unit in ((hours, 3600), (minutes, 60), (seconds, 1)):
        try:
            total += max(0, int(float(value))) * unit
        except (TypeError, ValueError):
            pass
    return total


def timed(handler, at):
    """ส่งเวลาสามช่องให้งานสร้างคลิปเป็นวินาทีรวมช่องเดียว (at = ตำแหน่งช่องชั่วโมงใน inputs)"""
    def run(*args):
        yield from handler(*args[:at], total_seconds(*args[at:at + 3]), *args[at + 3:])
    return run


def duration_hint(value):
    if value in (None, '') or not float(value) > 0:
        return '**อัตโนมัติ 45–75 วินาที** (AI เลือกตามเนื้อเรื่อง) · อยากได้ยาวแค่ไหนระบุเวลาเองได้ที่ ชั่วโมง : นาที : วินาที'
    short = float(value) < 15
    value = max(15, int(float(value)))
    hours, rest = divmod(value, 3600)
    minutes, seconds = divmod(rest, 60)
    text = f'{hours:,} ชั่วโมง {minutes} นาที {seconds} วินาที' if hours else f'{minutes:,} นาที {seconds} วินาที'
    return f'**ความยาวประมาณ {text}**' + (' · สั้นสุดได้ 15 วินาที จึงปัดขึ้นให้' if short else '')


with gr.Blocks(title="สตูดิโอคลิป · น้องหมอ") as ui:
    gr.HTML('<header class="app-head"><h1>สตูดิโอคลิป · น้องหมอ</h1>'
            '<p>สร้างคลิป เลือกดู และจัดเวลาโพสต์ในที่เดียว</p></header>')
    with gr.Tabs() as main_tabs:
        with gr.Tab("สร้างคลิป", id="create"):
            with gr.Row(equal_height=False):
                with gr.Column(scale=3, elem_classes="card"):
                    with gr.Tabs():
                        with gr.Tab("น้องหมอ"):
                            doctor_topic = gr.Textbox(label="หัวข้อที่อยากให้น้องหมออธิบาย",
                                                      info="เว้นว่างได้ AI จะหาเรื่องวิทย์ สาระ หรือเรื่องน่าสงสัยมาเอง",
                                                      placeholder="เช่น ทำไมแมวชอบกล่อง, ทำไมหาวแล้วติดกัน")
                            doctor_count = gr.Slider(1, 10, value=1, step=1, label="จำนวนคลิป", info="ทำทีละคลิปต่อกันจนครบ")
                            doctor_btn = gr.Button("ให้น้องหมออธิบาย", variant="primary", size="lg")
                            gr.HTML('<p class="hint">ภาพสติ๊กแมนวาดสด AI เขียนภาพใหม่ทุกคลิป (เปลี่ยนเป็นภาพจริงจากเว็บข่าว/คลังภาพฟรีได้ในตั้งค่าเพิ่มเติม) · เสียงน้องหมอจาก ElevenLabs (ใช้เครดิต) · '
                                    'ต้องมีไฟล์ elevenlabs-key.txt</p>')
                        outline_btns = []  # ผู้ใช้ 2026-12-03: ขอโครงเรื่องมาอ่าน/แก้ก่อนสร้าง (เดิมกดแล้วทำเลย ไม่รู้ว่าเรื่องเป็นยังไง)
                        long_tabs = []  # เรื่องยาว 2 ลายภาพ (ผู้ใช้ 2026-11-09): การ์ตูนลายเส้นนิทาน กับ สติ๊กแมน
                        for long_style, long_look in (("cartoon", "ภาพการ์ตูนลายเส้นนิทาน พื้นหลังละเอียด โทนอบอุ่น"),
                                                      ("stick", "ภาพสติ๊กแมนพื้นเรียบ")):
                            with gr.Tab(f"เรื่องยาว {longstory.STYLES[long_style][0]}"):
                                long_idea = gr.Textbox(label="ไอเดียเรื่อง", lines=3,
                                                       info="เว้นว่างได้ AI จะแต่งเรื่องแนวละครซึ้ง กินใจ หรือลุ้นให้เอง",
                                                       placeholder="เช่น แมวจรที่รอเจ้าของหน้าร้าน, จดหมายจากแม่ที่ส่งไม่ถึง")
                                outline_btns.append((gr.Button("คิดโครงเรื่องให้อ่านก่อน (แก้ในช่องข้างบนได้ แล้วค่อยกดสร้าง)", variant="secondary"), long_idea))
                                long_count = gr.Slider(1, 10, value=1, step=1, label="จำนวนคลิป", info="ทำทีละคลิปต่อกันจนครบ")
                                long_btn = gr.Button("ให้น้องหมอเล่าเรื่องยาว", variant="primary", size="lg")
                                gr.HTML(f'<p class="hint">คลิปแนวนอน 16:9 ยาวราว 5 นาที (ตั้งเวลาเองได้ในตั้งค่าเพิ่มเติม) · {long_look} วาดด้วย Codex '
                                        '(วาดรูปหลักตัวละครก่อน แล้ววาดทุกฉากพร้อมกัน 4 ตัว ราว 10-20 นาที ใช้โควตา Codex) · เสียงน้องหมอจาก ElevenLabs (ใช้เครดิต) · '
                                        'AI เลือกเพลงตามอารมณ์ของแต่ละฉาก (9 อารมณ์ เพลง Kevin MacLeod) + เสียงประกอบ · ไม่ตั้งเวลาโพสต์ให้ ดูคลิปก่อนแล้วกดโพสต์เองในคลังคลิป</p>')
                            long_tabs.append((long_btn, partial(go_long, style=long_style), [long_idea], long_count))
                        for drama_style in longstory.DRAMA_STYLES:  # ผู้ใช้ 2026-11-23: เรื่องซึ้งแนวโฆษณาไวรัล 2 ลายตัวคนน่ารัก
                            with gr.Tab(f"เรื่องซึ้ง {longstory.STYLES[drama_style][0]}"):
                                drama_idea = gr.Textbox(label="แนวเรื่องที่อยากได้", lines=2,
                                                        info="เว้นว่างได้ AI จะสุ่มแนว (ครอบครัว / สะท้อนชีวิต / จิตวิทยา / การแพทย์ / what if) "
                                                             "ค้นโฆษณาและเรื่องเล่าที่ไวรัลจริงทั้งไทยและต่างประเทศ แล้วแต่งเรื่องใหม่แนวเดียวกัน",
                                                        placeholder="เช่น พ่อที่ไม่เคยพูดว่ารัก, หมอกับคนไข้คนสุดท้ายของวัน")
                                outline_btns.append((gr.Button("คิดโครงเรื่องให้อ่านก่อน (แก้ในช่องข้างบนได้ แล้วค่อยกดสร้าง)", variant="secondary"), drama_idea))
                                drama_count = gr.Slider(1, 10, value=1, step=1, label="จำนวนคลิป", info="ทำทีละคลิปต่อกันจนครบ")
                                drama_btn = gr.Button("ให้น้องหมอเล่าเรื่องซึ้ง", variant="primary", size="lg")
                                gr.HTML('<p class="hint">คลิปแนวนอน 16:9 ยาวราว 5 นาที · แต่งเรื่องใหม่ ไม่เล่าพล็อตโฆษณาเดิมซ้ำ (ลิงก์เรื่องที่ใช้ดูแนวอยู่ในไฟล์ .txt) · '
                                        + (f'ภาพตัวคนน่ารักลาย{longstory.STYLES[drama_style][0]} วาดด้วย Codex ราว 10-20 นาที (ใช้โควตา Codex) · ' if drama_style != 'live' else
                                         'ภาพสติ๊กแมนกระดาษครีม AI เขียนโค้ดภาพใหม่ทั้งเรื่องแล้วโปรแกรมวาดทุกเฟรมเอง ราว 10-20 นาที (ไม่ใช้ Codex วาดรูป) · ')
                                        + 'เสียงผู้เล่าจาก ElevenLabs (ใช้เครดิต) · เพลงเปียโนแต่งใหม่ตามอารมณ์ฉาก · ไม่ตั้งเวลาโพสต์ให้ ดูคลิปก่อนแล้วกดโพสต์เองในคลังคลิป</p>')
                            long_tabs.append((drama_btn, partial(go_long, style=drama_style, kind="drama"), [drama_idea], drama_count))
                        with gr.Tab("ถอดสมอง"):  # ผู้ใช้ 2026-11-09: ตลกไร้สาระ ไม่ต้องมีเหตุผล เรื่อยเปื่อย
                            brain_idea = gr.Textbox(label="หัวข้อมุกที่อยากได้", lines=2,
                                                    info="เว้นว่างได้ AI จะค้นหามุกจริงจากเน็ตเอง สุ่ม 1 ใน 3 แบบ: มุกตลกที่คนแชร์เยอะ / ข่าวแปลกจริงที่ตลก / เรื่องฮาจากกระทู้และโซเชียล",
                                                    placeholder="เช่น มุกเสี่ยวเรื่องอาหาร, ข่าวแปลกเกี่ยวกับสัตว์")
                            brain_count = gr.Slider(1, 10, value=1, step=1, label="จำนวนคลิป", info="ทำทีละคลิปต่อกันจนครบ")
                            brain_btn = gr.Button("ถอดสมองเลย", variant="primary", size="lg")
                            gr.HTML('<p class="hint">คลิปสั้นแนวตั้ง 9:16 ราว 45 วินาที · มุกจริงที่ค้นจากเน็ต (ใส่ที่มาในไฟล์ .txt) · ภาพสติ๊กแมนวาดด้วย Codex · เสียงน้องหมอ (ใช้เครดิต ElevenLabs) · '
                                    'AI เลือกเพลงตามอารมณ์แต่ละฉาก · ไม่ตั้งเวลาโพสต์ให้ ดูคลิปก่อนแล้วกดโพสต์เองในคลังคลิป (YouTube เลือก Shorts)</p>')
                        long_tabs.append((brain_btn, partial(go_long, kind="brainrot"), [brain_idea], brain_count))
                        with gr.Tab("โมจิ"):  # ผู้ใช้ 2026-12-01: การ์ตูนแมวโมจิตอนยาวแนวนอน จบในตอน ด้วย Wan ในเครื่อง
                            mochi_idea = gr.Textbox(label="เรื่องของตอนนี้", lines=2,
                                                    info="เว้นว่างได้ AI จะแต่งเรื่องตลกจบในตอนให้เอง · งานค้าง กดใหม่ด้วยไอเดียเดิม (หรือเว้นว่างเหมือนเดิม) จะทำต่อจากช็อตที่ค้าง",
                                                    placeholder="เช่น โมจิอยากนอนในกล่องรองเท้า, โมจิกับแมลงวันตัวป่วน")
                            mochi_count = gr.Slider(1, 10, value=1, step=1, label="จำนวนคลิป", info="ทำทีละคลิปต่อกันจนครบ")
                            mochi_btn = gr.Button("สร้างตอนโมจิ", variant="primary", size="lg")
                            gr.HTML('<p class="hint">การ์ตูนแนวนอน 16:9 720p 60 เฟรม ยาวราว 5 นาที (ตั้งเวลาเองได้ในตั้งค่าเพิ่มเติม) · ไม่มีเสียงพากย์ มีเสียงแมวตามอารมณ์ (ElevenLabs สร้างครั้งแรกครั้งเดียว) · '
                                    'ท่าโมจิ ห้อง และของเล่นมาจากคลังที่ทำไว้แล้ว (mochi-anime/loops, mochi-anime/library) ไม่ใช้ Codex/Wan ทุกตอน '
                                    'AI เขียนบทเป็นลำดับท่า แล้วโปรแกรมวาดทุกเฟรมเอง (เดิน เด้งดึ๋ง กระโดด ของขยับ) · '
                                    'เพลง Kevin MacLeod + เสียงประกอบ Wikimedia ใส่เครดิตในคำอธิบายให้ (กันปัญหาลิขสิทธิ์ YouTube)</p>')
                        long_tabs.append((mochi_btn, go_mochi, [mochi_idea], mochi_count))
                        with gr.Tab("มีมแมว"):
                            meme_count = gr.Slider(1, 10, value=1, step=1, label="จำนวนคลิป")
                            meme_btn = gr.Button("ทำคลิปรวมแมวตลก", variant="primary", size="lg")
                            gr.HTML('<p class="hint">แต่ละเหตุการณ์ประมาณ 10–15 วินาที ให้เห็นก่อนเกิดเหตุและจังหวะรีแอกต์ · AI ดูภาพจริงแล้วข้ามช่วงที่ไม่มีมุก · ใช้คลิปแมวจริงบน YouTube ที่เจ้าของเปิดสิทธิ์ CC BY และเสียงจริงจากคลิป '
                                    'น้องหมอยืนรีแอกต์มุมจอ · ไม่ใช้เครดิต ElevenLabs · ใส่เครดิตเจ้าของคลิปในไฟล์ .txt ให้ · ไม่ซ้ำแมวที่เคยใช้</p>')
                        with gr.Tab("AI หาเรื่อง"):
                            genre = gr.Textbox(label="แนวเรื่อง", info="เว้นว่างได้ AI จะสุ่มเรื่องแปลก สาระ ข่าว เรื่องน่ากลัว จากทั่วโลกให้",
                                               placeholder="เช่น ผีญี่ปุ่น, สัตว์ทะเลลึก")
                            count = gr.Slider(1, 10, value=3, step=1, label="จำนวนคลิป")
                            auto_post = gr.Checkbox(value=True, label="ทำเสร็จแล้วตั้งเวลาโพสต์อัตโนมัติ (YouTube, TikTok, Facebook ช่วง 19:30–21:30 น. วันละไม่เกิน 2 คลิป)",
                                                    info="ผ่าน Buffer ทันทีที่แต่ละคลิปเสร็จ · ปิดไว้ถ้าอยากดูคลิปก่อนแล้วกดโพสต์เองในหน้าคลังคลิป")
                            auto_btn = gr.Button("ให้ AI หาเรื่องและสร้างคลิป", variant="primary", size="lg")
                            gr.HTML('<p class="hint">ราว 6 นาทีต่อคลิป ทำต่อกันจนครบ ไม่ซ้ำเรื่องที่เคยทำ · ใส่ "ข่าว" ให้น้องหมอเล่าข่าวได้</p>')
                        with gr.Tab("เรื่องของฉัน"):
                            story_text = gr.Textbox(label="วางเนื้อเรื่อง", lines=8,
                                                    placeholder="เรื่องเล่า นิทาน เรื่องผี สารคดี... AI จะเล่าใหม่ให้สนุกและหารูปประกอบให้")
                            story_file = gr.File(label="หรือเลือกไฟล์ .txt", file_types=[".txt"], type="filepath", height=110)
                            story_btn = gr.Button("สร้างคลิปจากเรื่องนี้", variant="primary", size="lg")
                            gr.HTML('<p class="hint">ถ้าเลือกไฟล์ จะใช้ไฟล์แทนข้อความ · น้องหมอเล่าใหม่ ราว 6 นาทีต่อคลิป</p>')
                        with gr.Tab("การ์ตูน"):
                            url = gr.Textbox(label="ลิงก์การ์ตูนบน YouTube", placeholder="วางลิงก์ youtube.com/...")
                            btn = gr.Button("สร้างคลิปสปอย", variant="primary", size="lg")
                            gr.HTML('<p class="hint">หรือไม่ต้องหาลิงก์เอง ให้ AI เลือกอนิเมะ หัวข้อ และคลิปจาก YouTube ให้</p>')
                            anime_count = gr.Slider(1, 10, value=3, step=1, label="จำนวนคลิป")
                            anime_btn = gr.Button("ให้ AI หาอนิเมะและสร้างคลิป", variant="secondary", size="lg")
                            gr.HTML('<p class="hint">น้องหมอเล่าสปอย ภาพนิ่งจากอนิเมะจริงแปะบนกระดาษ · ใช้ภาพอนิเมะของคนอื่น เสี่ยงโดนแจ้งลิขสิทธิ์</p>')
                    with gr.Accordion("ตั้งค่าเพิ่มเติม (ค่าเริ่มต้นใช้ได้เลย)", open=False):
                        gr.HTML('<p class="hint"><b>ความยาวคลิป</b> · 00 : 00 : 00 = AI เลือก 45–75 วินาทีตามเรื่อง · '
                                'ตั้งเองได้ตั้งแต่ 15 วินาที ไม่มีเพดาน (ชั่วโมงพิมพ์เลขเองได้) · คลิปยาวใช้เวลาสร้างและเครดิตเสียงมากขึ้น</p>')
                        with gr.Row(elem_classes="clock"):
                            clip_hours = gr.Dropdown([(f'{n:02d}', n) for n in range(13)], value=0, label="ชั่วโมง",
                                                     allow_custom_value=True, min_width=80)
                            clip_minutes = gr.Dropdown([(f'{n:02d}', n) for n in range(60)], value=0, label="นาที", min_width=80)
                            clip_secs = gr.Dropdown([(f'{n:02d}', n) for n in range(60)], value=0, label="วินาที", min_width=80)
                        duration = [clip_hours, clip_minutes, clip_secs]
                        with gr.Row():
                            auto_length = gr.Button("ให้ AI เลือกความยาว (00 : 00 : 00)", size="sm")
                        minutes_hint = gr.Markdown(duration_hint(None))
                        for picker in duration:
                            picker.change(lambda *v: duration_hint(total_seconds(*v)), duration, minutes_hint, queue=False, show_progress='hidden')
                        auto_length.click(lambda: (0, 0, 0), None, duration, queue=False, show_progress='hidden')
                        voice = gr.Radio(list(VOICES), value=list(VOICES)[0], label="เสียงพากย์", visible=False,  # ทุกโหมดใช้เสียงน้องหมอแล้ว
                                         info="อัตโนมัติ = เลือกชายหรือหญิงให้เข้ากับเรื่อง · ทำในเครื่อง ฟรี · OmniVoice ห้ามใช้กับช่องที่หารายได้ (Higgs ใช้ได้ถ้าใส่เครดิต)")
                        ai = gr.Radio(list(AIS), value=list(AIS)[0], label="AI เขียนบท",
                                      info="อัตโนมัติ = สลับ Claude / Codex / Grok ทีละคลิป ตัวไหนโทเคนหมดหรือยังไม่ล็อกอินข้ามให้เอง · รวมพลัง = ตัวหนึ่งค้นคว้า ตัวหนึ่งเขียน ตัวหนึ่งวิจารณ์ แล้วรวมร่าง (น้องหมอ ความยาว 00 : 00 : 00 = 90–150 วิ)")
                        # ค่าเก็บใน nongmor.COVER_NEW_POSE (ปิดทุกครั้งที่เปิดโปรแกรมใหม่) เพราะเป็นฟังก์ชันเสริมที่กินโควตา Codex
                        cover_pose = gr.Radio([("ท่าจากคลัง (ฟรี)", False), ("Codex วาดท่าใหม่ทุกคลิป", True)],
                                              value=lambda: nongmor.COVER_NEW_POSE, label="ท่าน้องหมอบนปกคลิป",
                                              info="Codex วาดใหม่ = ใช้โควตา Codex ราว 40,000 โทเคนและเพิ่มเวลาราว 5–10 นาทีต่อคลิป · ท่าใหม่เก็บเข้าคลังให้แบบฟรีสุ่มใช้ต่อ · วาดไม่สำเร็จใช้ท่าเดิมแทน")
                        cover_pose.change(lambda v: setattr(nongmor, 'COVER_NEW_POSE', bool(v)), cover_pose, None, queue=False, show_progress='hidden')
                        # 2026-12-05 ผู้ใช้ให้ผ่านสไตล์สติ๊กแมน B5 ("AI เขียนภาพใหม่ทุกคลิป") ค่าเก็บใน nongmor.STICKMAN
                        doctor_look = gr.Radio([("สติ๊กแมนวาดสด (AI เขียนภาพใหม่ทุกคลิป)", True), ("ภาพจริง + กระดานวาดแบบเดิม", False)],
                                               value=lambda: nongmor.STICKMAN, label="ภาพคลิปน้องหมอ",
                                               info="สติ๊กแมนวาดสด = ภาพสติ๊กแมนกระดาษครีมขยับตามคำพูด ซับขึ้นทีละคำ น้องหมอมุมขวาล่าง เสียงประกอบฟรี (ใช้โควตา Claude Sonnet เพิ่ม) · "
                                                    "ทำไม่สำเร็จจะกลับไปใช้ภาพแบบเดิมให้เอง · โหมดอนิเมะใช้ภาพจากคลิปจริงเหมือนเดิม")
                        doctor_look.change(lambda v: setattr(nongmor, 'STICKMAN', bool(v)), doctor_look, None, queue=False, show_progress='hidden')
                with gr.Column(scale=2, elem_classes="card"):
                    gr.HTML('<h2 style="margin:0;font-size:20px">ความคืบหน้า</h2>')
                    status = gr.HTML(status_cards({}))
                    with gr.Accordion('ดูรายละเอียดการทำงาน · บันทึกสด', open=True):
                        create_console = gr.Textbox(label='บันทึกการสร้างคลิป (อัปเดตทุกวินาที · เก็บไว้ใน logs/ ด้วย)', lines=10, max_lines=16,
                                                    interactive=False, autoscroll=True, buttons=['copy'], elem_classes='live-console')
                    folder = gr.Button("เปิดโฟลเดอร์คลิปที่เสร็จแล้ว", variant="secondary")
        with gr.Tab("คลังคลิป", id="library"):
            with gr.Column(elem_classes="card"):
                gr.Markdown("## คลังคลิป\nเลือกคลิปจากการ์ดด้านล่าง แล้วกดโพสต์คลิปที่เลือก")
                selected_clips = gr.State([])
                library_data = gr.State(clip_library.catalog)
                refresh_clips_btn = gr.Button('อัปเดตรายการคลิป', variant='secondary')
                buffer_config = buffer_publisher.read_json(buffer_publisher.SETTINGS, {})
                with gr.Accordion('เชื่อมต่อ Buffer', open=not bool(buffer_config.get('token'))):
                    gr.Markdown('เชื่อม YouTube, TikTok และ Facebook Page ใน Buffer ก่อน จากนั้นสร้างคีย์ที่ '
                                '[Buffer → Settings → API](https://publish.buffer.com/settings/api) แล้ววางด้านล่าง '
                                '· ใช้แผนฟรีได้ · ไม่ต้องส่งคีย์ในแชท')
                    buffer_key = gr.Textbox(label='API key ของ Buffer', type='password', placeholder='วาง API key ที่นี่')
                    connect_btn = gr.Button('ตรวจบัญชีและบันทึกคีย์', variant='primary')
                    buffer_message = gr.Markdown('บันทึกบัญชี Buffer แล้ว · กดตรวจบัญชีหากเพิ่งเปลี่ยนช่อง' if buffer_config.get('token') else 'ยังไม่ได้เชื่อมโปรแกรมกับ Buffer')
                    buffer_channels = []
                    with gr.Row():
                        for service, label in buffer_publisher.SERVICES.items():
                            buffer_channels.append(gr.Dropdown(label=label, choices=buffer_choices(buffer_config.get('channels', []), service),
                                                              value=buffer_config.get('selected', {}).get(service)))
                    save_channels_btn = gr.Button('บันทึกช่องโพสต์')
                    connect_btn.click(connect_buffer, buffer_key, [buffer_key, buffer_message, *buffer_channels])
                    save_channels_btn.click(save_buffer_channels, buffer_channels, buffer_message)
                with gr.Column(elem_classes="post-toolbar"):
                    post_destinations = gr.CheckboxGroup(choices=[('YouTube', 'youtube'), ('TikTok', 'tiktok'), ('Facebook', 'facebook')],
                                                         value=list(buffer_publisher.SERVICES), label='เลือกปลายทางที่จะโพสต์',
                                                         info='ใช้กับคลิปที่เลือกหรือคลิปใหม่ทั้งหมดในรอบนี้ · ลงเพิ่มภายหลังได้ โดยไม่ส่งซ้ำปลายทางเดิม')
                    youtube_kind = gr.Radio(choices=[('Shorts · ผ่าน Buffer', 'shorts'), ('คลิปทั่วไป · อัปโหลดตรง', 'regular')],
                                            value='shorts', label='รูปแบบ YouTube',
                                            info='Shorts: แนวตั้ง/สี่เหลี่ยม ไม่เกิน 3 นาที · คลิปทั่วไปที่สั้นกว่านี้จะเตรียมสำเนาแนวนอนให้')
                    with gr.Accordion('เชื่อม YouTube สำหรับคลิปทั่วไป', visible=False, open=True) as youtube_connection:
                        gr.Markdown('เลือกช่องผ่านหน้าล็อกอิน Google · อัปไฟล์จากเครื่องตรงไป YouTube '
                                    '· ต้องเปิด YouTube Data API v3 สำหรับ google-client.json ที่ใช้กับโปรแกรมนี้')
                        youtube_connect_btn = gr.Button('เชื่อม YouTube สำหรับคลิปทั่วไป', variant='secondary')
                        youtube_connection_status = gr.Markdown(youtube_publisher.connection_hint())
                        youtube_connect_btn.click(youtube_publisher.connect, None, youtube_connection_status, show_progress='hidden')
                    gr.Markdown('Facebook เลือกให้อัตโนมัติ: คลิปไม่เกิน 1 นาที 30 วินาทีส่งเป็น Reels · คลิปยาวกว่าส่งเป็นโพสต์วิดีโอ')
                    with gr.Row():
                        post_mode = gr.Radio(list(POST_MODES), value=list(POST_MODES)[0], label="เวลาโพสต์", scale=3)
                        post_interval = gr.Number(value=15, minimum=5, step=1, precision=0, label="ห่างกันคลิปละ (นาที)", visible=False, scale=1)
                    post_mode.change(lambda mode: gr.Number(visible=POST_MODES[mode] == "now"), post_mode, post_interval, queue=False)
                    selection_count = gr.Markdown("เลือกแล้ว 0 คลิป")
                    with gr.Row():
                        selected_post_btn = gr.Button("โพสต์คลิปที่เลือก", variant="primary", scale=2)
                        post_btn = gr.Button("โพสต์คลิปใหม่ทั้งหมด", variant="secondary", scale=1)
                    post_status = gr.HTML('', elem_id="posting-status")
                    with gr.Accordion('ดูรายละเอียดการทำงาน · บันทึกสด', open=False):
                        post_console = gr.Textbox(label='บันทึกการอัปโหลดและส่งโพสต์', lines=12, max_lines=18,
                                                  interactive=False, autoscroll=True, buttons=['copy'], elem_classes='live-console')
                    post_hint = gr.HTML(publish_hint())
                post_timer = gr.Timer(2)
                post_timer.tick(publish_hint, [post_destinations, youtube_kind], post_hint, queue=False, show_progress="hidden")
                for control in (post_destinations, youtube_kind):
                    control.change(lambda selected, kind: (gr.Radio(visible='youtube' in selected),
                                   gr.Accordion(visible='youtube' in selected and kind == 'regular'), publish_hint(selected, kind)),
                                   [post_destinations, youtube_kind], [youtube_kind, youtube_connection, post_hint], queue=False)
                preview = gr.Video(label="ดูคลิปที่เลือก", interactive=False, height=420, visible=False)

                @gr.render(inputs=library_data, queue=False, show_progress="hidden")
                def render_library(data):
                    for label, items in clip_library.groups(data):
                        gr.Markdown(f"### {label} · {len(items)} คลิป")
                        if not items:
                            gr.Markdown("คลิปจากการกดสร้างครั้งถัดไปจะทยอยปรากฏตรงนี้ทันทีที่เสร็จ")
                        with gr.Column(elem_classes="clip-grid", key=f"grid-{label}"):
                            for item in items:
                                name = item['name']
                                with gr.Column(key=f"clip-detail-{name}", elem_classes="clip-tile", min_width=0):
                                    gr.Image(clip_library.thumbnail(name), height=180, min_width=0,
                                             show_label=False, interactive=False, buttons=[], key=f"thumb-{name}")
                                    check = gr.Checkbox(label=Path(name).stem.rsplit(' (', 1)[0], key=f"select-{name}", interactive=True)
                                    watch = gr.Button("ดูวิดีโอ", key=f"watch-{name}", size="sm")
                                    check.change(partial(select_clip, name), [check, selected_clips], [selected_clips, selection_count], queue=True)
                                    watch.click(partial(preview_clip, name), None, preview, queue=False)

                library_timer = gr.Timer(2)
                library_timer.tick(refresh_library, library_data, library_data, queue=False, show_progress="hidden")
                refresh_clips_btn.click(clip_library.catalog, None, library_data, queue=False, show_progress='hidden')
                ui.load(clip_library.catalog, None, library_data, queue=False, show_progress='hidden')
                for button, all_clips in [(selected_post_btn, False), (post_btn, True)]:
                    button.click(posting_ack, None, [post_status, selected_post_btn, post_btn, post_console], queue=False,
                                 show_progress="hidden", scroll_to_output=True).then(
                        partial(publish_feedback, all_clips), [post_mode, post_interval, selected_clips, post_destinations, youtube_kind],
                        [post_status, selected_post_btn, post_btn, post_console], concurrency_id="clips", show_progress="hidden"
                    ).then(publish_hint, [post_destinations, youtube_kind], post_hint)
    for create_button, handler, inputs in [
        (btn, go, [url, *duration, voice, ai]),
        (story_btn, go_story, [story_text, story_file, *duration, voice, ai]),
        (anime_btn, go_anime, [anime_count, *duration, voice, ai]),
        (auto_btn, go_auto, [count, genre, *duration, voice, ai, auto_post]),
        (doctor_btn, go_doctor, [doctor_topic, *duration, voice, ai, doctor_count]),
        (meme_btn, go_meme, [meme_count, *duration, voice, ai]),
        *[(b, handler, [*ins, *duration, voice, ai, n]) for b, handler, ins, n in long_tabs],
    ]:
        create_button.click(timed(handler, inputs.index(clip_hours)), inputs, [status, create_console], concurrency_id='clips', show_progress='hidden').then(
            clip_library.catalog, None, library_data, queue=False, show_progress='hidden')
    for outline_btn, idea_box in outline_btns:  # ไม่เข้าคิวงานสร้างคลิป: คิดโครงเรื่องได้ระหว่างคลิปอื่นกำลังทำ
        outline_btn.click(draft_outline, [idea_box, ai], idea_box, concurrency_id='outline')
    ui.load(publish_hint, None, post_hint)  # นับคลิปรอโพสต์ใหม่ทุกครั้งที่เปิดหน้า (ทำคลิปเสร็จแล้วรีเฟรชก็เห็น)
    folder.click(lambda: subprocess.run(["open", str(FINAL)]) if MAC else os.startfile(FINAL))

# autoscroll=True ของ Gradio ไม่เลื่อนช่องที่ interactive=False ให้เอง: เลื่อนลงล่างสุดทุกครั้งที่ข้อความเปลี่ยน
# เว้นแต่ผู้ใช้เลื่อนขึ้นไปอ่านอยู่ (กลับลงล่างสุดเมื่อไหร่ก็เลื่อนตามต่อ)
FOLLOW_LOG = """<script>
setInterval(() => document.querySelectorAll('.live-console textarea').forEach(t => {
  if (!t.dataset.follow) { t.dataset.follow = '1';
    // ดูเฉพาะการเลื่อนจากผู้ใช้ (event scroll เกิดตอน Gradio ขยายช่องเองด้วย ทำให้หลุดจากการเลื่อนตาม)
    const check = () => setTimeout(() => { t.dataset.follow = t.scrollHeight - t.scrollTop - t.clientHeight < 40 ? '1' : '0'; }, 150);
    ['wheel', 'touchend', 'pointerup', 'keyup'].forEach(e => t.addEventListener(e, check, {passive: true})); }
  if (t.value !== t.dataset.seen) { t.dataset.seen = t.value; if (t.dataset.follow === '1') t.scrollTop = t.scrollHeight; }
}), 300);
</script>"""

def launch(port=7862):
    restart_previous_instances()
    FINAL.mkdir(exist_ok=True)
    from nongmor import POSTED
    buffer_publisher.start_worker(CLIP_LOCK, POSTED)
    ui.launch(server_port=port, inbrowser=True, allowed_paths=[str(FINAL)], theme=THEME, css=CSS, head=FOLLOW_LOG)


if __name__ == "__main__":
    launch()
