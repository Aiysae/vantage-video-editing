"""Create an editable Remotion project from a locked clock. Pure local file operations."""
from pathlib import Path
import subprocess
import json
import re
import shutil
import tempfile
from directing import SCRIPTS, MODES, VERSION, check, read, integer, file, local, fingerprint, probe


def srt(path,fps,total):
    data=file(path).read_text(encoding="utf-8-sig")
    def ts(x):
        m=re.fullmatch(r"([0-9]+):([0-5][0-9]):([0-5][0-9])[,.]([0-9]{3})",x)
        check(m is not None,"时间码错误："+x)
        h,m,s,ms=map(int,m.groups())
        return round((((h*60+m)*60+s)*1000+ms)*fps/1000)
    rows=[];end=0
    for block in re.split(r"\n[ \t]*\n+",data.strip()):
        arr=block.strip().splitlines()
        if arr and arr[0].strip().isdecimal():arr=arr[1:]
        check(len(arr)>=2,"字幕缺时间或台词："+block[:20])
        parts=re.split(r"\s*-->\s*",arr[0].strip())
        check(len(parts)==2,"SRT 时间箭头缺失")
        start,stop=map(ts,parts)
        check(end<=start<stop<=total, f"字幕重叠、过短或越界：{arr[0]} (片长 {total} 帧)")
        text=[re.sub(r"</?(i|b|u)>","",i.strip(),flags=re.I) for i in arr[1:] if i.strip()]
        check(text and len(text)<=3,"请把长字幕按语义拆行/拆句")
        rows.append(dict(start=start,end=stop,lines=text))
        end=stop
    return rows


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n"


def prepare(folder,layout,mode="live",route=None,source=None,voice=None,script=None,
            captions=None,assets=(),fps=30,show_source=False):
    """If called without a route this just scaffolds; a silent 30s template is not a locked VO."""
    check(mode in MODES and layout in ("16x9","9x16","9x16-fusion"),"未知模式或画幅")
    check(1<=integer(fps)<=120,"输出 fps 须在 1–120")
    d=Path(folder).expanduser().absolute()
    check(not d.is_symlink() and (not d.exists() or (d.is_dir() and not any(d.iterdir()))),
          "目标目录已有内容或为链接，请使用新的空目录；现有工程保持原样。")
    if route:
        check(route["mode"]==mode and route["layout"]==layout,"工程类型不一致")
        check(route["state"]=="ready","先锁声和检查音画长度再建工程；文案仍可单独 route 预判。")
        clock=route["clock"]
        duration=max(1,round(route["seconds"]*fps))
        if show_source:
            check(clock=="voice" and voice and source,"--show-source 要求 --voice 为主声，--source 为已校时底片")
            meta=route["source"]
            check(round((meta["video_s"] or meta["duration"])*fps)>=duration,"底片不够长，改做局部补镜或先定剪")
        main_sound=file(voice if clock=="voice" else source)
        q=subprocess.run(["ffmpeg","-v","info","-xerror","-nostdin","-i",str(main_sound),"-map","0:a:0",
                          "-af","volumedetect","-f","null","-"],capture_output=True,text=True)
        peak=re.search(r"max_volume:\s*(-?[\d.]+) dB",q.stderr)
        check(q.returncode==0 and peak and float(peak.group(1))>-80,
              "主音轨未检测到有效声音或无法完整解码，不能锁为定剪")
    else:
        clock="voice" if mode=="script" else "source"
        duration=900
    lines=srt(captions,fps,duration) if captions else []
    check(not (lines and clock=="source" and route and route["source"]["subtitle"]),
          "原片已有字幕轨，请先决定保留并重封装，不能默认覆盖。")
    skill=SCRIPTS.parent
    d.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".vantage-",dir=d.parent) as td:
        tmp=Path(td)/"ready"
        shutil.copytree(skill/"assets/remotion-template",tmp)
        for child in ("public/assets","out","audio","checks"):
            (tmp/child).mkdir(parents=True,exist_ok=True)
        shutil.copytree(skill/"components/fonts",tmp/"public/fonts")
        shutil.copy2(skill/"components/grain.png",tmp/"public/grain.png")
        shutil.copy2(skill/"design/tokens.json",tmp/"src/tokens.json")
        cfg=read(tmp/"project.json")
        cfg.update(width=1920 if layout=="16x9" else 1080,height=1080 if layout=="16x9" else 1920,
                   mode=mode,clock=clock,fps=fps,durationInFrames=duration,version=VERSION,
                   source="assets/source.mp4" if clock=="source" else "",voice="",references=[],
                   state="ready" if route else "scaffold",subtitle="external" if lines else "inspect",
                   inputs={})
        def add(origin,stem):
            p=file(origin)
            check(re.fullmatch(r"\.[A-Za-z0-9]{1,8}",p.suffix) is not None,"素材缺扩展名")
            fn="assets/"+stem+p.suffix.lower()
            destination=tmp/"public"/fn
            shutil.copyfile(p,destination)
            cfg["inputs"][fn]=fingerprint(destination)
            return fn
        if source:
            if clock=="source" or show_source:cfg["source"]=add(source,"source")
            else:cfg["references"].append(add(source,"roll-0"))
        if voice:
            if clock=="voice":cfg["voice"]=add(voice,"voice")
            else:cfg["references"].append(add(voice,"alternate"))
        for i,f in enumerate(assets,1):
            cfg["references"].append(add(f,"roll-"+str(i)))
        if script:
            shutil.copyfile(file(script),tmp/"script.txt")
        if lines:shutil.copyfile(file(captions),tmp/"subtitles.srt")
        (tmp/"project.json").write_text(encode(cfg),encoding="utf-8")
        (tmp/"src/captions.json").write_text(encode(lines),encoding="utf-8")
        check(not d.is_symlink() and (not d.exists() or not any(d.iterdir())),"创建过程中目标已改变")
        tmp.rename(d)
    return cfg


