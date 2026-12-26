"""Route visual gaps, search on public terms only, and verify actual files.
scout imports this module for local routing; no network until the find command.
"""
import argparse
from collections import Counter
import json
import os
import tempfile
import re
import struct
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

from sourcing import (NEEDS, VISUAL_TASKS, WEB_REASONS, board_hash, effective, mode_for,
                      need_for, verify_scene)

NO_CHROME = ('corner_label', 'header_label', 'eyebrow', 'corner_badge', 'chapter_chip',
             'top_label', 'source_badge', 'watermark_text', 'chapter_nav', 'header_tag',
             'cornerLabel', 'headerLabel', 'chapterNav', 'top_left_label', 'top_right_label',
             'corner_labels', 'header_badge', 'chapter_badge', 'material_badge')


def clear_frame(obj):
    """Labels in the production log are metadata, never overlays."""
    for k in NO_CHROME:
        check(not obj.get(k), '去掉抬头小标签：' + k)
    for layer in obj.get('overlays', []) or []:
        if isinstance(layer, dict):
            check(layer.get('type') not in NO_CHROME and layer.get('kind') not in NO_CHROME,
                  '去掉角标图层')
            clear_frame(layer)


CREATE = {'image': 'image_gen', 'video': 'video_model_if_authorized → remotion_mp4'}
ORIGIN = {'capture': '实拍或实录', 'record': '原始资料', 'stock': '通用素材',
          'ai-image': 'AI 生成图', 'ai-video': 'AI 生成视频', 'motion': '原创动画',
          'unknown': '原始来源未确定'}
VIA = {'local': '项目或本地库', 'web': '网上取得', 'created': '本次制作'}


def check(test, msg):
    if not test:
        raise ValueError(msg)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


@lru_cache(maxsize=256)
def signal(file):
    """Conservative indicator only, not a signature verifier. No remote lookups."""
    p = Path(file)
    if not file or not p.is_file():
        return 'unavailable'
    try:
        with p.open('rb') as f:
            if f.read(8) == b'\x89PNG\r\n\x1a\n':
                for _ in range(1024):
                    header = f.read(8)
                    if len(header) != 8:
                        break
                    size, name = struct.unpack('>I4s', header)
                    if name == b'caBX' and size <= 8 * 1024 * 1024:
                        data = f.read(size)
                        if any(k in data for k in (b'trainedAlgorithmicMedia',
                                                   b'compositeWithTrainedAlgorithmicMedia')):
                            return 'ai-indicated'
                    else:
                        f.seek(size, 1)
                    if name == b'IEND':
                        break
                    f.seek(4, 1)
            else:
                f.seek(0)
                data = f.read(1024 * 1024)
                if b'c2pa.actions' in data and (b'trainedAlgorithmicMedia' in data or
                                                b'compositeWithTrainedAlgorithmicMedia' in data):
                    return 'ai-indicated'
    except OSError:
        return 'unavailable'
    return 'unknown'  # No marker is never evidence of a real capture.


def assess(candidate, item, root, scene):
    path = item.get('absolute_path') or item.get('media_path')
    if not path and root:
        path = str(Path(root) / item['path'])
    if not path and Path(item['path']).is_absolute():
        path = item['path']
    origin = signal(path or '')
    if item.get('origin') in ('ai-image', 'ai-video') or item.get('ai_generated') is True:
        origin = 'ai-indicated'
    issues = []
    if not path or not Path(path).is_file() or origin == 'unavailable':
        issues.append('文件未定位')
    if candidate.get('kind') not in NEEDS[need_for(scene)]:
        issues.append('媒介不符')
    if len(candidate['hits']) < len(set(re.findall(r'[^\s,，、;；]+', candidate['query'].casefold()))):
        issues.append('部分词命中')
    candidate.update(via=item.get('source') or '本地索引', origin=origin,
                     fit=issues or ['需看原件和核实出处'])
    return candidate


