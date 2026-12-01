'use client';

import {useEffect,useRef,useState} from 'react';
import {buildReliefModel,createReliefRenderer} from './relief-renderer';

export default function ReliefSurface({markup,viewBox,sourceViewBox,active,angle,tilt,elevation,depth,zoom,onZoom,resetKey}){
  const canvas=useRef(null);
  const renderer=useRef(null);
  const dragging=useRef(null);
  const [pan,setPan]=useState([0,0]);
  const [state,setState]=useState('loading');
  const [model,setModel]=useState(null);
  useEffect(()=>{setPan([0,0]);},[resetKey,viewBox]);
  useEffect(()=>{
    if(!active||!viewBox||!markup)return;
    let cancelled=false;
    setState('loading');
    setModel(null);
    buildReliefModel(markup,viewBox,sourceViewBox).then(m=>{if(!cancelled)setModel(m);}).catch(()=>{if(!cancelled)setState('unavailable');});
    return()=>{cancelled=true;};
  },[markup,viewBox,sourceViewBox,active]);
  useEffect(()=>{
    if(!active)return;
    try{renderer.current=createReliefRenderer(canvas.current);}
    catch{setState('unavailable');return;}
    return()=>{renderer.current?.dispose();renderer.current=null;};
  },[active]);
  useEffect(()=>{
    if(!active||!model||!renderer.current)return;
    renderer.current.setModel(model);
  },[active,model]);
  useEffect(()=>{
    if(!active||!model||!renderer.current)return;
    const draw=()=>{if(renderer.current?.draw({angle,tilt,elevation,depth,zoom,pan}))setState('ready');};
    draw();
    const observer=new ResizeObserver(draw);observer.observe(canvas.current);
    return()=>observer.disconnect();
  },[active,model,angle,tilt,elevation,depth,zoom,pan]);
  useEffect(()=>{
    if(!active)return;
    const el=canvas.current;
    const wheel=e=>{e.preventDefault();onZoom(z=>Math.max(.6,Math.min(12,z*Math.exp(-e.deltaY*.0015))));};
    el.addEventListener('wheel',wheel,{passive:false});
    return()=>el.removeEventListener('wheel',wheel);
  },[active,onZoom]);
  if(!active)return null;
  return <div className="relief-stage" data-state={state}>
    <canvas ref={canvas} aria-label="Interpretive recessed groove relief" onPointerDown={e=>{if(e.button!==0)return;e.currentTarget.setPointerCapture(e.pointerId);dragging.current={x:e.clientX,y:e.clientY,pan};}} onPointerMove={e=>{if(!dragging.current||!model)return;const d=dragging.current;const rect=e.currentTarget.getBoundingClientRect();const unit=Math.max(model.frame[0]/rect.width,model.frame[1]*Math.cos(tilt*Math.PI/180)/rect.height)*1.12/zoom;setPan([d.pan[0]-(e.clientX-d.x)*unit,d.pan[1]-(e.clientY-d.y)*unit/Math.cos(tilt*Math.PI/180)]);}} onPointerUp={()=>dragging.current=null} onPointerCancel={()=>dragging.current=null} onLostPointerCapture={()=>dragging.current=null}/>
    {state!=='ready'&&<span className="relief-message">{state==='unavailable'?'Relief unavailable on this device. Switch to tracing.':'Building surface…'}</span>}
    <span className="relief-caption">Interpretive relief · generic stone material; groove depth is inferred, not measured</span>
  </div>;
}
