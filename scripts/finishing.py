"""Frame-addressed protection, listening draft and bounded editorial revisions."""
from copy import deepcopy
from pathlib import Path
import math
import subprocess
from directing import check, scaled_rect, expand, integer, number, fingerprint, strength, read


def union(rects):
    boxes=[scaled_rect(x) for x in rects]
    l,t=min(x[0] for x in boxes),min(x[1] for x in boxes)
    r,b=max(x[0]+x[2] for x in boxes),max(x[1]+x[3] for x in boxes)
    return [round(v,6) for v in (l,t,r-l,b-t)]


def protect(plan,effects,actor=None):
    """Add restoration masks only when there is FX. A missing live track restores the whole frame."""
    out=deepcopy(effects)
    rate,total=plan["fps"],plan["frames"]
    size=[plan.get("width",1920),plan.get("height",1080)]
    check(out["version"]==1 and out.get("fps",rate)==rate and out.get("size",size)==size,"光效计划时基或尺寸不符")
    out.update(fps=rate,size=size)
    cues=out["cues"]
    for c in cues:
        check(0<=integer(c["start"])<integer(c["end"])<=total,"光效越界")
        if "rect" in c:scaled_rect(c["rect"])
    active=[(c["start"],c["end"]) for c in cues if c.get("kind")!="protect"]
    if actor:
        check(actor["space"]=="output" and actor["fps"]==rate and actor["sample_hz"]>0,
              "保护区必须使用定剪、推拉和重构后的画面坐标")
    old={(c["start"],c["end"],tuple(c["rect"])) for c in cues if c["kind"]=="protect" and
         c.get("strength")==1 and c.get("in")==0 and c.get("out")==0 and c.get("dark",0)==0 and c.get("rect")}
    def on(a,b):return any(x<b and y>a for x,y in active)
    def shield(a,b,rect,feather=.02):
        if not on(a,b) or (a,b,tuple(rect)) in old:return
        cues.append({"kind":"protect","start":a,"end":b,"rect":rect,
                     "in":0,"out":0,"strength":1,"dark":0,"feather":feather})
        old.add((a,b,tuple(rect)))
    for s in plan["scenes"]:
        a,b=s["start"],s["end"]
        if not on(a,b):continue
        sub=s.get("subtitle") or ([0,.705,1,.295] if size[1]>size[0] else [0,.745,1,.255])
        shield(a,b,expand(sub,.015,.018),.015)
        for rect in s.get("protect",[]):shield(a,b,expand(rect))
        if not s.get("live"):continue
        if not actor:
            shield(a,b,[0,0,1,1],0)
            continue
        pad=max(1,math.ceil(rate/actor["sample_hz"]))
        samples=[r for r in actor["samples"] if a-pad<=r["frame"]<b+pad]
        for start in range(a,b,pad*2):
            end=min(b,start+pad*2)
            if not on(start,end):continue
            rows=[r for r in samples if start-pad<=r["frame"]<end+pad]
            faces=[r["face"] for r in rows if r.get("face")]
            if not faces or any(not r.get("face") or r.get("people",1)>1 for r in rows) or any(
                    min(abs(f-r["frame"]) for r in rows)>pad for f in (start,end-1)):
                shield(start,end,[0,0,1,1],0)
                continue
            shield(start,end,union([expand(r,max(.03,r[2]*.17),max(.06,r[3]*.28)) for r in faces]))
            hands=[expand(h,.047,.06) for r in rows for h in r.get("hands",[])]
            if hands:shield(start,end,union(hands))
    level=0
    for _,delta in sorted([(c["start"],1) for c in cues]+[(c["end"],-1) for c in cues]):
        level+=delta;check(level<=24,"保护后重叠光效超过 24，请减少光效，不得删除保护区")
    return out