def route(scene, number, shortlist, board=None):
    board = board or {}
    scene = effective(board, scene)
    task, need = scene['visual_task'], need_for(scene)
    mode = mode_for(scene, board.get('primary_source'))
    base = dict(scene=number, at=scene.get('out_in'), task=task, candidates=shortlist,
                missing_query=not any(s.strip() for s in scene.get('queries', [])))
    job = dict(need=need, mode=mode, web_kinds=[], public_queries=[], if_missing={},
               allow_web=scene['allow_web'], corner_labels=False)
    clear_frame(scene)
    if not job['allow_web']:
        job['web_reason'] = scene['web_reason']
    if mode == 'primary':
        step = ('查发布机构原文、原始表格或真实界面，核对版本、出处及使用范围，截取关键内容或实录结果'
                if job['allow_web'] else '只查获准的本地原件或实录，缺证据指出具体缺项')
    elif mode == 'compare':
        terms = scene.get('public_queries', [])
        check(isinstance(terms, list) and len(terms) <= 3 and all(isinstance(t, str) for t in terms),
              'public_queries 只能是一到三组脱敏的公开词')
        check(not any(q.strip() and q.strip() == str(scene.get('spoken_text') or '').strip() for q in terms),
              '不能把原句填进 public_queries，提炼公开主体和动作词')
        job['web_kinds'] = NEEDS[need]
        job['public_queries'] = list(dict.fromkeys(q.strip() for q in terms if q.strip()))
        step = ('先提炼脱敏 public_queries，再' if not job['public_queries'] else '') + (
            '执行 find，查看原件、动作和授权，再与本地实拍、图解比较')
    else:
        step = {'manual': '复核已查原作页和选择依据', 'local': '按限制只在本机选材', 'demo': '假设或教学算例，保留演示范围',
                'design': '用图形解释数量或机制', 'covered': '复查已选原件、动作和授权',
                'hold': '保留真人或留白'}[mode]
    if mode in ('compare', 'local', 'demo') and scene['allow_generation']:
        actions = CREATE if job['allow_web'] else {'image': 'local_illustration', 'video': 'remotion_mp4'}
        job['if_missing'] = {k: actions[k] for k in NEEDS[need]}
        if scene.get('create_now') is True and mode != 'compare':
            job['create_now'] = job['if_missing'].copy()
    return dict(base, next_step=step, production=job)


def public_term(query):
    # Only the editor can assess confidentiality. Reject obvious leaks even in this opt-in field.
    check(isinstance(query, str) and 1 <= len(query.strip()) <= 80 and
          not re.search(r'[@/\\:=\x00-\x1f]|[0-9]{6,}|https?://|www\.', query, flags=re.I),
          'public_queries 存在路径、长数字、网址或异常字符；改用通用主体和动作短语')
    return query.strip()


def relevance(item, query):
    terms = re.findall(r'[a-z0-9]+|[\u3400-\u9fff]+', query.casefold())
    title = item['title'].casefold()
    caption = title + ' ' + item.get('description', '').casefold()
    hits = [t for t in terms if t in caption]
    score = (len(hits)/max(len(terms),1), sum(t in title for t in hits),
             min(item.get('width') or 0,item.get('height') or 0)>=720)
    return score, hits


