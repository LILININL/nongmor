"""รายการคลิปและชุดงานล่าสุด ใช้ไฟล์ในเครื่องเป็นแหล่งข้อมูล"""
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import recap


def batch_file():
    return recap.FINAL / '.latest-batch.json'


def read_batch():
    try:
        return json.loads(batch_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'started': '', 'files': []}


def start_batch():
    recap.FINAL.mkdir(exist_ok=True)
    recap.save_json(batch_file(), {'started': datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(), 'files': []})


def record_clip(path):
    path = Path(path).resolve()
    if path.parent != recap.FINAL.resolve() or not path.is_file():
        return
    batch = read_batch()
    if path.name not in batch['files']:
        batch['files'].append(path.name)
        recap.save_json(batch_file(), batch)


def catalog():
    batch = read_batch()
    files = sorted(recap.FINAL.glob('*.mp4'), key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    return {'batch': batch, 'files': [{'name': p.name, 'modified': p.stat().st_mtime_ns} for p in files]}


def groups(data):
    latest, dates = [], {}
    for item in data['files']:
        if item['name'] in data['batch']['files']:
            latest.append(item)
        else:
            day = datetime.fromtimestamp(item['modified'] / 1e9, ZoneInfo('Asia/Bangkok')).strftime('%Y-%m-%d')
            dates.setdefault(day, []).append(item)
    return [('ชุดที่สร้างล่าสุด', latest)] + [(datetime.strptime(day, '%Y-%m-%d').strftime('%d/%m/%Y'), dates[day]) for day in sorted(dates, reverse=True)]


def thumbnail(name):
    path = recap.FINAL / name
    if path.parent.resolve() != recap.FINAL.resolve() or not path.is_file():
        return None
    cache = recap.FINAL / '.thumbnails'
    cache.mkdir(exist_ok=True)
    cover = path.with_name(path.stem + '.cover.png')  # ปกที่ nongmor.make_cover ทำไว้ ใช้แทนเฟรมแรก
    source = cover if cover.is_file() else path
    key = hashlib.sha1(f'{name}:{source.name}:{source.stat().st_mtime_ns}'.encode()).hexdigest()
    target = cache / f'{key}.jpg'
    if not target.exists():
        temp = cache / f'{key}.tmp.jpg'
        try:
            subprocess.run([recap.FFMPEG, '-v', 'error', '-y', '-ss', '0', '-i', str(source),
                            '-frames:v', '1', '-vf', 'scale=144:256:force_original_aspect_ratio=decrease', str(temp)],
                           check=True, capture_output=True, timeout=20)
            temp.replace(target)
        except (OSError, subprocess.SubprocessError):
            temp.unlink(missing_ok=True)
            return None
    return str(target)
