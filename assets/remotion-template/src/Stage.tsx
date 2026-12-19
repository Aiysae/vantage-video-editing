import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import direction from './direction.json';
import captions from './captions.json';
import {FootageMeter, type Meter} from './FootageMeter';

type Box = [number,number,number,number];
type Scene = {
  id:string; start:number; end:number; anchor:number; energy:number; verb:string;
  live:boolean; subject:string; hero?:string; insert?:string; trim?:number; meter?:Meter; insertAspect?:number;
  placement?:{slot:string;rect:Box|null}; curves:{visual:number;music:number};
};
type Ink = {background:string;foreground:string;accent:string;counter:string};
const plan=direction as unknown as {scenes:Scene[];palette:Ink;style:string};
const dialogue=captions as {start:number;end:number;lines:string[]}[];
const clamp=(n:number)=>Math.min(1,Math.max(0,n));
const ease=(n:number)=>1-Math.pow(1-clamp(n),3);
const units=(line:string)=>Array.from(line).reduce((v,c)=>v+(/[ -~]/.test(c)?.59:1),0);
const type=(line:string,available:number,limit:number)=>Math.min(limit,Math.floor(available/Math.max(units(line),1)));

// A reusable editorial sketch, not a substitute for evidence, performance or bespoke shots.
// Same subject = continuous position. Timing and intensity come from the real global clock.
function Mechanism({scene,since}: {scene:Scene;since:number}) {
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const {foreground:paper,accent:hot,counter:cold,background:bg}=plan.palette;
  const {start,anchor,verb}=scene;
  const p=clamp((frame-start+1)/Math.max(1,anchor-start+1));
  const q=ease(p); const e=scene.curves.visual/5;
  const slowly=ease((frame-since)/fps/2.8);
  const stroke=plan.style==='minimal'?3:5;
  const corners=plan.style==='documentary'?2:12;
  const line=(x1:number,y1:number,x2:number,y2:number,color:string,width=stroke)=>
    <path d={'M '+x1+' '+y1+' L '+x2+' '+y2} stroke={color} strokeWidth={width} strokeLinecap="round" fill="none"/>;
  const plate=(x:number,y:number,w:number,h:number,ink:string)=>
    <rect x={x} y={y} width={w} height={h} rx={corners} fill={ink}/>;
  const ring=(x:number,y:number,r:number,ink:string,w=stroke)=>
    <circle cx={x} cy={y} r={r} strokeWidth={w} fill="none" stroke={ink}/>;
  const many=(n:number,fn:(i:number)=>React.ReactNode)=>Array.from({length:n},(_,i)=><g key={i}>{fn(i)}</g>);
  const push=(8+e*18)*slowly;
  const phase=<g transform={'translate('+push+' '+push/2+') scale(.94)'}>
    {verb==='passage' ? <>
      {line(38,473,612,473,paper,6)}
      {many(9,i=>plate(54+63*i,473-55-i%3*32,45,55+i%3*32,cold))}
      <path d="M73 347 Q325 -104 577 347" stroke={paper} opacity={.36} strokeWidth={5} strokeDasharray="5 17"/>
      <circle cx={73+504*p} cy={347-902*p*(1-p)} r={48} fill={hot}/>
      {many(9,i=><g opacity={clamp(9*p-i)}>{plate(64+63*i,434-i%3*32,23,18,hot)}</g>)}
    </> : verb==='load' ? <>
      {many(7,i=><g opacity={clamp(7*p-i)}>{plate(128,440-i*49+60*q-70*(1-clamp(7*p-i)),385,41,i===6?hot:paper)}</g>)}
      {line(66,488+60*q,583,488+60*q,hot,16)}
      <path d={'M 195 596 L 237 '+(504+60*q)+' L 299 596 M 359 596 L 421 '+(504+60*q)+' L 470 596'} fill="none" stroke={cold} strokeWidth={9}/>
    </> : verb==='condense' ? <>
      {many(6,i=>plate(40+92*i+(239-92*i)*q,57+i*63+(135-i*63)*q,80+42*q,71+51*q,paper))}
      {ring(340,253,225-113*q,hot,13)}
      <g opacity={q}>{line(340,386,340,489,cold,9)}{plate(216,488,248,68,hot)}</g>
    </> : verb==='stall' ? <>
      {many(24,i=><g transform={'rotate('+(i*15+q*180)+' 330 313)'}>{plate(322,33,16,i%3===0?52:27,i%3===0?hot:paper)}</g>)}
      {ring(330,313,200,paper)}{line(330,313,208,415,hot,26)}
      <circle cx={330} cy={313} r={38} fill={hot}/>{line(249,474,411,474,cold,14)}
    </> : verb==='flood' ? <g transform={'translate(330 316) scale('+(1.76-.76*q)+')'}>
      {many(81,i=>{
        const x=i%9-4,y=Math.floor(i/9)-4,d=Math.hypot(x,y);
        const k=d===0?1:ease(p*7-d);
        return <g transform={'translate('+(x*61*k)+' '+(y*61*k)+') scale('+k+')'}>{plate(-25,-25,50,50,d===0?hot:d<3?cold:paper)}</g>;
      })}
    </g> : verb==='reveal'||verb==='reversal' ? <>
      {ring(331,319,249,cold)}{ring(331,319,185,hot,56)}{plate(284,272,94,94,paper)}
      {many(2,i=><g transform={'translate('+((i?1:-1)*(9+242*q))+' 0)'}>
        {plate(125+i*205,75,205,487,paper)}{line(162+i*205,135,288+i*205,135,bg,12)}
        {many(8,j=>line(162+i*205,181+j*46,255+i*205+(j%3)*15,181+j*46,bg,5))}
      </g>)}
    </> : <>
      {many(4,i=><g transform={'rotate('+(-42+14*i+42*q)+' 330 320)'}>
        <rect x={144+i*30} y={119+i*30} width={372-i*60} height={402-i*60} rx={62-i*12}
          fill={i===3?hot:'none'} stroke={i===3?hot:i%2?cold:paper} strokeWidth={8}/>
      </g>)}
      <path d="M 271 320 L 317 368 L 397 262" strokeWidth={20} stroke={bg} strokeLinejoin="round" fill="none" strokeDasharray={'200'} strokeDashoffset={200*(1-q)}/>
    </>}
  </g>;
  return <svg viewBox="0 0 654 646" width="100%" height="100%" fill="none">{phase}</svg>;
}