def revise(plan,notes):
    """Restrict changes to the diagnosed shot. Never shift a word or retime voice."""
    obj=deepcopy(plan)
    history=[]
    check(notes,"没有修订意见")
    for n in notes:
        at=integer(n["frame"])
        target=next((s for s in obj["scenes"] if s["start"]<=at<s["end"]),None)
        check(target and target["id"]==str(n["id"]),"帧号不属于指定场次")
        check(isinstance(n.get("reason"),str) and len(n["reason"].strip())>=3,"需要具体问题")
        before=deepcopy(target)
        change=n["action"]
        if change=="clear":
            target.pop("hero",None)
            if "placement" in target:target["placement"].update(slot="off",rect=None,review=True)
        elif change=="duck":
            target["curves"]["music"]=max(1,target["curves"]["music"]-1)
        elif change=="simplify":
            target["curves"]["visual"]=max(1,target["curves"]["visual"]-1)
            target["energy"]=max(1,target["energy"]-1)
        elif change=="hold":
            wanted=integer(n["frames"])
            check(target["hold"]<wanted<=target["end"]-target["start"],"要求的停留超过本场，改跨镜衔接")
            target["anchor"]=min(target["anchor"],target["end"]-wanted)
            target.update(hold=wanted,anchorType="revised")
        elif change=="protect":
            r=scaled_rect(n["rect"])
            arr=target.setdefault("protect",[])
            if r not in arr:arr.append(r)
        else:raise ValueError("只能执行 clear/duck/simplify/hold/protect")
        check(target!=before,"修订没有改变结果，不得标为已处理")
        changed={k:[before.get(k),target.get(k)] for k in set(target)|set(before) if before.get(k)!=target.get(k)}
        history.append(dict(id=target["id"],action=change,frame=at,reason=n["reason"],
                            changes={k:changed[k] for k in sorted(changed)},
                            render=[max(0,target["start"]-round(plan["fps"]*.5)),
                                    min(plan["frames"],target["end"]+round(plan["fps"]*.5))],
                            state="needs-render"))
    obj["changes"]=obj.get("changes",[])+history
    return obj


def shape(plan,voice,bed,out):
    """Shape an ALREADY aligned, licensed score; output only a new music stem (no duplicated voice)."""
    import numpy as np
    path=Path(out)
    check(path.suffix.lower()==".wav" and not path.exists() and not path.is_symlink(),"请给新 WAV 名")
    sr=48000
    rate=plan["fps"];frames=plan["frames"]
    n=round(frames*sr/rate)
    def load(p,ch):
        raw=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(Path(p).resolve()),
               "-map","0:a:0","-ar",str(sr),"-ac",str(ch),"-f","f32le","-"])
        x=np.frombuffer(raw,dtype="<f4").reshape(-1,ch)
        check(abs(len(x)-n)<=max(round(sr/rate),1024),"需先定剪等长的音乐与口播，不自动循环或变速")
        check(np.isfinite(x).all() and abs(x).max()>.0002,"无可用声音")
        return np.pad(x[:n],((0,max(0,n-len(x))),(0,0)))
    vo=load(voice,1)[:,0]
    score=load(bed,2)
    hop=480
    chopped=np.pad(vo,(0,(-n)%hop)).reshape(-1,hop)
    rms=10*np.log10(np.mean(chopped**2,axis=1)+1e-12)
    gate=max(-60,min(-34,float(np.percentile(rms,85))-19))
    onset=np.clip((rms-gate)/9,0,1)
    # 70ms pre-roll, 220ms release; an edit never changes the VO.
    padded=np.pad(onset,(22,7))
    wide=np.maximum.reduce([padded[i:i+len(onset)] for i in range(30)])
    active=np.convolve(np.pad(wide,(6,6),mode="edge"),np.ones(13)/13,mode="valid")
    contour=np.full_like(active,np.nan)
    for s in plan["scenes"]:
        k=strength(s["curves"]["music"])
        a,b=[round(s[key]*100/rate) for key in ("start","end")]
        if s["end"]==frames:b=len(contour)
        contour[a:b]=(-7,-4,-2,0,1.2)[k-1]
    check(np.isfinite(contour).all(),"音乐曲线有空档")
    smoothed=np.convolve(np.pad(contour,(11,11),mode="edge"),np.ones(23)/23,mode="valid")
    gain=smoothed-3.5*active
    # Interpolate sample gain in small chunks to avoid full-length double precision buffers.
    indices=np.arange(len(gain))
    for start in range(0,n,sr*5):
        end=min(n,start+sr*5)
        level=np.interp(np.arange(start,end)/hop,indices,gain)
        score[start:end]*=(10**(level*.05))[:,None]
    peak=float(np.abs(score).max())
    if peak>.946:score*=.946/peak
    path.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(["ffmpeg","-nostdin","-n","-v","error","-f","f32le","-ar",str(sr),"-ac","2","-i","-",
                    "-c:a","pcm_s24le",str(path)],input=score.astype("<f4",copy=False).tobytes(),check=True)
    return dict(samples=n,hz=sr,channels=2,voiceHash=fingerprint(voice),musicHash=fingerprint(bed),
                result=fingerprint(path),curveDb=[round(float(gain.min()),2),round(float(gain.max()),2)],
                note="只输出音乐分轨。与原声和拟音混合后再做响度、真峰值与原速复听。")
