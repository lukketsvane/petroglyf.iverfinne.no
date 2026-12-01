'use client';

import { useEffect, useMemo, useRef, useState } from 'react';

const labels = ['unclassified', 'human', 'boat', 'animal', 'symbol'];
const number = new Intl.NumberFormat('en-GB');
const qaLabels = {
  verified_pass: 'Independent trace agreement',
  disagreement_major: 'Major trace disagreement',
  disagreement_moderate: 'Moderate trace disagreement',
  disagreement_minor: 'Minor trace disagreement',
  not_dual_traced: 'No independent second trace'
};
const get = (url, signal) => fetch(url, { signal }).then(r => {
  if (!r.ok) throw Error(url + ': ' + r.status);
  return r.json();
});
const padded = ([x,y,w,h]) => {
  const pad = Math.max(w,h,1)*.045;
  return [x-pad,y-pad,Math.max(w,1)+pad*2,Math.max(h,1)+pad*2];
};
const matrix = e => 'matrix(' + e.matrix.join(' ') + ')';
const xml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
const year = n => n == null ? 'undated' : n < 0 ? number.format(-n)+' BCE' : n === 0 ? 'BCE/CE' : number.format(n)+' CE';

function saveSvg(payload, element) {
  const elements = element ? [element] : payload.elements;
  const box = element ? element.view_box : payload.frame.join(' ');
  const metadata = { source_id: payload.source_id, source_url: payload.source_url, source_sha256: payload.source_sha256, rights_holder: payload.rights_holder, licence: payload.licence, coverage: 'partial_or_unknown', elements: elements.map(e => ({ figure_id:e.id, svg_sha256:e.svg_sha256, qa_status:e.qa_status, review_status:e.review_status })) };
  const paths = elements.map(e => '<path id="'+xml(e.id)+'"'+(element?'':' transform="'+matrix(e)+'"')+' fill="#171717" fill-rule="'+e.fill_rule+'" d="'+xml(e.path)+'"/>').join('\n');
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+xml(box)+'"><metadata>'+xml(JSON.stringify(metadata))+'</metadata>\n'+paths+'\n</svg>';
  const url = URL.createObjectURL(new Blob([svg], {type:'image/svg+xml'}));
  const a = document.createElement('a');
  a.href = url;
  a.download = (element ? element.id : 'composition-'+payload.source_sha256.slice(0,16))+'.svg';
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function SceneCanvas({ payload, selected, setSelected, monochrome }) {
  const svg = useRef(null);
  const fitBox = padded(payload.bounds);
  const [box, setBox] = useState(fitBox);
  const camera = useRef(fitBox);
  const pointers = useRef(new Map());
  const gesture = useRef({moved:false, element:null});
  const update = value => { camera.current = value; setBox(value); };
  const midpoint = (a,b) => ({x:(a.x+b.x)/2,y:(a.y+b.y)/2});
  const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
  const point = e => ({x:e.clientX,y:e.clientY});
  const world = (p,b) => {
    const r = svg.current.getBoundingClientRect(), scale = Math.min(r.width/b[2],r.height/b[3]);
    return [b[0]+(p.x-r.left-(r.width-b[2]*scale)/2)/scale,b[1]+(p.y-r.top-(r.height-b[3]*scale)/2)/scale];
  };
  const move = (from,to,factor=1) => {
    const b = camera.current, anchor = world(from,b);
    const w = Math.max(fitBox[2]/50,Math.min(Math.max(payload.frame[2],fitBox[2])*4,b[2]/factor));
    const next = [b[0],b[1],w,b[3]*w/b[2]], offset = world(to,next);
    next[0] += anchor[0]-offset[0]; next[1] += anchor[1]-offset[1];
    if(next.every(Number.isFinite)) update(next);
  };
  const zoom = factor => {
    const r=svg.current.getBoundingClientRect(), p={x:r.left+r.width/2,y:r.top+r.height/2};
    move(p,p,factor);
  };
  useEffect(() => {
    const el=svg.current;
    const wheel=e=>{e.preventDefault();const p=point(e);const unit=e.deltaMode===1?16:e.deltaMode===2?el.clientHeight:1;move(p,p,Math.exp(-e.deltaY*unit*.002));};
    el.addEventListener('wheel',wheel,{passive:false});
    return()=>el.removeEventListener('wheel',wheel);
  }, []);
  const down = e => {
    if(e.pointerType==='mouse'&&e.button!==0)return;
    const ps=pointers.current,p=point(e);
    svg.current.setPointerCapture(e.pointerId);ps.set(e.pointerId,p);
    if(ps.size===1)gesture.current={moved:false,start:p,element:e.target.closest('[data-element]')?.dataset.element||null};
    else gesture.current.moved=true;
  };
  const drag = e => {
    const ps=pointers.current, prev=ps.get(e.pointerId);
    if(!prev)return;
    const before=[...ps.values()],next=point(e);ps.set(e.pointerId,next);
    if(ps.size===1){
      const g=gesture.current;
      if(!g.moved&&distance(g.start,next)<5)return;
      move(g.moved?prev:g.start,next);g.moved=true;
    }else if(ps.size===2){
      const after=[...ps.values()],d=distance(...before);
      if(d>2)move(midpoint(...before),midpoint(...after),distance(...after)/d);
    }
  };
  const end = (e,cancel=false) => {
    const ps=pointers.current;
    if(!ps.has(e.pointerId))return;
    ps.delete(e.pointerId);
    if(!ps.size&&!cancel&&!gesture.current.moved)setSelected(gesture.current.element===selected?null:gesture.current.element);
  };
  const magnification=Math.round(fitBox[2]/box[2]*100);
  return <div className="scene-canvas">
    <div className="canvas-toolbar" aria-label="Composition controls">
      <button onClick={()=>update(fitBox)} aria-label="Fit traced geometry">fit</button>
      <button onClick={()=>update(payload.frame)} aria-label="Show source frame">frame</button>
      <span className="canvas-zoom">{magnification}%</span>
      <button onClick={()=>zoom(1/1.5)} aria-label="Zoom out">−</button>
      <button onClick={()=>zoom(1.5)} aria-label="Zoom in">+</button>
    </div>
    <svg ref={svg} id="source-composition" viewBox={box.join(' ')} role="group" aria-label="Source composition in recorded image coordinates"
      onPointerDown={down} onPointerMove={drag} onPointerUp={e=>end(e)} onPointerCancel={e=>end(e,true)} onLostPointerCapture={e=>end(e,true)}
      className={monochrome?'monochrome':''}>
      {payload.elements.map(e=><path key={e.id} data-element={e.id} d={e.path} transform={matrix(e)} fillRule={e.fill_rule}
        className={'scene-path family-'+e.family+(selected===null||selected===e.id?'':' muted')}
        role="button" tabIndex={0} aria-label={labels[e.family]+' tracing'} aria-pressed={selected===e.id}
        onKeyDown={ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();setSelected(selected===e.id?null:e.id);}}}/>)}
    </svg>
  </div>;
}

