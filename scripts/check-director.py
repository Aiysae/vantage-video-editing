#!/usr/bin/env python3
"""Fast offline contract checks. Deliberately contains no personal files and no sample voices."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
from copy import deepcopy
from directing import misaligned,GOALS, LOOKS, check, write, rank, compile_plan, choose_slot, fingerprint, local, route
from studio import srt
from performance import transform
from conform import normalize
from finishing import protect,revise
from screening import store_preference,recall,verdict,plan_hash,PASSES,TESTS
from comparison import align


class Contract(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        self.script=self.p/"speech.txt";self.script.write_text("灯亮了，队伍没有动。",encoding="utf-8")
        self.scene=dict(id="one",start_frame=0,end_frame_exclusive=240,anchor_frame=126,
                        visual_task="illustration",spoken_text="灯亮了，队伍没有动。",
                        visual_action="外圈转动，指针不动。",hero="没有动")
        self.board=dict(fps=30,frames=240,scenes=[self.scene])
        self.c=dict(id="capture",origin="capture",rights=True,privacy=True,authentic=True,seen=True,
                    scores=[4,4,3,4,4],basis="现场")
        self.actor=dict(fps=30,sample_hz=10,space="source",sha256="example",samples=[
            dict(face=[.42,.18,.16,.28],hands=[[.13,.35,.2,.20]],frame=t) for t in range(0,240,3)])
        self.live=transform(self.actor,[dict(start=0,end=240,src=0)])
        self.effects=dict(version=1,cues=[dict(kind="dust",start=100,end=110)])
        self.media=dict(video="h264",audio="aac",width=720,height=1280,duration=10,video_s=10,audio_s=10)

    def plan(self):
        return compile_plan(self.board,"script","explain")

    def reject(self,fn,*args,**kwargs):
        with self.assertRaises(ValueError):fn(*args,**kwargs)

    def test_only_words_not_false_clock(self):
        r=route(script=self.script)
        self.assertEqual((r["mode"],r["state"],r["seconds"]),("script","await-voice",None))
        self.reject(route)
        self.reject(route,script=self.script,authority="source")

    def test_three_inputs(self):
        with patch("directing.probe",return_value=self.media):
            self.assertEqual(route(voice="narrator")["mode"],"script")
            self.assertEqual(route(source="speaker")["mode"],"live")
            self.assertEqual(route(source="speaker")["layout"],"9x16")
            self.assertEqual(route(source="speaker",script=self.script)["clock"],"source")
            self.assertEqual(route(source="speaker",assets=[self.script])["mode"],"mixed")
            self.assertEqual(route(source="speaker",voice="alt",authority="voice")["mode"],"mixed")
            self.reject(route,source="speaker",voice="alt")
        with patch("directing.probe",return_value=dict(self.media,audio=None)):
            r=route(source="screen",script=self.script)
            self.assertEqual((r["mode"],r["clock"],r["state"]),("mixed","voice","await-voice"))

    def test_scene_dynamics(self):
        d=self.plan()
        self.assertEqual(d["scenes"][0]["verb"],"stall")
        self.assertEqual(len(d["scenes"][0]["curves"]),4)
        self.assertEqual(len(d["trials"]),3)
        for x in LOOKS:
            for goal in GOALS:self.assertEqual(compile_plan(self.board,"script",goal,x)["style"],x)

    def test_gaps_frames_curve_and_voice(self):
        for item in [dict(start_frame=1),dict(end_frame_exclusive=222),dict(anchor_frame=240),
                     dict(curves={"music":0}),dict(curves={"visual":1.6}),dict(live=True),
                     dict(out_in=1),dict(energy=True),dict(energy=0),dict(visual_action="")]:
            self.reject(compile_plan,dict(self.board,scenes=[dict(self.scene,**item)]),"script","trust")
        self.reject(compile_plan,dict(self.board,clock="source"),"script","trust")
        self.reject(compile_plan,dict(self.board,trial_ranges={"open":[30,200]}),"script","trust")

    def test_permission_over_beauty(self):
        for key in ("privacy","rights","authentic","seen"):
            wrong={**self.c,key:False,"id":"x","scores":[5]*5}
            r=rank([wrong,self.c],"evidence")
            self.assertEqual(r["pick"],"capture")
            self.assertEqual(r["ranked"][0]["score"],76.0)
        self.assertIsNone(rank([dict(self.c,origin="ai-video")],"evidence")["pick"])
        self.assertIsNone(rank([dict(self.c,basis="")],"data")["pick"])
        self.assertIsNone(rank([dict(self.c,via="web")],"illustration",{"allow_web":False})["pick"])
        self.assertIsNone(rank([dict(self.c,required_motion=True)],"operation")["pick"])
        self.assertIsNone(rank([dict(self.c,scores=[2,5,5,5,5])],"operation")["pick"])

    def test_file_integrity(self):
        f=self.p/"x";f.write_bytes(b"fake reference")
        self.assertIsNone(rank([dict(self.c,file="x",sha256="bad")],"evidence",directory=self.p)["pick"])
        self.assertEqual(rank([dict(self.c,file="x",sha256=fingerprint(f))],"evidence",directory=self.p)["pick"],"capture")
        nested=self.p/"inside";nested.mkdir()
        (nested/"jump").symlink_to(f)
        self.reject(local,nested,"jump")
        self.reject(local,nested,"../x")
        with self.assertRaises(FileExistsError):write({"a":1},f)
        self.assertEqual(f.read_bytes(),b"fake reference")

    def test_edl(self):
        edl=dict(fps=30,frames=35,takes=[dict(start=0,end=30,a=96,b=126,crop=[.25,0,.5,1])],
                 holds=[dict(start=30,end=35,source_frame=125)])
        out=transform(self.actor,normalize(edl))
        self.assertEqual(out["samples"][0]["sourceFrame"],96)
        self.assertAlmostEqual(out["samples"][0]["face"][0],.34)
        self.assertTrue(out["samples"][-1]["frozen"])
        self.reject(normalize,{**edl,"holds":[]})
        self.reject(transform,out,[])
        self.reject(transform,self.actor,[dict(start=0,end=8,src=10,crop=[.7,0,.5,1])])

    def test_avoid_motion(self):
        self.assertEqual(choose_slot([],False)["slot"],"off")
        self.assertEqual(choose_slot(self.actor["samples"],False)["slot"],"right")
        self.actor["samples"][30]["hands"].append([.64,.20,.32,.4])
        self.assertEqual(choose_slot(self.actor["samples"],False)["slot"],"off")

    def test_untracked_suppression_and_protection(self):
        self.scene["live"]=True
        board=compile_plan(self.board,"live","trust")
        self.assertEqual(board["scenes"][0]["placement"]["slot"],"off")
        g=protect(board,self.effects)
        self.assertTrue(any(c.get("rect")==[0,0,1,1] for c in g["cues"]))
        full=protect(board,self.effects,self.live)
        self.assertEqual(full,protect(board,full,self.live))
        self.assertFalse(any(c.get("rect")==[0,0,1,1] for c in full["cues"]))
        self.reject(protect,board,self.effects,self.actor)
        self.reject(protect,board,{**self.effects,"fps":25})
        self.reject(protect,board,dict(version=1,cues=self.effects["cues"]*24))

    def test_edit_is_local(self):
        d=self.plan()
        q=revise(d,[dict(id="one",frame=25,action="clear",reason="移掉重复文字"),
                    dict(id="one",frame=55,action="hold",frames=132,reason="保留理解时间")])
        self.assertIn("hero",d["scenes"][0])
        self.assertNotIn("hero",q["scenes"][0])
        self.assertEqual(q["scenes"][0]["anchor"],108)
        self.assertEqual(q["frames"],d["frames"])
        self.reject(revise,d,[dict(id="two",frame=1,action="clear",reason="越界无效修正")])
        self.reject(revise,d,[dict(id="one",frame=1,action="hold",frames=260,reason="时长超出场次")])

    def test_memory(self):
        args=["explain","script","film-1",["style=cinema"]]
        self.reject(store_preference,None,"goal",*args)
        self.reject(store_preference,None,"project",*args[:3],["name=personal"])
        p=store_preference(None,"goal",*args,confirmed=True)
        p=store_preference(p,"project",*args[:3],["style=minimal"])
        self.assertEqual(recall(p,"film-1","script","explain"),{"style":"minimal"})
        self.assertEqual(recall(p,"film-2","script","explain"),{"style":"cinema"})
        self.assertEqual(recall(p,"film-2","live","explain"),{})
        self.assertEqual(recall(p,"film-2","script","trust"),{})
        self.reject(store_preference,p,"project",*args,shot="one")

    def test_caption_overlap(self):
        f=self.p/"example.srt"
        cue="1\n00:00:00,100 --> 00:00:02,000\n灯亮了\nThe light came on.\n\n"
        f.write_text(cue,encoding="utf-8-sig")
        self.assertEqual(srt(f,30,240)[0]["start"],3)
        self.reject(srt,f,30,45)
        f.write_text(cue+cue,encoding="utf-8")
        self.reject(srt,f,30,240)

    def test_sync_and_preferences(self):
        self.assertFalse(misaligned(self.media))
        self.assertTrue(misaligned(dict(self.media,audio_start=.4)))
        self.assertTrue(misaligned(dict(self.media,audio_s=1)))
        settings=None
        for style in ("cinema","minimal","cinema"):
            settings=store_preference(settings,"project","trust","live","p1",["style="+style])
        self.assertEqual(recall(settings,"p1","live","trust")["style"],"cinema")
        self.assertIsNone(rank([dict(self.c,origin="ai-image",demo="false",action_verified="false")],"operation")["pick"])
        self.assertEqual(choose_slot(self.actor["samples"],False,reserved=[[.6,.08,.4,.66]])["slot"],"off")

    def test_comparison_never_invents_a_shared_frame(self):
        m=align([(0,50,10),(50,80,70)],[(0,50,12),(50,76,74)],80,76)
        self.assertEqual(sum(t[1]-t[0] for t in m if t[3]),74)
        self.assertEqual(m[0][0],0)
        self.assertEqual(m[-1][1],80)
        for x,y in zip(m,m[1:]):self.assertEqual(x[1],y[0])
        self.reject(align,[(0,4,10)],[(0,5,22)],4,5)

    def test_handle_at_reordered_cut_does_not_flash(self):
        first=[(0,100,0),(100,250,303),(250,358,197)]
        second=[(0,100,0),(100,252,301),(252,356,197)]
        for seq in [align(first,second,367,373),align(second,first,373,367)]:
            for x,y,z,t,*hold in seq:
                self.assertLess(abs(z-x),15)
            self.assertTrue(any(not r[3] for r in seq))

    def test_unrendered_changes_are_blocked(self):
        d=revise(self.plan(),[dict(id="one",frame=25,action="clear",reason="调整遮挡问题")])
        scan=dict(canReview=True,errors=[],measure={"LUFS":-14,"decodedFrames":240},
                  sha256="new",planHash=plan_hash(d),screen=[])
        choices=dict(sha256="new",reviewer="tester",trials={},unresolved=[],fixes=[])
        trials=[]
        for i,win in enumerate(d["trials"]):
            trials.append(dict(win,a="a"+str(i),b="b"+str(i),fps=30,visual=dict(changed=True)))
            choices["trials"][win["role"]]=dict(winner="a",why="复看保留纸张运动")
        for k in PASSES+TESTS:choices[k]=dict(frame=10,accepted=True,note="只作单元验证")
        self.reject(verdict,scan,choices,trials,d)
        choices["fixes"]=[dict(frame=25,before="有字",after="无字",checked="复看")]
        self.reject(verdict,scan,choices,trials,d)
        probe=dict(id="one",frame=25,action="clear",planHash=scan["planHash"],focus="visual",
                   before="first",after="stale",evidence=dict(changed=True))
        self.reject(verdict,scan,choices,trials,d,[probe])
        probe["after"]="new"
        self.assertTrue(verdict(scan,choices,trials,d,[probe])["accepted"])

    def test_stale_verdict(self):
        scan=dict(canReview=True,errors=[],measure={"LUFS":-14},sha256="new")
        self.reject(verdict,scan,dict(sha256="old"),[])
        self.reject(verdict,scan,dict(sha256="new"),[])
        self.reject(verdict,{**scan,"canReview":False},dict(sha256="new"),[])


    def choice(self):
        # Unit-level fixture only. End-to-end motion sampling needs real timed footage.
        rel="public/assets/change.mp4"
        (self.p/rel).parent.mkdir(exist_ok=True,parents=True)
        (self.p/rel).write_bytes(b"mock")
        graphic=dict(self.c,id="table",origin="diagram")
        movie=dict(self.c,id="naked",file=rel,origin="record",action_verified=True,
                   visible_change="锁定机位，光线由亮变暗，路灯亮起。")
        overlay=dict(movie,id="count",meter=dict(unit="天",at=[3,11,19],values=[1,2,3]),basis="原话三天")
        policy=dict(spoken_text="三天以后再回来",span_frames=45,fps=30)
        return [graphic,movie,overlay],policy

    def test_semantic_not_number_lookup(self):
        from medium import intention
        for words,task,hint in [("转眼两周","data","elapsed"),("3 个月之后","illustration","elapsed"),
                                ("三个月的预算","data","metric"),("销量增长率","data","metric"),
                                ("三天后","evidence","proof"),("一小时后","operation","proof"),
                                ("一小时后","viewpoint","performance"),("从早上到晚上","pause","performance"),
                                ("2 weeks later","illustration","elapsed"),("在排队","illustration","process"),
                                ("工作原理","illustration","mechanism")]:
            self.assertEqual(intention(words,task),hint,words)
        self.assertEqual(intention("三天后","illustration","mechanism"),"mechanism")
        self.assertEqual(intention("三天后","illustration","elapsed",True),"performance")
        self.assertEqual(intention("三天后","evidence","elapsed"),"proof")
        self.reject(intention,"三天后","illustration","unlisted")

    def test_counter_timing_and_final_read(self):
        from medium import validate_meter,check_duration
        spec=dict(unit="天",at=[3,11,19],values=[1,2,3])
        self.assertEqual(validate_meter(spec,32,30)["align"],"center")
        for bad in [dict(at=[-1,11,19]),dict(at=[2,4,5]),dict(at=[0,14,14]),dict(at=[1,23,42]),
                    dict(at=[0,9,45]),dict(values=[1,2]),dict(values=[1,1,3]),dict(values=[2,1,3]),
                    dict(values=[True,2,3]),dict(unit=" "),dict(align="top"),dict(token=9)]:
            self.reject(validate_meter,dict(spec,**bad),45,30)
        check_duration("一晃二十一天",dict(spec,values=[1,10,21]))
        check_duration("十天后",dict(spec,values=[1,5,10]))
        self.reject(check_duration,"两天后",spec)
        self.reject(check_duration,"三年后",spec)
        self.reject(check_duration,"三天后",dict(spec,values=[5,4,3]))

    def test_prefer_information_not_medium_quota(self):
        items,ctx=self.choice()
        with patch("medium.motion_sample",return_value={"span":45,"fps":30}) as sample:
            vote=rank(items,"data",ctx,self.p)
            self.assertEqual(vote["pick"],"count")
            self.assertEqual(sample.call_count,1)
            self.assertEqual([x["fit"] for x in vote["ranked"]],[6,4,0])
            self.assertEqual(rank(items,"data",dict(ctx,spoken_text="预算占比"),self.p)["pick"],"table")
            self.assertEqual(rank(items[:2],"illustration",dict(ctx,spoken_text="队伍在排队"),self.p)["pick"],"naked")
            items[0]["scores"]=[5]*5
            self.assertEqual(rank(items,"data",ctx,self.p)["pick"],"table")

    def test_admission_precedes_fit(self):
        items,ctx=self.choice()
        with patch("medium.motion_sample",return_value={"span":45,"fps":30}):
            for bad in [dict(rights=False),dict(privacy=False),dict(authentic=False),dict(seen=False),
                        dict(action_verified=False),dict(action_verified=1),dict(visible_change=""),
                        dict(scores=[5,2,5,5,5]),dict(sha256="old"),dict(file="../secret"),
                        dict(origin="ai-video"),dict(basis=""),dict(trim=-1),dict(via="web")]:
                vote=rank([items[0],dict(items[2],**bad)],"illustration",ctx,self.p)
                self.assertEqual(vote["pick"],"table",bad)
                self.assertTrue(vote["ranked"][-1]["issues"],bad)
            for task in ("operation","evidence","pause"):
                self.assertIsNone(rank(items[2:],task,ctx,self.p)["pick"])
            self.assertIsNone(rank([dict(items[1],origin="stock")],"evidence",ctx,self.p)["pick"])
            self.assertIsNone(rank(items[2:],"data",dict(ctx,spoken_text="六周以后"),self.p)["pick"])
            self.assertIsNone(rank(items[1:],"data",ctx)["pick"])
            self.reject(rank,items,"data",dict(ctx,live="false"),self.p)

    def test_insertion_is_scoped_to_the_winner(self):
        options,ctx=self.choice()
        self.scene.update(candidates=options,spoken_text=ctx["spoken_text"],auto_insert=True)
        def scene():
            return compile_plan(self.board,"script","trust",root=self.p)["scenes"][0]
        with patch("medium.motion_sample",return_value={"span":240,"fps":30}):
            out=scene()
            self.assertEqual((out["medium"]["selected"],out["insert"],out["verb"]),
                             ("hybrid","assets/change.mp4","passage"))
            self.assertEqual(out["meter"]["at"],[3,11,19])
            self.scene["use_insert"]=True
            self.reject(scene)
            self.scene["use_insert"]=False
            self.board.update(allow_web=False,web_reason="user")
            self.scene["allow_web"]=True
            for v in options[1:]:v["via"]="web"
            self.assertTrue(all("禁用网材" in x["issues"] for x in scene()["decision"]["ranked"][1:]))
            self.assertNotIn("insert",scene())
            self.scene.update(candidates=options[1:])
            self.assertIsNone(scene()["decision"]["pick"])
            self.assertNotIn("meter",scene())
            self.scene["auto_insert"]="false"
            self.reject(scene)


if __name__=="__main__":main(verbosity=2)
