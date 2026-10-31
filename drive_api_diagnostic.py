"""ตรวจ Google Drive API v3 ด้วยข้อมูลทดสอบ ไม่ส่งคลิปไปเผยแพร่และไม่แสดง token"""
import configparser
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path


def main():
    config = configparser.ConfigParser(interpolation=None)
    config.read(Path(os.environ['APPDATA']) / 'rclone/rclone.conf', encoding='utf-8')
    token = json.loads(config.get('gdrive', 'token'))['access_token']

    def request(url, data=None, method=None, headers=None, timeout=90):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname != 'www.googleapis.com':
            raise RuntimeError('Unexpected Google API endpoint')
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={'Authorization': 'Bearer ' + token, **(headers or {})})
        return urllib.request.urlopen(req, timeout=timeout)

    def api(path, data=None, method=None):
        body = json.dumps(data).encode() if data is not None else None
        with request('https://www.googleapis.com/drive/v3/' + path, body, method,
                     {'Content-Type': 'application/json'} if body else {}) as response:
            return json.load(response)

    quota = api('about?fields=storageQuota')['storageQuota']
    print('Drive API authentication: OK', flush=True)
    print('Storage usage bytes:', quota.get('usage'), 'limit bytes:', quota.get('limit'), flush=True)
    params = urllib.parse.urlencode({'q': "name = 'Alumilite' and mimeType = 'application/vnd.google-apps.folder' and trashed = false",
                                    'fields': 'files(id)', 'pageSize': 100})
    folders = api('files?' + params)['files']
    if len(folders) != 1:
        raise RuntimeError('Could not identify the existing Alumilite folder unambiguously')
    content = os.urandom(2 * 1024 * 1024)
    metadata = {'name': 'alumilite-api-speed-check-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '.bin',
                'parents': [folders[0]['id']], 'mimeType': 'application/octet-stream'}
    started = time.monotonic()
    with request('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,size,md5Checksum',
                 json.dumps(metadata).encode(), 'POST',
                 {'Content-Type': 'application/json; charset=UTF-8', 'X-Upload-Content-Type': 'application/octet-stream',
                  'X-Upload-Content-Length': str(len(content))}) as response:
        session = response.headers['Location']
    print('Resumable upload session: OK; uploading 2 MiB test data', flush=True)
    upload_started = time.monotonic()
    result = None
    try:
        with request(session, content, 'PUT', {'Content-Type': 'application/octet-stream', 'Content-Length': str(len(content))}) as response:
            result = json.load(response)
        elapsed = time.monotonic() - upload_started
        print('Upload completed: seconds=', round(elapsed, 2), 'MB/s=', round(len(content) / elapsed / 1e6, 3), flush=True)
        print('Uploaded size bytes:', result.get('size'), 'checksum matches:', result.get('md5Checksum') == hashlib.md5(content).hexdigest(), flush=True)
        print('Total request time seconds:', round(time.monotonic() - started, 2), flush=True)
    finally:
        if result and result.get('id'):
            api('files/' + result['id'] + '?fields=trashed', {'trashed': True}, 'PATCH')
            print('Synthetic test file moved to Drive trash; original videos unchanged', flush=True)


if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode())
            details = payload.get('error', {})
            reasons = [item.get('reason') for item in details.get('errors', [])]
            print('Google API rejected request:', e.code, 'reasons:', reasons, flush=True)
        except (ValueError, UnicodeError):
            print('Google API rejected request:', e.code, flush=True)
        raise SystemExit(1)
    except (urllib.error.URLError, TimeoutError):
        print('Google API request timed out or connection failed', flush=True)
        raise SystemExit(1)
