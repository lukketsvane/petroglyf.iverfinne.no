'use client';

import {useEffect, useMemo, useRef, useState} from 'react';
import ReliefSurface from './relief-surface';

const number = new Intl.NumberFormat('en-GB');
const escapeXml = value => String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
const candidateLabel = v => v.status==='unresolved_ink'?'Unresolved ink':v.name.startsWith('ALTERNATE |')?'Alternate partition':v.name.includes('ALTERNATE')?'Manual alternative':v.name.startsWith('PARTS')?'Independent parts':'Candidate composition';
const attrs = values => Object.entries(values).map(([k,v])=>' '+k+'="'+escapeXml(v)+'"').join('');

function saveElement(payload, element) {
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+payload.viewBox+'" fill="none"><metadata>'+escapeXml(JSON.stringify({...payload.metadata,element_id:element.id}))+'</metadata>'+payload.defs+'<g'+attrs(payload.group_attributes)+'>'+element.svg+'</g></svg>';
  const url = URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
  const a = document.createElement('a');
  a.href=url;a.download=element.id.replace(/[^a-z0-9_-]/gi,'-')+'.svg';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export default function ReconstructionExplorer({manifest}) {
  const sources=manifest.sources;
  const first=sources.find(s=>s.source_id==='wikimedia_122019441'&&s.variants.some(v=>v.public))||sources.find(s=>s.variants.some(v=>v.public))||sources[0];
  const [sourceId,setSourceId]=useState(first.source_id);
  const [variantId,setVariantId]=useState((first.variants.find(v=>v.public)||first.variants[0])?.id);
  const [query,setQuery]=useState('');
  const [payload,setPayload]=useState(null);
  const [selected,setSelected]=useState('');
  const [error,setError]=useState('');
  const [viewBox,setViewBox]=useState('');
  const [reliefBox,setReliefBox]=useState('');
  const [mode,setMode]=useState('relief');
  const [angle,setAngle]=useState(225);
  const [tilt,setTilt]=useState(22);
  const [yaw,setYaw]=useState(0);
  const [elevation,setElevation]=useState(19);
  const [depth,setDepth]=useState(1.2);
  const [zoom,setZoom]=useState(1);
  const [resetKey,setResetKey]=useState(0);
  const group=useRef(null);
  const source=sources.find(s=>s.source_id===sourceId)||first;
  const variant=source.variants.find(v=>v.id===variantId);
  const current=payload?.id===variant?.id?payload:null;
  const element=current?.elements.find(e=>e.id===selected);
  const publicVariants=sources.flatMap(s=>s.variants.filter(v=>v.public));
  const filtered=useMemo(()=>sources.filter(s=>[s.site,s.source_id].some(v=>v.toLowerCase().includes(query.toLowerCase().trim()))),[sources,query]);
  const selectSource=s=>{
    setSourceId(s.source_id);
    setVariantId((s.variants.find(v=>v.public)||s.variants[0])?.id);
    setSelected('');
    setError('');
    history.replaceState(null,'','?source='+encodeURIComponent(s.source_id));
  };
  useEffect(()=>{
    const sid=new URLSearchParams(location.search).get('source');
    const s=sources.find(s=>s.source_id===sid);
    if(s){setSourceId(s.source_id);setVariantId((s.variants.find(v=>v.public)||s.variants[0])?.id);}
  },[]);
  useEffect(()=>{
    setSelected('');setError('');
    if(!variant?.public)return;
    const controller=new AbortController();
    setPayload(null);
    fetch(variant.geometry_url,{signal:controller.signal}).then(async r=>{
      if(!r.ok)throw Error('Geometry unavailable');
      const bytes=await r.arrayBuffer();
      const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
      if(hash!==variant.geometry_sha256)throw Error('Geometry integrity mismatch');
      return JSON.parse(new TextDecoder().decode(bytes));
    }).then(p=>{
      if(controller.signal.aborted)return;
      if(p.id!==variant.id||p.elements.length!==variant.element_count)throw Error('Geometry membership mismatch');
      setPayload(p);setViewBox(p.viewBox);
    }).catch(e=>{if(!controller.signal.aborted&&e.name!=='AbortError')setError(e.message)});
    return()=>controller.abort();
  },[variant]);
  useEffect(()=>{
    if(!current)return;
    const b=group.current?.getBBox();
    const fit=b&&b.width+b.height>0?(()=>{const p=Math.max(b.width,b.height,1)*.07;return [b.x-p,b.y-p,Math.max(b.width,1)+2*p,Math.max(b.height,1)+2*p].join(' ');})():current.viewBox;
    setViewBox(element?fit:current.viewBox);
    setReliefBox(fit);
  },[current,element]);
  useEffect(()=>{setZoom(1);},[viewBox,reliefBox,variantId]);
  const inner=current?current.defs+'<g'+attrs(current.group_attributes)+'>'+(element?element.svg:current.elements.map(e=>e.svg).join(''))+'</g>':'';
  return <main className="scene-shell review-shell">
    <header className="scene-header"><nav aria-label="Atlas views"><a href="/">map</a><a href="/view/">forms</a><a href="/scenes/">scenes</a><span aria-current="page">reconstructions</span></nav><a href={manifest.workspace} target="_blank" rel="noreferrer">Figma ↗</a></header>
    <div className="scene-layout">
      <aside className="scene-list">
        <label htmlFor="reconstruction-search">Reconstruction workspace</label>
        <input id="reconstruction-search" placeholder="Site or source ID" value={query} onChange={e=>setQuery(e.target.value)}/>
        <div className="scene-result-count">{number.format(sources.length)} source boards · {number.format(publicVariants.length)} public candidates</div>
        <div className="scene-list-scroll">{filtered.map(s=><button key={s.source_id} aria-pressed={s.source_id===sourceId} onClick={()=>selectSource(s)}><span>{s.site}</span><small>{s.variants.some(v=>v.public)?s.variants.filter(v=>v.public).length+' candidate export(s)':'Figma review only'} · {s.source_id}</small></button>)}{!filtered.length&&<p>No matching sources</p>}</div>
      </aside>
      <section className="review-workspace">
        <div className="review-context">
          <div><p className="review-kicker">Candidate · not archaeologically approved</p><h1>{source.site}</h1><p>{source.source_id}</p></div>
          <div className="review-selects">
            <select aria-label="Reconstruction variant" value={variantId||''} onChange={e=>{setVariantId(e.target.value);setSelected('');}}>{source.variants.map(v=><option key={v.id} value={v.id}>{candidateLabel(v)} · {v.public?v.element_count+' elements':v.vector_layers+' layers'}</option>)}</select>
            {current&&<select aria-label="Isolate editable element" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Full composition</option>{current.elements.map(e=><option key={e.id} value={e.id}>{e.id}</option>)}</select>}
          </div>
        </div>
        <div className="review-canvas" data-mode={mode}>
          {variant?.public?(current?<><div className="relief-toolbar">
            <div className="relief-switch"><button aria-pressed={mode==='relief'} onClick={()=>setMode('relief')}>Relief</button><button aria-pressed={mode==='tracing'} onClick={()=>setMode('tracing')}>Tracing</button></div>
            {mode==='relief'&&<div className="relief-controls"><label>Light<input aria-label="Light direction" type="range" min="0" max="360" value={angle} onChange={e=>setAngle(+e.target.value)}/></label><label>Elevation<input aria-label="Light elevation" type="range" min="10" max="70" value={elevation} onChange={e=>setElevation(+e.target.value)}/></label><label>Rotate<input aria-label="Viewing rotation" type="range" min="-180" max="180" value={yaw} onChange={e=>setYaw(+e.target.value)}/></label><label>Tilt<input aria-label="Viewing tilt" type="range" min="0" max="55" value={tilt} onChange={e=>setTilt(+e.target.value)}/></label><label>Depth<input aria-label="Interpretive depth" type="range" min=".3" max="2" step=".1" value={depth} onChange={e=>setDepth(+e.target.value)}/></label><button aria-label="Zoom out" onClick={()=>setZoom(z=>Math.max(.6,z/1.3))}>-</button><button aria-label="Zoom in" onClick={()=>setZoom(z=>Math.min(12,z*1.3))}>+</button><button onClick={()=>{setZoom(1);setResetKey(k=>k+1);}}>Fit</button></div>}
          </div><div className="review-geometry"><svg className={mode==='relief'?'tracing-measure':'tracing-display'} aria-label={element?'Isolated candidate element':'Candidate composition'} viewBox={viewBox||current.viewBox} xmlns="http://www.w3.org/2000/svg" role="img" fill="none"><g ref={group} dangerouslySetInnerHTML={{__html:inner}}/></svg><ReliefSurface markup={inner} viewBox={reliefBox||current.viewBox} sourceViewBox={current.viewBox} active={mode==='relief'} angle={angle} tilt={tilt} yaw={yaw} elevation={elevation} depth={depth} zoom={zoom} onZoom={setZoom} resetKey={resetKey}/></div></>:<p>{error||'Loading reconstruction…'}</p>):<div className="review-withheld"><h2>Figma review only</h2><p>{variant?.reason||'No candidate geometry available.'} Public geometry is withheld until reuse rights and source review permit export.</p><a href={variant?.figma_url||source.figma_url} target="_blank" rel="noreferrer">Open editable Figma layers ↗</a></div>}
        </div>
        <footer className="review-footer">
          <div className="review-provenance">
            {variant&&<p>{variant.width} × {variant.height} source pixels{variant.public?' · '+variant.element_count+' editable groups':''}</p>}
            <p>Source documentation: {source.rights_holder}</p>
            <p>Derived tracing; incomplete or uncertain source coverage. Not a verified archaeological scene.</p>
            {source.notes.length>0&&<details><summary>Review notes</summary>{source.notes.map((n,i)=><p key={i}>{n}</p>)}</details>}
          </div>
          <div className="review-actions">
            {current&&element&&<button onClick={()=>saveElement(current,element)}>export element SVG</button>}
            {variant?.public&&<a className="review-export" href={variant.svg_url} download={source.source_id+'-'+variant.id+'.svg'}>export composition SVG</a>}
            <a href={variant?.figma_url||source.figma_url} target="_blank" rel="noreferrer">Figma layers ↗</a>
            {source.source_url&&<a href={source.source_url} target="_blank" rel="noreferrer">source ↗</a>}
            {source.licence_url&&<a href={source.licence_url} target="_blank" rel="noreferrer">source terms ↗</a>}
          </div>
        </footer>
      </section>
    </div>
  </main>;
}
