"""Buffer GraphQL API: บัญชี ช่องโพสต์ และคิวที่บันทึกในเครื่อง"""
import json
import os
import re
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from recap import duration, save_json
import youtube_publisher

ROOT = Path(__file__).parent
SETTINGS = ROOT / 'buffer-settings.json'
STATE = ROOT / 'buffer-posts.json'
SERVICES = {'youtube': 'YouTube', 'tiktok': 'TikTok', 'facebook': 'Facebook · Reels / วิดีโอ'}
LOCK = threading.RLock()


class BufferError(RuntimeError):
    pass


class BufferWaiting(BufferError):
    pass


class BufferUncertain(BufferError):
    pass


def read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise BufferError(f'อ่านไฟล์ {path.name} ไม่ได้ กรุณาเก็บไฟล์เดิมไว้เพื่อตรวจประวัติการส่ง') from e


def settings():
    config = read_json(SETTINGS, {})
    token = os.environ.get('BUFFER_API_KEY') or config.get('token', '')
    if not token:
        raise BufferError('ยังไม่ได้เชื่อม Buffer · เปิด “เชื่อมต่อ Buffer” แล้วใส่ API key ก่อนครับ')
    return {**config, 'token': token}


def api(query, variables=None, token=None):
    token = token or settings()['token']
    body = json.dumps({'query': query, 'variables': variables or {}}).encode()
    req = urllib.request.Request('https://api.buffer.com', data=body,
                                 headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise BufferError('Buffer ไม่ยอมรับ API key หรือสิทธิ์ไม่พอ กรุณาตรวจคีย์และบัญชีที่เชื่อม') from e
        if e.code == 429:
            raise BufferWaiting('ถึงโควตาคำขอ Buffer แล้ว · เก็บคิวไว้และจะลองใหม่ภายหลัง') from e
        if e.code >= 500:
            raise BufferUncertain('Buffer ตอบผิดพลาดชั่วคราว ต้องตรวจผลใน Buffer ก่อนส่งซ้ำ') from e
        raise BufferError(f'Buffer ปฏิเสธคำขอ (รหัส {e.code})') from e
    except (urllib.error.URLError, TimeoutError, socket.timeout, ValueError) as e:
        raise BufferUncertain('ไม่ได้รับผลตอบกลับจาก Buffer ต้องตรวจผลใน Buffer ก่อนส่งซ้ำ') from e
    if payload.get('errors'):
        message = '; '.join(str(e.get('message', '')) for e in payload['errors'])
        if query.lstrip().startswith('mutation') and any(e.get('extensions', {}).get('code') != 'GRAPHQL_VALIDATION_FAILED' for e in payload['errors']):
            raise BufferUncertain('Buffer ส่งผลผิดพลาดหลังรับคำขอ ต้องตรวจใน Buffer ก่อนส่งซ้ำ')
        raise BufferError('Buffer: ' + message.replace(token, '[ซ่อนคีย์]')[:700])
    return payload.get('data') or {}


def discover(token):
    if not token.strip() or any(c.isspace() for c in token.strip()):
        raise BufferError('กรุณาใส่ API key ของ Buffer ให้ครบ')
    account = api('query { account { organizations { id name } } }', token=token.strip())['account']
    channels = []
    for org in account['organizations']:
        data = api('query($input: ChannelsInput!) { channels(input: $input) { id name displayName service type organizationId isDisconnected isLocked isQueuePaused } }',
                   {'input': {'organizationId': org['id']}}, token=token.strip())
        channels.extend(c for c in data['channels'] if c['service'] in SERVICES and
                        (c['service'] != 'facebook' or c['type'] == 'page'))
    if not channels:
        raise BufferError('ยังไม่พบช่อง YouTube, TikTok หรือ Facebook Page ใน Buffer กรุณาเชื่อมช่องก่อน')
    return channels


def save_connection(token):
    channels = discover(token)
    previous = read_json(SETTINGS, {})
    selected = {}
    for service in SERVICES:
        found = [c for c in channels if c['service'] == service and not c['isDisconnected'] and not c['isLocked']]
        old_id = previous.get('selected', {}).get(service)
        selected[service] = old_id if any(c['id'] == old_id for c in found) else (found[0]['id'] if len(found) == 1 else None)
    with LOCK:
        save_json(SETTINGS, {'token': token.strip(), 'channels': channels, 'selected': selected})
    return channels, selected


def select_channels(ids):
    config = settings()
    for service, channel_id in zip(SERVICES, ids):
        if channel_id is None:
            continue
        if not any(c['id'] == channel_id and c['service'] == service for c in config.get('channels', [])):
            raise BufferError(f'กรุณาเลือกช่อง {SERVICES[service]} ให้ครบ')
    with LOCK:
        save_json(SETTINGS, {**config, 'selected': dict(zip(SERVICES, ids))})


def targets(services=None, youtube_kind='shorts'):
    services = list(SERVICES) if services is None else services
    if not services or any(s not in SERVICES for s in services) or youtube_kind not in {'shorts', 'regular'}:
        raise BufferError('เลือกปลายทางอย่างน้อยหนึ่งที่ และเลือกรูปแบบ YouTube ให้ถูกต้อง')
    direct = 'youtube' in services and youtube_kind == 'regular'
    config = settings() if any(s != 'youtube' or not direct for s in services) else {}
    result = []
    for service in dict.fromkeys(services):
        if service == 'youtube' and direct:
            result.append(youtube_publisher.target())
            continue
        channel = next((c for c in config.get('channels', []) if c['id'] == config.get('selected', {}).get(service)), None)
        if not channel or channel['service'] != service:
            raise BufferError(f'ยังไม่ได้เลือกช่อง {SERVICES[service]} · ตรวจใน “เชื่อมต่อ Buffer”')
        if channel['isDisconnected'] or channel['isLocked'] or channel['isQueuePaused']:
            raise BufferError(f'{SERVICES[service]} ขาดการเชื่อมต่อ ถูกล็อก หรือพักคิวอยู่ กรุณาตรวจใน Buffer')
        result.append(channel)
    return result


def accepted_services(key, state=None):
    state = read_json(STATE, {'jobs': {}}) if state is None else state
    return {c['service'] for c in state['jobs'].get(key, {}).get('channels', [])
            if c['state'] == 'accepted' and c.get('remote_status') not in {'error', 'draft', 'needs_approval'} and not c.get('notification')}


def media_url(link):
    parsed = urllib.parse.urlparse(link)
    if parsed.hostname in {'drive.google.com', 'drive.usercontent.google.com'}:
        file_id = urllib.parse.parse_qs(parsed.query).get('id', [''])[0]
        if not file_id and '/file/d/' in parsed.path:
            file_id = parsed.path.split('/file/d/', 1)[1].split('/')[0]
        if not file_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in file_id):
            raise BufferError('ลิงก์ Google Drive ไม่มีรหัสไฟล์ที่ถูกต้อง')
        link = 'https://drive.usercontent.google.com/download?' + urllib.parse.urlencode({'id': file_id, 'export': 'download', 'confirm': 't'})
    if urllib.parse.urlparse(link).scheme != 'https':
        raise BufferError('ลิงก์วิดีโอต้องเป็น HTTPS ที่เปิดไฟล์ได้โดยตรง')
    request = urllib.request.Request(link, headers={'Range': 'bytes=0-511', 'User-Agent': 'Alumilite/1.0'})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            content_type = response.headers.get('Content-Type', '').split(';')[0]
            if content_type not in {'video/mp4', 'application/octet-stream'} or b'ftyp' not in response.read(64):
                raise BufferError('ลิงก์นี้ยังเป็นหน้าเว็บหรือหน้าแชร์ ไม่ใช่ไฟล์ MP4 โดยตรง Buffer จึงดึงคลิปไม่ได้')
    except (urllib.error.URLError, TimeoutError) as e:
        raise BufferError('ตรวจลิงก์วิดีโอไม่สำเร็จ กรุณาตรวจสิทธิ์แชร์ Drive และการเชื่อมต่ออินเทอร์เน็ต') from e
    return link


