"""คลิป YouTube ทั่วไป: เชื่อม Google และอัปไฟล์ตรง ไม่ผ่าน Buffer/Drive"""
import json
import re
import socket
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from recap import FFMPEG, FFPROBE, run, save_json

ROOT = Path(__file__).parent
SETTINGS = ROOT / 'youtube-settings.json'
CLIENT = ROOT / 'google-client.json'
SCOPES = ['https://www.googleapis.com/auth/youtube.upload', 'https://www.googleapis.com/auth/youtube.readonly']
AUTH_LOCK = threading.Lock()

# เน็ตเครื่องนี้ไป Google ผ่าน IPv6 ~0.06 MB/วิ แต่ IPv4 ~7 MB/วิ (วัด 2026-12-03) จึงตัด IPv6 เฉพาะโดเมน Google
_getaddrinfo = socket.getaddrinfo


def _google_ipv4(host, *args, **kwargs):
    found = _getaddrinfo(host, *args, **kwargs)
    if isinstance(host, str) and host.endswith(('googleapis.com', 'google.com')):
        return [r for r in found if r[0] == socket.AF_INET] or found
    return found


socket.getaddrinfo = _google_ipv4


class UploadRejected(ValueError):
    pass


def settings():
    return json.loads(SETTINGS.read_text(encoding='utf-8')) if SETTINGS.exists() else {}


def connection_hint():
    channel = settings().get('channel', {})
    return ('YouTube คลิปทั่วไป: ' + channel['title']) if channel else 'ยังไม่ได้เชื่อม YouTube สำหรับคลิปทั่วไป'


def connect():
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    if not AUTH_LOCK.acquire(blocking=False):
        yield 'กำลังรอล็อกอิน Google จากหน้าต่างที่เปิดไว้แล้ว'
        return
    try:
        if not CLIENT.is_file():
            raise ValueError('ยังไม่มี google-client.json กรุณาสร้าง OAuth client แบบ Desktop app และเปิด YouTube Data API v3 ใน Google Cloud ก่อน')
        yield 'กำลังเปิดหน้าล็อกอิน Google · เลือกบัญชีและช่อง YouTube ที่ต้องการลงคลิปทั่วไป (รอได้ 3 นาที)'
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES, autogenerate_code_verifier=True)
        credentials = flow.run_local_server(host='127.0.0.1', port=0, timeout_seconds=180,
                                           authorization_prompt_message='', success_message='เชื่อม Google แล้ว กลับไปดูผลในโปรแกรมได้เลย',
                                           prompt='consent', access_type='offline')
        with build('youtube', 'v3', credentials=credentials, cache_discovery=False) as service:
            channels = service.channels().list(part='id,snippet', mine=True).execute().get('items', [])
        if len(channels) != 1:
            raise ValueError('ไม่พบช่อง YouTube ที่ชัดเจน กรุณาล็อกอินและเลือกช่องที่ต้องการใหม่')
        channel = {'id': channels[0]['id'], 'title': channels[0]['snippet']['title']}
        save_json(SETTINGS, {'credentials': json.loads(credentials.to_json()), 'channel': channel})
        yield connection_hint() + ' · เชื่อมแล้ว พร้อมอัปโหลดตรง'
    except Exception as e:
        yield 'เชื่อม YouTube ไม่สำเร็จ · ' + str(e)[:500]
    finally:
        AUTH_LOCK.release()


def target():
    config = settings()
    if not config.get('credentials') or not config.get('channel'):
        raise ValueError('กรุณากด “เชื่อม YouTube สำหรับคลิปทั่วไป” และเลือกช่องก่อน')
    return {'id': 'youtube-direct-' + config['channel']['id'], 'service': 'youtube', 'provider': 'youtube-direct',
            'name': config['channel']['title'], 'displayName': config['channel']['title'], 'channel_id': config['channel']['id']}


def video_info(path):
    data = json.loads(run([FFPROBE, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                           'stream=width,height:format=duration', '-of', 'json', str(path)], capture_output=True, text=True).stdout)
    stream = data['streams'][0]
    length = float(data['format']['duration'])
    if not 0 < length < float('inf') or not stream['width'] or not stream['height']:
        raise ValueError('อ่านขนาดหรือความยาววิดีโอไม่ได้')
    return length, stream['width'], stream['height']


