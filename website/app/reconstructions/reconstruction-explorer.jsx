'use client';

import {useEffect,useMemo,useRef,useState} from 'react';
import Link from 'next/link';
import {useSearchParams} from 'next/navigation';
import ReliefSurface from './relief-surface';
import {englishPlace} from '../vectors/english-labels.mjs';

const siteName = name => englishPlace(name).replace(/\(del (\d+)\)/g,'(part $1)')
  .replace('Bru sogn, Kinn pgd.', 'Bru Parish, Kinn parish district').replace(' baksidan', ' (reverse)');
const searchText = value => value.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replaceAll('ø','o').replaceAll('æ','ae');

const escapeXml = value => String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
const candidateLabel = v => v.kind==='candidate_composition'?'Catalogue tracing':v.status==='unresolved_ink'?'Unresolved ink':v.name.startsWith('ALTERNATE |')?'Alternate partition':v.name.includes('ALTERNATE')?'Manual alternative':v.name.startsWith('PARTS')?'Independent parts':'Candidate composition';
const attrs = values => Object.entries(values).map(([k,v])=>' '+k+'="'+escapeXml(v)+'"').join('');
const defaultVariant = s => (s.variants.find(v=>v.public)||s.variants[0])?.id;
// One line carries every caveat: candidate status, partial/uncertain coverage, no archaeological verification.
const CAVEAT = 'Candidate · partial, uncertain tracing · not archaeologically verified';
const CAVEAT_FULL = 'Derived tracing; incomplete or uncertain source coverage. Not a verified archaeological scene.';

// Exports keep provenance (source ID, link, checksum, review status), not credits or licences.
const provenance = ({rights_holder, licence, licence_url, adaptation_licence, adaptation_licence_url, ...rest}) => rest;
const POLICY_NOTE = /\b(?:creative\s+commons|cc(?:\s*0|\s*by(?:-[a-z0-9.]+)*)|licen[cs]e[ds]?|contributor\s*:|attribution|credits?)\b/i;
const publicNotes = notes => (notes || []).map(n => String(n).split(/\s*[|•·]\s*/).filter(p => p && !POLICY_NOTE.test(p)).join(' · ').trim()).filter(Boolean);

function catalogueGeometry(p,source,variant) {
  if(p.source_id!==source.source_id||p.id!=='candidate:'+p.source_sha256||p.frame.join(' ')!=='0 0 '+variant.width+' '+variant.height)throw Error('Catalogue frame mismatch');
  const metadata={source_id:p.source_id,source_url:p.source_url,source_sha256:p.source_sha256,figma_url:source.figma_url,review_status:'candidate',coverage:p.coverage};
  return {id:p.id,viewBox:p.frame.join(' '),defs:'',group_attributes:{fill:'#171a1b'},metadata,elements:p.elements.map(e=>({
    id:e.id,svg:'<path'+attrs({id:e.id,d:e.path,'fill-rule':e.fill_rule,transform:'matrix('+e.matrix.join(' ')+')'})+'/>'
  }))};
}