def bind(folder,plan):
    """Only replace the untouched blank data; never replace the user's composition or cuts."""
    d=Path(folder).resolve(strict=True)
    cfg=read(local(d,"project.json"))
    dest=d/"src/direction.json"
    check(not dest.is_symlink() and local(d,"src/direction.json")==dest,"工程数据不能是外部链接")
    check((cfg["fps"],cfg["durationInFrames"],cfg["mode"],cfg["clock"])==
          (plan["fps"],plan["frames"],plan["mode"],plan["clock"]),"用同一条定剪时轴导入，不自动拉伸")
    check((cfg["width"],cfg["height"])==(plan.get("width",cfg["width"]),plan.get("height",cfg["height"])),
          "画幅不一致，先重排安全区")
    # Keep existing 3.0 compositions readable; they predate validated counter layers.
    legacy=plan.get("version")=="3.0.0"
    check((legacy or plan.get("version") in ("3.1.0",VERSION)) and plan["scenes"],"需兼容的 plan 产物")
    check(not legacy or not any("meter" in x for x in plan["scenes"]),"带刻度的计划须用新版重新 plan")
    for key in ("source","voice"):
        if not cfg.get(key):continue
        source=local(d/"public",cfg[key])
        if cfg.get("state")=="ready":
            check(fingerprint(source)==cfg["inputs"].get(cfg[key]),"定剪输入已更换，先校时："+key)
    n=0
    for s in plan["scenes"]:
        check(n==s["start"]<=s["anchor"]<s["end"]<=plan["frames"],"不是完整的导演表")
        n=s["end"]
        if s.get("live"):
            check(cfg.get("source"),"缺原片底图：用 --show-source 显式校时，或改为非真人场并用 use_insert")
        check("meter" not in s or (s.get("insert") and not s.get("live")),"刻度不得脱离实拍或遮盖讲述者")
        if s.get("insert"):
            check(s["insert"].startswith("assets/"),"只读 public/assets 内本地素材")
            item=local(d/"public",s["insert"])
            check(s.get("decision") and s["decision"].get("pick"),"补镜未完成准入评审")
            selected=next(c for c in s["decision"]["ranked"] if c["id"]==s["decision"]["pick"])
            check(not selected["issues"] and selected["sha256"]==fingerprint(item),"补镜与通过的素材不一致")
            if "receipt" in selected:
                from medium import receipt
                check(receipt(d/"public",s["insert"],selected["sha256"])==selected["receipt"],
                      "网材来源信息变更，先重做选镜")
            if "motion" in selected:
                check(s.get("trim",0)==selected["trim"],"实拍起点变更，先重做选镜")
                check(s["end"]-s["start"]==selected["motion"]["span"] and cfg["fps"]==selected["motion"]["fps"],
                      "实拍区间变更，先重做选镜")
            check(selected.get("meter")==s.get("meter"),"数字层与选镜决策不一致")
            if "meter" in s:
                from medium import validate_meter
                check(selected.get("medium")=="hybrid" and "motion" in selected,"实拍刻度缺画面依据")
                check(selected["motion"].get("aspect")==s.get("insertAspect"),"补镜比例与选镜决策不一致")
                validate_meter(s["meter"],s["end"]-s["start"],cfg["fps"])
            if item.suffix.lower() not in (".png",".jpg",".jpeg",".webp"):
                duration=probe(item)["video_s"]
                check(duration>0 and round(duration*cfg["fps"])>=s["end"]-s["start"]+s.get("trim",0),
                      "补镜不足，禁止循环冒充新动作")
    check(n==plan["frames"],"收尾缺帧")
    blank=SCRIPTS.parent/"assets/remotion-template/src/direction.json"
    if read(dest)!=plan:
        check(dest.read_bytes()==blank.read_bytes(),"已有导演表，请保留该版并在副本迭代")
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=dest.parent,delete=False) as f:
            f.write(encode(plan))
        tmp=Path(f.name)
        try:
            check(dest.read_bytes()==blank.read_bytes(),"导入期间原稿已改变")
            tmp.replace(dest)
        finally:
            if tmp.exists():tmp.unlink()
    return dict(bound=len(plan["scenes"]),frames=n,sha256=fingerprint(dest),warnings=plan["alerts"])


if __name__=="__main__":
    import sys
    try:
        folder,layout,mode=sys.argv[1:]
        cfg=prepare(folder,layout,mode)
        print(f"Remotion project ready: {folder} ({layout}, {mode})")
        print("模板 900 帧仅占位。以实际定剪音轨校时，再制作与 npm run check。")
    except (OSError,ValueError) as e:
        sys.exit(str(e))
