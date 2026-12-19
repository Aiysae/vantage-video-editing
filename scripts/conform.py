"""Validate single-camera cuts and render a review proxy, not a replacement for source footage."""
from pathlib import Path
import math
import subprocess
import tempfile
from directing import check, integer, scaled_rect, probe, file, fingerprint


def normalize(edl):
    fps=integer(edl["fps"])
    check(1<=fps<=120,"EDL fps 应为定剪整数帧率")
    rows=[]
    for s in edl["takes"]:
        t=dict(s)
        if "a" in s:t["src"]=s["a"]
        if "b" in s:t["srcEnd"]=s["b"]
        t["srcEnd"]=t.get("srcEnd",t["src"]+t["end"]-t["start"])
        rows.append(t)
    for seg in edl.get("holds",[]):
        f=integer(seg["source_frame"])
        rows.append(dict(seg,src=f,srcEnd=f+1,freeze=True))
    last=0
    for row in sorted(rows,key=lambda x:x["start"]):
        a,b,u,v=(integer(row[k]) for k in ("start","end","src","srcEnd"))
        check(last==a<b and 0<=u<v,"EDL 有缺帧、倒序或重叠")
        last=b
        if row.get("crop"):scaled_rect(row["crop"])
    check(rows and last==integer(edl["frames"]),"EDL 未覆盖全片")
    return sorted(rows,key=lambda x:x["start"])


def proxy(source,edl,out):
    """Refer to normalized source frames (same fps as edit). No speech stretching."""
    movie=file(source)
    m=probe(movie)
    check(m["audio"] and m["video"],"需要真人画面与同期声")
    if edl.get("sha256"):check(fingerprint(movie)==edl["sha256"],"不是 EDL 对应的原片")
    path=Path(out).absolute()
    check(path.suffix.lower()==".mp4" and not path.exists() and not path.is_symlink(),"请给出新 MP4 路径")
    rows=normalize(edl)
    check(1<=len(rows)<=300,"粗剪最多 300 段，长片先分章")
    fps=edl["fps"];samples=48000
    limit=round(fps*(m["video_s"] or m["duration"]))
    path.parent.mkdir(exist_ok=True,parents=True)
    wide=m["width"]>=m["height"]
    small=max(2,round(960*min(m["width"],m["height"])/max(m["width"],m["height"])/2)*2)
    width,height=(960,small) if wide else (small,960)
    concat=[];segments=[]
    # Seek and render in bounded chunks; concat lossless audio to avoid a priming gap per edit.
    with tempfile.TemporaryDirectory(prefix="vantage-cut-",dir=path.parent) as tmp:
        for i,r in enumerate(rows):
            u,v,a,b=[r[k] for k in ("src","srcEnd","start","end")]
            hold=r.get("freeze")
            check(0<=u<v<=limit and (hold or b-a==v-u),"此粗剪不做换速或超出素材的剪切")
            check(not r.get("crop") or r.get("crop")==[0,0,1,1],"粗剪保持全幅，最终构图在原片上完成")
            n=round(b*samples/fps)-round(a*samples/fps)
            part=Path(tmp)/f"cut-{i:04d}.mov"
            # Decode from the head to keep the original presentation grid, including VFR phone clips.
            video=f"[0:v:0]fps={fps},trim=start_frame={u}:end_frame={v},setpts=PTS-STARTPTS,scale={width}:{height},setsar=1"
            if hold:
                video+=f",loop=loop={b-a-1}:size=1:start=0,trim=end_frame={b-a},setpts=N/({fps}*TB)"
                sound=f"anullsrc=r={samples}:cl=stereo,atrim=end_sample={n}"
            else:
                offset=round(u*samples/fps)
                sound=(f"[0:a:0]aresample={samples}:async=1:first_pts=0,atrim=start_sample={offset}:end_sample={offset+n},"
                       f"asetpts=PTS-STARTPTS,afade=t=in:ss=0:ns={min(n,96)},afade=t=out:ss={max(0,n-96)}:ns={min(n,96)}")
            chain=video+"[v];"+sound+"[a]"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-threads","3","-i",str(movie),
                            "-filter_complex",chain,"-map","[v]","-map","[a]","-c:v","libx264","-crf","15",
                            "-preset","veryfast","-threads","3","-pix_fmt","yuv420p","-bf","0","-c:a","pcm_s16le",
                            "-ar",str(samples),"-ac","2","-n",str(part)],check=True)
            t=probe(part)
            check(t["frames"]==b-a and abs(t["audio_s"]-n/samples)<.002,f"第{i+1}段，{t['frames']}/{b-a} 帧，{t['audio_s']:.5f}/{n/samples:.5f} 秒，缺少源帧或声轨，未拼接")
            segments.append(str(part.name))
        listing=Path(tmp)/"cuts.txt"
        listing.write_text("".join("file '"+p+"'\n" for p in segments),encoding="utf-8")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-f","concat","-safe","1","-i",str(listing),
                        "-map","0:v:0","-map","0:a:0","-c:v","copy","-af","asetpts=N/SR/TB","-c:a","aac",
                        "-b:a","192k","-movflags","+faststart","-n",str(path)],check=True)
    info=probe(path)
    check(info["frames"]==edl["frames"] and abs(info["audio_s"]-edl["frames"]/fps)<=.05,"粗剪时轴偏移")
    return dict(sha256=fingerprint(path),frames=info["frames"],seconds=info["duration"],segments=len(rows),
                note="粗剪预览，停帧补静音。正式剪辑仍用原片、自然环境声和锁定映射。")
