#!/usr/bin/env python3
"""Search reusable Commons images/footage and fetch a selected original with its source receipt."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import Request, urlopen

from asset_index import dump, sha256

API = 'https://commons.wikimedia.org/w/api.php'
AGENT = 'VantageMedia/1.0 (local video editing; Wikimedia Commons asset lookup)'
FORMATS = {
    'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp',
    'video/webm': '.webm', 'video/ogg': '.ogv', 'video/mp4': '.mp4', 'video/mpeg': '.mpg',
}
FIELDS = ('Artist', 'Attribution', 'AttributionRequired', 'License', 'LicenseShortName',
          'LicenseUrl', 'Restrictions', 'ImageDescription', 'Credit')


def open_url(url):
    return urlopen(Request(url, headers={'User-Agent': AGENT}), timeout=35)


def pages(with_transcodes=False, **params):
    params.update(action='query', format='json', formatversion=2, uselang='en', prop='imageinfo',
                  iiprop='url|mime|mediatype|size|sha1|extmetadata',
                  iiextmetadatafilter='|'.join(FIELDS), iiextmetadatalanguage='en')
    if with_transcodes:
        params.update(prop='imageinfo|videoinfo', viprop='derivatives')
    with open_url(API + '?' + urlencode(params)) as response:
        result = json.load(response)
    if 'error' in result:
        raise ValueError(result['error'].get('info', str(result['error'])))
    return sorted(result.get('query', {}).get('pages', []), key=lambda row: row.get('index', 0))


def plain(html):
    return ' '.join(unescape(re.sub(r'<[^>]*>', ' ', html)).split())


def asset(page, allow_attribution):
    if page.get('ns') != 6 or not page.get('imageinfo'):
        return None
    info = page['imageinfo'][0]
    meta = {k: plain(v['value']) for k, v in info.get('extmetadata', {}).items()}
    license_name = meta.get('LicenseShortName', '')
    license_url = meta.get('LicenseUrl', '')
    license_path = urlsplit(license_url)
    requires_credit = bool(re.fullmatch(r'CC BY [1-4]\.\d(?: [A-Z]+)?', license_name))
    by_license = (requires_credit and allow_attribution and
                  license_path.hostname == 'creativecommons.org' and
                  re.match(r'^/licenses/by/[1-4]\.\d(?:/|$)', license_path.path)
                  and (meta.get('Attribution') or meta.get('Artist')))
    no_credit = (license_name in ('CC0', 'Public domain') and
                 meta.get('AttributionRequired', '').lower() != 'true')
    mime = info['mime']
    if mime == 'application/ogg' and info.get('mediatype') == 'VIDEO':
        mime = 'video/ogg'
    if not (by_license or no_credit) or meta.get('Restrictions') or mime not in FORMATS:
        return None
    media = urlsplit(info['url'])
    # Keep the stable original-file URL when imageinfo adds only campaign parameters.
    if media.query and all(key.startswith('utm_') for key, _ in parse_qsl(media.query, keep_blank_values=True)):
        media = media._replace(query='')
    return {
        'provider': 'Wikimedia Commons', 'id': page['pageid'],
        'title': page['title'].removeprefix('File:'), 'kind': mime.split('/')[0],
        'description': meta.get('ImageDescription', '')[:750], 'artist': meta.get('Artist', ''),
        'attribution': meta.get('Attribution') or meta.get('Artist', ''),
        'credit': meta.get('Credit', ''), 'attribution_required': requires_credit,
        'license': license_name, 'license_url': license_url or info['descriptionurl'],
        'source_url': info['descriptionurl'], 'media_url': media.geturl(), 'preview_url': info.get('thumburl', ''),
        'mime': mime, 'width': info['width'], 'height': info['height'], 'bytes': info['size'],
        'duration': info.get('duration'), 'source_sha1': info['sha1'],
    }


def rest_pages(phrase, count):
    # Same repository, independent discovery endpoint. Never loosen the licence filter.
    url = 'https://commons.wikimedia.org/w/rest.php/v1/search/page?' + urlencode(
        {'q': phrase, 'limit': count})
    with open_url(url) as response:
        data = json.load(response)
    ids = [str(row['id']) for row in data['pages'] if row.get('key', '').startswith('File:')]
    if not ids:
        return []
    found = pages(pageids='|'.join(ids), iiurlwidth=360)
    by_id = {str(row['pageid']):row for row in found if 'pageid' in row}
    return [by_id[i] for i in ids if i in by_id]


def search(args):
    constraint = 'filetype:' + ('bitmap' if args.kind == 'image' else 'video')
    conditions = [constraint, constraint + ' haswbstatement:P6216=Q19652|P275=Q6938433']
    if not args.allow_attribution:
        conditions.reverse()
    count = min(50, max(12, args.limit * 3))
    results, use_rest, issues = {}, False, []
    for condition in conditions:
        phrase = f'{args.query} {condition}'
        try:
            if not use_rest:
                try:
                    rows = pages(generator='search', gsrnamespace=6, iiurlwidth=360,
                                 gsrlimit=count, gsrsearch=phrase)
                except (OSError, ValueError) as exc:
                    if isinstance(exc, HTTPError) and exc.code not in (500,502,503,504):
                        raise
                    issues.append(str(exc)[:120])
                    use_rest = True
            if use_rest:
                rows = rest_pages(phrase, count)
        except (OSError, ValueError, KeyError) as exc:
            if not results:
                raise
            issues.append(str(exc)[:120])
            break
        for page in rows:
            match = asset(page, args.allow_attribution)
            if match and match['kind'] == args.kind:
                results[match['id']] = match
            if len(results) >= args.limit:
                break
        if len(results) >= args.limit:
            break
    return {'query': args.query, 'kind': args.kind, 'results': list(results.values()),
            'lookup': 'Commons REST + imageinfo' if use_rest else 'Commons API', 'notes': issues}


def fetch(args):
    rows = pages(pageids=args.id, with_transcodes=args.max_height is not None)
    item = asset(rows[0], args.allow_attribution) if rows else None
    if not item:
        raise ValueError('文件不存在，或当前文件类型或许可不符合所选条件。')
    version = ''
    if args.max_height is not None:
        if item['kind'] != 'video' or args.max_height < 1:
            raise ValueError('--max-height 用于选择指定最大高度的官方视频转码。')
        variants = next(iter(rows[0].get('videoinfo', [])), {}).get('derivatives', [])
        clips = [v for v in variants if 0 < v.get('height', 0) <= args.max_height
                 and urlsplit(v['src']).path.endswith(('.webm', '.mp4', '.mov'))]
        if not clips:
            raise ValueError('该文件没有此范围的可下载转码。省略 --max-height 可取原件。')
        clip = max(clips, key=lambda v: (v['height'], v['width']))
        version = '-' + re.sub(r'[^a-zA-Z0-9.-]+', '-', clip['transcodekey'])
        item.update(original_url=item['media_url'], original_bytes=item['bytes'],
                    original_dimensions=[item['width'], item['height']], rendition=clip['transcodekey'],
                    media_url=clip['src'], width=clip['width'], height=clip['height'],
                    mime=clip['type'].split(';')[0], bytes=None)
    if urlsplit(item['media_url']).hostname != 'upload.wikimedia.org':
        raise ValueError('Commons 返回的原文件地址不在 Wikimedia 上传域。')
    folder = args.dest.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    ext = Path(urlsplit(item['media_url']).path).suffix if version else FORMATS[item['mime']]
    # Wikimedia often includes the extension in transcodekey (e.g. 480p.vp9.webm).
    stem = f"commons-{item['id']}-{item['source_sha1'][:12]}"
    target = folder / f"{stem}{version.removesuffix(ext)}{ext}"
    legacy = folder / f"{stem}{version}{ext}"
    if legacy != target and not target.exists() and legacy.is_file() and legacy.with_suffix(ext+'.source.json').is_file():
        target = legacy  # keep paths in existing edits usable, without a second download
    receipt = target.with_suffix(target.suffix + '.source.json')
    cached = None
    if receipt.is_file() and target.is_file():
        try:
            cached = json.loads(receipt.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
    if (isinstance(cached, dict) and cached.get('source_sha1') == item['source_sha1']
            and cached.get('sha256') == sha256(target)):
        item.update(path=str(target), receipt=str(receipt), sha256=cached['sha256'],
                    bytes=target.stat().st_size, retrieved_at=cached.get('retrieved_at'))
        dump(receipt, item)
        return item
    with tempfile.TemporaryDirectory(dir=folder) as staging:
        staged = Path(staging) / target.name
        source_hash = hashlib.sha1()
        with open_url(item['media_url']) as response, staged.open('wb') as stream:
            expected_bytes = response.headers.get('Content-Length')
            for block in iter(lambda: response.read(1024 * 1024), b''):
                stream.write(block)
                source_hash.update(block)
        size = staged.stat().st_size
        if size == 0 or (expected_bytes and size != int(expected_bytes)):
            raise ValueError('媒体下载不完整，请稍后重试。')
        if not version and (size != item['bytes'] or source_hash.hexdigest() != item['source_sha1']):
            raise ValueError('下载内容与 Commons 原件大小或指纹不一致，请重新选择或重试。')
        ffmpeg = shutil.which('ffmpeg') or str(Path.home() / '.local/bin/ffmpeg')
        subprocess.run([ffmpeg, '-v', 'error', '-xerror', '-i', str(staged), '-map', '0:v:0',
                        '-frames:v', '1', '-f', 'null', '-'], check=True, timeout=60)
        if version:
            ffprobe = shutil.which('ffprobe') or str(Path.home() / '.local/bin/ffprobe')
            probe = subprocess.check_output([ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                            'stream=width,height:format=duration', '-of', 'json', str(staged)], timeout=30)
            info = json.loads(probe)
            video = info['streams'][0]
            if (video['width'] != item['width'] or video['height'] != item['height'] or
                    (item['duration'] and abs(float(info['format']['duration']) - item['duration']) > 1)):
                raise ValueError('转码实测宽高或时长与 Commons 本条视频不符。')
        item.update(path=str(target), receipt=str(receipt), bytes=size, sha256=sha256(staged),
                    retrieved_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        staged_receipt = staged.with_suffix(ext + '.source.json')
        dump(staged_receipt, item)
        os.replace(staged, target)
        os.replace(staged_receipt, receipt)
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='operation', required=True)
    s = cmd.add_parser('search', help='List candidates by spoken concept and medium')
    s.add_argument('query')
    s.add_argument('--kind', choices=('image', 'video'), required=True)
    s.add_argument('--limit', type=int, choices=range(1, 21), default=6, metavar='1..20')
    f = cmd.add_parser('fetch', help='Download selected Commons page ID into the project')
    f.add_argument('id', type=int)
    f.add_argument('--dest', type=Path, required=True)
    f.add_argument('--max-height', type=int, help='Select the largest official video rendition up to this height')
    for command in (s, f):
        command.add_argument('--allow-attribution', action='store_true',
                             help='Also accept simple CC BY licences, requiring a published credit')
    args = parser.parse_args()
    try:
        result = search(args) if args.operation == 'search' else fetch(args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, URLError) as error:
        if isinstance(error, HTTPError) and error.code == 429:
            detail = f'{urlsplit(error.geturl()).netloc} 限流。请稍后重试，Retry-After={error.headers.get("Retry-After", "未给出")}'
        else:
            detail = str(error)
        print(detail, file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
