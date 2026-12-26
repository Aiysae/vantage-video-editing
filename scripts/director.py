#!/usr/bin/env python3
"""Vantage 3.1 local CLI. No automatic uploads, publishing, installs, or mutation of input media."""
import sys
sys.dont_write_bytecode = True
import argparse
from pathlib import Path
import subprocess
import json
from directing import VERSION, GOALS, MODES, LOOKS, TASKS, check, read, write, route, compile_plan
from studio import prepare, bind
from performance import track, transform, rhythm, moments
from conform import proxy, normalize
from finishing import protect, revise, shape
from screening import WINDOWS, SCOPES, inspect, duel, compare_repair, verdict, store_preference, recall


def opt(path):
    return read(path) if path else None


def cli():
    root=argparse.ArgumentParser(description="Vantage "+VERSION+" · 从声音时间线到选镜、同轴试剪和复看")
    root.add_argument("--version",action="version",version="Vantage "+VERSION)
    cmds=root.add_subparsers(dest="name",required=True)

    def command(name,desc,*args):
        c=cmds.add_parser(name,help=desc,description=desc)
        for key in args:c.add_argument(key)
        c.add_argument("--out",help="新 JSON 文件；默认标准输出")
        return c

    def identity(c,required=True):
        c.add_argument("--mode",required=True,choices=MODES)
        c.add_argument("--goal",required=True,choices=tuple(GOALS))
        c.add_argument("--project-id",required=required,help="匿名工程代号；不存客户名和路径")
    c=command("route","识别文案/真人/混合，锁定时钟后可选建工程")
    for n in ("source","script","voice","captions","project"):c.add_argument("--"+n)
    c.add_argument("--show-source",action="store_true",help="配音为主声时，显式把校时原片设为静音底图")
    c.add_argument("--asset",action="append",default=[])
    c.add_argument("--authority",choices=["source","voice"])
    c.add_argument("--layout",choices=("auto","16x9","9x16"),default="auto")
    c.add_argument("--fps",type=int,default=30)
    c=command("plan","将编辑写的语义分镜编译为有时间码的导演表","board")
    identity(c,False)
    c.add_argument("--style",choices=tuple(LOOKS))
    c.add_argument("--actor",help="映射到成片裁切后的轨迹")
    c.add_argument("--memory",help="只读用户指定的本地偏好")
    c.add_argument("--root",help="素材根目录，默认分镜所在位置")
    command("bind","只向未填写的模板导入导演表","project","plan")
    c=command("rank","逐候选实拍、图解与混合选镜，核实片段和刻度","candidates")
    c.add_argument("--task",required=True,choices=TASKS)
    c.add_argument("--root")
    c=command("track","本地 Apple Vision 原片跟踪，非 Mac 改用人工区域","source")
    c.add_argument("--fps",type=int,default=30)
    c.add_argument("--hz",type=int,default=8)
    c=command("map","把原片轨迹按 EDL 与裁切映射到定剪","actor","edl")
    c.add_argument("--camera",help="逐帧 [dx,dy,scale]，原点左上")
    c.add_argument("--size",type=int,nargs=2,metavar=("W","H"))
    command("moments","查看切点两侧的口型、眨眼、手势与声能提示","actor","plan","voice")
    command("roughcut","从原片 EDL 生成新粗剪预览，不做口播变速","source","edl","movie")
    command("rhythm","原声实测停顿与峰值复听区间","voice","plan")
    command("shape","按配音、乐句曲线输出等长新音乐分轨，不改人声","voice","music","plan","wav")
    c=command("protect","按字幕与动态区域生成带保护的 Metal 计划","plan","effects")
    c.add_argument("--actor")
    c=command("duel","核对同一试剪窗口是否真的有两种版本","a","b")
    c.add_argument("--role",choices=WINDOWS,required=True)
    c.add_argument("--start",type=int,required=True)
    c.add_argument("--focus",choices=("visual","sound","both"),default="visual")
    c.add_argument("--plan")
    c=command("review","逐帧解码、采样巡查、响度与字幕检查","movie")
    c.add_argument("--plan")
    c.add_argument("--captions")
    c.add_argument("--picture-only",action="store_true",help="仅限无声中间画面，不作为交付")
    command("repair","按场次与帧号生成新版导演表和重渲染范围","plan","notes")
    c=command("recheck","对选定修订区间比较重渲染前后的实际画面或声音","a","b","plan")
    c.add_argument("--index",type=int,default=-1)
    c.add_argument("--focus",choices=("visual","sound"),default="visual")
    c=command("accept","验证三段试剪、五轮审片、三类减法与修订的事实记录","scan","decisions")
    c.add_argument("--recheck",action="append",default=[],help="所有 repair 改动的复看结果，可多次指定")
    c.add_argument("--trial",action="append",required=True,help="duel 输出，指定三次")
    c.add_argument("--plan",required=True)
    c.add_argument("--board",type=Path,help="默认取导演表同目录的 storyboard.json")
    c.add_argument("--root",type=Path,help="与 plan 相同的素材根目录")
    c=command("learn","只记录结构化偏好或通过复审的拍法，不写入公共 Skill")
    identity(c)
    c.add_argument("--base")
    c.add_argument("--scope",choices=SCOPES,default="project")
    c.add_argument("--set",action="append",default=[])
    c.add_argument("--confirmed",action="store_true",help="仅当用户明确确认了长期偏好时指定")
    for n in ("shot","plan","review","movie"):c.add_argument("--"+n)
    c=command("recall","按项目、任务、适用范围读取偏好","memory")
    identity(c)
    command("compare","生成本地同帧/同句双屏放映页","spec","page")
    return root.parse_args()


