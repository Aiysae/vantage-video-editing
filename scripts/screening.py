"""Screening never interprets a decoder exit code or a histogram as a taste judgement."""
import json
import math
import hashlib
import re
import subprocess
from pathlib import Path
from directing import check, misaligned, integer, VERSION, GOALS, MODES, LOOKS, LANGUAGE, TASKS, probe, file, read, fingerprint
from studio import srt

PASSES=("audience","story","art","sound","technical")
WINDOWS=("open","hard","close")
TESTS=("mute","listen","subtract")
PREFS={"style":set(LOOKS),"music":{"quiet","layered","neutral"},"captions":{"keep","bilingual","single"}}
SCOPES=("project","goal","global")


def plan_hash(plan):
    if plan is None:return None
    return hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def decode(movie,audio=True):
    cmd=["ffmpeg","-hide_banner","-nostdin","-xerror","-nostats","-progress","pipe:1",
         "-threads","4","-i",str(file(movie)),"-map","0:v:0","-vsync","0"]
    if audio:
        cmd+=["-map","0:a:0","-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json"]
    r=subprocess.run(cmd+["-f","null","-"],capture_output=True,text=True)
    check(not r.returncode and "progress=end" in r.stdout,"完整解码失败："+r.stderr[-500:])
    counts=re.findall(r"^frame=\s*(\d+)",r.stdout,re.M)
    check(counts and int(counts[-1])>0,"无输出帧")
    values={"decodedFrames":int(counts[-1])}
    if audio:
        matches=re.findall(r'\{\s*"input_i".*?\}',r.stderr,re.S)
        check(matches,"没有音频测量值")
        metrics=json.loads(matches[-1])
        for key,src in (("LUFS","input_i"),("dBTP","input_tp"),("LRA","input_lra")):
            val=float(metrics[src]);values[key]=val if math.isfinite(val) else None
    return values


def strip(movie,start=0,seconds=None,hz=5,audio=False):
    import numpy as np
    args=["ffmpeg","-nostdin","-v","error","-threads","3","-xerror","-ss",f"{start:.8f}","-i",str(file(movie))]
    if seconds is not None:args+=["-t",f"{seconds:.8f}"]
    if audio:
        raw=subprocess.check_output(args+["-map","0:a:0","-ac","1","-ar","16000","-f","f32le","-"])
        return np.frombuffer(raw,dtype="<f4")
    raw=subprocess.check_output(args+["-map","0:v:0","-vf",f"fps={hz},scale=96:54:flags=area",
                                    "-pix_fmt","rgb24","-f","rawvideo","-"])
    return np.frombuffer(raw,dtype=np.uint8).reshape(-1,54,96,3)


def ranges(arr,hz,minimum,duration):
    import numpy as np
    spans=np.flatnonzero(np.diff(np.r_[False,arr,False].astype(int))).reshape(-1,2)
    return [[round(a/hz,3),round(min(b/hz,duration),3)] for a,b in spans if b-a>=minimum*hz]


