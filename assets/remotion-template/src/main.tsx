import React from 'react';
import {AbsoluteFill, Audio, Composition, getRemotionEnvironment, Img, OffthreadVideo, registerRoot, staticFile, useCurrentFrame} from 'remotion';
import project from '../project.json';
import tokens from './tokens.json';
import direction from './direction.json';
import {Stage, Dialogue} from './Stage';

// Supply project-specific scenes to the six ordered layers.
export function Layers({graphic, behind, person, hud, captions}: {
  graphic?: React.ReactNode; behind?: React.ReactNode; person?: React.ReactNode;
  hud?: React.ReactNode; captions?: React.ReactNode;
}) {
  return <AbsoluteFill style={{background: tokens.color.bg, color: tokens.color.text, fontFamily: 'MU UI Local, sans-serif'}}>
    <style>{`
      @font-face{font-family:'MU UI Local';font-weight:400;src:url('${staticFile('fonts/NotoSansSC-Regular.otf')}')}
      @font-face{font-family:'MU UI Local';font-weight:500;src:url('${staticFile('fonts/NotoSansSC-Medium.otf')}')}
      @font-face{font-family:'MU UI Local';font-weight:700;src:url('${staticFile('fonts/NotoSansSC-Bold.otf')}')}
      @font-face{font-family:'MU Display Local';font-weight:900;src:url('${staticFile('fonts/NotoSansSC-Black.otf')}')}
      *{box-sizing:border-box}
    `}</style>
    {project.source ? <OffthreadVideo src={staticFile(project.source)} muted={Boolean(project.voice)}
      style={{width:'100%',height:'100%',objectFit:'cover'}}/> : null}
    {project.voice ? <Audio src={staticFile(project.voice)}/> : null}
    <AbsoluteFill>{graphic}</AbsoluteFill>
    <AbsoluteFill>{behind}</AbsoluteFill>
    <AbsoluteFill>{person}</AbsoluteFill>
    <AbsoluteFill>{hud}</AbsoluteFill>
    <AbsoluteFill>{captions}</AbsoluteFill>
  </AbsoluteFill>;
}

const Film = () => {
  const frame = useCurrentFrame();
  if (!project.source && direction.scenes.length === 0 && getRemotionEnvironment().isRendering) {
    throw new Error('No picture. Bind a direction plan or supply an authored composition before rendering.');
  }
  // Optional aligned transparent sequence: 0000.png, 0001.png, ...
  // For edits/speed changes, apply the SAME source-frame mapping to L0 and L3.
  const person = project.subjectFramesDir ? <Img
    src={staticFile(`${project.subjectFramesDir}/${String(frame).padStart(4,'0')}.png`)}
    style={{width:'100%',height:'100%',objectFit:'cover'}}/> : undefined;
  return <Layers graphic={<Stage/>} person={person} captions={<Dialogue/>}/>;
};

const Root = () => <Composition id="MotionUpgrade" component={Film}
  width={project.width} height={project.height} fps={project.fps} durationInFrames={project.durationInFrames}/>;
registerRoot(Root);