def find(rows, limit, allow_by, only):
    import web_visuals
    import archive_visuals
    jobs, cache, rate_limited = [], {}, set()
    # Validate all jobs before the first request. Never fall back to local queries / transcript.
    work = [r for r in rows if r['task'] in VISUAL_TASKS and (not only or r['scene'] in only)]
    if only:
        check(set(only).issubset({r['scene'] for r in work}), '只能指定实际需要补镜的场次')
    statuses = {'manual': 'reviewed-pages', 'primary': 'primary-required', 'demo': 'demo', 'local': 'local-only',
                'design': 'design', 'covered': 'check-original'}
    for row in work:
        cfg = row['production']
        check(cfg['mode'] in (*statuses, 'compare') and type(cfg.get('allow_web')) is bool,
              '请用当前版本的 scout 重新分流')
        if not cfg['allow_web']:
            check(cfg.get('web_reason') in WEB_REASONS, '禁网原因缺失，重新 scout')
        if cfg['mode'] == 'compare':
            check(cfg['allow_web'] and cfg['web_kinds'] == NEEDS[cfg['need']], '公开检索范围冲突，重新 scout')
            terms = cfg['public_queries']
            check(isinstance(terms, list) and 1 <= len(terms) <= 3,
                  '第 %s 场缺脱敏 public_queries，先补词重跑' % row['scene'])
            for q in terms:
                public_term(q)
        else:
            check(not cfg['web_kinds'] and not cfg['public_queries'], '非图库场次不得携带外发词')
    for row in work:
        cfg = row['production']
        job = {'scene': row['scene'], 'need': cfg['need'], 'attempts': [], 'candidates': {},
               'make_if_rejected': cfg['if_missing'], 'status': 'review'}
        if cfg['mode'] != 'compare':
            job.update(status=statuses[cfg['mode']], next_step=row['next_step'],
                       allow_web=cfg['allow_web'], make_now=cfg.get('create_now', {}))
            jobs.append(job)
            continue
        for kind in cfg['web_kinds']:
            candidates = {}
            for service in ([web_visuals, archive_visuals] if kind == 'video' else [web_visuals]):
                for q in cfg['public_queries']:
                    provider = service.__name__
                    key = (provider, kind, q)
                    if key not in cache and provider not in rate_limited:
                        try:
                            args = argparse.Namespace(query=q, kind=kind, limit=limit,
                                                      allow_attribution=allow_by)
                            result = service.search(args)
                            location = result.get('lookup', provider)
                            cache[key] = (result['results'], location, 'ok', result.get('notes', []))
                        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
                            if isinstance(e, HTTPError) and e.code == 429:
                                rate_limited.add(provider)
                            cache[key] = ([], provider, 'error', [type(e).__name__ + ': ' + str(e)[:160]])
                    hits, log, status, notes = cache.get(key, ([], provider, 'skipped', ['限流，停止访问该平台']))
                    job['attempts'].append(dict(kind=kind, query=q, via=log, status=status,
                                                count=len(hits), notes=notes))
                    for item in hits:
                        identity = item.get('source_sha1') or item['source_url']
                        score, matched = relevance(item,q)
                        if not matched:  # avoid false positives from unrelated page text
                            continue
                        if identity not in candidates or candidates[identity][0] < score:
                            candidates[identity] = (score, dict(item, matched=matched, query=q))
                if candidates:
                    break
            best = sorted(candidates.values(), key=lambda pair:pair[0], reverse=True)
            job['candidates'][kind] = [item for _,item in best[:limit]]
        misses = [k for k in NEEDS[cfg['need']] if not job['candidates'].get(k)]
        if cfg['need'] == 'either' and any(job['candidates'].values()):
            misses = []
        job['make_now'] = {k: cfg['if_missing'][k] for k in misses if k in cfg['if_missing']}
        failed = set(misses) - {a['kind'] for a in job['attempts'] if a['status'] == 'ok'}
        if failed:
            job.update(status='retry', make_now={}, next_step='访问失败，换源或重试。不能当作检索无结果')
        elif misses:
            if cfg['need']=='either':
                job['choose_one'] = True
            job['status'] = 'produce' if job['make_now'] else 'return-to-presenter'
        jobs.append(job)
    return jobs


def save_results(dest, jobs, only):
    # Do not truncate a prior batch when validation fails or a lookup is interrupted.
    from asset_index import dump
    check(not dest.is_symlink() and dest.suffix == '.json', '检索记录必须是 JSON 文件，不能是链接')
    prior = read(dest) if dest.exists() and dest.stat().st_size else []
    check(isinstance(prior, list) and all(isinstance(r, dict) and 'scene' in r and 'attempts' in r for r in prior),
          '输出位置已有其他内容，请用本项目的检索结果路径')
    merged = {r['scene']: r for r in prior} if only else {}
    merged.update({r['scene']: r for r in jobs})
    dump(dest, [merged[n] for n in sorted(merged)])
    return dict(scenes=len(jobs), status=dict(Counter(r['status'] for r in jobs)))