def post_input(clip, channel, when, mode):
    service = channel['service']
    if service == 'youtube' and duration(clip['path']) > 180:
        raise BufferError('YouTube Shorts รองรับไม่เกิน 3 นาที กรุณาเลือกรูปแบบคลิปทั่วไป')
    title = re.sub(r'\s*#shorts\b', '', clip['title'], flags=re.I).strip()[:100]
    text = clip.get('text') or ''
    if service == 'youtube':
        text = re.sub(r'(?i)(?<!\w)#shorts\b[ \t]*', '', text).strip()
    if service != 'youtube':
        text = '\n\n'.join(x for x in (title, text) if x)
    facebook_type = 'reel'
    if service == 'facebook':
        try:
            length = duration(clip['path'])
        except Exception as e:
            raise BufferError('อ่านความยาวคลิปไม่ได้ จึงยังไม่ส่ง Facebook กรุณาตรวจไฟล์วิดีโอในเครื่อง') from e
        if length <= 0:
            raise BufferError('ไฟล์วิดีโอไม่มีความยาว จึงยังไม่ส่ง Facebook')
        # BUFFER_FB_POST=1 = บังคับโพสต์วิดีโอปกติ (2026-11-08 Buffer ปฏิเสธ Reel 84.6 วิ ว่าเกิน 1m 30s ทั้งที่ไม่เกิน)
        facebook_type = 'post' if length > 90 or os.environ.get('BUFFER_FB_POST') == '1' else 'reel'
    metadata = {'youtube': {'title': title, 'categoryId': '27',
                            'privacy': 'public', 'madeForKids': False, 'isAiGenerated': False},
                'tiktok': {'isAiGenerated': False}, 'facebook': {'type': facebook_type}}
    if clip.get('first_comment'):
        metadata['facebook']['firstComment'] = clip['first_comment']
    value = {'channelId': channel['id'], 'text': text or clip['title'],
             'assets': [{'video': {'url': clip['link']}}], 'metadata': {service: metadata[service]},
             'schedulingType': 'automatic', 'needsApproval': False, 'saveToDraft': False, 'aiAssisted': False,
             'mode': 'shareNow' if mode == 'instant' else 'customScheduled'}
    if mode != 'instant':
        value['dueAt'] = max(when, datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat()
    return value


def queued_counts(channels):
    channels = [c for c in channels if c.get('provider') != 'youtube-direct']
    counts = {c['id']: 0 for c in channels}
    for org_id in {c['organizationId'] for c in channels}:
        after = None
        while True:
            data = api('query($input: PostsInput!, $after: String) { posts(input: $input, first: 100, after: $after) { edges { node { channelId } } pageInfo { hasNextPage endCursor } } }',
                       {'input': {'organizationId': org_id, 'filter': {'channelIds': [c['id'] for c in channels if c['organizationId'] == org_id], 'status': ['scheduled', 'sending']}}, 'after': after})['posts']
            for edge in data.get('edges') or []:
                channel_id = edge['node']['channelId']
                if channel_id in counts:
                    counts[channel_id] += 1
            if not data['pageInfo']['hasNextPage']:
                break
            after = data['pageInfo']['endCursor']
    return counts


def enqueue(clip, when, mode, channels):
    with LOCK:
        state = read_json(STATE, {'jobs': {}})
        if clip['key'] not in state['jobs']:
            state['jobs'][clip['key']] = {'clip': {k: str(v) if isinstance(v, Path) else v for k, v in clip.items()},
                                         'when': when.isoformat(), 'mode': mode,
                                         'channels': [{**c, 'state': 'pending'} for c in channels]}
        job = state['jobs'][clip['key']]
        job.update(when=when.isoformat(), mode=mode)
        requested = {c['id'] for c in channels}
        for c in job['channels']:
            c['enabled'] = c['id'] in requested
        for channel in channels:
            if channel['service'] in accepted_services(clip['key'], state):
                continue
            if any(c['id'] == channel['id'] for c in job['channels']):
                continue
            if any(c['service'] == channel['service'] and c['state'] in {'sending', 'unknown'} for c in job['channels']):
                raise BufferUncertain('ปลายทางนี้มีผลการส่งเดิมที่ไม่ชัดเจน กรุณาตรวจก่อนเปลี่ยนช่องหรือรูปแบบ เพื่อป้องกันโพสต์ซ้ำ')
            job['channels'].append({**channel, 'state': 'pending', 'enabled': True})
        save_json(STATE, state)


def full_video_link(parent, state):
    """ลิงก์โพสต์คลิปเต็มบน Facebook (มีหลังเผยแพร่แล้วเท่านั้น) สำหรับคอมเมนต์แรกของ Reel ไฮไลต์"""
    channel = next((c for c in state['jobs'].get(parent, {}).get('channels', [])
                    if c['service'] == 'facebook' and c['state'] == 'accepted'), None)
    if not channel:
        raise BufferWaiting('Reel ไฮไลต์รอคลิปเต็มขึ้น Facebook ก่อน จะส่งตามให้ทุก 30 นาทีขณะเปิดโปรแกรม')
    if not channel.get('external_link'):
        channel['external_link'] = api('query($input: PostInput!) { post(input: $input) { externalLink } }',
                                       {'input': {'id': channel['post_id']}})['post'].get('externalLink') or ''
    if not channel['external_link'].startswith('https://'):
        raise BufferWaiting('Reel ไฮไลต์รอ Facebook เผยแพร่คลิปเต็มก่อน (ยังไม่มีลิงก์) จะส่งตามให้ทุก 30 นาทีขณะเปิดโปรแกรม')
    return channel['external_link']


def submit(key, counts, progress=None):
    with LOCK:
        state = read_json(STATE, {'jobs': {}})
        job = state['jobs'][key]
        for channel in job['channels']:
            if not channel.get('enabled', True):
                continue
            if channel['state'] == 'accepted':
                if channel.get('remote_status') in {'error', 'draft', 'needs_approval'} or channel.get('notification'):
                    location = 'YouTube Studio' if channel.get('provider') == 'youtube-direct' else 'Buffer'
                    raise BufferError(f'{SERVICES[channel["service"]]}: รับโพสต์แล้วแต่ยังเผยแพร่อัตโนมัติไม่ได้ กรุณาตรวจโพสต์ {channel["post_id"]} ใน {location}')
                continue
            if channel['state'] in {'sending', 'unknown'}:
                location = 'YouTube Studio' if channel.get('provider') == 'youtube-direct' else 'Buffer'
                raise BufferUncertain(f'{SERVICES[channel["service"]]}: ผลการส่งครั้งก่อนยังไม่ชัดเจน กรุณาตรวจใน {location} ก่อน เพื่อป้องกันโพสต์ซ้ำ')
            direct = channel.get('provider') == 'youtube-direct'
            if not direct and job['mode'] != 'instant' and counts.get(channel['id'], 10) >= 10:
                continue
            if job['clip'].get('parent'):
                link = full_video_link(job['clip']['parent'], state)
                job['clip']['first_comment'] = 'ดูคลิปเต็มได้ที่นี่ ' + link
            value = None if direct else post_input(job['clip'], channel, datetime.fromisoformat(job['when']), job['mode'])
            if progress:
                progress(f'กำลังส่งไป {SERVICES[channel["service"]]}' + (' โดยตรง · คลิปทั่วไป' if direct else ' ผ่าน Buffer'))
                if channel['service'] == 'facebook':
                    progress('Facebook: ส่งเป็นโพสต์วิดีโอ (คลิปยาวกว่า 1 นาที 30 วินาที)' if value['metadata']['facebook']['type'] == 'post'
                             else 'Facebook: ส่งเป็น Reels')
            channel['state'] = 'sending'
            save_json(STATE, state)
            try:
                if direct:
                    post = youtube_publisher.upload(job['clip'], channel, datetime.fromisoformat(job['when']), job['mode'], progress)
                    result = {'__typename': 'PostActionSuccess', 'post': post}
                else:
                    data = api('mutation($input: CreatePostInput!) { createPost(input: $input) { __typename ... on PostActionSuccess { post { id status schedulingType } } ... on MutationError { message } } }',
                               {'input': value})
                    result = data.get('createPost')
                if not isinstance(result, dict) or not result.get('__typename') or (result['__typename'] == 'PostActionSuccess' and not result.get('post', {}).get('id')):
                    raise BufferUncertain('Buffer ส่งผลกลับมาไม่ครบ ต้องตรวจโพสต์ใน Buffer ก่อนส่งซ้ำ')
            except youtube_publisher.UploadRejected as e:
                channel['state'] = 'pending'
                save_json(STATE, state)
                raise BufferError(str(e)) from e
            except BufferUncertain:
                channel['state'] = 'unknown'
                save_json(STATE, state)
                raise
            except BufferError:
                channel['state'] = 'pending'
                save_json(STATE, state)
                raise
            except Exception as e:
                channel['state'] = 'unknown'
                save_json(STATE, state)
                raise BufferUncertain('ผลการส่งไม่ชัดเจน กรุณาตรวจที่ปลายทางก่อนส่งซ้ำ') from e
            if result.get('__typename') != 'PostActionSuccess' or not result.get('post', {}).get('id'):
                channel['state'] = 'pending'
                save_json(STATE, state)
                raise BufferError('Buffer ไม่รับโพสต์: ' + result.get('message', 'ไม่ได้รับรหัสโพสต์'))
            channel.update(state='accepted', post_id=result['post']['id'], remote_status=result['post']['status'],
                           notification=result['post'].get('schedulingType') != 'automatic')
            counts[channel['id']] = counts.get(channel['id'], 0) + 1
            save_json(STATE, state)
            if channel['remote_status'] in {'error', 'draft', 'needs_approval'} or channel['notification']:
                raise BufferError(f'{SERVICES[channel["service"]]}: รับวิดีโอแล้วแต่ยังเผยแพร่อัตโนมัติไม่ได้ กรุณาตรวจโพสต์ {channel["post_id"]} ที่ปลายทาง')
        active = [c for c in job['channels'] if c.get('enabled', True)]
        if not all(c['state'] == 'accepted' for c in active):
            raise BufferWaiting('คิว Buffer ฟรีเต็ม · เก็บคลิปไว้ในเครื่องแล้ว จะลองเติมคิวทุก 30 นาทีขณะเปิดโปรแกรม')
        return [c['post_id'] for c in active]


def backlog_keys():
    return [key for key, job in read_json(STATE, {'jobs': {}})['jobs'].items()
            if any(c.get('enabled', True) and c['state'] != 'accepted' for c in job['channels'])]


def start_worker(clip_lock, posted):
    def refill():
        while True:
            threading.Event().wait(1800)
            if not clip_lock.acquire(blocking=False):
                continue
            try:
                keys = backlog_keys()
                if not keys:
                    continue
                channels = [c for job in read_json(STATE, {'jobs': {}})['jobs'].values() for c in job['channels'] if c.get('enabled', True)]
                counts = queued_counts(channels)
                for key in keys:
                    try:
                        submit(key, counts)
                    except BufferError:
                        continue
                    done = set(posted.read_text(encoding='utf-8').split()) if posted.exists() else set()
                    if key not in done and set(SERVICES) <= accepted_services(key):
                        with posted.open('a', encoding='utf-8') as f:
                            f.write(key + '\n')
            except Exception:
                pass  # งานยังอยู่ในไฟล์คิว; หน้าเว็บแสดงจำนวนรออยู่ และผู้ใช้กดลองใหม่ได้
            finally:
                clip_lock.release()
    thread = threading.Thread(target=refill, daemon=True, name='buffer-refill')
    thread.start()
    return thread
