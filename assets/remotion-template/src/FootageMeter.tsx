import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';

export type Meter = {values:number[];unit:string;at:number[];align:'left'|'center'|'right'};
type Pose = {x:number;y:number;size:number};
type Match = {mix:number;digits:Pose;unit:Pose;angle?:number};
const clamp=(x:number)=>Math.max(0,Math.min(1,x));
const smooth=(x:number)=>{const t=clamp(x);return t*t*(3-2*t)};
const lerp=(a:number,b:number,p:number)=>a+(b-a)*p;

// Render in an insert-local Sequence. The digits change on the marked sound frames;
// the horizon, unit and numeral column do not drift while the world moves behind them.
export function FootageMeter({spec,accent,ink,family='MU Display Local',match,pictureAspect}:{
  spec:Meter;accent:string;ink:string;family?:string;match?:Match;pictureAspect?:number;
}){
  const f=useCurrentFrame();
  const {width:w,height:h,fps}=useVideoConfig();
  const {unit,values,at,align}=spec;
  const i=at.reduce((prev,t,n)=>t<=f?n:prev,-1);
  // A wide insert in a portrait film is contained, not cropped. Use its clear upper band
  // rather than placing a digit halfway over the image edge. Never change the source crop.
  const band=Math.max(0,(1-w/h/(pictureAspect||w/h))/2);
  const above=band>=.21;
  const v=h>w,mid=above||align==='center';
  const charCount=Math.max(...values.map(n=>String(n).length));
  const unitCount=Array.from(unit).reduce((v,c)=>v+(/[ -~]/.test(c)?.6:1),0);
  const unitRatio=.414;
  const numRatio=.586*charCount;
  const gap=.082;
  const size=Math.min(h*(above?Math.min(.18,band*.55):v?.16:.353),w*(v?(mid?.82:.6):(mid?.57:.266))/(numRatio+gap+unitRatio*unitCount));
  const cx=w*(mid?.50:align==='left'?(v?.37:.184):(v?.63:.816));
  const cy=h*(above?band*.565:v?Math.max(.32,band+.12):mid?.41:.365);
  const p=clamp(match?.mix||0);
  const enter=smooth((f-at[0]+.105*fps+1)/(.105*fps));
  const age=(f-at[Math.max(0,i)])/fps;
  const pulse=i<0?0:(1-clamp(age/.135))**2;
  const position=(x:number,y:number,s:number,final?:Pose):React.CSSProperties=>({
    position:'absolute',left:lerp(x,final?.x??x,p),top:lerp(y,final?.y??y,p),
    fontSize:lerp(s,final?.size??s,p),fontWeight:900,lineHeight:1,
    transform:'translate(-50%,-50%) rotate('+(p*(match?.angle||0))+'deg)',whiteSpace:'nowrap',
    textShadow:'0 .014em .04em #0007,0 .022em .17em #0008',
  });
  const edge=(mid?49:36);
  const glow='radial-gradient(ellipse '+edge+'% 54% at '+(100*cx/w)+'% '+(100*cy/h)+'%, #040b15a8, #050a133e 58%, transparent 100%)';
  return <AbsoluteFill style={{pointerEvents:'none',overflow:'hidden',fontFamily:family+',sans-serif'}}>
    <AbsoluteFill style={{background:glow,opacity:.18+.82*enter}}/>
    <AbsoluteFill style={{opacity:enter,transform:'translateY('+(size*.135*(1-enter))+'px)'}}>
      <div style={{...position(cx-(gap+unitRatio*unitCount)*size/2,cy,size*(1+.062*pulse),match?.digits),
        fontFamily:'Arial,'+family+',sans-serif',fontWeight:900,fontVariantNumeric:'tabular-nums',color:accent}}>
        {values[Math.max(0,i)]}
        {p>0?<span style={{position:'absolute',inset:0,color:ink,opacity:p,textShadow:'none'}}>{values[Math.max(0,i)]}</span>:null}
      </div>
      <div style={{...position(cx+(numRatio+gap)*size/2,cy+size*.108,unitRatio*size,match?.unit),
         letterSpacing:'-.025em',color:ink}}>{unit}</div>
    </AbsoluteFill>
  </AbsoluteFill>;
}