@lru_cache(maxsize=128)
def inspect(file):
    from asset_index import kind, probe, sha256
    medium = kind(file)
    check(medium in ('image', 'video'), '只接受图片或视频：' + file.name)
    if medium == 'video' and file.suffix.lower() in ('.webm', '.mkv'):
        from directing import probe as track_probe
        video = track_probe(file)
        check(video['video'] and video['video_s'] > 0, '没有可定时的视频流：' + file.name)
        info = dict(size=[video['width'], video['height']], duration=video['video_s'])
    else:
        info = probe(file)
    if medium == 'image':
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(file),
                        '-frames:v', '1', '-f', 'null', '-'], timeout=45, check=True)
    return dict(kind=medium, sha256=sha256(file), size=info['size'], duration=info.get('duration'))


def check_motion(file, start, length, generated):
    data = subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-ss',
            str(start),'-i',str(file),'-t',str(length),'-map','0:v:0','-vf',
            'fps=6,scale=64:36,format=gray','-f','rawvideo','-'], timeout=180)
    frames = [data[i:i+2304] for i in range(0, len(data), 2304)]
    check(len(frames) >= int(length*6)-1, '片段未完整解码：' + file.name)
    if generated and length >= 0.6:
        check(len(frames)>1 and any(sum(abs(a-b) for a,b in zip(frames[0],f)) > 2304
                                     for f in frames[1:]), '视频接近静帧，请重做对象运动：' + file.name)


def visual_record(root, scene, n, mat):
    via, origin, name = mat['via'], mat['origin'], mat['path']
    check(via in VIA and origin in ORIGIN, '未知来源分类：' + name)
    check(name and not Path(name).is_absolute(), '使用项目内相对路径')
    file = (root/name).resolve()
    check(root in file.parents and file.is_file(), '素材缺失或不在项目中：' + name)
    info = inspect(file)
    if 'sha256' in mat:
        check(mat['sha256'] == info['sha256'], '登记的素材指纹与原件不符：' + name)
    sign = signal(str(file))
    ai = origin in ('ai-image','ai-video')
    synthetic = ai or origin == 'motion'
    check(sign != 'ai-indicated' or ai, '文件含生成标识，不能登记为实拍或普通素材：' + name)
    if via == 'created':
        check(synthetic or origin == 'capture', '本次制作需注明实录、生成或动画：'+name)
    if synthetic:
        check(info['kind'] == ('image' if origin == 'ai-image' else 'video'), '生成类型与文件不匹配：'+name)
    clear_frame(mat)
    check(not mat.get('label'), '素材说明请写到工程的 production_note，移除画面小标：'+name)
    label = mat.get('production_note','').strip()
    source = mat.get('source','').strip()
    receipt = {}
    if origin == 'motion' and via == 'created':
        side = file.with_suffix(file.suffix+'.source.json')
        if side.is_file():
            check(root in side.resolve().parents and read(side)['sha256']==info['sha256'],
                  '渲染文件与制作记录不一致：'+name)
    if via == 'web':
        side = file.with_suffix(file.suffix+'.source.json')
        check(side.is_file() and root in side.resolve().parents, '缺少同名 .source.json：' + name)
        receipt = read(side)
        check(info['sha256']==receipt.get('sha256'), '来源凭证与原件指纹不符：' + name)
        link = receipt.get('source_url','')
        check(urlsplit(link).scheme in ('http','https') and urlsplit(link).hostname and
              receipt.get('license') and (receipt.get('artist') or receipt.get('attribution')),
              '网络素材缺少发布页、许可或署名：'+name)
        check(receipt['license'] in ('CC0', 'Public domain') or
              (receipt.get('license_url') and mat.get('rights_note')),
              '需补许可依据、署名位置与改动说明：' + name)
        source = link
    check(bool(source), '缺少来源、工具或创作说明：'+name)
    if origin in ('capture','record'):
        check(mat.get('basis','').strip(), '缺少可追溯原始依据，不能标实录：'+name)
    a,b = float(mat.get('at',scene['out_in'])),float(mat.get('end',scene['out_out']))
    check(float(scene['out_in']) <= a < b <= float(scene['out_out']), '剪入范围超出场次：' + name)
    offset = None
    if info['kind']=='video':
        offset = float(mat.get('clip_in',0))
        check(offset>=0 and b-a+offset <= info['duration']+0.05, '视频不足以覆盖剪入范围：'+name)
        check_motion(file,offset,b-a,synthetic)
    return dict(scene=n, at=a, end=b, clip_in=offset, path=name, via=via, origin=origin,
                source=source, label=label, signal=sign, basis=mat.get('basis',''),
                license=receipt.get('license',''), artist=receipt.get('attribution') or receipt.get('artist',''),
                rights_note=mat.get('rights_note',''), license_url=receipt.get('license_url',''), **info)


