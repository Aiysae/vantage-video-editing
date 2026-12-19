"""Editorial medium selection, distinct from the sound clock. No uploads or asset acquisition."""
import math
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit
from directing import check, integer, number, local, probe, read, fingerprint

REAL = {"source", "record", "stock", "capture"}
ART = {"diagram", "motion"}
BRIEFS = {
    "elapsed": "先遮住数字看时间是否真的在走。对比同机位状态变化、连续动作与图解；需要准确时长时只加一组刻度，最后一拍留给结果。",
    "process": "先看实拍里动作如何开始、完成并造成结果；仅在关键关系看不清时补最少的标示。",
    "metric": "同一标尺对比前后读数。实物能直接承载数值时也可用，不为真实感硬插空镜。",
    "mechanism": "优先让物件或图解演出因果，实拍能直接展示内部过程时例外。",
    "performance": "保留本人表情、动作或停顿，避免用无关补镜盖住判断。",
    "proof": "先核对一手证据或操作与结果。氛围素材和演绎不得冒充证据。",
    "open": "比较实拍、图形与两者结合。看哪种最容易复述本句，再与前后镜头连看。"
}
PASSAGE = re.compile(
    r"(?:[零〇一二两三四五六七八九十百千万半几数\d.]+(?:个)?(?:星期|季度|月|小时|天|周|年|分钟|秒钟|秒)(?:之|以|过)?后"
    r"|(?:过了|过去了|又过|一晃|转眼|等了|时隔|隔了|再过)[零〇一二两三四五六七八九十百千万半几数\d.]+个?(?:星期|季度|月|小时|天|周|年|分钟|秒)"
    r"|一夜之间|日复一日|天亮了|天黑了|入夜|从(?:早上|清晨|白天|傍晚).{0,6}到(?:晚上|夜里|黄昏|天黑|深夜)"
    r"|\b(?:days?|weeks?|months?|hours?|years?)\s+later\b)",re.I)
QUANT = re.compile(r"\d+(?:\.\d+)?\s*[%％]|百分点|倍数|同比|环比|占比|提升了|降低了|增长率|下降了|从.{1,10}(?:降|增|涨|减)到")
MECHANISM = re.compile(r"运作原理|工作原理|内部机制|为什么会|如何运作|怎么实现|底层逻辑|数据流向")
ACTION = re.compile(r"排队|打包发货|装箱|装卸|拣货|流水线|进出车间|敲键盘|手工录入|来回搬|不断扩建|生产线|装配|重复操作|翻找|等车")


def time_text(text):
    return re.sub(r"(?<=[0-9一二两三四五六七八九十个])\s+(?=个|月|周|日|年|小时|天|星期|分钟|秒)","",text)


def intention(text,task,explicit=None,live=False):
    """Hints, not a mandate to switch shots. The evidence gates never depend on this hint."""
    check(explicit is None or isinstance(explicit,str) and explicit in BRIEFS,"未知 visual_intent")
    if task in ("evidence","operation"):return "proof"
    if live or task=="pause":return "performance"
    if explicit is not None:return explicit
    if task=="viewpoint":return "performance"
    if PASSAGE.search(time_text(text)):return "elapsed"
    if QUANT.search(text):return "metric"
    if MECHANISM.search(text):return "mechanism"
    if ACTION.search(text):return "process"
    return "metric" if task=="data" else "open"


# Only compare an unambiguous count. Never derive months from screen time or invent rounds.
COUNT = re.compile(r"(?<![.\d零〇一二两三四五六七八九十百千万半几数])"
                   r"(\d{1,3}|[一二两三四五六七八九]?十[一二三四五六七八九]?|[一二两三四五六七八九])"
                   r"个?(星期|季度|月|小时|天|周|年|分钟|秒钟|秒)")
UNITS = {"星期":"周","秒钟":"秒","个月":"月","个季度":"季度","个星期":"周","个小时":"小时"}


