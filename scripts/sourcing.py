"""Shared sourcing decisions for the scout, director and delivery checks. Always offline."""
import hashlib
import json
import re
from urllib.parse import urlsplit

NEEDS = {'image': ['image'], 'video': ['video'], 'either': ['video', 'image'],
         'both': ['video', 'image']}
VISUAL_TASKS = ('operation', 'evidence', 'data', 'illustration')
ORIGINAL = ('record', 'capture')
WEB_REASONS = ('user', 'privacy', 'rights', 'offline')


def text(value):
    return isinstance(value, str) and bool(value.strip())


def need_for(scene):
    need = scene.get('media_need', 'video' if scene['visual_task'] == 'operation' else 'either')
    if need not in NEEDS:
        raise ValueError('media_need 应为 image / video / either / both')
    return need


def effective(board, scene):
    """An instruction at either level can narrow access. Never infer consent from a missing reason."""
    scoped = dict(scene)
    for flag in ('allow_web', 'allow_generation'):
        for owner in (board, scene):
            if type(owner.get(flag, True)) is not bool:
                raise ValueError(flag + ' 必须为布尔值')
        scoped[flag] = board.get(flag, True) and scene.get(flag, True)
    if not scoped['allow_web']:
        owner = board if board.get('allow_web') is False else scene
        if owner.get('web_reason') not in WEB_REASONS:
            raise ValueError('已停止联网。allow_web:false 须在同层注明 web_reason '
                             '（user / privacy / rights / offline）。隔离旧项目不要求关闭公开检索。')
        scoped['web_reason'] = owner['web_reason']
    if type(scene.get('demo', False)) is not bool:
        raise ValueError('demo 必须为布尔值')
    return scoped


def primary(scene):
    task = scene['visual_task']
    if task == 'evidence' or scene.get('visual_intent') == 'proof' or re.search(r'https?://', str(scene.get('source_ref', '')), re.I):
        return True
    if task in ('operation', 'data'):
        return not (scene.get('demo') is True and text(scene.get('demo_reason')))
    return False


def mode_for(scene, original=None):
    task = scene['visual_task']
    if task not in VISUAL_TASKS:
        if task not in ('viewpoint', 'pause'):
            raise ValueError('未知 visual_task: ' + str(task))
        return 'hold'
    if primary(scene):
        return 'primary'
    if task in ('data', 'operation'):
        return 'demo'
    if not scene.get('allow_web', True):
        return 'local'
    main = scene.get('visual_source')
    if original and main == original:
        return 'covered'
    # A library hit, a logo on top of an illustration or an unverified file is not coverage.
    for mat in scene.get('materials', []):
        if (main and mat.get('path') == main and mat.get('origin') in (*ORIGINAL, 'stock')
                and mat.get('via') in ('local', 'web', 'created')):
            return 'covered'
    if (main == 'diagram' and not scene.get('materials') and 'media_need' not in scene
            and scene.get('visual_intent') in ('mechanism', 'metric') and text(scene.get('medium_reason'))):
        return 'design'
    return 'manual' if manual_search(scene) and not scene.get('public_queries') else 'compare'


def original_ok(scene, original, records):
    main = scene.get('visual_source')
    if original and main == original and text(scene.get('basis')):
        return True
    return any(r['origin'] in ORIGINAL and r['path'] == main and text(r.get('basis'))
               for r in records)


def reviewed(scene):
    """A specific passage plus the editorial reason for redrawing it. Never a substitute for proof."""
    info = scene.get('source_review')
    if not isinstance(info, dict) or not all(text(info.get(k)) for k in ('locator', 'reason')):
        return False
    if info['locator'].strip() == str(scene.get('source_ref', '')).strip():
        return False
    return scene['visual_task'] == 'data' or scene.get('demo') is True


def manual_search(scene):
    pages = scene.get('reviewed_urls')
    if not isinstance(pages, list) or not pages:
        return False
    return all(text(p) and urlsplit(p).scheme in ('https', 'http') and urlsplit(p).hostname
               for p in pages)


def searched(scene, number, online):
    """Only completed, relevant lookups count. A failure, a shortlist or a query alone never does."""
    if manual_search(scene):
        return True
    terms = scene.get('public_queries', [])
    if not isinstance(terms, list) or not terms or not all(text(q) for q in terms):
        return False
    terms = {q.strip() for q in terms}
    need = need_for(scene)
    kinds = set()
    for job in online:
        if job.get('scene') != number or job.get('need') != need:
            continue
        for log in job.get('attempts', []):
            if (log.get('status') == 'ok' and log.get('query') in terms and text(log.get('via'))
                    and type(log.get('count')) is int and log['count'] >= 0):
                kinds.add(log.get('kind'))
    return set(NEEDS[need]).issubset(kinds)


def verify_scene(board, scene, number, records, online):
    mode = mode_for(scene, board.get('primary_source'))
    prefix = '第 %d 场：' % number
    if mode == 'primary':
        if not text(scene.get('source_ref')):
            raise ValueError(prefix + '缺 source_ref，先查一手资料或实录。假设算例请明确 demo 与 demo_reason')
        if original_ok(scene, board.get('primary_source'), records):
            return 'original'
        if scene['visual_task'] == 'evidence':
            raise ValueError(prefix + '举证主画面必须是有 basis 的原件或实录，链接、图库或生成图不能举证')
        if not reviewed(scene):
            raise ValueError(prefix + '先用原件或实录。确需重绘须记录 source_review.locator 和 reason，'
                             '演示操作或情境另标 demo:true')
        return 'redrawn'
    if mode in ('compare', 'manual'):
        if not searched(scene, number, online):
            raise ValueError(prefix + '缺匹配的公开检索记录。运行 scout → find，或填写实际查看的原作页 reviewed_urls')
        if not text(scene.get('medium_reason')):
            raise ValueError(prefix + '写明 medium_reason，说明看过候选后为何选用原创或图解')
        return 'searched'
    return mode


def board_hash(board):
    # Bind acceptance to the actual board without copying private text into the director plan.
    raw = json.dumps(board, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()