def verify(board, out=None, root=None, plan=None):
    from asset_index import dump, write_text
    obj = read(board)
    root = (Path(root) if root else board.parent).resolve()
    check(isinstance(obj, dict) and isinstance(obj.get('scenes'), list) and obj['scenes'],
          '需含非空 scenes 数组的分镜对象')
    if plan is not None:
        check(board_hash(obj) == plan.get('boardHash') and len(plan['scenes']) == len(obj['scenes']),
              '分镜已变化，请以本版重新 plan 和复审')
    effective(obj, {})
    inspect.cache_clear()
    signal.cache_clear()
    rows, modes, online = [], Counter(), []
    lookup = root/'checks/online.json'
    if lookup.is_file():
        check(root in lookup.resolve().parents, '检索记录不能引用工程外文件')
        online = read(lookup)
        check(isinstance(online, list), 'checks/online.json 应是 find 的输出')
    clear_frame(obj)
    original = obj.get('primary_source')
    if original:
        raw = (root/original).resolve()
        check(not Path(original).is_absolute() and root in raw.parents and raw.is_file(), '主轨原片不在项目内')
        from asset_index import kind, probe
        check(kind(raw)=='video', '主轨应指向口播视频，不接受图片冒充原片')
        probe(raw)
    for n, scene in enumerate(obj['scenes'],1):
        scene = effective(obj, scene)
        task = scene['visual_task']
        if 'out_in' not in scene or 'out_out' not in scene:
            from directing import frames_of, number
            fps = number(obj['fps'])
            check(1 <= fps <= 120, '分镜帧率异常')
            a, b = frames_of(scene, fps)
            scene.update(out_in=a/fps, out_out=b/fps)
        check(0 <= float(scene['out_in']) < float(scene['out_out']), '第 %d 场时间范围无效' % n)
        clear_frame(scene)
        check(task in (*VISUAL_TASKS, 'viewpoint','pause'), '未知场次种类')
        mats = scene.get('materials',[])
        main = scene.get('visual_source')
        check(main and (main=='diagram' or main==obj.get('primary_source') or
                        any(m['path']==main for m in mats)), '第 %d 场主画面未登记' % n)
        records = [visual_record(root,scene,n,m) for m in mats]
        point = plan['scenes'][n-1] if plan else {}
        if point.get('insert'):
            pick = point['decision']['ranked'][0]
            check(any(r['path'] == 'public/' + point['insert'] and r['sha256'] == pick['sha256']
                      for r in records), '第 %d 场实际导入的补镜未登记或文件已变化' % n)
        if task in VISUAL_TASKS and 'media_need' in scene:
            need=need_for(scene)
            if need!='either':
                present = {r['kind'] for r in records}
                if original and main == original:
                    present.add('video')
                check(set(NEEDS[need]).issubset(present),
                      '第 %d 场缺所需类型 %s，不能用静图冒充视频' % (n, need))
        for record in records:
            if not scene['allow_generation']:
                check(record['origin'] not in ('ai-image','ai-video','motion'), '此场禁用生成素材')
            if not scene['allow_web']:
                check(record['via']!='web', '此场禁用网络取材')
        modes[verify_scene(obj, scene, n, records, online)] += 1
        rows.extend(records)
    summary = {'scenes': len(obj['scenes']), 'records': len(rows), 'sourcing': dict(modes),
               'unique_files': {via: len({r['sha256'] for r in rows if r['via'] == via}) for via in VIA}}
    if out is None:
        return summary
    lines = ['# 补充画面来源','', '时间按成片秒数。只列辅助文件，不含原片主轨和工程内直接绘制的图形。','']
    for r in rows:
        lines += ['## %.2f–%.2f 秒 ｜ %s · %s' % (r['at'],r['end'],VIA[r['via']],ORIGIN[r['origin']]),
                  '', '- 项目文件：'+r['path'],'- 来源：'+r['source']]
        if r['clip_in'] is not None:
            lines += ['- 取用原素材：%.2f–%.2f 秒' % (r['clip_in'],r['clip_in']+r['end']-r['at'])]
        for key,title in [('basis','依据'),('artist','作者'),('license','许可'),('license_url','许可页'),
                          ('rights_note','使用与署名'),('label','工程备注')]:
            if r[key]:
                lines.append('- '+title+'：'+r[key])
        lines += ['- SHA-256：'+r['sha256'],'']
    dump(out/'素材来源.json', rows)
    write_text(out/'素材来源.md', '\n'.join(lines)+'\n')
    return dict(summary, report=str((out/'素材来源.md').resolve()))


