"""Vantage 3: small, deterministic directing primitives. No model, network or publishing side effects."""
from pathlib import Path
import hashlib
import json
import math
import os
import re
import subprocess
from fractions import Fraction

VERSION = "3.1.1"
SCRIPTS = Path(__file__).resolve().parent
GOALS = {"showcase": "看见差异", "explain": "复述原因", "trust": "相信当事人", "action": "完成下一步"}
TASKS = ("viewpoint", "pause", "data", "operation", "evidence", "illustration")
MODES = ("script", "live", "mixed")
# bg, foreground, emphasis, counterpoint, nominal shot weight, music character
LOOKS = {
    "tech": ("#0B101B", "#F5F8FC", "#6AD8F4", "#FFC267", 3, "克制电子脉冲 / 精确短反馈"),
    "documentary": ("#181C20", "#F6F1E6", "#F7A953", "#78DBD1", 2, "现场声 / 温暖低弦与实体拟音"),
    "minimal": ("#121415", "#FAF8F3", "#F4C16B", "#AEC5CC", 1, "人声优先 / 轻打击与留空"),
    "cinema": ("#121920", "#F8EEE0", "#F0B475", "#83B7D4", 2, "空间环境 / 乐句推动"),
    "launch": ("#070A18", "#F9F7F2", "#FF683D", "#73DEEF", 4, "强弱分明的节拍组 / 大动作后撤一层"),
}
DEFAULT_LOOK = dict(showcase="launch", explain="tech", trust="documentary", action="minimal")
LANGUAGE = {
    "load": "负担增加：同一承重物累积受压，固定一个不变的参照。",
    "condense": "提效：冗长步骤折成一次触发，让旧路径与结果同在。",
    "stall": "停滞：周边事物持续变化，核心读数或参照物不动。",
    "flood": "量变：由一个可辨对象扩展到群体，再拉远组织关系。",
    "reversal": "反转：先中断原有动作与声音，停住后让反例出现。",
    "reveal": "揭示：剥开一层，看到此前隐藏的原因。",
    "land": "结论：撤掉陪衬，留给人物或贯穿的物件完成收句。",
    "passage": "经过：保留同一参照，让环境或动作推进时间；刻度只补准确时长，终值落稳后接结果。",
    "observe": "观察：用光线、景别或同期声承接，不加无关动作。",
}
CORE = ("information","emotion","visual","music")


def check(test, reason):
    if not test:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      parse_constant=lambda x: check(False, "非有限数值 "+x))


def write(obj, out=None):
    s = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n"
    if out is None:
        print(s, end="")
        return
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Never clobber a decision or follow an existing output symlink.
    if p.exists() and not p.is_symlink() and p.is_file() and p.read_bytes()==s.encode():
        print("已有相同结果:",p)
        return
    with p.open("x",encoding="utf-8") as f:
        f.write(s)
    print("已写入:", p)


