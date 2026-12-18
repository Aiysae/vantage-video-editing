#include <metal_stdlib>
using namespace metal;
// All inputs are display-referred SDR. Normalized source-space rectangles are independent of aspect ratio.
struct Cue {
    float4 time;   // mode, envelope, progress, local seconds
    float4 rect;   // x,y,w,h
    float4 axis;   // pivot x,y, size, rotation in radians
    float4 light;  // color & deterministic seed
    float4 opts;   // stretch, speed, dark-area mask, feather
};
constexpr sampler samp(coord::normalized, address::clamp_to_edge, filter::linear);
inline float luma(float3 c){return dot(c,float3(.2126,.7152,.0722));}
inline float hash1(float v){ float3 p=fract(v*float3(.1031,.11369,.13787));p+=dot(p,p.yzx+19.19);return fract((p.x+p.y)*p.z);}
inline float bell(float v){return exp2(-v*v);}
inline float2 rotate2(float2 p,float t){float2 d=float2(cos(t),sin(t));return float2(dot(p,d),dot(p,float2(-d.y,d.x)));}
inline float3 screenMix(float3 src,float3 light){return src+(1.f-src)*(1.f-exp(-max(light,0.f)));}
inline float3 flare(float2 p,float3 tint,float phase,float elong){
    float r=length(p),a=atan2(p.y,p.x);
    float s=length(p*float2(1.f/max(elong,.1f),1.f));
    float band=.87*bell(p.y*330.)*exp(-abs(p.x)*4./elong)+.29*bell(p.y*84.)*exp(-abs(p.x)*6./elong);
    float core=2.7*bell(r*45.)+.56*bell(r*11.)+.25*bell(r*4.7);
    float rays=pow(abs(cos(5.*a+.16*phase)),56.f)*exp(-18.f*r)*.85;
    float arc=bell((r-.103-.009*phase)*270.)*.056;
    float3 glow=tint*(core+band+rays+arc)+float3(.38,.74,1.)*.115*bell(s*5.);
    for(int j=0;j<3;j++){
        float shift=(.181+.075*j)*(1.03-.14*phase);
        float ghost=length((p-float2(-shift,.18*shift))*float2(1.,1.17));
        float border=.014+float(j)*.008;
        float w=.036*bell(ghost/border)+.049*bell((ghost-border)*400.);
        glow+=mix(tint,float3(.28,.72,1.),float(j)*.47)*w;
    }
    return glow;
}
// Persistent polar cells: no per-frame random reseeding; each streak accelerates away from its own vanishing point.
inline float3 travel(float2 p,float t,float3 hue,float seed,float stretch){
    float r=length(p),a=atan2(p.y,p.x);
    float3 dust=0;
    for(int j=0;j<3;j++){
        float count=256.+64.*j;
        float u=(a/6.2831853+.5)*count;
        float k=floor(u)+seed+float(j)*641.;
        float v=hash1(k+17.), depth=hash1(k+41.);
        float age=fract(hash1(k+13.)+t*(.19+.58*depth));
        float radius=.068+age*age*(1.2+.22*v);
        float width=.00048+.0012*depth*age;
        float d=r-radius;
        float tangent=(fract(u)-(.21+.58*v))*r*6.2831853/count;
        float tail=width+(.009+.053*depth)*stretch*age*age;
        float w=bell(tangent/width)*bell(d/(d>0.f?width*1.7:tail));
        w+=.086*bell(tangent/(width*3.7))*bell(d/(tail*1.13));
        dust+=mix(hue,float3(1.,.87,.64),step(.88,v))*w*(.24+depth)*smoothstep(.03f,.33f,age)*(1.-smoothstep(.83f,1.f,age));
    }
    return dust;
}
inline float3 silk(float2 p,float t,float3 color,float amplitude,float seed){
    float x=p.x,fall=bell(x*1.42);
    float w=.104*sin(4.7*x+1.33*t+seed)+.032*sin(10.*x-1.2*t)+.022*cos(7.3*x+2.*t);
    float y=p.y-w*amplitude;
    float3 ans=color*.23*bell((y+.018)*7.1)*fall;
    for(int j=0;j<10;j++){
        float n=float(j)*.11111,u=x*5.6-t*.83+n*1.21;
        float h=y+(n-.5)*(.082+.088*sin(u))+.011*cos(x*11.+t+n*4.);
        float strength=.64+.36*sin(9.*x+t*1.68+n*2.71);
        float3 strand=mix(color,float3(.89,.98,1.),.28*n);
        ans+=strand*(.13*bell(h*420.)+.027*bell(h*79.))*strength*fall;
    }
    return ans;
}
inline float3 orbit(float2 p,float t,float3 color,float stretch,float seed){
    float2 q=p*float2(1.,1./stretch);
    float a=atan2(q.y,q.x),r=length(q);
    float3 ans=0;
    for(int j=0;j<3;j++){
        float ro=.39+j*.018+.007*cos(a*2.+t+j*2.);
        float arc=fract((a+seed+j*2.1-t*(1.2+j*.27))/6.2831853);
        float delta=(r-ro)*stretch;
        float roll=pow(arc,4.f);
        ans+=color*(.67*bell(delta*1010.)+.17*bell(delta*167.))*roll;
        float glint=length(float2(delta,(arc-.993)*1.74));
        ans+=mix(color,float3(1.),.35)*(.66*bell(glint*255.)+.34*bell(glint*49.));
        float spots=(a/6.2831853+.5)*208.;
        float v=hash1(floor(spots)+35.*j+seed);
        float g=bell((delta+.048*(v-.5))*640.)*bell((fract(spots)-.54)*8.);
        ans+=color*g*(.07+.85*roll);
    }
    return ans;
}
inline float3 bloom(texture2d<float> src,float2 uv,float2 px,float3 tint,float radius){
    float3 sum=0;
    for(int j=0;j<14;j++){
        float k=float(j),angle=k*2.39996;
        float2 stepv=float2(cos(angle),sin(angle))*(1.9+.164*k*k)*radius;
        float3 c=src.sample(samp,uv+stepv*px).rgb;
        float gate=smoothstep(.53f,.93f,max(c.r,max(c.g,c.b)));
        sum+=c*gate;
    }
    return (sum/14.)*mix(float3(1.),tint,.47);
}
kernel void finishFrame(texture2d<float,access::sample> input [[texture(0)]],
                        texture2d<float,access::write> output [[texture(1)]],
                        constant Cue *cues [[buffer(0)]],constant uint& count [[buffer(1)]],
                        uint2 pos [[thread_position_in_grid]]){
    uint2 dim=uint2(input.get_width(),input.get_height());
    if(any(pos>=dim))return;
    float2 sz=float2(dim),uv=(float2(pos)+.5)/sz,px=1./sz;
    float3 original=input.read(pos).rgb,base=original,light=0;
    float hold=0;
    for(uint k=0;k<count;k++){
        Cue c=cues[k];int kind=int(c.time.x);float mixin=c.time.y;
        float2 local=(uv-c.rect.xy)/c.rect.zw;
        float2 canvas=sz*c.rect.zw;
        float2 edge=min(local,1.-local)*canvas;
        float small=min(canvas.x,canvas.y);
        float dist=min(edge.x,edge.y);
        float3 tint=c.light.xyz;
        float phase=c.time.z,t=c.time.w*c.opts.y,seed=c.light.w;
        float alpha=mixin*mix(1.f,1.-smoothstep(.06f,.63f,luma(original)),c.opts.z);
        if(kind==7){ // soft reflected light and travelling glints, restricted to the edge of a rectangle
            float radius=max(.8f,small*.035f);
            if(dist < -radius*2.5 || dist > radius*.5)continue;
            float2 d=abs(local-.5)*canvas-(.5*canvas-radius);
            float sdf=length(max(d,0.f))+min(max(d.x,d.y),0.f)-radius;
            float2 sampleUV=c.rect.xy+c.rect.zw*clamp(local,float2(.058),float2(.942));
            float3 amb=input.sample(samp,sampleUV).rgb;
            float path=atan2(local.y-.5,local.x-.5);
            float beat=pow(max(0.f,.5+.5*cos(path-seed-6.2831853*phase*c.opts.y)),14.f);
            float ring=bell(sdf/max(.96f,radius*.074f))*(.21+.97*beat);
            float spill=bell(sdf/radius)*smoothstep(-3.f,3.f,sdf)*(.105+.28*beat);
            light+=alpha*(tint*ring+(tint+amb*.43)*spill);
            continue;
        }
        if(dist<0.)continue;
        if(c.opts.w>0.)alpha*=smoothstep(0.f,c.opts.w*small,dist);
        if(alpha<.0001)continue;
        float2 p=rotate2((local-c.axis.xy)*canvas/(small*c.axis.z),c.axis.w);
        float stretch=c.opts.x;
        switch(kind){
          case 9: hold=max(hold,min(alpha,1.f));break;
          case 1: light+=alpha*flare(p,tint,phase,stretch);break;
          case 2: light+=alpha*travel(p,t,tint,seed,stretch);break;
          case 3: light+=alpha*silk(p,t,tint,stretch,seed);break;
          case 4: light+=alpha*orbit(p,t,tint,stretch,seed);break;
          case 5: light+=alpha*bloom(input,uv,px,tint,c.axis.z*small/1080.);break;
          case 6: {
            float2 delta=(local-c.axis.xy)*c.rect.zw;
            float a=smoothstep(.16f,.66f,length(p))*min(alpha,1.f);
            if(a>.001){
              float3 sum=0;
              for(int n=0;n<9;n++)sum+=input.sample(samp,uv-delta*(n*.006*stretch)).rgb;
              base=mix(base,sum/9.,a);
            }break;
          }
          case 8: {
            float2 q=(local-c.axis.xy)*canvas/small;
            float r=length(p);
            float ripple=sin(53.*r-11.*t)*bell(8.*(r-.56*phase));
            float2 shift=normalize(q+float2(.0001))*ripple*.018*small*px*stretch;
            float2 readUV=clamp(uv+shift,c.rect.xy+.5*px,c.rect.xy+c.rect.zw-.5*px);
            base=mix(base,input.sample(samp,readUV).rgb,min(alpha,1.f));
            light+=alpha*tint*.1*max(ripple,0.f);break;
          }
        }
    }
    output.write(float4(mix(screenMix(base,light),original,hold),1.),pos);
}
// Limited range BT.709; box-filter chroma before subsampling. No CPU framebuffer readback in production.
kernel void convert420(texture2d<float,access::read> rgb [[texture(0)]],
                       texture2d<float,access::write> y [[texture(1)]],
                       texture2d<float,access::write> uv [[texture(2)]],
                       uint2 pos [[thread_position_in_grid]]){
    if(pos.x>=uv.get_width() || pos.y>=uv.get_height())return;
    float3 avg=0;
    for(uint n=0;n<4;n++){
        uint2 p=pos*2+uint2(n&1u,n>>1);
        float3 c=rgb.read(p).rgb;
        float yy=(16.+219.*luma(c))/255.;
        y.write(float4(yy,0.,0.,1.),p);avg+=c*.25;
    }
    float yy=luma(avg);
    float2 chroma=float2((avg.b-yy)/1.8556,(avg.r-yy)/1.5748);
    uv.write(float4((128.+224.*chroma)/255.,0.,1.),pos);
}