def render(project, entry, composition, dest):
    from asset_index import dump, sha256
    project, entry, dest = project.resolve(), (project/entry).resolve(), (project/dest).resolve()
    check(project in entry.parents and entry.is_file(), '需要本工程内的 Remotion 入口')
    check(project in dest.parents and dest.suffix=='.mp4' and not dest.exists(),
          '输出必须是项目内尚不存在的 .mp4')
    check(re.fullmatch(r'[A-Za-z0-9-]+',composition), '无效的合成名称')
    binary = project/'node_modules/.bin/remotion'
    check(binary.is_file(), '先按工程锁文件安装本地 Remotion')
    dest.parent.mkdir(parents=True,exist_ok=True)
    side = dest.with_suffix('.mp4.source.json')
    check(not side.exists(), '此处已有来源记录，换一个名称')
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder)/'insert.mp4'
        subprocess.run([str(binary),'render',str(entry.relative_to(project)),composition,str(tmp),
                        '--codec=h264','--crf=17','--pixel-format=yuv420p','--muted',
                        '--concurrency=2','--log=error'],cwd=project,check=True,stdout=sys.stderr)
        info = inspect(tmp)
        check_motion(tmp,0,info['duration'],True)
        row = dict(path=str(dest.relative_to(project)),via='created',origin='motion',
                   source='Remotion · '+str(entry.relative_to(project))+' · '+composition,
                   entry_sha256=sha256(entry), **info)
        check(not dest.exists() and not side.exists(), '输出在渲染期间发生变化')
        os.replace(tmp,dest)
        dump(side,row)
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest='mode',required=True)
    p=cmds.add_parser('find',help='实际查询素材，不把口播或库内检索词发往网络')
    p.add_argument('scout',type=Path)
    p.add_argument('--out',type=Path,help='写检索结果，配合 --only 只更新指定场次')
    p.add_argument('--only',nargs='+',type=int,help='仅补这些场次序号（1 起算）')
    p.add_argument('--limit',type=int,choices=range(1,11),default=4)
    p.add_argument('--allow-attribution',action='store_true')
    p=cmds.add_parser('render',help='从本片原创 Remotion 场景输出静音补镜及来源记录')
    p.add_argument('project',type=Path)
    p.add_argument('entry',type=Path)
    p.add_argument('composition')
    p.add_argument('dest',type=Path)
    p=cmds.add_parser('verify',help='检查项目内素材，输出可读的来源清单')
    p.add_argument('board',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--root',type=Path,help='素材与 checks 所在目录，默认分镜所在目录')
    p=cmds.add_parser('check',help='离线检查取材与项目原件，不写文件')
    p.add_argument('board',type=Path)
    p.add_argument('--root',type=Path,help='素材与 checks 所在目录，默认分镜所在目录')
    args=parser.parse_args()
    try:
        if args.mode=='find':
            if args.out:
                check(args.out.resolve()!=args.scout.resolve(), '检索结果和 scout 输入不能同名')
            result=find(read(args.scout),args.limit,args.allow_attribution,args.only)
            if args.out:
                result=save_results(args.out,result,args.only)
        elif args.mode=='render':
            result=render(args.project,args.entry,args.composition,args.dest)
        else:
            result=verify(args.board,getattr(args,'out',None),args.root)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, ImportError, subprocess.SubprocessError) as exc:
        parser.exit(1, '取材：'+str(exc)+'\n')


if __name__=='__main__':
    main()