def fingerprint(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for x in iter(lambda:f.read(1024*1024),b""):
            h.update(x)
    return h.hexdigest()


def number(x, label="数字"):
    check(type(x) in (int,float) and math.isfinite(x), f"{label} 必须为有限数")
    return x


def integer(x, label="帧号"):
    check(type(x) is int, f"{label} 必须为整数")
    return x


def file(path):
    q=Path(path).expanduser().resolve(strict=True)
    check(q.is_file() and q.stat().st_size>0,"无有效文件："+str(path))
    return q


def local(root,path):
    check(isinstance(path,str) and path and not Path(path).is_absolute(),"素材路径须为工程相对路径")
    p=file(Path(root)/path)
    check(Path(root).resolve() in p.parents,"素材越出工程目录："+path)
    return p


def webm_span(path, index, fps):
    """Measure just the picture timeline. WebM often omits stream.duration and audio can run longer."""
    result=subprocess.run(["ffprobe","-v","error","-select_streams",str(index),
                           "-show_entries","packet=pts_time,duration_time","-of","compact=p=0:nk=1",str(path)],
                          capture_output=True,text=True,timeout=120)
    check(not result.returncode,"ffprobe: "+result.stderr[-300:])
    first,last=math.inf,-math.inf
    for row in result.stdout.splitlines():
        fields=row.split("|",2)
        try:stamp=float(fields[0])
        except ValueError:continue
        if not math.isfinite(stamp):continue
        try:length=float(fields[1])
        except (IndexError,ValueError):length=0
        if not math.isfinite(length) or length<=0:
            length=1/fps if fps>0 else 0
        first,last=min(first,stamp),max(last,stamp+length)
    return round(last-first,6) if last>first else 0.0


def probe(path):
    p=file(path)
    r=subprocess.run(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(p)],
                     capture_output=True,text=True,timeout=120)
    check(not r.returncode,"ffprobe: "+r.stderr[-300:])
    obj=json.loads(r.stdout); streams=obj["streams"]
    v=next((s for s in streams if s["codec_type"]=="video" and not s.get("disposition",{}).get("attached_pic")),{})
    a=next((s for s in streams if s["codec_type"]=="audio"),{})
    angle=next((x["rotation"] for x in v.get("side_data_list",[]) if "rotation" in x),
               v.get("tags",{}).get("rotate",0))
    w,h=v.get("width",0),v.get("height",0)
    if int(float(angle))%180==90:
        w,h=h,w
    def duration(s,key="duration"):
        try:return round(float(s[key]),6)
        except (ValueError,TypeError,KeyError):return 0.0
    def rate(value):
        try:return float(Fraction(value))
        except (ValueError,TypeError,ZeroDivisionError):return 0.0
    fps=rate(v.get("avg_frame_rate",""))
    video_s=duration(v)
    if v and "webm" in obj["format"].get("format_name","").split(","):
        fps=fps or rate(v.get("r_frame_rate",""))
        if not video_s:
            video_s=webm_span(p,v["index"],fps)
    return dict(width=w,height=h,rotation=int(float(angle)),video=v.get("codec_name"),
                fps=fps,frames=int(v["nb_frames"]) if str(v.get("nb_frames","")).isdecimal() else 0,
                audio=a.get("codec_name"),channels=a.get("channels",0),hz=int(a.get("sample_rate",0)),
                duration=duration(obj["format"]),audio_s=duration(a),video_s=video_s,
                video_start=duration(v,"start_time"),audio_start=duration(a,"start_time"),
                subtitle=any(s["codec_type"]=="subtitle" for s in streams))


def misaligned(m,expected=None,tolerance=None):
    if not (m.get("video") and m.get("audio")):return False
    diff=m.get("audio_start",0)-m.get("video_start",0)
    limit=tolerance if tolerance is not None else max(.05,1/max(1,m.get("fps",30)))
    picture=expected or m.get("video_s") or m.get("duration")
    sound=m.get("audio_s") or m.get("duration")
    return abs(diff)>limit or bool(picture and sound and abs(diff+sound-picture)>limit)