export function Stage(){
  const frame=useCurrentFrame();
  const {width,height,fps}=useVideoConfig();
  const k=plan.scenes.findIndex(r=>frame>=r.start&&frame<r.end);
  if(k<0)return null;
  const scene=plan.scenes[k], vert=height>width;
  const {foreground,accent,background}=plan.palette;
  const title=scene.hero||'';
  let first=k;
  while(first>0&&plan.scenes[first-1].subject===scene.subject)first--;
  const since=plan.scenes[first].start;
  const show=ease((frame-scene.start+1)/(fps*.27));
  const words:React.CSSProperties={color:foreground,fontFamily:'MU Display Local',fontWeight:900,
    lineHeight:1.1,opacity:show,letterSpacing:'-.035em',transform:'translateY('+((1-show)*25)+'px)'};
  if(scene.live){
    const r=scene.placement?.rect;
    if(!title||!r||scene.placement?.slot==='off')return null;
    const [x,y,w,h]=r;
    return <div style={{...words,position:'absolute',left:x*width,top:y*height,width:w*width,height:h*height,
      display:'grid',placeItems:'center',textShadow:'0 4px 24px #000a',overflow:'hidden',whiteSpace:'nowrap',
      fontSize:type(title,.94*w*width,Math.min(100,.74*h*height))}}>{title}</div>;
  }
  if(scene.insert){
    const src=staticFile(scene.insert);
    const fit:React.CSSProperties={width:'100%',height:'100%',objectFit:'contain'};
    return <Sequence from={scene.start} durationInFrames={scene.end-scene.start} style={{background}}>
      {/\.(png|jpe?g|webp)$/i.test(scene.insert)?<Img src={src} style={fit}/>:
        <OffthreadVideo src={src} muted trimBefore={scene.trim||0} style={fit}/>}
      {scene.meter?<FootageMeter spec={scene.meter} pictureAspect={scene.insertAspect} accent={accent} ink={foreground}/>:null}
    </Sequence>;
  }
  const square=Math.min(width*(vert?.77:title?.42:.53),height*.72);
  const box=width*(vert?.84:.43);
  return <AbsoluteFill style={{background:'radial-gradient(ellipse at 72% 38%, '+accent+'20, transparent 58%), '+background,
    alignItems:'center',justifyContent:'center',flexDirection:vert?'column-reverse':'row',paddingBottom:height*(vert?.18:.12)}}>
    {title?<div style={{...words,textAlign:vert?'center':'left',width:box,fontSize:type(title,box*.97,width*(vert?.12:.085))}}>{title}</div>:null}
    <div style={{width:square,height:square}}><Mechanism scene={scene} since={since}/></div>
  </AbsoluteFill>;
}

export function Dialogue(){
  const frame=useCurrentFrame();
  const {width,height}=useVideoConfig();
  const row=dialogue.find(r=>r.start<=frame&&frame<r.end);
  if(!row)return null;
  const vert=height>width;
  return <div style={{position:'absolute',left:width*.05,width:width*.90,bottom:height*(vert?.136:.065),
    textAlign:'center',color:'white',whiteSpace:'nowrap',textShadow:'0 2px 5px #000d, 0 0 24px #000f',lineHeight:1.28}}>
    {row.lines.map((line,i)=><div key={i} style={{fontWeight:i===0?700:500,opacity:i===0?1:.90,
      fontSize:type(line,width*.87,(i?32:52)*(vert?.91:1))}}>{line}</div>)}
  </div>;
}