def check_duration(text,meter):
    # Multiple quantities, approximations and converted units need editorial review, not a guess.
    counts=COUNT.findall(text)
    if len(counts)!=1:return
    value,unit=counts[0]
    if value.isdecimal():n=int(value)
    else:
        head,ten,tail=value.replace("两","二").partition("十")
        digit="零一二三四五六七八九".index
        n=(digit(head or "一")*10+digit(tail or "零")) if ten else digit(head)
    check(UNITS.get(unit,unit)==UNITS.get(meter["unit"],meter["unit"]),"刻度单位与口播时长不符")
    check(meter["values"][-1]==n and meter["values"][0]<n,"经过时间需递增并落在口播的终值")


def receipt(root,place,digest):
    side=local(root,place+".source.json")
    meta=read(side)
    check(isinstance(meta,dict) and meta.get("sha256")==digest,"网材来源凭证与实拍文件不符")
    url=meta.get("source_url")
    check(isinstance(url,str) and urlsplit(url).scheme in ("http","https") and urlsplit(url).hostname
          and meta.get("license") and (meta.get("artist") or meta.get("attribution")),"网材缺少发布页、许可或署名")
    return fingerprint(side)


def validate_meter(raw,frames,fps):
    """Meter positions are supplied by the editor on the actual output beat, never by stretching audio."""
    check(isinstance(raw,dict) and not set(raw)-{"unit","values","at","align"},"刻度只接受 unit, values, at, align")
    unit=raw.get("unit")
    check(isinstance(unit,str) and 0<len(unit.strip())<=5 and unit==unit.strip() and unit.isprintable(),"刻度单位需 1–5 个可见字")
    ticks=raw.get("at");values=raw.get("values")
    check(isinstance(ticks,list) and isinstance(values,list) and 2<=len(ticks)==len(values)<=6,"需要 2–6 组真实刻度及落帧")
    check(all(type(x) is int and 0<=x<=9999 for x in values),"刻度需为 0–9999 整数")
    delta=[y-x for x,y in zip(values,values[1:])]
    check(all(d>0 for d in delta) or all(d<0 for d in delta),"同组刻度必须单向推进")
    check(all(type(t) is int and 0<=t<frames for t in ticks),"刻度越出场次")
    check(all(b-a>=max(1,math.ceil(fps*.1)) for a,b in zip(ticks,ticks[1:])),"刻度挤在一起，请减拍")
    check(frames-ticks[-1]>=math.ceil(fps*.42),"终值不够读，提前落定或减少刻度")
    align=raw.get("align","center")
    check(align in ("left","center","right"),"刻度对齐方向无效")
    return dict(values=values,unit=unit,at=ticks,align=align)


def motion_sample(path,trim,span,fps):
    """Reject empty/frozen/too-short excerpts. Pixel change is NOT semantic confirmation."""
    meta=probe(path)
    check(meta["video"] and meta["fps"]>0 and meta["video_s"]>0,"没有可定时的视频流")
    check(round(meta["video_s"]*fps)>=span+trim,"实拍切片过短，禁止循环冒充变化")
    check(span>=3,"少于三帧无法确认过程")
    # Bound the sample count. Ignore common subtitle and letterbox strips.
    secs=span/fps
    check(secs<=180,"单个过程过长，请按事件拆分")
    samples=min(span,12)
    filt=f"crop=iw*0.92:ih*0.70:iw*0.04:ih*0.10,scale=64:36:flags=area,format=gray,fps={samples/secs:.9f}"
    cmd=["ffmpeg","-nostdin","-v","error","-xerror","-threads","2","-ss",f"{trim/fps:.9f}",
         "-t",f"{secs:.9f}","-i",str(path),"-map","0:v:0","-an","-vf",filt,"-frames:v",str(samples),
         "-f","rawvideo","-pix_fmt","gray","pipe:1"]
    q=subprocess.run(cmd,capture_output=True,timeout=45)
    size=64*36
    check(q.returncode==0 and len(q.stdout)>=max(3,samples-1)*size,"无法完整抽检所选区间")
    frames=[q.stdout[i:i+size] for i in range(0,len(q.stdout),size)]
    changes=[sum(abs(u-v)>7 for u,v in zip(a,b))/size for a,b in zip(frames,frames[1:])]
    active=sum(x>=.008 for x in changes)
    check(active>=2,"该区间近似定帧或只有一次硬切；换区间、选图解或人工复看")
    return dict(span=span,fps=fps,samples=len(frames),changes=active,peak=round(max(changes),4),
                aspect=round(meta["width"]/meta["height"],6))