def route(source=None,script=None,voice=None,assets=(),authority=None,layout="auto"):
    """A still, a reference or a mute screen capture cannot displace the actual narrator."""
    check(source or voice or script,"需指定 --script、--source 或 --voice")
    if script:
        check(file(script).read_text(encoding="utf-8-sig").strip(),"文案为空")
    extra=[file(p) for p in assets]
    if source:
        media=probe(source)
        check(media["video"] and (media["video_s"] or media["duration"]),"主片必须是有时长的视频")
    else:media={}
    if voice:
        vo=probe(voice)
        check(vo["audio"] and (vo["audio_s"] or vo["duration"]),"配音无有效音轨")
    else:vo={}
    if media.get("audio") and voice and not authority:
        raise ValueError("两条声音都可作主时钟：指定 --authority source 或 voice；禁止擅自换声")
    clock=authority or ("source" if media.get("audio") else "voice")
    check(clock in ("source","voice"),"未知时钟")
    if clock=="source":
        check(media.get("audio"),"源片没有原声音轨")
        mode="mixed" if extra or voice else "live"
        duration=media["video_s"] or media["duration"]
    else:
        check(voice or script,"仅有无声素材：请提供文案或一条旁白")
        mode="mixed" if extra or source else "script"
        duration=vo.get("audio_s") or vo.get("duration")
    alerts=[]
    state="ready" if duration else "await-voice"
    if clock=="source":
        if misaligned(media,duration):
            state="check-sync"
            alerts.append("音画轨起点或终点不一致，先检查头尾和切点，完成定剪再建工程")
    elif source:
        alerts.append("默认仅将视频当补镜；要当全片底片需 --show-source 且已校时")
    if layout=="auto":
        layout="9x16" if media and media["height"]>media["width"] else "16x9"
    check(layout in ("16x9","9x16"),"未知画幅")
    return dict(version=VERSION,mode=mode,clock=clock,state=state,alerts=alerts,
                layout=layout,seconds=duration,source=media or None,voice=vo or None,
                notes=("文案校对原声；保留表情、限定词、口型，先做真人粗剪。" if clock=="source"
                       else "按实测旁白定位；锁声后只调整镜头。" if duration
                       else "先比选重音、语气和停顿，再给 --voice。没有录音就不虚构时长。"),
                referenceCount=len(extra)+int(bool(clock=="voice" and source or clock=="source" and voice)))


def scaled_rect(x):
    check(isinstance(x,list) and len(x)==4,"矩形应为 [x,y,w,h]")
    a,b,w,h=(number(t) for t in x)
    check(a>=0 and b>=0 and w>0 and h>0 and a+w<=1.000001 and b+h<=1.000001,"矩形越界")
    return x


def expand(rect,px=.025,py=.04):
    x,y,w,h=scaled_rect(rect)
    l=max(0,x-px);t=max(0,y-py)
    return [round(f,6) for f in [l,t,min(1,x+w+px)-l,min(1,y+h+py)-t]]


def overlap(x,y):
    return max(0,min(x[0]+x[2],y[0]+y[2])-max(x[0],y[0]))*max(0,min(x[1]+x[3],y[1]+y[3])-max(x[1],y[1]))


def choose_slot(samples,vertical,subtitle=None,reserved=()):
    # Deliberately conservative: avoid the entire motion envelope. Never let a mean hide a crossing.
    options=({"top":[.07,.09,.76,.19],"upper-left":[.05,.29,.27,.18],"upper-right":[.58,.29,.26,.18]}
             if vertical else {"left":[.045,.22,.26,.29],"right":[.695,.22,.26,.29],"top":[.32,.045,.36,.13]})
    boxes=[scaled_rect(subtitle) if subtitle else [0,.72 if vertical else .765,1,.245 if vertical else .215]]
    boxes.extend(expand(r) for r in reserved)
    valid=0
    for sample in samples:
        f=sample.get("face")
        if f:
            boxes.append(expand(f,max(.03,f[2]*.15),max(.06,f[3]*.22)))
            valid+=1
        boxes.extend(expand(r,.025,.04) for r in sample.get("hands",[]))
    free=[k for k,r in options.items() if all(overlap(r,b)<1e-7 for b in boxes)]
    reliable=bool(samples and valid/len(samples)>=.8 and all(t.get("people",1)<=1 for t in samples))
    slot=free[0] if free and reliable else "off"
    return dict(slot=slot,rect=options.get(slot),tracked=valid,samples=len(samples),
                review=not reliable or not free,gesture=any(x.get("hands") for x in samples))