def regular_video(path, progress=None):
    path = Path(path)
    length, width, height = video_info(path)
    if length > 180 or width > height:
        return path
    # YouTube classifies square/vertical videos <= 3 minutes as Shorts automatically.
    import hashlib
    fingerprint = hashlib.sha1(f'{path.resolve()}:{path.stat().st_size}:{path.stat().st_mtime_ns}'.encode()).hexdigest()[:16]
    out = path.parent / '.youtube-regular' / (fingerprint + '.mp4')
    if not out.is_file():
        out.parent.mkdir(exist_ok=True)
        if progress:
            progress('เตรียมสำเนาแนวนอนสำหรับคลิปทั่วไป · เก็บภาพต้นฉบับเต็มและเติมพื้นหลังเบลอ')
        tmp = out.with_suffix('.tmp.mp4')
        try:
            run([FFMPEG, '-y', '-v', 'error', '-i', str(path), '-filter_complex',
                 '[0:v]split=2[bg][fg];[bg]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=20:5[b];'
                 '[fg]scale=1280:720:force_original_aspect_ratio=decrease[f];[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1[v]',
                 '-map', '[v]', '-map', '0:a?', '-c:v', 'libx264', '-preset', 'fast', '-crf', '20', '-c:a', 'aac',
                 '-movflags', '+faststart', str(tmp)])
            tmp.replace(out)
        finally:
            tmp.unlink(missing_ok=True)
    return out


def metadata(clip, when, mode):
    title = re.sub(r'\s*#shorts\b', '', clip['title'], flags=re.I).strip()[:100]
    text = re.sub(r'(?i)(?<!\w)#shorts\b[ \t]*', '', clip.get('text') or '').strip()
    status = {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': False}
    if mode != 'instant':
        status.update(privacyStatus='private', publishAt=max(when, datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat())
    return {'snippet': {'title': title, 'description': text, 'categoryId': '27',
                        'tags': [tag for tag in clip.get('tags', []) if tag.lower().lstrip('#') != 'shorts']}, 'status': status}


def upload(clip, channel, when, mode, progress=None):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    config = settings()
    if config.get('channel', {}).get('id') != channel['channel_id']:
        raise UploadRejected('ช่อง YouTube ที่เชื่อมเปลี่ยนไปจากคิวเดิม กรุณาตรวจช่องก่อนส่ง')
    credentials = Credentials.from_authorized_user_info(config['credentials'], SCOPES)
    if not credentials.valid:
        from google.auth.exceptions import RefreshError
        try:
            credentials.refresh(Request())
        except RefreshError as e:  # ยังไม่ได้อัปอะไร: ส่งใหม่ได้หลังเชื่อมใหม่ (แอป OAuth โหมด Testing โทเคนหมดอายุใน 7 วัน)
            raise UploadRejected('สิทธิ์ YouTube หมดอายุหรือถูกยกเลิก กรุณากด "เชื่อม YouTube สำหรับคลิปทั่วไป" ใหม่แล้วส่งอีกครั้ง') from e
        save_json(SETTINGS, {**config, 'credentials': json.loads(credentials.to_json())})
    path = regular_video(clip['path'], progress)
    with build('youtube', 'v3', credentials=credentials, cache_discovery=False) as service:
        media = MediaFileUpload(str(path), mimetype='video/mp4', chunksize=64 * 1024 * 1024, resumable=True)  # ก้อนเดียวกับ rclone ที่วัดว่าเร็วสุด
        try:
            request = service.videos().insert(part='snippet,status', body=metadata(clip, when, mode), media_body=media)
            response = None
            # shortcut: retries resume within this run; after a crash, verify the upload in Studio before sending again.
            while response is None:
                status, response = request.next_chunk(num_retries=2)
                if status and progress:
                    progress(f'อัปโหลดตรงไป YouTube · {status.progress():.0%}')
        except HttpError as e:
            if 400 <= e.resp.status < 500 and e.resp.status not in {408, 429}:
                try:
                    message = json.loads(e.content).get('error', {}).get('message', 'กรุณาตรวจสิทธิ์ช่องและ YouTube Data API v3')
                except (ValueError, AttributeError):
                    message = 'กรุณาตรวจสิทธิ์ช่องและ YouTube Data API v3'
                raise UploadRejected('YouTube ปฏิเสธการอัปโหลด: ' + message[:400]) from e
            raise
        finally:
            media.stream().close()
    if not response or not response.get('id'):
        raise RuntimeError('YouTube ไม่ส่งรหัสวิดีโอกลับมา กรุณาตรวจใน YouTube Studio ก่อนส่งซ้ำ')
    ready = response.get('status', {})
    remote = 'published' if ready.get('privacyStatus') == 'public' else 'scheduled' if ready.get('publishAt') else 'error'
    return {'id': response['id'], 'status': remote, 'schedulingType': 'automatic'}
