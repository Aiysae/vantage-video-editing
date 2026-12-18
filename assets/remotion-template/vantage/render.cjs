#!/usr/bin/env node
'use strict';
/* Vantage. The project owns the timeline. This renderer emits a silent SDR picture master. */
const fs=require('node:fs'),os=require('node:os'),p=require('node:path'),cp=require('node:child_process');
const {createRequire}=require('node:module'),{createHash}=require('node:crypto');
const root=process.cwd(),local=createRequire(p.join(root,'package.json')),here=__dirname;
const fail=m=>{throw new Error(m)};
const ok=(test,m)=>{if(!test)fail(m)};
const options={};
const flags=['probe','portable','require-hybrid','help'];
const values=['id','out','entry','plan','frames','concurrency','browser-executable','bitrate','quality','gl','capture','references','reference-step','video','props'];
for(const t of process.argv.slice(2)){
 const [k,...v]=t.slice(2).split('=');
 ok(t.startsWith('--')&&(flags.includes(k)?!v.length:values.includes(k)&&v.join('=').length),'unknown option or missing --key=value: '+t);
 ok(options[k]===undefined,'duplicate option: '+k);options[k]=v.length?v.join('='):true;
}
if(options.help){
 console.log('node vantage/render.cjs [--id=MotionUpgrade] [--entry=src/main.tsx] [--out=out/picture.mp4] [--frames=0-89] [--plan=effects.json] [--props=props.json] [--quality=0.79 | --bitrate=16000000] [--concurrency=4] [--gl=angle] [--capture=png|jpeg] [--browser-executable=/path] [--require-hybrid|--portable] [--probe] [--references=newDir --reference-step=15] [--video=flattened.mp4]');
 process.exit(0);
}
const readJson=file=>JSON.parse(fs.readFileSync(file,'utf8'));
const run=(cmd,args)=>{
 const r=cp.spawnSync(cmd,args,{encoding:'utf8',maxBuffer:4*1024*1024});
 if(r.error)throw r.error;
 if(r.status!==0)fail(cmd+' exit '+r.status+' '+r.stderr.trim());
 return r.stdout;
};
const inRange=(v,a,b,name)=>{ok(Number.isFinite(v)&&v>=a&&v<=b,name+' must be in ['+a+','+b+']');return v};
function whole(v,a,b,name){v=Number(v);ok(Number.isInteger(v),name+' must be an integer');return inRange(v,a,b,name)}
const pair=(v,n,f)=>{ok(Array.isArray(v)&&v.length===n,'expected '+n+' numbers');return v.map(f)};
const kinds=['','flare','dust','silk','orbit','bloom','zoom','rim','ripple','protect'];
function loadPlan(file,comp){
 if(!file)return [];
 const plan=readJson(file);
 ok(plan.version===1&&Array.isArray(plan.cues),'expected {version:1,cues:[...]}');
 if(plan.composition)ok(plan.composition===comp.id,'plan targets a different composition');
 if(plan.fps!==undefined)ok(Math.abs(comp.fps-plan.fps)<.0001,'plan fps mismatch');
 if(plan.size)ok(plan.size[0]===comp.width && plan.size[1]===comp.height,'plan size mismatch');
 const allowed='kind start end in out strength rect center to color scale angle stretch speed dark feather seed cycle'.split(' ');
 return plan.cues.map((v,i)=>{
  for(const key of Object.keys(v))ok(allowed.includes(key),'unknown cue key '+key+' in '+i);
  const mode=kinds.indexOf(v.kind);ok(mode>0,'unknown effect '+v.kind);
  const a=whole(v.start,0,comp.durationInFrames-1,'start'),b=whole(v.end,a+1,comp.durationInFrames,'end');
  const rect=pair(v.rect||[0,0,1,1],4,x=>inRange(x,0,1,'rect'));
  ok(rect[2]>0&&rect[3]>0&&rect[0]+rect[2]<=1.000001&&rect[1]+rect[3]<=1.000001,'rectangle crosses frame');
  const pivot=x=>pair(x,2,v=>inRange(v,-2,3,'center'));
  const center=pivot(v.center||[.5,.5]),to=pivot(v.to||center);
  const hex=v.color||'#72dcff';ok(/^#[\da-f]{6}$/i.test(hex),'use #RRGGBB');
  const tint=[1,3,5].map(k=>parseInt(hex.substring(k,k+2),16)/255);
  const param=(k,f,l,h)=>inRange(v[k]??f,l,h,k);
  const cycle=whole(v.cycle??(b-a),1,b-a,'cycle');
  const fIn=param('in',Math.min(4,Math.floor(cycle/4)),0,cycle),fOut=param('out',Math.min(5,Math.floor(cycle/4)),0,cycle);
  const strength=param('strength',.6,0,3),axis=[param('scale',1,.01,20),param('angle',0,-360,360)*Math.PI/180];
  const attrs=[...axis,...tint,param('seed',i,0,100000),param('stretch',1,.02,8),param('speed',1,-10,10),param('dark',0,0,1),param('feather',0,0,.5)];
  const ease=x=>(x>=1?1:x*x*(3-2*x));
  return {a,b,pack(f){
   const t=(f-a)%cycle, u=t/Math.max(1,cycle-1),q=ease(u);
   const gain=strength*(fIn?ease(t/fIn):1)*(fOut?ease((cycle-t-1)/fOut):1);
   if(gain<.00001)return null;
   return [mode,gain,u,t/comp.fps,...rect,...center.map((x,j)=>x+(to[j]-x)*q),...attrs];
  }};
 });
}
function getNative(){
 ok(process.platform==='darwin','Metal requires macOS');
 const mm=p.join(here,'engine.mm'),msl=p.join(here,'finish.metal');
 const tag=createHash('sha256').update(fs.readFileSync(mm)).update(fs.readFileSync(msl)).update(process.arch+os.release()).digest('hex').slice(0,20);
 const cache=p.join(os.homedir(),'Library','Caches','Vantage-Metal',tag);
 const executable=p.join(cache,'vantage-metal');
 if(!fs.existsSync(executable)){
  fs.mkdirSync(cache,{recursive:true,mode:0o700});
  const temp=fs.mkdtempSync(p.join(cache,'build-'));
  try{
   const libs=['Foundation','AVFoundation','CoreVideo','CoreMedia','ImageIO','CoreGraphics','VideoToolbox','Metal'];
   run('xcrun',['clang++','-std=c++17','-fobjc-arc','-fblocks','-O3','-Wno-deprecated-declarations',...libs.flatMap(x=>['-framework',x]),mm,'-o',p.join(temp,'gpu')]);
   fs.renameSync(p.join(temp,'gpu'),executable);
  }finally{fs.rmSync(temp,{recursive:true,force:true})}
 }
 const probe=run(executable,[msl,'probe']).trim();
 ok(/hardware=true/.test(probe),'native probe failed');
 return {executable,msl,probe};
}
function frameRate(fps){
 for(let d of [1,1001,1000,10000,1000000]){
  const n=Math.round(fps*d);if(Math.abs(n/d-fps)<1e-7)return [n,d];
 }
 fail('nonstandard frame rate');
}
function getVideo(file){
 const info=JSON.parse(run('ffprobe',['-v','error','-select_streams','v:0','-show_streams','-of','json',file])).streams[0];
 ok(info && info.avg_frame_rate===info.r_frame_rate && Number(info.nb_frames)>0,'use a constant frame rate file with a frame count');
 ok(!info.side_data_list?.some(e=>e.rotation),'bake video rotation before this pass');
 ok(!/10|12|16/.test(info.pix_fmt||'') && !/smpte2084|arib-std-b67/.test(info.color_transfer||'')&&!/2020/.test(info.color_space||''),'HDR/2020 needs a separate color-managed workflow');
 const [n,d]=info.avg_frame_rate.split('/').map(Number);
 return {id:'Video',fps:n/d,width:info.width,height:info.height,durationInFrames:Number(info.nb_frames)};
}
function child(command,args,stdio){
 const proc=cp.spawn(command,args,{stdio});
 const done=new Promise((resolve,reject)=>{
  proc.once('error',reject);
  proc.once('close',(code,sig)=>code===0?resolve():reject(Error(p.basename(command)+' failed ('+(sig||code)+')')));
 });
 done.catch(()=>{});return {proc,done};
}
async function decodeVideo(file,comp,first,last,send){
 const args=['-nostdin','-v','error','-xerror','-hwaccel','videotoolbox','-i',file,'-map','0:v:0','-an','-vf','trim=start_frame='+first+':end_frame='+(last+1),'-fps_mode','passthrough','-pix_fmt','bgra','-f','rawvideo','pipe:1'];
 const {proc,done}=child('ffmpeg',args,['ignore','pipe','inherit']);
 const size=comp.width*comp.height*4;
 let data=Buffer.allocUnsafe(size),n=0,id=first;
 try{
  for await(const block of proc.stdout){
   let z=0;
   while(z<block.length){
    const amount=Math.min(size-n,block.length-z);block.copy(data,n,z,z+amount);n+=amount;z+=amount;
    if(n===size){await send(data,id++);n=0;}
   }
  }
  await done;ok(id===last+1 && n===0,'missing source frames');
 }finally{if(proc.exitCode===null)proc.kill()}
}
async function hybrid(native,comp,range,cues,out,draw,refs,bitrate){
 const [first,last]=range,[num,den]=frameRate(comp.fps);
 const count=last-first+1;
 const refStep=whole(options['reference-step']??1,1,10000000,'reference-step');
 const {proc,done}=child(native.executable,[native.msl,'encode',comp.width,comp.height,num,den,first,count,bitrate,out,refs||''].map(String),['pipe','inherit','inherit']);
 let next=first,busy=false,err=null,begin=Date.now();
 const waiting=new Map();
 function abort(e){err=e;for(const v of waiting.values())v.reject(e);waiting.clear()}
 proc.stdin.on('error',abort);done.catch(abort);
 async function flush(){
  if(busy)return;busy=true;
  try{
   while(waiting.has(next)){
    const {buffer,resolve}=waiting.get(next);
    const active=[];
    for(const c of cues)if(c.a<=next && next<c.b){const v=c.pack(next);if(v)active.push(v)}
    ok(active.length<=24,'at most 24 simultaneous effects');
    const h=Buffer.alloc(16+80*active.length);
    h.writeUInt32LE(buffer.length,0);h.writeUInt32LE(next,4);h.writeUInt32LE(active.length,8);h.writeUInt32LE((refs && (next-first)%refStep===0?1:0)+(options.video?2:0),12);
    active.forEach((a,i)=>a.forEach((v,j)=>h.writeFloatLE(v,16+i*80+j*4)));
    await new Promise((yes,no)=>{
     proc.stdin.write(h);
     proc.stdin.write(buffer,e=>e?no(e):yes());
    });
    waiting.delete(next);next++;resolve();
    if((next-first)%300===0||next===last+1)console.log('sent '+(next-first)+'/'+count+' '+((Date.now()-begin)/1000).toFixed(2)+' s');
   }
  }catch(e){abort(e)}finally{busy=false}
 }
 const send=(buffer,f)=>new Promise((resolve,reject)=>{
  if(err)return reject(err);
  ok(f>=next && f<=last && !waiting.has(f),'duplicate or invalid frame: '+f);
  waiting.set(f,{buffer,resolve,reject});flush();
 });
 try{
  await draw(send);
  ok(next===last+1 && !waiting.size,'incomplete frame stream');
  proc.stdin.end();await done;
 }finally{
  proc.stdin.destroy();
  if(proc.exitCode===null){proc.kill();await done.catch(()=>{})}
 }
}
async function main(){
 const started=Date.now();
 ok(!(options.portable && options['require-hybrid']),'incompatible modes');
 if(options.probe){console.log(getNative().probe);return}
 const out=p.resolve(options.out||'out/picture.mp4');
 ok(/\.mp4$/i.test(out)&&!fs.existsSync(out),'use a new .mp4 path; existing outputs are protected');
 const refs=options.references&&p.resolve(options.references);
 if(options['reference-step'])ok(refs,'--reference-step needs --references');
 if(refs)ok(!fs.existsSync(refs),'references must be a new directory');
 ok(!(options.bitrate && options.quality),'choose --quality or --bitrate, not both');
 const quality=options.quality?inRange(Number(options.quality),.01,1,'quality'):(!options.bitrate && process.arch==='arm64'?.79:null);
 const jobs=whole(options.concurrency??Math.min(4,os.cpus().length),1,32,'concurrency');
 const capture=options.capture||'png';ok(['png','jpeg'].includes(capture),'use png or jpeg');
 const inputProps=options.props?readJson(options.props):{};
 const gl=options.gl, executable=options['browser-executable'];
 const settings={browserExecutable:executable,chromiumOptions:gl?{gl}:{},timeoutInMilliseconds:110000};
 const plan=options.plan==='none'?null:options.plan||(fs.existsSync('effects.json')?'effects.json':null);
 const strict=options['require-hybrid']||options.video||refs;
 let native=null;
 if(!options.portable){
  try{native=getNative()}catch(e){
   if(strict)throw e;
   console.warn('Metal unavailable: '+e.message+'; fallback to standard Remotion (no optical pass).');
  }
 }else ok(!strict,'native-only arguments are not portable');
 const work=fs.mkdtempSync(p.join(os.tmpdir(),'vantage-pic-'));
 fs.mkdirSync(p.dirname(out),{recursive:true});
 const dest=fs.mkdtempSync(p.join(p.dirname(out),'.vantage-'));
 let browser;
 try{
  const tmp=p.join(dest,'master.mp4');
  let comp,renderer,common;
  if(options.video)comp=getVideo(options.video);
  else{
   const {bundle}=local('@remotion/bundler');renderer=local('@remotion/renderer');
   const serveUrl=await bundle({entryPoint:p.resolve(options.entry||'src/main.tsx'),outDir:p.join(work,'bundle'),rootDir:root});
   browser=await renderer.openBrowser('chrome',settings);
   common={serveUrl,inputProps,...settings,puppeteerInstance:browser};
   comp=await renderer.selectComposition({...common,id:options.id||'MotionUpgrade'});
  }
  if(options.frames)ok(/^\d+-\d+$/.test(options.frames),'--frames=first-last');
  const range=options.frames?options.frames.split('-').map(Number):[0,comp.durationInFrames-1];
  ok(range.length===2 && range.every(x=>Number.isInteger(x) && x>=0 && x<comp.durationInFrames)&&range[1]>=range[0],'invalid inclusive frame range');
  const cues=loadPlan(plan,comp);
  const edges=cues.flatMap(q=>[[q.a,1],[q.b,-1]]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  let simultaneous=0;for(const [,d] of edges){simultaneous+=d;ok(simultaneous<=24,'at most 24 simultaneous cues')}
  const bitrate=quality?null:whole(options.bitrate??Math.round(Math.max(2000000,comp.width*comp.height*comp.fps*.26)),100000,500000000,'bitrate');
  if(native)ok(!(comp.width%2+comp.height%2) && comp.width<=8192 && comp.height<=8192,'use even SDR dimensions up to 8192');
  const args={...common,composition:comp,frameRange:range,muted:true,concurrency:jobs,imageFormat:capture,...(capture==='jpeg'?{jpegQuality:98}:{})};
  console.log(JSON.stringify({id:comp.id,range,capture,jobs,...(native?{bitrate,quality}:{crf:15}),cues:cues.length,route:native?'Metal+VT':'Remotion-x264',gl:gl||'default'}));
  if(native){
   if(refs)fs.mkdirSync(refs,{recursive:true});
   const draw=options.video
    ?send=>decodeVideo(options.video,comp,...range,send)
    :send=>renderer.renderFrames({...args,outputDir:null,onStart:()=>{},onFrameUpdate:()=>{},onFrameBuffer:send});
   try{
    await hybrid(native,comp,range,cues,tmp,draw,refs,quality?-Math.round(quality*10000):bitrate);
   }catch(e){
    if(strict)throw e;
    console.warn('Hybrid failed: '+e.message+'; retrying once with standard Remotion, no Metal effects.');
    fs.rmSync(tmp,{force:true});native=null;
   }
  }
  if(!native){
   if(cues.length)console.warn('Portable render omits the Metal cue sheet.');
   await renderer.renderMedia({...args,codec:'h264',outputLocation:tmp,crf:15,x264Preset:'fast',colorSpace:'bt709',pixelFormat:'yuv420p'});
  }
  ok(fs.statSync(tmp).size>100,'missing picture master');
  try{fs.linkSync(tmp,out)}catch(e){if(e.code==='EEXIST')throw e;fs.copyFileSync(tmp,out,fs.constants.COPYFILE_EXCL)}
  console.log('Completed '+(native?'Metal+VT':'Remotion-x264')+' silent master: '+out+' in '+((Date.now()-started)/1000).toFixed(3)+' s');
 }finally{
  try{await browser?.close({silent:true})}finally{fs.rmSync(work,{recursive:true,force:true});fs.rmSync(dest,{recursive:true,force:true})}
 }
}
main().catch(e=>{console.error(e.stack||e);process.exitCode=1});
