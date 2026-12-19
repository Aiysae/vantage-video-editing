"""A private, portable player: relative media links, no telemetry, no uploads, no duplicated media."""
from pathlib import Path
from urllib.parse import quote
import json
import os
from directing import file, integer, check, read, probe, SCRIPTS, fingerprint


def spans(edl,count,rate):
    check(edl["fps"]==rate,"EDL 帧率与导出影片不符")
    check(edl.get("frames",edl.get("duration",count))==count,"EDL 长度与影片不符")
    clips=[]
    for r in edl["takes"]:
        a,b=integer(r["start"]),integer(r["end"])
        u=integer(r.get("a",r.get("src")))
        v=integer(r.get("b",r.get("srcEnd",u+b-a)))
        check(0<=a<b<=count and 0<=u<v and v-u==b-a,"对照只接受未换速的同源切片")
        clips.append((a,b,u))
    prev=0
    for a,b,_ in sorted(clips):
        check(prev<=a,"定剪区间重叠")
        prev=b
    check(clips,"没有可对应的原片区间")
    return sorted(clips)


def align(main,other,total,other_total,rate=30):
    """Resolve raw-frame intersection before constructing separate maps in both directions.
    Return [start,end,otherStart,exact]; missing footage is never labelled as the same shot.
    """
    links=[]
    for a,b,u in main:
        common=[]
        for c,d,v in other:
            lo=max(u,v);hi=min(u+b-a,v+d-c)
            if hi>lo:
                x=a+lo-u;y=a+hi-u;z=c+lo-v
                common.append((x,y,z))
        edges=sorted({i for x,y,z in common for i in (x,y)})
        for x,y in zip(edges,edges[1:]):
            matches=[z+x-i for i,j,z in common if i<=x and y<=j]
            if not matches:continue
            # Re-used source frames: prefer the nearest chronological occurrence.
            z=min(matches,key=lambda t:abs(t/other_total-x/total))
            links.append([x,y,z,True])
    check(links,"两片没有共用的原片帧")
    # Do not jump a whole sentence for a few frames of overlapping source handles.
    # A short, remote intersection with no adjacent match is a cut edge, not a replay.
    solid=[]
    for i,(x,y,z,t) in enumerate(links):
        delta=z-x
        left=links[i-1] if i else None
        right=links[i+1] if i+1<len(links) else None
        far=lambda q: q is None or abs(q[2]-q[0]-delta)>max(8,rate*.75)
        if (len(links)>1 and y-x<=max(3,round(.20*rate)) and
            abs(z-other_total*x/total)>max(12,rate) and far(left) and far(right)):
            continue
        solid.append([x,y,z,t])
    links=solid or links
    result=[];last=0;prev=0
    for x,y,z,t in links+[[total,total,other_total,False]]:
        if x>last:
            # If both have pauses here, walk only the common length then hold nearest.
            m=min(x-last,max(0,z-prev))
            if m:result.append([last,last+m,prev,False])
            if x-last>m:result.append([last+m,x,max(0,min(z-1,other_total-1)),False,0])
        if y>x:result.append([x,y,z,t])
        last=y;prev=z+y-x
    check(result[0][0]==0 and result[-1][1]==total,"对照映射未覆盖全片")
    return result


def pair(spec,base,folder):
    meta=[];edls=[]
    for side in ("old","new"):
        m=spec[side]
        p=file(base/m["file"])
        check(p.suffix.lower() in (".mp4",".mov",".webm",".m4v"),"只接收本地视频")
        src=probe(p)
        check(src["video"] and src["audio"] and src["frames"]>0 and src["fps"]>0,"需要有声常帧率影片")
        url=quote(Path(os.path.relpath(str(p),str(folder))).as_posix(),safe="/.-")
        meta.append(dict(label=m["label"],url=url,frames=src["frames"],fps=src["fps"],
                         width=src["width"],height=src["height"]))
        edls.append(read(base/m["edl"]) if m.get("edl") else None)
    old,new=meta;duration=old["frames"];other=new["frames"]
    check(abs(old["fps"]-new["fps"])<.0001,"请先统一对照片的帧时基")
    check(old["width"]*new["height"]==new["width"]*old["height"],"请先统一画幅")
    if any(edls):
        check(all(edls),"两份剪辑表缺一不可")
        a,b=edls
        check(not a.get("sha256") or not b.get("sha256") or a["sha256"]==b["sha256"],"不是同一原片")
        x=spans(a,duration,old["fps"]);y=spans(b,other,new["fps"])
        maps=[align(x,y,duration,other,old["fps"]),align(y,x,other,duration,new["fps"])]
        clock="原片帧"
    else:
        check(duration==other,"片长不等，必须按原片 EDL 对齐，不得拉伸")
        maps=[[[0,duration,0,True]],[[0,duration,0,True]]]
        clock="同一时间码"
    chapters=spec["chapters"]
    prev=-1;points=[]
    for c in chapters:
        check(prev<integer(c["frame"])<other,"对照点应在新版影片内且按时间递增")
        prev=c["frame"]
        points.append({"frame":prev,"label":str(c["label"]),"note":str(c["note"])})
    check(points and points[0]["frame"]==0,"首个对照点从第 0 帧开始")
    return dict(name=str(spec["name"]),kind=str(spec["kind"]),media=meta,maps=maps,clock=clock,chapters=points)


def publish(config,page):
    conf=file(config);spec=read(conf)
    p=Path(page).absolute()
    check(p.suffix.lower()==".html" and not p.exists() and not p.is_symlink(),"请使用新 HTML 路径")
    data=dict(title=str(spec.get("title","新旧对照")),pairs=[pair(x,conf.parent,p.parent) for x in spec["pairs"]])
    check(data["pairs"],"至少一对影片")
    raw=json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    template=(SCRIPTS.parent/"assets/screening.html").read_text(encoding="utf-8")
    check(template.count("%%FILMS%%")==1,"播放器模板缺少数据入口")
    page=template.replace("%%FILMS%%",raw)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x",encoding="utf-8") as f:f.write(page)
    return dict(pairs=len(data["pairs"]),sha256=fingerprint(p),
                sharedFrames=[sum(y-x for x,y,z,exact,*_ in f["maps"][1] if exact) for f in data["pairs"]],
                note="本地对照，不嵌入影片。请保持相对目录结构；未匹配的停顿会另行标出。")