def inspect(movie,plan=None,captions=None,audio=True):
    import numpy as np
    m=probe(movie)
    errors=[];flags=[]
    if not m["video"] or not m["fps"]:raise ValueError("无可用画面")
    if audio and not m["audio"]:errors.append("无音轨：不能作为有声片交付")
    metrics=decode(movie,audio and bool(m["audio"]))
    frames=metrics["decodedFrames"]
    fps=m["fps"]
    if plan:
        if frames!=plan["frames"] or abs(plan["fps"]-fps)>.001:errors.append("总帧数或帧率与定剪不一致")
        if (m["width"],m["height"])!=(plan.get("width",1920),plan.get("height",1080)):
            errors.append("画幅与定剪不一致")
    if m["frames"] and frames!=m["frames"]:errors.append("容器与实际解码帧数不一致")
    if audio and m["audio"]:
        if misaligned(m,frames/fps):
            errors.append("音画起止偏差，核对 PTS、采样和拼接")
        if metrics["LUFS"] is None or metrics["LUFS"]<-60:errors.append("音轨静音或几乎无声")
        elif abs(metrics["LUFS"]+14)>1.5:flags.append(["listen","检查整体响度与目标平台"])
        if (metrics["dBTP"] is not None and metrics["dBTP"]>-1):
            flags.append(["listen","AAC 真峰值高于 −1 dBTP，请调整余量"])
        if m["hz"]!=48000 or m["channels"]!=2:flags.append(["listen","确认采样率和声道"])
    lines=srt(captions,fps,frames) if captions else []
    for i,t in enumerate(lines):
        if len(t["lines"][0])/((t["end"]-t["start"])/fps)>10:
            flags.append(["read",i+1,round(t["start"]/fps,3),"阅读速度可能偏快"])
    hz=min(5,fps)
    rows=strip(movie,hz=hz)
    if not len(rows):raise ValueError("无有效画面采样")
    luma=rows.mean(axis=3)
    color=luma.mean(axis=(1,2))
    flat=(rows.max(axis=(1,2)).astype(int)-rows.min(axis=(1,2)).astype(int)).max(axis=1)<=5
    if bool(np.all(flat)):errors.append("采样全为纯色或模板底图，检查视频底片和分镜绑定")
    for x,y in ranges(flat,hz,.55,frames/fps):flags.append(["flat",x,y,"检查纯色空场或遮罩失效"])
    dark=ranges((luma.max(axis=(1,2))<18)&(color<8),hz,.4,frames/fps)
    delta=np.abs(np.diff(luma,axis=0)).mean(axis=(1,2))
    still=ranges(np.r_[False,delta<.90],hz,2.5,frames/fps)
    for x,y in dark:flags.append(["black",x,y,"核对黑场、拼接与刻意留白"])
    for x,y in still:flags.append(["hold",x,y,"核对静止画面是否有阅读或停顿目的"])
    for i in np.where(np.abs(np.diff(color))>105)[0]:
        flags.append(["contrast",round(float(i+1)/hz,3),"明暗大幅变化，复看转场"])
    if np.max(luma)<18:errors.append("采样全黑")
    return dict(version=VERSION,sha256=fingerprint(movie),planHash=plan_hash(plan),media=m,measure=metrics,captionCount=len(lines),
                errors=errors,screen=flags,decodeOk=True,canReview=not errors,sampledHz=hz,
                note="抽样只定位风险，不能代替逐帧检查、听感、口型与审美；未给出人工或编辑结论。")


def compare_frames(a,b,start=0,seconds=None,audio=False,hz=12):
    import numpy as np
    x,y=[strip(p,start,seconds,hz=16000 if audio else hz,audio=audio) for p in (a,b)]
    n=min(len(x),len(y))
    check(n>0,"比较范围内没有媒体")
    delta=np.abs(x[:n].astype(np.float32)-y[:n])
    if audio:
        rms=float(np.sqrt(np.mean(delta**2)))
        return dict(samples=n,deltaRms=round(rms,7),changed=rms>.0003)
    per=delta.mean(axis=(1,2,3))
    return dict(samples=n,meanRgbDelta=round(float(np.mean(per)),4),maxRgbDelta=round(float(np.max(per)),4),
                changed=bool(np.max(per)>.12))