def rank(candidates,task,policy=None,directory=None):
    """Rate observed alternatives. A high beauty score can never make fiction evidence."""
    from medium import context, enrich
    from sourcing import primary, reviewed
    policy=policy or {}
    scene=dict(policy,visual_task=task)
    require_original=(task=="evidence" or policy.get("original_required")
                      or (policy.get("source_ref") and primary(scene) and not reviewed(scene)))
    check(task in TASKS,"未知画面任务")
    ctx=context(policy,task)
    ranked=[];cache={}
    for c in candidates:
        refusals=[]
        name=c["id"]
        check(isinstance(name,str) and name.strip(),"候选标识为空")
        check(all(k not in policy or type(policy[k]) is bool for k in ("allow_generation","allow_web")),"策略必须为布尔值")
        origin=c.get("origin")
        if task=="operation" and origin not in ("source","record","capture") and c.get("demo") is not True:
            refusals.append("非实录操作须明确示意，不得冒充真实界面")
        if not all(c.get(k) is True for k in ("rights","privacy","authentic","seen")):
            refusals.append("权限、隐私、来源或实际观看未通过")
        if origin not in ("capture","record","stock","ai-image","ai-video","motion","diagram","source"):
            refusals.append("来源不明")
        if require_original and (origin not in ("source","record","capture") or not isinstance(c.get("basis"),str) or not c["basis"].strip()):
            refusals.append("举证需一手资料与依据；将演绎改为示意")
        if task=="data" and not ((isinstance(c.get("basis"),str) and c["basis"].strip()) or c.get("demo") is True):
            refusals.append("数据未注明出处或演示性质")
        if any(k in c and type(c[k]) is not bool for k in ("demo","required_motion","action_verified")):
            refusals.append("示意与动作状态必须是真布尔值")
        if origin in ("ai-image","ai-video") and policy.get("allow_generation") is False:
            refusals.append("禁用生成")
        if c.get("via")=="web" and policy.get("allow_web") is False:
            refusals.append("禁用网材")
        if c.get("required_motion") and c.get("action_verified") is not True:
            refusals.append("动作或结果未出现")
        path=c.get("file")
        digest=None
        if directory and path:
            try:digest=fingerprint(local(directory,path))
            except (OSError,ValueError):refusals.append("原件不可读或越界")
        if directory and not path and origin not in ("diagram","motion"):
            refusals.append("缺原件")
        if c.get("sha256") and digest and c["sha256"]!=digest:refusals.append("文件已更换")
        scores=c.get("scores",[])
        check(isinstance(scores,list) and len(scores)==5 and all(0<=number(i)<=5 for i in scores),
              name+" 需 0–5 五项：语义、动作结果、美感、衔接、情绪")
        if scores[0]<3 or (task in ("operation","evidence") and scores[1]<3):
            refusals.append("主体或关键动作不清")
        total=round(sum(x*w for x,w in zip(scores,(30,25,20,15,10)))/5,2)
        row=dict(id=name,score=total,why=c.get("why",""),issues=refusals,sha256=digest)
        enrich(row,c,ctx,directory,cache)
        row["priority"]=round(total+row["fit"],2)
        ranked.append(row)
    check(len({x["id"] for x in ranked})==len(ranked),"候选 id 重复")
    ranked.sort(key=lambda x:(bool(x["issues"]),-x["priority"],-x["score"]))
    return dict(pick=ranked[0]["id"] if ranked and not ranked[0]["issues"] else None,
                ranked=ranked,intent=ctx["intent"])


def classify(text,task):
    for k,expr in [("stall",r"没[有]?动|不[再]?变|持平|停滞|仍然没|没涨|原地"),
                   ("reversal",r"但是|竟然|结果却|反而|偏偏|谁去改|不用|停一下"),
                   ("condense",r"缩短|提效|省下|省事|合并|脱手|自动"),
                   ("load",r"堆|负担|越来越多|越压|积压|成本"),
                   ("flood",r"百|成千|全员|矩阵|批量|一排|海量"),
                   ("reveal",r"拆开|揭开|原因|为什么|发现|根本|背后|没有写")]:
        if re.search(expr,text):return k
    return "land" if task=="viewpoint" else "observe"