def enrich(row,c,context,directory,cache):
    """Only add a small tie-break for an eligible, checked means of conveying this beat."""
    intent=context["intent"]
    origin=c.get("origin")
    has_meter="meter" in c
    real=origin in REAL
    medium=("hybrid" if has_meter else "footage") if real else ("graphic" if origin in ART else "generated")
    row.update(medium=medium,fit=0,reason="沿用五维质量排序")
    if row["issues"]:return
    temporal=intent in ("elapsed","process")
    if has_meter and (not real or intent not in ("elapsed","process","metric")):
        row["issues"].append("刻度只能补充合格实拍的时间、过程或读数；不许覆盖证据和真人判断")
        return
    if real and (temporal or has_meter):
        try:
            check(c.get("action_verified") is True and isinstance(c.get("visible_change"),str)
                  and len(c["visible_change"].strip())>=4,"需要看过无字画面并写清起止变化")
            check(c['scores'][1]>=3,"看不清动作或结果")
            check(directory and row["sha256"],"未提供本地实拍原件")
            place=c["file"]
            check(Path(place).suffix.lower() not in (".jpg",".jpeg",".png",".webp",".gif",".avif"),"静图不能冒充实拍过程")
            if c.get("via")=="web":row["receipt"]=receipt(directory,place,row["sha256"])
            trim=integer(c.get("trim",0))
            check(trim>=0,"补镜起点为负")
            span=context["span"]
            fps=context["fps"]
            check(span is not None,"先指定 span_frames 和 fps 再复看实拍切片")
            key=(row["sha256"],trim,span,fps)
            if key not in cache:cache[key]=motion_sample(local(directory,place),trim,span,fps)
            row.update(motion=cache[key],observed=c["visible_change"].strip(),trim=trim)
            if has_meter:
                check(isinstance(c.get("basis"),str) and c["basis"].strip(),"读数需给出原话或数据出处")
                row["meter"]=validate_meter(c["meter"],span,fps)
                if intent=="elapsed":check_duration(context["words"],row["meter"])
                row["basis"]=c["basis"].strip()
        except (ValueError,OSError,subprocess.SubprocessError) as error:
            row["issues"].append(str(error));return
        if temporal:
            row.update(fit=4,reason="实拍本身呈现可见变化")
            if has_meter and intent=="elapsed":
                row.update(fit=6,reason="实拍表现经过，刻度补足可核实的时长")
    elif origin in ART and intent in ("metric","mechanism"):
        row.update(fit=2,reason="同一标尺或因果结构比无关空镜更直接")


def context(policy,task):
    words=policy.get("spoken_text","")
    check(isinstance(words,str),"spoken_text 应为文本")
    check(type(policy.get("live",False)) is bool,"live 应为布尔值")
    words=time_text(words)
    intent=intention(words,task,policy.get("visual_intent"),policy.get("live",False))
    fps=number(policy.get("fps",30),"fps")
    span=policy.get("span_frames")
    check(1<=fps<=120 and (span is None or integer(span)>0),"帧率或场次长度错误")
    return dict(intent=intent,span=span,fps=fps,words=words)


def brief(intent,decision,live):
    pick=decision["ranked"][0] if decision and decision["pick"] else None
    selected="performance" if live else pick["medium"] if pick else None
    return dict(intent=intent,selected=selected,guide=BRIEFS[intent])