def duel(a,b,role,start=0,focus="visual",plan=None):
    check(role in WINDOWS,"未知试剪位置")
    check(focus in ("visual","sound","both"),"未知试剪对象")
    x,y=probe(a),probe(b)
    fps=x["fps"];count=x["frames"]
    check(count>0 and fps>0 and (x["width"],x["height"],count)==(y["width"],y["height"],y["frames"])
          and abs(fps-y["fps"])<.001,"A/B 必须同画幅、帧率、帧数")
    check(abs(x["video_s"]-y["video_s"])<=1/fps,"A/B 视频长度不一致")
    check(x["audio"] and y["audio"],"试剪必须能听到实际混音")
    check(not any(misaligned(p,count/fps) for p in (x,y)),
          "试听音轨未覆盖完整窗口")
    check(min(5,plan["frames"]/fps if plan else 5)<=count/fps<=12,"A/B 同轴试剪需 5–12 秒，超短片传入 --plan")
    check(start>=0,"起帧错误")
    if plan:
        win=next(w for w in plan["trials"] if w["role"]==role)
        check((start,start+count)==(win["start"],win["end"]) and abs(plan["fps"]-fps)<.001,
              "试剪不属于指定全局帧段；调整 trial_ranges 后重试")
    result=dict(version=VERSION,role=role,start=start,end=start+count,fps=fps,
                a=fingerprint(a),b=fingerprint(b),focus=focus)
    check(result["a"]!=result["b"],"相同文件不算两版")
    result["visual"]=compare_frames(a,b)
    result["sound"]=compare_frames(a,b,audio=True)
    for k in ("visual","sound"):
        if focus==k or focus=="both":check(result[k]["changed"],k+" 未见变化，不得冒充不同方案")
    result["measure"]=[decode(p) for p in (a,b)]
    check(all(m["LUFS"] is not None and m["LUFS"]>-60 and m["decodedFrames"]==count for m in result["measure"]),
          "试剪静音或缺帧")
    result["note"]="同一主轴仍需复听语句、确认两种拍法；数字只验变体存在，不判优胜。"
    return result


def compare_repair(a,b,plan,change=-1,focus="visual"):
    check(focus in ("visual","sound"),"请指定画面或声音")
    edit=plan["changes"][change]
    start,end=edit["render"]
    fps=plan["fps"]
    for p in (a,b):
        m=probe(p)
        check(m["frames"]==plan["frames"] and abs(m["fps"]-fps)<.001,"需同一条全长定剪")
    observed=compare_frames(a,b,start/fps,(end-start)/fps,focus=="sound",hz=fps)
    check(observed["changed"],"指定时段未发生可测变化")
    return dict(id=edit["id"],reason=edit["reason"],frame=edit["frame"],action=edit["action"],planHash=plan_hash(plan),start=start,end=end,focus=focus,
                before=fingerprint(a),after=fingerprint(b),evidence=observed,state="requires-replay")


def verdict(scan,decisions,trials,plan=None,rechecks=()):
    check(scan["canReview"] and not scan["errors"] and scan["measure"].get("LUFS") is not None,
          "片源存在硬错误、缺声音或未做完整解码")
    check(scan["sha256"]==decisions["sha256"],"剪辑有变；不得拿旧审片单放行新版")
    check(len(trials)==3 and {trial["role"] for trial in trials}==set(WINDOWS),"三类试剪不完整")
    check(len({tuple(sorted([t["a"],t["b"]])) for t in trials})==3 or scan["media"]["duration"]<=12,
          "不可把一对小样复制为三次")
    for t in trials:
        check(t["a"]!=t["b"] and (t["visual"]["changed"] or t["sound"]["changed"]),"没有两版差异")
        pick=decisions["trials"][t["role"]]
        check(pick["winner"] in ("a","b","hybrid") and len(pick["why"].strip())>=4,
              "选择必须有具体视听理由")
        if plan:
            win=next(w for w in plan["trials"] if w["role"]==t["role"])
            check((win["start"],win["end"])==(t["start"],t["end"]) and plan["fps"]==t["fps"],
                  "小样窗口与实际导演表不符")
    check(decisions.get("unresolved")==[],"需要明确确认没有未解决的阻断项")
    check(isinstance(decisions.get("reviewer"),str) and decisions["reviewer"].strip(),"需要实际复看人或代理")
    if plan or scan.get("planHash"):
        check(plan and scan.get("planHash")==plan_hash(plan),"需同版导演表及绑定该表的 review 测量")
    for change in (plan or {}).get("changes",[]):
        focus="sound" if change["action"]=="duck" else "visual"
        check(any(item["frame"]==change["frame"] for item in decisions.get("fixes",[])),
              "没有该修改的复看记录："+change["id"])
        check(any(r.get("id")==change["id"] and r.get("frame")==change["frame"] and
                  r.get("action")==change["action"] and r.get("planHash")==scan["planHash"] and
                  r.get("before")!=scan["sha256"] and r.get("after")==scan["sha256"] and
                  r.get("focus")==focus and r.get("evidence",{}).get("changed") is True
                  for r in rechecks),"缺少与当前成片一致的 recheck："+change["id"])
    for k in PASSES+TESTS:
        r=decisions[k]
        check(r["accepted"] is True and len(r["note"].strip())>=4 and
              0<=integer(r["frame"])<scan["measure"]["decodedFrames"],"缺检查依据："+k)
    if scan["screen"]:
        check(len(decisions.get("screenNotes","").strip())>=4,"需对抽样风险作具体判断")
    for r in decisions.get("fixes",[]):
        check(0<=integer(r["frame"])<scan["measure"]["decodedFrames"] and
              all(r.get(k,"").strip() for k in ("before","after","checked")),"修订需定位、前后状态和复看")
    return dict(version=VERSION,sha256=scan["sha256"],planHash=scan.get("planHash"),accepted=True,reviewer=decisions["reviewer"],
                trials=decisions["trials"],passes={k:decisions[k] for k in PASSES+TESTS},
                fixes=decisions.get("fixes",[]),screenNotes=decisions.get("screenNotes",""),
                note="编辑记录；不代表真实用户认可、留存或播放数据。")


