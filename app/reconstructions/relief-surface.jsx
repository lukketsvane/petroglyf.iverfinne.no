'use client';

import {useEffect,useRef,useState} from 'react';
import {buildReliefDetail,buildReliefModel,createReliefRenderer} from './relief-renderer';
import {cameraProjection,detailWindow} from './relief-model.mjs';

export default function ReliefSurface({markup,viewBox,sourceViewBox,active,angle,tilt,yaw,elevation,depth,zoom,onZoom,resetKey}){
  const canvas=useRef(null);
  const renderer=useRef(null);
  const pointers=useRef(new Map());
  const gesture=useRef(null);
  const [pan,setPan]=useState([0,0]);
  const [state,setState]=useState('loading');
  const [model,setModel]=useState(null);
  const [contextVersion,setContextVersion]=useState(0);
  const [detail,setDetail]=useState(null);
  const live=useRef({pan,zoom});
  live.current={pan,zoom};
  useEffect(()=>{setPan([0,0]);pointers.current.clear();gesture.current=null;},[resetKey,viewBox]);
  useEffect(()=>{
    if(!active||!viewBox||!markup)return;
    let cancelled=false;
    setState('loading');
    setModel(null);setDetail(null);
    buildReliefModel(markup,viewBox,sourceViewBox).then(m=>{if(!cancelled)setModel(m);}).catch(()=>{if(!cancelled)setState('unavailable');});
    return()=>{cancelled=true;};
  },[markup,viewBox,sourceViewBox,active]);
  useEffect(()=>{
    if(!active)return;
    const el=canvas.current;
    let instance;
    const lost=e=>{e.preventDefault();renderer.current=null;setState('recovering');};
    const restored=()=>{setState('loading');setContextVersion(v=>v+1);};
    el.addEventListener('webglcontextlost',lost);
    el.addEventListener('webglcontextrestored',restored);
    try{instance=createReliefRenderer(el);renderer.current=instance;}
    catch{setState('unavailable');}
    return()=>{
      el.removeEventListener('webglcontextlost',lost);
      el.removeEventListener('webglcontextrestored',restored);
      instance?.dispose();renderer.current=null;
    };
  },[active,contextVersion]);
  useEffect(()=>{
    if(!active||!model||!renderer.current)return;
    renderer.current.setModel(model);
  },[active,model,contextVersion]);
  useEffect(()=>{
    if(!active||!model||!renderer.current)return;
    if(zoom<2){setDetail(null);return;}
    const el=canvas.current;
    let timer,cancelled=false,revision=0;
    const refresh=()=>{
      const id=++revision;
      clearTimeout(timer);
      timer=setTimeout(async()=>{
        const window=detailWindow(model.frame,el.clientWidth,el.clientHeight,tilt,zoom,pan,yaw);
        if(!window){if(!cancelled&&id===revision)setDetail(null);return;}
        try{
          const tile=await buildReliefDetail(markup,model,window);
          if(!cancelled&&id===revision)setDetail({model,tile});
        }catch{if(!cancelled&&id===revision)setDetail(null);}
      },180);
    };
    refresh();
    const observer=new ResizeObserver(refresh);observer.observe(el);
    return()=>{cancelled=true;clearTimeout(timer);observer.disconnect();};
  },[active,model,markup,zoom,tilt,yaw,pan]);
  useEffect(()=>{
    if(!active||!model||!renderer.current)return;
    renderer.current.setDetail(detail?.model===model?detail.tile:null);
  },[active,model,detail,contextVersion]);
  useEffect(()=>{
    if(!active||!model||!renderer.current)return;
    const draw=()=>{if(renderer.current?.draw({angle,tilt,yaw,elevation,depth,zoom,pan}))setState('ready');};
    draw();
    const observer=new ResizeObserver(draw);observer.observe(canvas.current);
    return()=>observer.disconnect();
  },[active,model,detail,angle,tilt,yaw,elevation,depth,zoom,pan,contextVersion]);
  function applyView(nextPan,nextZoom){
    live.current={pan:nextPan,zoom:nextZoom};
    setPan(nextPan);onZoom(nextZoom);
  }
  function points(){
    const list=Array.from(pointers.current.values());
    if(list.length===1)return {center:list[0],distance:0};
    if(list.length===2){
      const [a,b]=list;
      return {center:[(a[0]+b[0])*.5,(a[1]+b[1])*.5],distance:Math.hypot(a[0]-b[0],a[1]-b[1])};
    }
    return null;
  }
  function rebase(){
    const p=points();
    gesture.current=p?{...p,...live.current}:null;
  }
  function offset(point,z,rect){
    return cameraProjection(model.frame,rect.width,rect.height,tilt,yaw,z).offset(point[0]-rect.left-rect.width*.5,point[1]-rect.top-rect.height*.5);
  }
  function moveView(anchor,point,nextZoom,rect){
    const a=offset(anchor.center,anchor.zoom,rect);
    const b=offset(point,nextZoom,rect);
    applyView([anchor.pan[0]+a[0]-b[0],anchor.pan[1]+a[1]-b[1]],nextZoom);
  }
  function pointerDown(e){
    if(!model||e.button!==0||pointers.current.size>=2)return;
    e.currentTarget.setPointerCapture(e.pointerId);
    pointers.current.set(e.pointerId,[e.clientX,e.clientY]);
    rebase();
  }
  function pointerMove(e){
    if(!model||!pointers.current.has(e.pointerId)||!gesture.current)return;
    pointers.current.set(e.pointerId,[e.clientX,e.clientY]);
    const p=points(),g=gesture.current;
    const nextZoom=g.distance?Math.max(.6,Math.min(12,g.zoom*p.distance/g.distance)):g.zoom;
    moveView(g,p.center,nextZoom,e.currentTarget.getBoundingClientRect());
  }
  function pointerEnd(e){
    if(pointers.current.delete(e.pointerId))rebase();
  }
  useEffect(()=>{
    if(!active||!model)return;
    const el=canvas.current;
    const wheel=e=>{
      e.preventDefault();
      const center=[e.clientX,e.clientY],current=live.current;
      const nextZoom=Math.max(.6,Math.min(12,current.zoom*Math.exp(-e.deltaY*.0015)));
      moveView({...current,center},center,nextZoom,el.getBoundingClientRect());
    };
    el.addEventListener('wheel',wheel,{passive:false});
    return()=>el.removeEventListener('wheel',wheel);
  },[active,model,tilt,yaw,onZoom]);
  if(!active)return null;
  return <div className="relief-stage" data-state={state} data-zoom={zoom} data-detail={detail?.model===model&&detail?"native-zoom":"overview"} data-field-density={model?detail?.model===model?detail.tile.density/model.density:1:0}>
    <canvas ref={canvas} aria-label="Interpretive recessed groove relief" onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={pointerEnd} onPointerCancel={pointerEnd} onLostPointerCapture={pointerEnd}/>
    {state!=='ready'&&<span className="relief-message">{state==='unavailable'?'Relief unavailable on this device. Switch to tracing.':state==='recovering'?'Restoring relief surface. Tracing remains available.':'Building surface…'}</span>}
    <span className="relief-caption">Interpretive relief · generic stone material; groove depth is inferred, not measured</span>
  </div>;
}