def frames_of(s,fps):
    values=[]
    for k,sec in (("start_frame","out_in"),("end_frame_exclusive","out_out")):
        if k in s:
            frame=integer(s[k])
            if sec in s:
                check(abs(number(s[sec])*fps-frame)<=.51, f"{s.get('id','场次')} 帧与秒不一致")
        else:frame=round(number(s[sec])*fps)
        values.append(frame)
    return tuple(values)


def strength(x):
    check(type(x) is int and 1<=x<=5,"曲线强度必须为 1–5 整数")
    return x


def clamp(x):
    return min(5,max(1,int(round(x))))


def compile_plan(board,mode,goal,style=None,actor=None,prefs=None,root=None):
    from medium import intention, brief
    from sourcing import board_hash, effective, mode_for, original_ok, reviewed
    check(mode in MODES and goal in GOALS,"先判输入和目标")
    style=style or (prefs or {}).get("style") or DEFAULT_LOOK[goal]
    check(style in LOOKS,"未知美术方向")
    bg,fg,accent,counter,weight,motif=LOOKS[style]
    fps=number(board["fps"],"fps");total=integer(board["frames"])
    check(1<=fps<=120 and total>0,"帧率或时长不合理")
    scenes=board["scenes"]
    check(scenes and isinstance(scenes,list),"没有分镜")
    authority=board.get("clock","voice" if mode=="script" else "source")
    check(authority in ("source","voice") and (mode=="mixed" or (mode=="live")== (authority=="source")),"时间主轴与输入类型冲突")
    if actor:
        check(abs(actor["fps"]-fps)<.01 and actor.get("space")=="output","需转换到输出帧和最终裁切坐标")
    width,height=integer(board.get("width",1920)),integer(board.get("height",1080))
    check(min(width,height)>0,"画幅应为正数")
    vertical=height>width
    agenda=[];alerts=[];ends=0;seen=set();last={};allwins=[];high=0
    for i,s in enumerate(scenes):
        a,b=frames_of(s,fps)
        sid=str(s.get("id",i+1))
        check(sid not in seen and sid.strip(),"场次 id 缺失或重复")
        seen.add(sid)
        check(a==ends and a<b<=total,f"{sid} 缺帧、交叠或越界：期望 {ends}，实际 [{a},{b})")
        ends=b
        task=s["visual_task"]
        check(task in TASKS, sid+" 未知画面任务")
        words=s.get("spoken_text","").strip();action=s.get("visual_action","").strip()
        check(action and (words or s.get("hold_reason") or task=="pause"),sid+" 缺可见变化或无旁白理由")
        focus=s.get("focus") or s.get("title") or action
        subject=str(s.get("obj_id",focus))
        level=clamp(weight+(1 if i==0 and goal=="showcase" else 0)
                    -(2 if task=="pause" else int(task=="viewpoint")))
        live=s.get("live",authority=="source" and task in ("viewpoint","pause"))
        check(type(live) is bool,"live 应为布尔值")
        if live and mode=="script":raise ValueError(sid+" 无真人原片，不能强行合成人物层")
        anchor=integer(s.get("anchor_frame",a+round((b-a-1)*.48)))
        check(a<=anchor<b,sid+" 动作峰值越界")
        energy=strength(s.get("energy",level))
        intent=intention(words,task,s.get("visual_intent"),live)
        change="passage" if intent=="elapsed" else classify(words,task)
        verb=s.get("verb",change)
        if verb not in LANGUAGE:verb=change
        emphasis=(goal=="showcase" and task in ("operation","illustration"))
        info=5 if task in ("data","evidence") else 4 if task=="operation" else 1 if task=="pause" else 3
        emotion=clamp(2+int(bool(re.search("谁|吗|？|！|没想到|却",words)))+int(verb in ("land","reversal"))+int(i==0))
        visual=clamp(energy+int(emphasis)-int(live and task=="viewpoint"))
        music=clamp(energy-int(info>=4)-int(live or task=="pause"))
        if prefs and prefs.get("music")=="quiet":music=clamp(music-1)
        if prefs and prefs.get("music")=="layered" and not live and energy>=4:music=clamp(music+1)
        curves=dict(information=info,emotion=emotion,visual=visual,music=music)
        for key,value in s.get("curves",{}).items():
            check(key in CORE, "未知曲线 "+key);curves[key]=strength(value)
        target=round(fps*(1.2 if task in ("evidence","operation","data") else .42))
        hold=integer(s.get("hold_frames",min(b-anchor,target)))
        check(0<=hold<=b-anchor,sid+" 读图停留超出本场")
        if task in ("evidence","data","operation") and hold<target and not s.get("hold_reason"):
            alerts.append([sid,"确认结果跨镜继续或提早落定",hold,target])
        scoped=effective(board,s)
        source_mode=mode_for(scoped,board.get("primary_source"))
        if source_mode=="primary":
            if not s.get("source_ref") or not (original_ok(s,board.get("primary_source"),s.get("materials",[]))
                                               or (task!="evidence" and reviewed(s))):
                alerts.append([sid,"核对原页或操作实录并登记原件；链接和演绎不能举证"])
        elif source_mode=="compare" and not (s.get("public_queries") or s.get("reviewed_urls")):
            alerts.append([sid,"补脱敏 public_queries，执行 scout 和 find，再决定是否创作"])
        if task=="pause" and words:alerts.append([sid,"留白含台词：核对该词能否听清"])
        high=(high+b-a) if curves["visual"]>=4 else 0
        if high>fps*12 and not s.get("hold_reason"):
            alerts.append([sid,"连续高密度；比较撤掉一层的版本"]);high=0
        if last.get("subject")==subject and last.get("action")==action:
            alerts.append([sid,"连续构图没有新动作"])
        policy=dict(spoken_text=words,visual_intent=intent,live=live,span_frames=b-a,fps=fps)
        policy.update(allow_generation=scoped["allow_generation"],allow_web=scoped["allow_web"],
                      original_required=source_mode=="primary" and (task=="evidence" or not reviewed(s)))
        decision=rank(s["candidates"],task,policy,root) if s.get("candidates") else None
        medium=brief(intent,decision,live)
        if intent=="elapsed" and medium["selected"] not in ("footage","hybrid") and not s.get("medium_reason"):
            alerts.append([sid,"时间经过：对比真实状态变化和图解；没有合适素材就说明取舍，勿用无关空镜"])
        if "medium_reason" in s:
            check(isinstance(s["medium_reason"],str) and s["medium_reason"].strip(),sid+" 请写明取舍理由")
            medium["reason"]=s["medium_reason"].strip()
        if decision and decision["pick"] is None:alerts.append([sid,"无合格素材，改拍/示意/真人留白"])
        gap=curves["information"]+curves["emotion"]+abs(energy-last.get("energy",energy))
        handoff="hold" if live and task in ("pause","viewpoint") else ("match" if last.get("subject")==subject else "cut")
        point=dict(id=sid,start=a,end=b,sourcing=source_mode,anchor=anchor,anchorType="marked" if "anchor_frame" in s else "estimate",
                   energy=energy,curves=curves,task=task,focus=focus,subject=subject,action=action,hold=hold,
                   live=live,handoff=handoff,verb=verb,staging=LANGUAGE[verb],decision=decision,medium=medium,
                   sound=s.get("voice_intent") or ("原声与底噪，留尾韵" if live else motif),
                   holdReason=s.get("hold_reason",""))
        refs=[t for t in (prefs or {}).get("patterns",[]) if t["task"]==task and
              t["style"]==style and t["live"]==live and t["verb"]==verb]
        if refs:point["consider"]=refs[-1]["shape"]
        if s.get("hero"):
            check(isinstance(s["hero"],str) and len(s["hero"])<60,"主体文字过长或非文本")
            point["hero"]=s["hero"]
        if s.get("subtitle_rect"):point["subtitle"]=scaled_rect(s["subtitle_rect"])
        if s.get("protect"):
            point["protect"]=[scaled_rect(t) for t in s["protect"]]
        auto=s.get("auto_insert",False)
        manual=s.get("use_insert",False)
        check(type(auto) is bool and type(manual) is bool and not (auto and manual),sid+" 只选一种布尔导入方式")
        if manual or auto:
            check(not live and decision,sid+" 导入前先提供候选，不遮挡真人")
        if manual:
            check(decision.get("pick"),sid+" 导入前先选出合规素材")
        if manual or (auto and medium["selected"] in ("footage","hybrid","generated")):
            pick=next(v for v in s["candidates"] if v["id"]==decision["pick"])
            place=pick.get("file","")
            check(place.startswith("public/assets/") and decision["ranked"][0]["sha256"],"先将选用的原件放入工程 public/assets")
            point["insert"]=place[7:]
            point["trim"]=integer(pick.get("trim",0))
            check(point["trim"]>=0, "补镜不得使用负帧")
            meter=decision["ranked"][0].get("meter")
            if meter:
                point["meter"]=meter
                aspect=decision["ranked"][0]["motion"].get("aspect")
                if aspect:point["insertAspect"]=aspect
        if medium["selected"]=="hybrid" and "meter" not in point:
            alerts.append([sid,"已选实拍叠层但未导入；启用 auto_insert 或核实自绘合成"])
        if live:
            rows=[x for x in (actor or {}).get("samples",[]) if a<=x["frame"]<b]
            placement=choose_slot(rows,vertical,s.get("subtitle_rect"),s.get("protect",[]))
            check(len(rows)==0 or (actor and actor.get("sample_hz",1)>0),"采样率不正确")
            if rows:
                spacing=fps/actor.get("sample_hz",1)
                ticks=[a]+sorted(r["frame"] for r in rows)+[b]
                if max(y-x for x,y in zip(ticks,ticks[1:]))>2.5*spacing:
                    placement.update(slot="off",rect=None,review=True)
            point["placement"]=placement
            if placement["review"]:alerts.append([sid,"禁用自动前景：追踪不足或安全区域不足"])
        if .18*total < a < .82*total:
            allwins.append((gap,a,sid))
        last=point;agenda.append(point)
    check(ends==total,"分镜没有覆盖结尾")
    peak=max(allwins,default=(0,agenda[len(agenda)//2]["anchor"],agenda[len(agenda)//2]["id"]))
    length=min(total,round(8*fps))
    mid=max(0,min(total-length,round(peak[1]-length*.4)))
    windows=[dict(role="open",start=0,end=length,alternatives=["先见结果","建立问题后揭示"]),
             dict(role="hard",start=mid,end=mid+length,scene=peak[2],alternatives=["实物与动作","拆解因果"]),
             dict(role="close",start=total-length,end=total,alternatives=["回扣开头","收在原声或结果"])]
    for win in windows:
        if win["role"] in board.get("trial_ranges",{}):
            a,b=map(integer,board["trial_ranges"][win["role"]])
            check(0<=a<b<=total and min(total,round(5*fps))<=b-a<=12*fps,"试剪长度应为 5–12 秒；超短片用实际片长")
            check((win["role"]!="open" or a==0) and (win["role"]!="close" or b==total),"片头片尾的窗口不在边界")
            win.update(start=a,end=b)
            if win["role"]=="hard":
                win["scene"]=next(s["id"] for s in agenda if s["start"]<=(a+b)//2<s["end"])
    return dict(version=VERSION,boardHash=board_hash(board),mode=mode,clock=authority,goal=goal,criterion=GOALS[goal],style=style,
                fps=fps,frames=total,width=width,height=height,palette=dict(background=bg,foreground=fg,accent=accent,counter=counter),
                scenes=agenda,trials=windows,alerts=alerts,preferences=prefs or {})
