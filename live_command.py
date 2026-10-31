"""อ่านผลคำสั่งระหว่างทำงาน พร้อมจำกัดเวลารอและเก็บสาเหตุที่ล้มเหลว"""
import json
import subprocess
import time
from collections import deque
from pathlib import Path
from queue import Empty, Queue
from threading import Thread


def transfer_status(stats, total=0):
    sent = max(0, stats.get('bytes') or 0)
    total = max(total, stats.get('totalBytes') or 0)
    speed = max(0, stats.get('speed') or 0)
    percent = min(100, int(sent * 100 / total)) if total and sent else None
    message = f'อัปโหลด {sent / 1e6:.1f} / {total / 1e6:.1f} MB · {speed / 1e6:.2f} MB/วินาที'
    eta = stats.get('eta')
    if isinstance(eta, (int, float)) and eta >= 0 and speed:
        message += f' · เหลือประมาณ {int(eta)} วินาที'
    if not speed and not sent:
        message += ' · กำลังรอ Google Drive ตอบกลับ'
    return percent, message


def stream_command(command, log=print, progress=None, timeout=600, total=0):
    log(f'เริ่มคำสั่ง {Path(command[0]).name} {command[1]}')
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding='utf-8', errors='replace', bufsize=1)
    lines = Queue()
    tail = deque(maxlen=20)
    started = time.monotonic()

    def read():
        try:
            for line in process.stdout:
                lines.put(line.rstrip())
        except (OSError, ValueError):
            pass
        finally:
            lines.put(None)

    Thread(target=read, daemon=True).start()
    try:
        while True:
            if time.monotonic() - started > timeout:
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                line = lines.get(timeout=0.5)
            except Empty:
                continue
            if line is None:
                break
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                entry = {'msg': line}
            if isinstance(entry, dict) and isinstance(entry.get('stats'), dict):
                percent, message = transfer_status(entry['stats'], total)
                log(message)
                if progress:
                    progress(percent, message)
            else:
                message = str(entry.get('msg', line)) if isinstance(entry, dict) else line
                tail.append(message)
                log(message)
        code = process.wait(timeout=5)
        if code:
            raise subprocess.CalledProcessError(code, command, stderr='\n'.join(tail))
        log('คำสั่งเสร็จแล้ว')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        process.stdout.close()