def store_preference(existing,scope,goal,mode,project,values,confirmed=False,shot=None,plan=None,review=None,movie=None):
    """Strictly typed opt-in. Never store speech, faces, paths or media in a preference record."""
    check(scope in SCOPES and goal in GOALS and mode in MODES,"偏好适用范围不明")
    check(scope=="project" or confirmed,"跨项目偏好只记用户已明确确认的选择")
    check(re.fullmatch(r"[A-Za-z0-9-]{1,64}",project or "") is not None,"项目代号必须匿名")
    records=list((existing or {}).get("records",[]))
    entry=dict(scope=scope,origin=project,confirmed=confirmed,settings={})
    if scope!="global":entry.update(goal=goal,mode=mode)
    for pair in values:
        k,sep,v=pair.partition("=")
        check(sep and k in PREFS and v in PREFS[k],"不得记入私人文案、素材路径或无效偏好")
        entry["settings"][k]=v
    if shot:
        check(review and movie and review.get("accepted") is True and review["sha256"]==fingerprint(movie),
              "只可登记通过复审的成片中的拍法")
        check(plan and plan["mode"]==mode and plan["goal"]==goal and plan_hash(plan)==review.get("planHash"),"导演表不匹配")
        scene=next((s for s in plan["scenes"] if s["id"]==shot),None)
        check(scene and scene["task"] in TASKS and scene["verb"] in LANGUAGE,"缺有效镜头")
        entry["pattern"]=dict(task=scene["task"],verb=scene["verb"],style=plan["style"],
                              live=scene["live"],shape=scene["curves"])
    check(entry["settings"] or entry.get("pattern"),"没有可记忆的内容")
    records=[r for r in records if r!=entry]+[entry]
    return dict(version=VERSION,records=records)


def recall(bank,project,mode,goal):
    settings={};patterns=[]
    for phase in ("global","goal","project"):
        for r in bank["records"]:
            if r["scope"]!=phase:continue
            if phase!="project" and r.get("confirmed") is not True:continue
            if phase!="global" and (r["goal"]!=goal or r["mode"]!=mode):continue
            if phase=="project" and r["origin"]!=project:continue
            for k,v in r["settings"].items():
                check(k in PREFS and v in PREFS[k],"偏好项无效")
                settings[k]=v
            if r.get("pattern") and r["pattern"] not in patterns:patterns.append(r["pattern"])
    if patterns:settings["patterns"]=patterns
    return settings