export default function SceneExplorer() {
  const [index,setIndex]=useState(null);
  const [payload,setPayload]=useState(null);
  const [error,setError]=useState('');
  const [query,setQuery]=useState('');
  const [filter,setFilter]=useState('all');
  const [sceneId,setSceneId]=useState('');
  const [selected,setSelected]=useState(null);
  const [mode,setMode]=useState('composition');
  const [monochrome,setMonochrome]=useState(true);
  useEffect(()=>{
    const controller=new AbortController();
    get('/scenes.json',controller.signal).then(data=>{
      const params=new URLSearchParams(location.search), figure=params.get('figure');
      const scene=data.scenes.find(s=>s.id===params.get('scene'))||data.scenes.find(s=>s.figure_ids.includes(figure))||data.scenes[0];
      setIndex(data);setSceneId(scene.id);
      if(scene.figure_ids.includes(figure))setSelected(figure);
    }).catch(e=>{if(e.name!=='AbortError')setError(e.message)});
    return()=>controller.abort();
  },[]);
  const scene=index?.scenes.find(s=>s.id===sceneId);
  useEffect(()=>{
    if(!scene)return;
    const controller=new AbortController();
    setPayload(null);setError('');
    get(scene.geometry_url,controller.signal).then(data=>{
      if(data.id!==scene.id||data.elements.length!==scene.figure_ids.length||data.elements.some((e,i)=>e.id!==scene.figure_ids[i]))throw Error('Scene geometry membership mismatch');
      setPayload(data);
    }).catch(e=>{if(e.name!=='AbortError')setError(e.message)});
    return()=>controller.abort();
  },[scene]);
  const scenes=useMemo(()=>{
    const q=query.trim().toLowerCase();
    return index?.scenes.filter(s=>(!q||[s.site,s.country,s.source_id,...s.figure_ids].some(v=>(v||'').toLowerCase().includes(q)))&&
      (filter==='all'||filter==='multi'&&s.members.length>1||filter==='flagged'&&(s.review_count>0||s.legacy_crop_cap||s.dimensions_status!=='reported_dimensions'||(s.qa_counts.disagreement_major||0)>0)||filter==='agreement'&&(s.qa_counts.verified_pass||0)>0))||[];
  },[index,query,filter]);
  const current=payload?.id===sceneId?payload:null;
  const element=current?.elements.find(e=>e.id===selected);
  const selectScene=s=>{
    setSceneId(s.id);setSelected(null);
    const u=new URL(location.href);u.searchParams.delete('figure');u.searchParams.set('scene',s.id);
    history.replaceState(null,'',u);
  };
  if(!scene)return <main className="scene-loading">{error?'Scene data could not be loaded: '+error:'Loading source compositions...'}<a href="/">Return to map</a></main>;
  return <main className="scene-shell">
    <header className="scene-header">
      <nav aria-label="Atlas views"><a href="/">map</a><a href="/view/">forms</a><span aria-current="page">scenes</span><a href="/reconstructions/">reconstructions</a></nav>
      <div className="scene-total">{number.format(index.scenes.length)} source compositions</div>
    </header>
    <div className="scene-layout">
      <aside className="scene-list">
        <label htmlFor="scene-search">Find a source composition</label>
        <input id="scene-search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Site, country or record ID"/>
        <select aria-label="Filter compositions" value={filter} onChange={e=>setFilter(e.target.value)}>
          <option value="all">all compositions</option><option value="multi">multiple elements</option><option value="flagged">flagged for review</option><option value="agreement">trace agreement available</option>
        </select>
        <div className="scene-result-count">{number.format(scenes.length)} matching sources</div>
        <div className="scene-list-scroll">
          {scenes.map(s=><button key={s.id} aria-pressed={s.id===scene.id} onClick={()=>selectScene(s)}>
            <span>{s.site}</span><small>{s.country} · {s.members.length} regions · {s.source_id}</small>
          </button>)}
          {!scenes.length&&<p>No matching sources</p>}
        </div>
      </aside>
      <section className="scene-workspace">
        <div className="scene-context">
          <div><h1>{scene.site}</h1><p>{scene.country} · {scene.source_id} · {scene.members.length} of {scene.archived_regions} archived regions</p>
          <p>Partial source reconstruction · native image coordinates</p>
          <p>{scene.qa_counts.verified_pass||0} independent trace agreements{scene.dimensions_status==='reported_dimensions'?'':' · frame extent needs review'}{scene.legacy_crop_cap?' · extraction cap reached':''}</p></div>
          <div className="scene-options">
            <div className="scene-mode" aria-label="Display mode">
              <button aria-pressed={mode==='composition'} onClick={()=>setMode('composition')}>composition</button>
              <button aria-pressed={mode==='elements'} onClick={()=>setMode('elements')}>elements</button>
            </div>
            <button className="ink-toggle" aria-pressed={!monochrome} onClick={()=>setMonochrome(v=>!v)}>{monochrome?'motif colors':'monochrome'}</button>
          </div>
        </div>
        {!current?<div className="scene-empty">{error?'Could not load composition: '+error:'Loading exact source geometry...'}</div>:mode==='composition'?
          <SceneCanvas key={current.id} payload={current} selected={selected} setSelected={setSelected} monochrome={monochrome}/>:
          <div className={'scene-element-grid'+(monochrome?' monochrome':'')} aria-label="Individual source elements">
            {current.elements.map(e=><button key={e.id} data-element={e.id} aria-label={labels[e.family]+' tracing'} aria-pressed={selected===e.id} onClick={()=>setSelected(selected===e.id?null:e.id)}>
              <svg viewBox={padded(e.bounds).join(' ')}><path d={e.path} fillRule={e.fill_rule} className={'scene-path family-'+e.family}/></svg>
            </button>)}
          </div>}
        <footer className="scene-footer">
          <div className="scene-inspector">
            <span>{element?labels[element.family]+' · '+element.id:'Select an element to isolate it.'}</span>
            {element&&<small>{qaLabels[element.qa_status]||'Trace status unknown'}{element.trace_iou!=null?' · IoU '+Number(element.trace_iou).toFixed(3):''}{element.review_reason?' · '+element.review_reason.replaceAll('_',' '):''}<br/>{year(element.date_from)} – {year(element.date_to)} · {element.geo_level.replaceAll('_',' ')}</small>}
          </div>
          {selected!==null&&<button onClick={()=>setSelected(null)}>clear selection</button>}
          {current&&<button className="svg-export" onClick={()=>saveSvg(current,element)}>export {element?'element':'composition'} SVG</button>}
          {scene.source_url&&/^https?:\/\//.test(scene.source_url)&&<a href={scene.source_url} target="_blank" rel="noreferrer">source record ↗</a>}
        </footer>
      </section>
    </div>
  </main>;
}
