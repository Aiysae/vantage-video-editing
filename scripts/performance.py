"""Performance and sound cues. All detections are review hints, not emotions or identities."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import json
import math
import statistics
import subprocess
from directing import check, number, integer, file, fingerprint, probe, frames_of, scaled_rect, SCRIPTS, read


def track(source,fps=30,hz=8):
    check(1<=hz<=min(30,fps) and fps<=120,"采样频率 1–30 且不超过输出 fps")
    p=file(source)
    info=probe(p)
    check(info["width"] and info["height"],"缺少画面")
    scale=640/max(info["width"],info["height"])
    w,h=[max(2,round(info[k]*scale/2)*2) for k in ("width","height")]
    with TemporaryDirectory(prefix="vantage-actor-") as tmp:
        exe=Path(tmp)/"performer"
        subprocess.run(["xcrun","swiftc","-O",str(SCRIPTS/"performer.swift"),"-o",str(exe)],check=True)
        cmd=["ffmpeg","-nostdin","-v","error","-xerror","-threads","3","-i",str(p),
             "-map","0:v:0","-vf",f"fps={hz}:round=near,scale={w}:{h}:flags=bicubic",
             "-pix_fmt","bgra","-f","rawvideo","-"]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE) as ff:
            try:
                res=subprocess.run([str(exe),str(w),str(h),str(fps),str(hz)],
                                   stdin=ff.stdout,stdout=subprocess.PIPE,check=True)
            finally:
                ff.stdout.close()
            check(ff.wait()==0,"ffmpeg 人物采样中断")
    rows=[json.loads(x) for x in res.stdout.splitlines()]
    check(rows and all(0<=r["frame"] and "hands" in r for r in rows),"无有效人物轨迹")
    for r in rows:
        if r.get("face"):scaled_rect(r["face"])
        for hbox in r["hands"]:scaled_rect(hbox)
    valid=[r for r in rows if r.get("face")]
    typical=statistics.median([r["face"][2] for r in valid]) if valid else 0
    openings=[r["aperture"] for r in valid if r.get("aperture") is not None]
    usual=statistics.median(openings) if openings else 0
    for r in rows:
        r["hints"]=[]
        if r.get("hands"):r["hints"].append("gesture")
        if r.get("people",0)>1:r["hints"].append("multiple")
        if r.get("aperture",usual)<usual*.53:r["hints"].append("check-blink")
        if abs(r.get("yaw",0))>.20:r["hints"].append("turn")
        if not r.get("face"):r["hints"].append("no-face")
        elif r["face"][2]>1.10*typical:r["hints"].append("closer")
        if r.get("motion",0)>.13:r["hints"].append("check-edge")
        if r.get("mouth",0)>.045:r["hints"].append("check-lips")
    return dict(space="source",fps=fps,sample_hz=hz,width=info["width"],height=info["height"],
                sha256=fingerprint(p),detected=len(valid),gestures=sum(bool(r['hands']) for r in rows),samples=rows)


def transform(actor,spans):
    """Source frames -> final frames. Each EDL span can describe a different crop."""
    check(actor["space"]=="source","不要二次变换")
    out=[]
    last=0
    for s in spans:
        a,b=integer(s["start"]),integer(s["end"])
        check(last<=a<b,"EDL 输出段重叠或倒序")
        last=b
        if "src" not in s:continue
        u=integer(s["src"]);v=integer(s.get("srcEnd",u+b-a))
        check(0<=u<v,"EDL 源边界错误")
        x,y,w,h=scaled_rect(s.get("crop",[0,0,1,1]))
        def box(t):
            if not t:return None
            i,j,l,m=scaled_rect(t)
            l=min(x+w,i+l)-max(x,i);m=min(y+h,j+m)-max(y,j)
            if l<=0 or m<=0:return None
            return [(max(i,x)-x)/w,(max(j,y)-y)/h,l/w,m/h]
        frozen=s.get("freeze") is True
        samples=actor["samples"]
        if frozen:
            check(v-u==1 and samples,"停帧需要明确的一帧和可用轨迹")
            row=min(samples,key=lambda v:abs(v["frame"]-u))
            if abs(row["frame"]-u)>math.ceil(actor["fps"]/actor["sample_hz"]):continue
            step=max(1,round(actor["fps"]/actor["sample_hz"]))
            samples=[dict(row,frame=u,offset=q-a) for q in range(a,b,step)]
        for r in samples:
            if u<=r["frame"]<v:
                new={**r,"sourceFrame":r["frame"],"frame":min(b-1,a+round((r["frame"]-u)*(b-a)/(v-u)))}
                if frozen:
                    new["frame"]=a+new.pop("offset")
                    new["frozen"]=True
                new["face"]=box(r.get("face"))
                new["hands"]=[t for t in map(box,r.get("hands",[])) if t is not None]
                if r.get("eyes"):
                    new["eyes"]=[[(l-x)/w,(m-y)/h] for l,m in r["eyes"] if x<=l<=x+w and y<=m<=y+h]
                out.append(new)
    return dict(space="output",fps=actor["fps"],sample_hz=actor["sample_hz"],sourceSha256=actor["sha256"],samples=out)


def rhythm(voice, plan):
    """10 ms RMS, actual silence ranges and peak near a marked word. Never modify the VO."""
    import numpy as np
    p=file(voice)
    fps=plan['fps']
    wave=subprocess.check_output(["ffmpeg","-v","error","-nostdin","-xerror","-i",str(p),"-map","0:a:0","-ac","1","-ar","16000","-f","f32le","-"])
    data=np.frombuffer(wave,dtype="<f4")
    check(len(data)>160 and abs(len(data)/16000-plan["frames"]/fps)<=max(.05,1/fps),
          "配音长度与分镜不符，勿自动变速")
    raw=data[:len(data)//160*160].reshape(-1,160)
    db=10*np.log10(np.mean(raw**2,axis=1)+1e-11)
    check(float(np.max(db))>-75,"无有效声能：请确认输入的是配音干声")
    threshold=max(-62,min(-34,float(np.percentile(db,82))-21))
    silence=db<threshold
    edges=np.flatnonzero(np.diff(np.r_[False,silence,False].astype(int)))
    quiet=[[round(a*fps/100),round(b*fps/100)] for a,b in edges.reshape(-1,2) if b-a>=12]
    result=[]
    for row in plan["scenes"]:
        n=row["anchor"]
        a=max(0,round(max(row["start"]/fps,n/fps-.24)*100))
        b=min(len(db),round(min(row["end"]/fps,n/fps+.24)*100))
        voiced=b>a and np.max(db[a:b])>=threshold
        crest=round((a+int(np.argmax(db[a:b])))*fps/100) if voiced else None
        pauses=[s for s in quiet if s[0]<row["end"] and s[1]>row["start"]]
        result.append(dict(id=row["id"],anchor=n,crest=crest,pauses=pauses,
                           listen=[max(0,n-round(1.3*fps)),min(plan["frames"],n+round(1.1*fps))]))
    return dict(voiceHash=fingerprint(p),fps=fps,gate=round(threshold,1),pauses=quiet,
                note="峰值仅供复听定位，非词级语义重音；重音以原声和标注为准。",events=result)

def moments(actor,plan,voice):
    """Annotate the two sides of an edit rather than cutting through a gesture or blink.
    Eye geometry = location, not the person's emotion, intent, gaze target or identity.
    """
    from directing import overlap
    check(actor["space"]=="output" and actor["fps"]==plan["fps"],"请先做 EDL 与推拉映射")
    acoustic=rhythm(voice,plan)
    fps=plan["fps"];pad=round(fps*.20)
    gap=math.ceil(fps/actor["sample_hz"])
    face=actor["samples"]
    result=[]
    for i,s in enumerate(plan["scenes"]):
        if not s["live"]:continue
        start,end=s["start"],s["end"]
        rows=[x for x in face if start<=x["frame"]<end]
        sub=s.get("subtitle",[0,.72 if plan.get("height",1080)>plan.get("width",1920) else .765,1,.22])
        collisions=[x["frame"] for x in rows if any(overlap(t,sub)>.003 for t in x.get("hands",[]))]
        edges=[]
        for label,frame in (("in",start),("anchor",s["anchor"]),("out",end-1)):
            near=[x for x in face if abs(x["frame"]-frame)<=pad]
            reasons=[]
            quiet=any(a<=frame<b for a,b in acoustic["pauses"])
            if not near or min(abs(x["frame"]-frame) for x in near)>gap:reasons.append("untracked")
            else:
                row=min(near,key=lambda x:abs(x["frame"]-frame))
                reasons.extend(row.get("hints",[]))
                if "check-lips" in reasons and not quiet:reasons.append("listen-edge")
                if any(x.get("hands") for x in near) and not row.get("hands"):reasons.append("gesture-edge")
            edges.append(dict(at=label,frame=frame,tags=reasons,quiet=quiet,
                              inspect=[max(0,frame-pad),min(plan["frames"],frame+pad+1)]))
        eyes=[point for r in rows for point in r.get("eyes",[])]
        center=[round(statistics.median(t),4) for t in zip(*eyes)] if eyes else []
        result.append(dict(id=s["id"],review=edges,subtitleHandFrames=collisions,medianEyeXY=center,
                           handSamples=sum(bool(r.get("hands")) for r in rows)))
    return dict(voiceHash=acoustic["voiceHash"],fps=fps,scenes=result,
                note="只提示要回放的时段。保留表演、问句和必要呼吸；手进入字区时先看真实遮挡，必要时换落点。")

def compose_camera(actor,moves,width,height):
    """Map a top-left-origin translate(px) scale(z) path to actual display geometry."""
    check(actor["space"]=="output","先从源片做一次 EDL 变换")
    check(not actor.get("camera"),"镜头运动已应用")
    check(min(integer(width),integer(height))>0,"需最终画幅")
    check(moves and isinstance(moves,list),"缺逐帧相机路径")
    rows=[]
    for r in actor["samples"]:
        f=r["frame"]
        check(f<len(moves) and len(moves[f])>=3,"缺镜头参数或不足三项")
        px,py,z=map(number,moves[f][:3])
        check(z>0,"缩放必须为正")
        def dot(q):return [q[0]*z+px/width,q[1]*z+py/height]
        def rect(t):
            if not t:return None
            x,y,w,h=scaled_rect(t)
            a,b=dot([x,y]);c,d=dot([x+w,y+h])
            a,b=max(a,0),max(b,0);c,d=min(c,1),min(d,1)
            if a>=c or b>=d:return None
            return [a,b,c-a,d-b]
        points=[dot(t) for t in r.get("eyes",[])]
        rows.append(dict(r,face=rect(r.get("face")),hands=list(filter(None,map(rect,r.get("hands",[])))),
                         eyes=[p for p in points if min(p)>=0 and max(p)<=1]))
    return dict(actor,samples=rows,width=width,height=height,camera=True)
