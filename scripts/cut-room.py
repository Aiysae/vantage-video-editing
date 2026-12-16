"""Shortlist real footage and audition explicit, frame-anchored sound choices.
scout and sounds: standard library. mix: numpy + ffmpeg. No network or library writes.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys

SR = 48000

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)

def sec(value):
    return round(float(value) * SR)

def require(condition, message):
    if not condition:
        raise ValueError(message)

def scout(board, index):
    from visuals import assess, need_for, route
    doc = read(board)
    library = read(index) if str(index) != '-' else {'items': []}
    scenes, items = doc['scenes'], library['items']
    results = []
    for number, scene in enumerate(scenes, 1):
        scene = dict(scene)
        for gate in ('allow_web', 'allow_generation'):
            if doc.get(gate, True) is not True:
                scene[gate] = False
        task = scene['visual_task']
        queries = scene.get('queries', [])
        if task in ('pause', 'viewpoint'):
            continue
        require(isinstance(queries, list) and all(isinstance(q, str) for q in queries), 'queries 应为字符串列表')
        need = need_for(scene)
        best = {}
        for q in queries:
            terms = set(re.findall(r'[^\s,，、;；]+', q.casefold()))
            if not terms:
                continue
            for item in items:
                identity = item.get('sha256') or item.get('id') or item['path']
                meta = ' '.join(str(item.get(k,'')) for k in
                                ('title','description','tags','uses','capture_type','original_name')).casefold()
                if not item.get('analyzed'):
                    meta += ' ' + item['path'].casefold()
                for seg in item.get('segments') or [{}]:
                    detail = seg.get('description','').casefold()
                    hits = sorted(t for t in terms if t in meta or t in detail)
                    if not hits:
                        continue
                    rank = (need in ('both', 'either') or item.get('kind') == need,
                            len(hits)/len(terms), sum(t in detail for t in hits),
                            len(hits), bool(item.get('analyzed')))
                    if identity not in best or rank > best[identity][0]:
                        best[identity] = (rank, dict(path=item['path'], id=item.get('id'),
                            kind=item.get('kind'), query=q, hits=hits, segment=seg,
                            reviewed_card=bool(item.get('analyzed'))), item)
        ranked = sorted(best.values(), key=lambda pair: pair[0], reverse=True)
        if need in ('both', 'either'):
            # Preserve at least one hit of each requested kind, even in still-heavy libraries.
            first = [next((r for r in ranked if r[1]['kind'] == k), None) for k in ('video','image')]
            front = sorted((r for r in first if r), key=lambda r:r[0], reverse=True)
            ranked = front + [r for r in ranked if r not in front]
        shortlist = [assess(v, item, library.get('root'), scene) for _, v, item in ranked[:5]]
        results.append(route(scene, number, shortlist))
    print(dump(results))

def sounds(request, timeline):
    """Read one user-selected existing project. Return references, never copy assets."""
    data = read(timeline)
    assets = data.get("assets", {})
    require(isinstance(assets,dict), "需要按文件名索引的 assets")
    result = []
    for query in read(request)['requests']:
        terms = {t.casefold() for t in query['terms'] if t.strip()}
        require(terms, "缺少动作与材质词")
        hits = {}
        for event in data.get('events',[]):
            key = event.get('source')
            meta = assets.get(key)
            if not meta or not meta.get('file') or event.get('kind')=='synthesis':
                continue
            label = ' '.join([str(meta.get('title','')),key,str(event.get('action',''))]).casefold()
            words = sorted(t for t in terms if t in label)
            if not words:
                continue
            asset = timeline.resolve().parent.parent/meta['file']
            if not asset.is_file() or not meta.get('sha256') or not meta.get('license'):
                continue
            ident = meta['sha256']
            if ident in hits and len(words)<=len(hits[ident]['hits']):
                continue
            if digest(asset)!=ident:
                continue
            hits[ident] = dict(file=str(asset),hits=words,title=meta.get('title'),action=event.get('action'),
                               prior_trim=[event.get(k) for k in ('src_in','src_anchor','src_out')],
                               page=meta.get('page'),author=meta.get('author'),license=meta['license'],sha256=ident)
        result.append(dict(id=query['id'],candidates=sorted(hits.values(),key=lambda x:-len(x['hits']))[:5]))
    print(dump(result))

def decode(path, duration=None):
    cmd = ['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path)]
    if duration is not None:
        cmd += ['-t',str(duration)]
    data = subprocess.run(cmd+['-map','0:a:0','-ac','2','-ar',str(SR),'-f','f32le','-'],
                          stdout=subprocess.PIPE, check=True).stdout
    audio = np.frombuffer(data,np.float32).reshape(-1,2)
    require(len(audio)>0 and np.isfinite(audio).all(), f'空音轨或非有限值: {path}')
    return audio

def write(path, audio):
    subprocess.run(['ffmpeg','-v','error','-n','-f','f32le','-ar',str(SR),'-ac','2',
                    '-i','-','-c:a','pcm_s24le',str(path)],input=audio.tobytes(),check=True)

def db(x):
    return 20 * math.log10(max(1e-9, float(np.sqrt(np.mean(x*x)))))

def gain(d):
    return 10**(d/20)

def automate(track, points):
    if not points:
        return
    times = [sec(p[0]) for p in points]
    require(0 <= times[0] and times[-1] <= len(track) and
            all(b>a for a,b in zip(times,times[1:])), '包络必须在片内严格递增')
    levels = [gain(float(p[1])) for p in points]
    for i in range(0,len(track),SR):
        part = track[i:i+SR]
        part *= np.interp(np.arange(i,i+len(part)),times,levels)[:,None]

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):
            h.update(chunk)
    return h.hexdigest()

def mix(plan, out):
    cfg = read(plan)
    fps = float(cfg['fps'])
    frames = int(cfg['frames'])
    require(fps>0 and frames>0,'无效帧率或帧数')
    n = sec(frames/fps)
    voice = decode(plan.parent/cfg['vo'], frames/fps if cfg.get('preview') else (frames+2)/fps)
    require(abs(len(voice)-n)<=math.ceil(SR/fps), 'VO 与画面长度差超过一帧')
    voice = np.pad(voice[:n],((0,max(0,n-len(voice))),(0,0)))
    hop = SR//10
    windows = [(i,min(i+hop*2,n)) for i in range(0,n,hop)]
    levels = [db(voice[a:b]) for a,b in windows]
    require(max(levels)>-75, '无有效口播')
    voiced = [(a,b,v) for (a,b),v in zip(windows,levels) if v>max(levels)-25]
    ref = float(np.median([v for a,b,v in voiced]))
    report = dict(samples=n, voice_ref_dbfs=round(ref,2), events=[], reductions={}, alerts=[])
    buses = {'bgm':np.zeros_like(voice),'sfx':np.zeros_like(voice)}
    hashes = {}
    for role,bus in buses.items():
        for event in cfg.get(role,[]):
            path = plan.parent/event['file']
            if path not in hashes:
                hashes[path] = digest(path)
            start, end = sec(event['in']), sec(event['out'])
            anchor = sec(event['anchor'])
            require(isinstance(event['frame'],int), '落点用整数帧')
            target = sec(event['frame']/fps)
            require(0<=start<=anchor<end and 0<=target<n, f'锚点越界: {event}')
            source = decode(path,end/SR)
            require(end<=len(source)+48, f'源文件过短: {path}')
            pos = target-(anchor-start)
            left,right = max(0,pos), min(n,pos+min(end,len(source))-start)
            x = source[start+left-pos:start+right-pos].copy()
            require(left<=target<right and len(x)>1, '裁切后锚点不可用')
            peak = float(np.abs(x).max())
            require(peak>1e-7, f'静音素材: {path}')
            active = x[np.max(np.abs(x),axis=1)>peak*0.04]
            delta = ref + float(event['rel']) - db(active)
            x *= gain(delta)
            for key,tail in [('fade_in',False),('fade_out',True)]:
                size = min(len(x),sec(event.get(key,0.002 if not tail else 0.03)))
                require(size>=0,'淡入淡出时长为负')
                if size:
                    ramp = np.linspace(0,1,size,dtype=np.float32)[:,None]
                    if tail:
                        x[-size:] *= ramp[::-1]
                    else:
                        x[:size] *= ramp
            require(np.isfinite(x).all() and np.any(x), '片段淡化后无有效声音')
            bus[left:right] += x
            report['events'].append(dict(event,role=role,sha256=hashes[path],gain_db=round(delta,3),
                                         start_sample=left,anchor_sample=target,end_sample=right))
        automate(bus,cfg.get(role+'_db',[]))
        # Limit overlapping layers locally; never turn down a whole film for one hit.
        limit = float(cfg.get(role+'_limit',-15 if role=='bgm' else -12))
        curve = np.zeros(len(windows)+1)
        for a,b,v in voiced:
            cut = min(0,v+limit-db(bus[a:b]))
            i = a//hop
            curve[max(0,i-1):i+3] = np.minimum(curve[max(0,i-1):i+3],cut)
        for i in range(1,len(curve)):
            curve[i] = min(curve[i],curve[i-1]+2)
        automate(bus,[(min(i*hop,n)/SR,d) for i,d in enumerate(curve)])
        report['reductions'][role] = dict(max_db=round(-float(curve.min()),2),
                                         at_s=round(int(curve.argmin())*hop/SR,3))
    bed = buses['sfx']+buses['bgm']
    for a,b,v in voiced:
        gap = v-db(bed[a:b])
        if gap<10:
            report['alerts'].append(dict(t=a/SR,margin_db=round(gap,2)))
    combined = voice+bed
    peak = max(float(np.abs(x).max()) for x in [combined,voice,*buses.values()])
    require(math.isfinite(peak), '增益越界')
    trim = min(1,0.94/peak)
    report['common_trim_db'] = round(20*math.log10(trim),3)
    out.mkdir(parents=True,exist_ok=False)
    for name,x in dict(buses,vo=voice,mix=combined).items():
        write(out/(name+'.wav'),x*trim)
    (out/'mix-report.json').write_text(dump(report)+'\n',encoding='utf-8')
    print(dump({k:v for k,v in report.items() if k!='events' and k!='alerts'}))
    print('review windows:',len(report['alerts']))

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('scout','sounds','mix'))
    parser.add_argument('input',type=Path)
    parser.add_argument('index_or_output',type=Path)
    args = parser.parse_args()
    try:
        if args.mode=='scout':
            scout(args.input,args.index_or_output)
        elif args.mode=='sounds':
            sounds(args.input,args.index_or_output)
        else:
            import numpy as np
            mix(args.input,args.index_or_output)
    except (ValueError,KeyError,OSError,TypeError,ImportError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
