#!/usr/bin/env python3
"""Search Internet Archive stock footage and copy a selected MP4 into an edit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from asset_index import dump, probe, sha256

BASE = 'https://archive.org'
LICENSES = {'/publicdomain/mark/1.0': 'Public domain', '/publicdomain/zero/1.0': 'CC0'}
BY = {'/licenses/by/' + v: 'CC BY ' + v for v in ('1.0', '2.0', '2.5', '3.0', '4.0')}


def open_url(url):
    return urlopen(Request(url, headers={'User-Agent': 'VantageMedia/1.0 (local media lookup)'}), timeout=35)


def read_json(url):
    with open_url(url) as response:
        return json.load(response)


def credit(meta, allow_by):
    url = meta.get('licenseurl', '')
    if not isinstance(url, str):
        return None
    address = urlsplit(url)
    if address.scheme not in ('https', 'http') or address.hostname != 'creativecommons.org':
        return None
    path = address.path.rstrip('/')
    creator = meta.get('creator', '')
    if isinstance(creator, list):
        creator = ', '.join(str(c) for c in creator)
    label = LICENSES.get(path) or (BY.get(path) if allow_by and creator else None)
    if not label:
        return None
    item = meta['identifier']
    if not re.fullmatch(r'[\w-][\w.-]{0,149}', item, re.ASCII):
        return None
    return {'provider': 'Internet Archive', 'id': item, 'kind': 'video', 'title': meta.get('title', item),
            'artist': creator, 'attribution': creator, 'attribution_required': path in BY,
            'license': label, 'license_url': 'https://creativecommons.org' + path + '/',
            'source_url': BASE + '/details/' + item}


def search(args):
    # Quote words independently so a user-supplied query remains ordinary search text.
    words = ['"' + w.replace('\\', '\\\\').replace('"', '\\"') + '"' for w in args.query.split()]
    if not words:
        raise ValueError('请输入实拍动作或对象。')
    paths = list(LICENSES) + (list(BY) if args.allow_attribution else [])
    licenses = ' OR '.join(f'licenseurl:"{scheme}://creativecommons.org{p}/"'
                           for p in paths for scheme in ('http', 'https'))
    query = ' AND '.join(['collection:stock_footage', 'mediatype:movies', '(' + licenses + ')', *words])
    params = {'q': query, 'fl[]': ['identifier', 'title', 'creator', 'licenseurl'],
              'rows': min(100, args.limit * 2), 'output': 'json'}
    data = read_json(BASE + '/advancedsearch.php?' + urlencode(params, doseq=True))
    if 'response' not in data:
        raise ValueError('Internet Archive 搜索未返回结果集。')
    items = [credit(m, args.allow_attribution) for m in data['response']['docs']]
    return {'query': args.query, 'results': [i for i in items if i][:args.limit]}


def restricted(row, field):
    return str(row.get(field, '')).lower() in ('true', '1', 'yes')


def catalog(identifier, allow_by):
    if not re.fullmatch(r'[\w-][\w.-]{0,149}', identifier, re.ASCII):
        raise ValueError('作品 ID 无效。')
    raw = read_json(BASE + '/metadata/' + identifier)
    meta = raw.get('metadata', {})
    item = credit(meta, allow_by)
    if (not item or meta.get('identifier') != identifier or meta.get('mediatype') != 'movies'
            or restricted(meta, 'access-restricted-item') or restricted(raw, 'is_dark')):
        raise ValueError('作品未公开或缺少符合条件的逐项许可。')
    files = []
    for f in raw.get('files', []):
        name = f.get('name', '')
        if (not name.lower().endswith('.mp4') or restricted(f, 'private')
                or not re.fullmatch(r'[0-9a-f]{32}', f.get('md5', ''))):
            continue
        if not str(f.get('size', '')).isdigit() or int(f['size']) <= 0:
            continue
        files.append({'filename': name, 'bytes': int(f['size']), 'source_md5': f['md5'],
                      'width': f.get('width'), 'height': f.get('height'), 'duration': f.get('length')})
    return item, sorted(files, key=lambda f: f['bytes'])


def fetch(item, file, dest):
    folder = dest.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"ia-{item['id']}-{file['source_md5'][:12]}.mp4"
    sidecar = target.with_suffix('.mp4.source.json')
    cached = {}
    if target.is_file() and sidecar.is_file():
        try:
            cached = json.loads(sidecar.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            pass
    record = {**item, **file, 'media_url': BASE + '/download/' + item['id'] + '/' + quote(file['filename']),
              'path': str(target), 'receipt': str(sidecar)}
    if (isinstance(cached, dict) and cached.get('source_md5') == file['source_md5']
            and target.is_file() and target.stat().st_size == file['bytes'] and sha256(target) == cached.get('sha256')):
        record.update(width=cached['width'], height=cached['height'], duration=cached['duration'],
                      sha256=cached['sha256'], retrieved_at=cached.get('retrieved_at'))
    else:
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / 'source.mp4'
            digest = hashlib.md5()
            length = 0
            with open_url(record['media_url']) as source, staged.open('wb') as out:
                for part in iter(lambda: source.read(512 * 1024), b''):
                    length += len(part)
                    if length > file['bytes']:
                        raise ValueError('文件大于来源记录，请重新检查文件列表。')
                    digest.update(part)
                    out.write(part)
            if length != file['bytes'] or digest.hexdigest() != file['source_md5']:
                raise ValueError('视频文件与来源的长度或指纹不符。')
            media = probe(staged)
            if not media.get('size') or not media.get('duration'):
                raise ValueError('文件缺少可读视频轨。')
            subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-i', str(staged),
                            '-map', '0:v:0', '-frames:v', '1', '-f', 'null', '-'],
                           check=True, timeout=30)
            record.update(sha256=sha256(staged), width=media['size'][0], height=media['size'][1],
                          duration=media['duration'], retrieved_at=datetime.now(timezone.utc).isoformat())
            os.replace(staged, target)
    dump(sidecar, record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    find = actions.add_parser('search')
    find.add_argument('query')
    find.add_argument('--limit', type=int, default=5)
    listing = actions.add_parser('files')
    get = actions.add_parser('fetch')
    for cmd in [find, listing, get]:
        cmd.add_argument('--allow-attribution', action='store_true', help='Also include CC BY with a named creator')
    for cmd in [listing, get]:
        cmd.add_argument('item')
    get.add_argument('filename')
    get.add_argument('--dest', required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'search':
            if not 1 <= args.limit <= 30:
                parser.error('--limit should be 1–30')
            result = search(args)
        else:
            item, files = catalog(args.item, args.allow_attribution)
            if args.action == 'files':
                result = {**item, 'files': files}
            else:
                file = next((f for f in files if f['filename'] == args.filename), None)
                if not file:
                    raise ValueError('请选择该作品 files 列表内的公开 MP4。')
                result = fetch(item, file, args.dest)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, URLError) as exc:
        parser.exit(1, f'Internet Archive: {exc}\n')


if __name__ == '__main__':
    main()