function saveDrawing(payload, element) {
  const metadata=provenance(payload.metadata);
  const content=element?element.svg:payload.elements.map(e=>e.svg).join('');
  if(element)metadata.element_id=element.id;
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+payload.viewBox+'" fill="none"><metadata>'+escapeXml(JSON.stringify(metadata))+'</metadata>'+payload.defs+'<g'+attrs(payload.group_attributes)+'>'+content+'</g></svg>';
  const url = URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
  const a = document.createElement('a');
  a.href=url;a.download=(element?element.id:metadata.source_id+'-candidate').replace(/[^a-z0-9_-]/gi,'-')+'.svg';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

const ICONS = {
  search:<><circle cx="8.5" cy="8.5" r="5"/><path d="M12.3 12.3 16.5 16.5"/></>,
  relief:<><path d="M2.5 15.5h15"/><path d="M4.5 15.5c1.2-4.2 3.1-7.5 5.5-7.5s4.3 3.3 5.5 7.5"/><path d="M10.5 10.5l2 2.6M11.6 8.9l2.4 3.2"/></>,
  tracing:<path d="M3 14.5c1.6-4.5 3.4-6.5 4.6-4.6 1.3 2-.2 4.6 1.6 4.6 2.2 0 2.4-7.9 5-7.9 1.2 0 2 1.3 2.8 2.6"/>,
  sun:<><circle cx="10" cy="10" r="3.2"/><path d="M10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M4.7 15.3l1.4-1.4M13.9 6.1l1.4-1.4"/></>,
  azimuth:<><circle cx="10" cy="10" r="6.5"/><path d="M10 10l3.6-3.6"/><circle cx="14.4" cy="5.6" r="1.6"/></>,
  elevation:<><path d="M2.5 15.5h15"/><path d="M6 15.5a4 4 0 0 1 8 0"/><path d="M10 3.5v4.5M8.2 5.3 10 3.5l1.8 1.8"/></>,
  rotate:<><path d="M15.5 10a5.5 5.5 0 1 1-1.6-3.9"/><path d="M14.5 2.8v3.6h-3.6"/></>,
  tilt:<path d="M2.5 15.5 6.5 7h11l-4 8.5z"/>,
  depth:<path d="M2.5 7h4l3.5 7 3.5-7h4"/>,
  minus:<path d="M5 10h10"/>,
  plus:<path d="M5 10h10M10 5v10"/>,
  fit:<path d="M3.5 7.5v-4h4M12.5 3.5h4v4M16.5 12.5v4h-4M7.5 16.5h-4v-4"/>,
  download:<path d="M10 3v9.5M6 8.5l4 4 4-4M4 16.5h12"/>,
  element:<><rect x="3" y="3" width="7.5" height="7.5" rx="1.2"/><path d="M14.5 7.5v9M11.5 13.5l3 3 3-3"/></>,
  layers:<><path d="M10 3 17 7l-7 4-7-4z"/><path d="M3 10.5l7 4 7-4"/><path d="M3 14l7 4 7-4"/></>,
  record:<><path d="M11.5 3H5v14h10V6.5z"/><path d="M11.5 3v3.5H15M7.5 10.5h5M7.5 13.5h5"/></>,
  terms:<><circle cx="10" cy="10" r="7"/><path d="M12.5 8a3 3 0 1 0 0 4"/></>,
  scene:<><rect x="2.5" y="4" width="15" height="12" rx="1.5"/><path d="M5.5 13l3-4 2 2.5 1.5-2 2.5 3.5"/></>,
  map:<><path d="M10 17.5s5.5-5 5.5-9.5a5.5 5.5 0 0 0-11 0c0 4.5 5.5 9.5 5.5 9.5z"/><circle cx="10" cy="8" r="2"/></>,
  info:<><circle cx="10" cy="10" r="7.5"/><path d="M10 9v5"/><circle cx="10" cy="6.3" r=".6"/></>
};
const Icon = ({name}) => <svg className="rx-icon" viewBox="0 0 20 20" aria-hidden="true" focusable="false">{ICONS[name]}</svg>;

const SLIDERS = [
  ['azimuth','Light direction',0,360,1,'angle'],
  ['elevation','Light elevation',10,70,1,'elevation'],
  ['rotate','Viewing rotation',-180,180,1,'yaw'],
  ['tilt','Viewing tilt',0,55,1,'tilt'],
  ['depth','Interpretive depth',.3,2,.1,'depth']
];

export default function ReconstructionExplorer({sources}) {
  const params=useSearchParams();
  const wanted=params.get('source');
  const wantedVariant=params.get('variant');
  const fallback=sources.find(s=>s.source_id==='wikimedia_122019441')||sources[0];
  const pick=id=>sources.find(s=>s.source_id===id);
  const initial=pick(wanted)||fallback;
  const [sourceId,setSourceId]=useState(initial.source_id);
  const [variantId,setVariantId]=useState(()=>{const v=params.get('variant');return initial.variants.some(x=>x.id===v)?v:defaultVariant(initial);});
  const [query,setQuery]=useState('');
  const [payload,setPayload]=useState(null);
  const [selected,setSelected]=useState('');
  const [error,setError]=useState('');
  const [viewBox,setViewBox]=useState('');
  const [reliefBox,setReliefBox]=useState('');
  const [mode,setMode]=useState('relief');
  const [tune,setTune]=useState(false);
  const [view,setView]=useState({angle:225,tilt:22,yaw:0,elevation:19,depth:1.2});
  const [zoom,setZoom]=useState(1);
  const [resetKey,setResetKey]=useState(0);
  const [notice,setNotice]=useState('');
  const group=useRef(null);
  const list=useRef(null);
  const info=useRef(null);
  const replacedInvalid=useRef('');
  const source=pick(sourceId)||fallback;
  const variant=source.variants.find(v=>v.id===variantId);
  const current=payload?.id===variant?.id?payload:null;
  const element=current?.elements.find(e=>e.id===selected);
  const scene=source.scene;
  const figma=variant?.figma_url||source.figma_url;
  const notes=useMemo(()=>publicNotes(source.notes),[source.notes]);
  const filtered=useMemo(()=>{const q=searchText(query.trim());return q?sources.filter(s=>[s.site,siteName(s.site),s.source_id].some(v=>searchText(v).includes(q))):sources;},[sources,query]);

  const show=(s,v)=>{
    setSourceId(s.source_id);
    setVariantId(s.variants.some(x=>x.id===v)?v:defaultVariant(s));
    setSelected('');
    setError('');
    if(info.current)info.current.open=false;
  };
  const sync=(s,v)=>history.replaceState(null,'','?source='+encodeURIComponent(s.source_id)+(v&&v!==defaultVariant(s)?'&variant='+encodeURIComponent(v):''));
  const selectSource=s=>{setNotice('');show(s);sync(s);};
  const selectVariant=v=>{setNotice('');setVariantId(v);setSelected('');sync(source,v);};

  // The URL is the state: react when ?source= changes from outside (tab resume, cross-links, back/forward).
  useEffect(()=>{
    if(!wanted){setNotice('');return;}
    const s=pick(wanted);
    if(s){
      if(replacedInvalid.current===s.source_id){replacedInvalid.current='';return;}
      setNotice('');
      const targetVariant=s.variants.some(x=>x.id===wantedVariant)?wantedVariant:defaultVariant(s);
      if(s.source_id!==sourceId||targetVariant!==variantId)show(s,wantedVariant);
      return;
    }
    replacedInvalid.current=fallback.source_id;
    setNotice('Unknown source “'+wanted+'”. Showing '+siteName(fallback.site)+'.');
    if(sourceId!==fallback.source_id)show(fallback);
    sync(fallback);
  },[wanted,wantedVariant]);
  useEffect(()=>{
    const box=list.current,el=box?.querySelector('[aria-pressed="true"]');
    if(!el)return;
    const r=el.getBoundingClientRect(),c=box.getBoundingClientRect();
    if(r.top<c.top||r.bottom>c.bottom)box.scrollTop+=r.top-c.top-(c.height-r.height)/2;
    if(r.left<c.left||r.right>c.right)box.scrollLeft+=r.left-c.left-(c.width-r.width)/2;
  },[sourceId]);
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
      const drawing=variant.kind==='candidate_composition'?catalogueGeometry(p,source,variant):p;
      setPayload(drawing);setViewBox(drawing.viewBox);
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

  return <main className="rx" data-source={source.source_id}>
    <aside className="rx-list">
      <a className="pg-skip" href="#rx-work">Skip the list of sources</a>
      <label className="rx-find"><Icon name="search"/><input type="search" aria-label="Search sources by site or source ID" placeholder="Search" value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <span className="rx-count" role="status">{query.trim()?filtered.length+' / '+sources.length:sources.length} sources</span>
      <div className="rx-sources" ref={list}>
        {filtered.map(s=><button key={s.source_id} data-source={s.source_id} aria-pressed={s.source_id===sourceId} title={s.source_id} onClick={()=>selectSource(s)}>
          <span className="rx-site">{siteName(s.site)}</span>
        </button>)}
        {!filtered.length&&<p className="rx-none">No match</p>}
      </div>
    </aside>
    <section className="rx-work" id="rx-work" tabIndex={-1}>
      <header className="rx-head">
        <div className="rx-title">
          <p className="rx-kicker" title={CAVEAT_FULL}>{variant?.kind==='candidate_composition'?'Catalogue candidate · partial tracing · not archaeologically verified':CAVEAT}</p>
          <h1 data-source={source.source_id}>{siteName(source.site)}</h1>
          {notice&&<p className="rx-notice" role="status">{notice}</p>}
        </div>
        {scene&&<nav className="rx-nav" aria-label="Same composition elsewhere">
          <Link href={'/?scene='+encodeURIComponent(scene)} prefetch={false} aria-label="Show on map" title="Show this composition on the map"><Icon name="map"/></Link>
        </nav>}
        {(source.variants.length>1||variant?.public)&&<div className="rx-selects">
          {source.variants.length>1&&<div className="rx-variants" role="group" aria-label="Reconstruction variant">{source.variants.map((v,i)=>{const label=candidateLabel(v)+' · '+(v.public?v.element_count+' elements':v.vector_layers+' layers, Figma review only');return <button key={v.id} data-variant={v.id} aria-pressed={v.id===variantId} aria-label={'Variant '+(i+1)+': '+label} title={label} onClick={()=>selectVariant(v.id)}>{i+1}</button>;})}</div>}
          {variant?.public&&<select aria-label="Isolate editable element" value={selected} disabled={!current} onChange={e=>setSelected(e.target.value)}><option value="">Full composition</option>{current?.elements.map(e=><option key={e.id} value={e.id}>{e.id}</option>)}</select>}
        </div>}
      </header>
      <div className="rx-canvas" data-mode={mode}>
        {variant?.public?<>
          <div className="relief-toolbar">
            <div className="relief-switch" role="group" aria-label="Display">
              <button aria-pressed={mode==='relief'} aria-label="Relief" title="Interpretive relief" onClick={()=>setMode('relief')}><Icon name="relief"/></button>
              <button aria-pressed={mode==='tracing'} aria-label="Tracing" title="Candidate tracing" onClick={()=>setMode('tracing')}><Icon name="tracing"/></button>
            </div>
            {mode==='relief'&&<div className="relief-controls">
              <button className="rx-tune" aria-label="Light and view" title="Light and view" aria-expanded={tune} aria-controls="rx-sliders" onClick={()=>setTune(t=>!t)}><Icon name="sun"/></button>
              <div className="relief-sliders" id="rx-sliders" data-open={tune} onKeyDown={e=>{if(e.key==='Escape')setTune(false);}}>
                {SLIDERS.map(([icon,label,min,max,step,key])=><label key={key} title={label}><Icon name={icon}/><input aria-label={label} type="range" min={min} max={max} step={step} value={view[key]} onChange={e=>{const value=+e.target.value;setView(v=>({...v,[key]:value}));}}/></label>)}
              </div>
              <div className="rx-zoom">
                <button aria-label="Zoom out" title="Zoom out" onClick={()=>setZoom(z=>Math.max(.6,z/1.3))}><Icon name="minus"/></button>
                <button aria-label="Zoom in" title="Zoom in" onClick={()=>setZoom(z=>Math.min(12,z*1.3))}><Icon name="plus"/></button>
                <button aria-label="Fit" title="Fit to view" onClick={()=>{setZoom(1);setResetKey(k=>k+1);}}><Icon name="fit"/></button>
              </div>
            </div>}
          </div>
          <div className="rx-geometry">{current?<>
            <svg className={'rx-drawing '+(mode==='relief'?'tracing-measure':'tracing-display')} aria-label={element?'Isolated candidate element':'Candidate composition'} viewBox={viewBox||current.viewBox} xmlns="http://www.w3.org/2000/svg" role="img" fill="none"><g ref={group} dangerouslySetInnerHTML={{__html:inner}}/></svg>
            <ReliefSurface markup={inner} viewBox={reliefBox||current.viewBox} sourceViewBox={current.viewBox} active={mode==='relief'} angle={view.angle} tilt={view.tilt} yaw={view.yaw} elevation={view.elevation} depth={view.depth} zoom={zoom} onZoom={setZoom} resetKey={resetKey}/>
          </>:<p className="rx-status" role="status">{error||'Loading…'}</p>}</div>
        </>:null}
      </div>
      <footer className="rx-foot">
        <div className="rx-actions">
          {current&&element&&<button aria-label="Download element SVG" title={'Download '+element.id+' (SVG)'} onClick={()=>saveDrawing(current,element)}><Icon name="element"/></button>}
          {variant?.svg_url&&<a href={variant.svg_url} download={source.source_id+'-'+variant.id+'.svg'} aria-label="Download composition SVG" title="Download candidate composition (SVG)"><Icon name="download"/></a>}
          {variant?.kind==='candidate_composition'&&current&&<button aria-label="Download composition SVG" title="Download catalogue tracing (SVG)" onClick={()=>saveDrawing(current)}><Icon name="download"/></button>}
          <a href={figma} target="_blank" rel="noreferrer" aria-label="Editable Figma layers" title="Editable layers in Figma"><Icon name="layers"/></a>
          {source.source_url&&<a href={source.source_url} target="_blank" rel="noreferrer" aria-label="Source record" title={'Source record · '+source.source_id}><Icon name="record"/></a>}
          <details className="rx-info" ref={info}>
            <summary title="Details"><Icon name="info"/><span className="rx-sr">Details</span></summary>
            <div className="rx-info-panel">
              <p>{CAVEAT_FULL}</p>
              {variant&&<p>{candidateLabel(variant)} · {variant.width} × {variant.height} source pixels · {variant.public?variant.element_count+' editable groups':variant.vector_layers+' layers'}</p>}
              <p>{source.source_id}</p>
              {notes.length>0&&<ul>{notes.map((n,i)=><li key={i}>{n}</li>)}</ul>}
            </div>
          </details>
        </div>
      </footer>
    </section>
  </main>;
}