def execute(a):
    n=a.name
    if n=="route":
        d=route(a.source,a.script,a.voice,a.asset,a.authority,a.layout)
        check(not a.show_source or a.project,"--show-source 用于创建 --project")
        if a.project:
            if a.show_source:
                d["alerts"]=[x for x in d["alerts"] if "--show-source" not in x]
            d["config"]=prepare(a.project,d["layout"],d["mode"],d,a.source,a.voice,a.script,a.captions,a.asset,a.fps,a.show_source)
            d["referenceCount"]=len(d["config"]["references"])
        elif a.captions:
            from studio import srt
            check(d["seconds"],"先锁声再校验字幕")
            d["captionCount"]=len(srt(a.captions,a.fps,round(a.fps*d["seconds"])))
        return d
    if n=="plan":
        check(not a.memory or a.project_id,"读偏好请指定 --project-id")
        prefs=recall(read(a.memory),a.project_id,a.mode,a.goal) if a.memory else {}
        return compile_plan(read(a.board),a.mode,a.goal,a.style,opt(a.actor),prefs,a.root or Path(a.board).resolve().parent)
    if n=="bind":return bind(a.project,read(a.plan))
    if n=="rank":
        from directing import rank
        c=read(a.candidates)
        return rank(c["candidates"],a.task,c,a.root or Path(a.candidates).resolve().parent)
    if n=="track":return track(a.source,a.fps,a.hz)
    if n=="map":
        actor,edl=read(a.actor),read(a.edl)
        if isinstance(edl,list):
            check(not a.camera,"动态构图请提供明确时基的完整 EDL")
            return transform(actor,edl)
        check(edl["fps"]==actor["fps"],"原片时基不同")
        check(not edl.get("sha256") or edl["sha256"]==actor["sha256"],"轨迹与原片不同")
        result=transform(actor,normalize(edl))
        if a.camera:
            from performance import compose_camera
            moves=read(a.camera)
            check(a.size and len(moves)==edl["frames"],"动态构图需 --size 宽 高，逐帧相机与成片等长")
            result=compose_camera(result,moves,*a.size)
        return result
    if n=="roughcut":return proxy(a.source,read(a.edl),a.movie)
    if n=="moments":return moments(read(a.actor),read(a.plan),a.voice)
    if n=="rhythm":return rhythm(a.voice,read(a.plan))
    if n=="shape":return shape(read(a.plan),a.voice,a.music,a.wav)
    if n=="protect":return protect(read(a.plan),read(a.effects),opt(a.actor))
    if n=="duel":return duel(a.a,a.b,a.role,a.start,a.focus,opt(a.plan))
    if n=="review":return inspect(a.movie,opt(a.plan),a.captions,not a.picture_only)
    if n=="repair":return revise(read(a.plan),read(a.notes))
    if n=="recheck":return compare_repair(a.a,a.b,read(a.plan),a.index,a.focus)
    if n=="accept":
        from visuals import verify
        plan=read(a.plan)
        check(plan.get("boardHash"),"新版验收须先用当前分镜重新 plan 和 review")
        board=a.board or Path(a.plan).resolve().parent/"storyboard.json"
        audit=verify(board,root=a.root,plan=plan)
        result=verdict(read(a.scan),read(a.decisions),[read(x) for x in a.trial],plan,[read(x) for x in a.recheck])
        return dict(result,sourcing=audit)
    if n=="learn":return store_preference(opt(a.base),a.scope,a.goal,a.mode,a.project_id,a.set,
                                         a.confirmed,a.shot,opt(a.plan),opt(a.review),a.movie)
    if n=="recall":return recall(read(a.memory),a.project_id,a.mode,a.goal)
    if n=="compare":
        from comparison import publish
        return publish(a.spec,a.page)
    raise ValueError(n)


def main():
    a=cli()
    try:
        if a.out:
            dest=Path(a.out)
            for key in ("movie","wav","page"):
                if getattr(a,key,None):check(Path(getattr(a,key)).resolve()!=dest.resolve(),"记录与媒体路径不能相同")
            check(not dest.is_symlink(),"不写入链接")
            if a.name in ("route","roughcut","shape") and dest.exists():
                raise ValueError("请使用新的记录路径")
        result=execute(a)
        write(result,a.out)
        return 3 if result.get("errors") else 0
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,OSError,subprocess.SubprocessError,ImportError) as e:
        print("Vantage:",e,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
