'use client';

import { Fragment, memo, useCallback, useDeferredValue, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';

const labels = ['unclassified', 'human', 'boat', 'animal', 'symbol'];
const number = new Intl.NumberFormat('en-GB');
const qaLabels = {
  verified_pass: 'independent trace agreement',
  disagreement_major: 'major trace disagreement',
  disagreement_moderate: 'moderate trace disagreement',
  disagreement_minor: 'minor trace disagreement',
  not_dual_traced: 'no independent second trace'
};
const licences = {
  'CC BY 4.0': 'https://creativecommons.org/licenses/by/4.0/',
  'CC BY-SA 4.0': 'https://creativecommons.org/licenses/by-sa/4.0/',
  'CC BY 3.0': 'https://creativecommons.org/licenses/by/3.0/',
  'CC BY-SA 3.0': 'https://creativecommons.org/licenses/by-sa/3.0/'
};
const get = url => fetch(url).then(r => {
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
const aborted = () => Object.assign(Error('aborted'), { name: 'AbortError' });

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

/* ---------- session caches: module level, so returning to the tab is instant ---------- */

const MEMORY = 'petroglyf.scenes.v1';
const memory = (() => {
  if (typeof window === 'undefined') return {};
  try { return JSON.parse(sessionStorage.getItem(MEMORY)) || {}; } catch { return {}; }
})();
// Server HTML (and the first hydration) uses defaults; later mounts resume from memory at once.
let hydrated = false;
const recall = (key, fallback) => hydrated && memory[key] !== undefined ? memory[key] : fallback;
const remember = patch => {
  Object.assign(memory, patch);
  try { sessionStorage.setItem(MEMORY, JSON.stringify(memory)); } catch {}
};

let sceneIndex = null, indexJob = null;
const loadIndex = () => indexJob ||= get('/scenes.json').then(d => {
  const byId = new Map(), byFigure = new Map();
  for (const s of d.scenes) { byId.set(s.id, s); for (const f of s.figure_ids) byFigure.set(f, s); }
  return sceneIndex = { scenes: d.scenes, byId, byFigure };
}).catch(e => { indexJob = null; throw e; });

// Exact scene geometry, shared by the thumbnails and the main canvas. Background
// (thumbnail) requests wait in a small queue and are dropped when their tile scrolls away.
const LIMIT = 4, BUDGET = 24e6;
const payloads = new Map(), weights = new WeakMap(), jobs = new Map(), queue = [];
let running = 0, held = 0;
const peek = url => payloads.get(url);
function store(url, data) {
  if (payloads.has(url)) { payloads.delete(url); payloads.set(url, data); return; }
  const weight = data.elements.reduce((n, e) => n + e.path.length + 200, 0);
  weights.set(data, weight); held += weight; payloads.set(url, data);
  for (const [old, d] of payloads) {
    if (held <= BUDGET || payloads.size <= 2) break;
    payloads.delete(old); held -= weights.get(d);
  }
}
function start(url) {
  const job = jobs.get(url);
  job.started = true; running++;
  get(url).then(data => { store(url, data); job.resolve(data); }, job.reject)
    .finally(() => { jobs.delete(url); running--; pump(); });
}
function pump() { while (running < LIMIT && queue.length) start(queue.shift()); }
function unqueue(url) { const i = queue.indexOf(url); if (i >= 0) queue.splice(i, 1); }
function loadPayload(url, priority = 'idle') {
  const data = payloads.get(url);
  if (data) { store(url, data); return Promise.resolve(data); }
  let job = jobs.get(url);
  if (!job) {
    job = { priority };
    job.promise = new Promise((resolve, reject) => { job.resolve = resolve; job.reject = reject; });
    job.promise.catch(() => {});
    jobs.set(url, job);
    if (priority === 'now') start(url); else priority === 'soon' ? queue.unshift(url) : queue.push(url);
  } else if (!job.started && priority !== 'idle') {
    job.priority = priority;
    unqueue(url);
    if (priority === 'now') start(url); else queue.unshift(url);
  }
  pump();
  return job.promise;
}
function forget(url) {
  const job = jobs.get(url);
  if (!job || job.started || job.priority !== 'idle') return;
  unqueue(url); jobs.delete(url); job.reject(aborted());
}
const verified = new WeakMap();
function verify(scene, data) {
  let ok = verified.get(data);
  if (ok === undefined) {
    ok = data.id === scene.id && data.elements.length === scene.figure_ids.length && data.elements.every((e, i) => e.id === scene.figure_ids[i]);
    verified.set(data, ok);
  }
  return ok;
}

// Thumbnails: the whole composition drawn once from its exact paths into a small
// alpha mask, then inked with CSS so both colour schemes stay in sync.
const thumbs = new Map(), drawing = new Map();
let drawChain = Promise.resolve();
const idle = () => new Promise(resolve => window.requestIdleCallback ? requestIdleCallback(() => resolve(), { timeout: 250 }) : setTimeout(resolve, 16));
function rasterize(data) {
  const [x, y, w, h] = padded(data.bounds), size = 224, k = size / Math.max(w, h);
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(w * k)); canvas.height = Math.max(1, Math.round(h * k));
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#000';
  for (const e of data.elements) {
    const [a, b, c, d, tx, ty] = e.matrix;
    ctx.setTransform(k * a, k * b, k * c, k * d, k * (tx - x), k * (ty - y));
    ctx.fill(new Path2D(e.path), e.fill_rule === 'evenodd' ? 'evenodd' : 'nonzero');
  }
  return new Promise(resolve => canvas.toBlob(blob => resolve(blob ? URL.createObjectURL(blob) : canvas.toDataURL()), 'image/png'));
}
function requestThumb(scene) {
  const have = thumbs.get(scene.id);
  if (have) return Promise.resolve(have);
  let job = drawing.get(scene.id);
  if (!job) {
    job = loadPayload(scene.geometry_url).then(data => {
      if (!verify(scene, data)) throw Error('Scene geometry membership mismatch');
      const run = drawChain.then(idle).then(() => rasterize(data));
      drawChain = run.catch(() => {});
      return run;
    }).then(url => { thumbs.set(scene.id, url); return url; });
    drawing.set(scene.id, job);
    job.catch(() => {}).finally(() => drawing.delete(scene.id));
  }
  return job;
}
const releaseThumb = scene => forget(scene.geometry_url);

/* ---------- pictograms ---------- */

const icons = {
  prev: <path d="M14.5 5.5 8 12l6.5 6.5"/>,
  next: <path d="M9.5 5.5 16 12l-6.5 6.5"/>,
  filter: <path d="M4 7h16M7 12h10M10 17h4"/>,
  composition: <><rect x="4" y="4" width="16" height="16" rx="2.5"/><path d="M8 15.5l2.5-3.5 2.5 3.5M14.5 9.5h.01M15.5 15h.01M8.5 8.5h.01" strokeWidth="2.2"/></>,
  elements: <><rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/></>,
  colours: <><circle cx="12" cy="7" r="2.6"/><circle cx="7" cy="12" r="2.6"/><circle cx="17" cy="12" r="2.6"/><circle cx="12" cy="17" r="2.6"/></>,
  fit: <path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15"/>,
  frame: <><rect x="3.5" y="5.5" width="17" height="13" rx="1"/><path d="M8 14.5l2.5-3 2 2.5 1.5-1.5 2 2" /></>,
  zoomIn: <path d="M12 5v14M5 12h14"/>,
  zoomOut: <path d="M5 12h14"/>,
  export: <path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19.5h14"/>,
  clear: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>,
  map: <><path d="M12 20.5s-6-5.4-6-10.5a6 6 0 0 1 12 0c0 5.1-6 10.5-6 10.5z"/><circle cx="12" cy="10" r="2.2"/></>,
  relief: <path d="M3 18.5h18M4.5 18.5 9.5 10l3.5 5 2.5-3.5 4 7M9.5 10l1.5-2.5"/>,
  source: <path d="M13.5 4.5H19.5V10.5M19.5 4.5 11 13M18 14v4.5A1.5 1.5 0 0 1 16.5 20h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>
};
const Icon = ({ name }) => <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">{icons[name]}</svg>;

/* ---------- composition canvas ---------- */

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
  const [fx,fy,fw,fh]=payload.frame;
  return <div className="sx-canvas">
    <svg ref={svg} id="source-composition" viewBox={box.join(' ')} role="group" aria-label="Source composition in recorded image coordinates"
      onPointerDown={down} onPointerMove={drag} onPointerUp={e=>end(e)} onPointerCancel={e=>end(e,true)} onLostPointerCapture={e=>end(e,true)}
      className={monochrome?'monochrome':''}>
      <rect className="sx-frame" x={fx} y={fy} width={fw} height={fh}/>
      {payload.elements.map(e=><path key={e.id} data-element={e.id} d={e.path} transform={matrix(e)} fillRule={e.fill_rule}
        className={'scene-path family-'+e.family+(selected===null||selected===e.id?'':' muted')}
        role="button" tabIndex={0} aria-label={labels[e.family]+' tracing'} aria-pressed={selected===e.id}
        onKeyDown={ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();setSelected(selected===e.id?null:e.id);}}}/>)}
    </svg>
    <div className="sx-zoom sx-pill" role="toolbar" aria-label="Composition controls" aria-orientation="vertical">
      <button className="sx-icon" onClick={()=>zoom(1.5)} aria-label="Zoom in" title="Zoom in"><Icon name="zoomIn"/></button>
      <button className="sx-icon" onClick={()=>zoom(1/1.5)} aria-label="Zoom out" title="Zoom out"><Icon name="zoomOut"/></button>
      <button className="sx-icon" onClick={()=>update(fitBox)} aria-label="Fit traced geometry" title="Fit traced geometry"><Icon name="fit"/></button>
      <button className="sx-icon" onClick={()=>update(payload.frame)} aria-label="Show source frame" title="Show source frame"><Icon name="frame"/></button>
    </div>
  </div>;
}

/* ---------- composition list ---------- */

const Tile = memo(function Tile({ scene, active, observe, pick }) {
  const [src, setSrc] = useState(() => thumbs.get(scene.id) || null);
  const ref = useRef(null);
  useEffect(() => {
    if (src) return;
    let live = true;
    const stop = observe(ref.current, visible => {
      if (!visible) return releaseThumb(scene);
      requestThumb(scene).then(url => { if (live) setSrc(url); }).catch(() => {});
    });
    return () => { live = false; stop(); releaseThumb(scene); };
  }, [scene, src, observe]);
  const n = scene.members.length;
  return <button ref={ref} className="sx-tile" data-scene={scene.id} aria-pressed={active} onClick={() => pick(scene)}
    aria-label={scene.site + ', ' + scene.country + ', ' + n + (n === 1 ? ' traced element' : ' traced elements')} title={scene.site}>
    <span className="sx-ink" data-ready={src ? '' : undefined} style={src ? { WebkitMaskImage: 'url("' + src + '")', maskImage: 'url("' + src + '")' } : undefined}/>
    <span className="sx-name">{scene.site}</span>
  </button>;
});

function useObserver(root) {
  const io = useRef(null), watchers = useRef(new Map());
  useEffect(() => () => { io.current?.disconnect(); io.current = null; }, []);
  return useCallback((node, callback) => {
    if (!node) return () => {};
    if (!io.current) io.current = new IntersectionObserver(entries => {
      for (const e of entries) watchers.current.get(e.target)?.(e.isIntersecting);
    }, { root: root.current, rootMargin: '160px' });
    watchers.current.set(node, callback);
    io.current.observe(node);
    return () => { io.current?.unobserve(node); watchers.current.delete(node); };
  }, [root]);
}

const matches = (s, q, filter) =>
  (!q || [s.site, s.country, s.source_id, ...s.figure_ids].some(v => (v || '').toLowerCase().includes(q))) &&
  (filter === 'all' || filter === 'multi' && s.members.length > 1 ||
    filter === 'flagged' && (s.review_count > 0 || s.legacy_crop_cap || s.dimensions_status !== 'reported_dimensions' || (s.qa_counts.disagreement_major || 0) > 0) ||
    filter === 'agreement' && (s.qa_counts.verified_pass || 0) > 0);

function resolve(index, search) {
  const p = new URLSearchParams(search), figure = p.get('figure');
  const scene = index.byId.get(p.get('scene')) || (figure && index.byFigure.get(figure)) || index.byId.get(memory.scene) || index.scenes[0];
  return { scene: scene.id, selected: figure && scene.figure_ids.includes(figure) ? figure : null };
}

/* ---------- explorer ---------- */

export default function SceneExplorer({ relief = [] }) {
  const search = useSearchParams().toString();
  const [index, setIndex] = useState(sceneIndex);
  const [failed, setFailed] = useState('');
  const [query, setQuery] = useState(() => recall('query', ''));
  const [filter, setFilter] = useState(() => recall('filter', 'all'));
  const [mode, setMode] = useState(() => recall('mode', 'composition'));
  const [monochrome, setMonochrome] = useState(() => recall('monochrome', true));
  const [sceneId, setSceneId] = useState(() => sceneIndex ? resolve(sceneIndex, search).scene : '');
  const [selected, setSelected] = useState(() => sceneIndex ? resolve(sceneIndex, search).selected : null);
  const [loaded, setLoaded] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [credit, setCredit] = useState(false);
  const [, bump] = useReducer(n => n + 1, 0);
  const written = useRef(new Set());
  const listRef = useRef(null);
  const scrolled = useRef(false);
  const observe = useObserver(listRef);
  const reliefSources = useMemo(() => new Set(relief), [relief]);

  useEffect(() => {
    if (index) return;
    let live = true;
    loadIndex().then(d => live && setIndex(d), e => live && setFailed(e.message));
    return () => { live = false; };
  }, [index]);
  useEffect(() => {
    if (hydrated) return;
    hydrated = true;
    if (memory.query) setQuery(memory.query);
    if (memory.filter) setFilter(memory.filter);
    if (memory.mode === 'elements') setMode('elements');
    if (memory.monochrome === false) setMonochrome(false);
  }, []);
  useEffect(() => { if (hydrated) remember({ query, filter, mode, monochrome }); }, [query, filter, mode, monochrome]);

  // URL -> state (deep links and navigation from the other views); our own writes are echoes.
  useEffect(() => {
    if (!index || written.current.has(search)) return;
    const next = resolve(index, search);
    setSceneId(next.scene); setSelected(next.selected);
  }, [index, search]);
  // state -> URL, so the view can be linked and resumed.
  useEffect(() => {
    if (!sceneId) return;
    remember({ scene: sceneId });
    if (!location.pathname.startsWith('/scenes')) return;
    const u = new URL(location.href);
    u.searchParams.set('scene', sceneId);
    if (selected) u.searchParams.set('figure', selected); else u.searchParams.delete('figure');
    const next = u.searchParams.toString();
    if (next === new URLSearchParams(location.search).toString()) return;
    written.current.add(next);
    history.replaceState(null, '', u);
  }, [sceneId, selected]);

  const scene = index?.byId.get(sceneId) || null;
  const q = useDeferredValue(query.trim().toLowerCase());
  const list = useMemo(() => index ? index.scenes.filter(s => matches(s, q, filter)) : [], [index, q, filter]);
  const at = scene ? list.indexOf(scene) : -1;
  const pick = useCallback(s => { setSceneId(s.id); setSelected(null); setCredit(false); }, []);
  const step = useCallback(dir => {
    if (!list.length) return;
    pick(list[at < 0 ? (dir > 0 ? 0 : list.length - 1) : (at + dir + list.length) % list.length]);
  }, [list, at, pick]);

  // Geometry for the main canvas: instant when a thumbnail already fetched it.
  const url = scene?.geometry_url;
  const payload = url ? peek(url) || (loaded?.url === url ? loaded.data : null) : null;
  useEffect(() => {
    if (!url) return;
    let live = true;
    loadPayload(url, 'now').then(data => { if (live) { setLoaded({ url, data }); bump(); } },
      e => { if (live && e.name !== 'AbortError') setLoadError({ url, message: e.message }); });
    return () => { live = false; };
  }, [url]);
  const current = payload && scene && verify(scene, payload) ? payload : null;
  const problem = payload && !current ? 'Scene geometry membership mismatch' : loadError && loadError.url === url ? loadError.message : '';
  const element = current?.elements.find(e => e.id === selected) || null;

  // Warm the neighbours so previous/next feel instant.
  useEffect(() => {
    if (!current || at < 0 || list.length < 2) return;
    for (const s of [list[(at + 1) % list.length], list[(at - 1 + list.length) % list.length]]) loadPayload(s.geometry_url, 'soon').catch(() => {});
  }, [current, list, at]);

  useEffect(() => {
    const key = e => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (e.target instanceof Element && e.target.closest('input,select,textarea,[contenteditable]:not([contenteditable=false])')) return;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); step(e.key === 'ArrowRight' ? 1 : -1); }
      else if (e.key === 'Escape') { setSelected(null); setCredit(false); }
    };
    addEventListener('keydown', key);
    return () => removeEventListener('keydown', key);
  }, [step]);

  // Keep the selected composition in view inside the list only (never scroll the page).
  useEffect(() => {
    const box = listRef.current;
    const tile = box && sceneId && box.querySelector('[data-scene="' + CSS.escape(sceneId) + '"]');
    if (!tile) return;
    const b = box.getBoundingClientRect(), t = tile.getBoundingClientRect(), pad = 12;
    const dx = t.left < b.left + pad ? t.left - b.left - pad : t.right > b.right - pad ? t.right - b.right + pad : 0;
    const dy = t.top < b.top + pad ? t.top - b.top - pad : t.bottom > b.bottom - pad ? t.bottom - b.bottom + pad : 0;
    const calm = !scrolled.current || Math.abs(dx) > b.width * 2 || Math.abs(dy) > b.height * 2 || matchMedia('(prefers-reduced-motion: reduce)').matches;
    scrolled.current = true;
    if (dx || dy) box.scrollBy({ left: dx, top: dy, behavior: calm ? 'auto' : 'smooth' });
  }, [sceneId, list]);

  const agreements = scene?.qa_counts.verified_pass || 0;
  const meta = scene ? [
    [scene.country, 'Country'],
    [scene.members.length + '/' + scene.archived_regions + ' regions', 'Traced regions shown / regions archived for this source'],
    ['partial', 'Source coverage is partial or unknown'],
    scene.legacy_crop_cap && ['cap reached', 'Legacy extraction cap reached: more regions may exist in the source'],
    scene.dimensions_status !== 'reported_dimensions' && ['frame unverified', 'Source frame extent needs review'],
    agreements > 0 && [agreements + (agreements === 1 ? ' trace agreement' : ' trace agreements'), 'Independent trace agreements'],
    scene.review_count > 0 && [scene.review_count + ' for review', 'Elements flagged for review'],
    [scene.source_id, 'Source record ID']
  ].filter(Boolean) : [];
  const licence = current?.licence;
  const credits = current ? [current.rights_holder, licence].filter(Boolean).join(' · ') : '';
  const safeSource = scene?.source_url && /^https?:\/\//.test(scene.source_url) ? scene.source_url : '';
  const empty = failed ? <p className="sx-note">Scene data could not be loaded: {failed} · <Link href="/">map</Link></p> :
    problem ? <p className="sx-note">Could not load composition: {problem}</p> : !current ? <span className="sx-wait" aria-label="Loading exact source geometry"/> : null;

  return <main className="scene-shell">
    <div className="sx">
      <aside className="sx-side">
        <div className="sx-search">
          <input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search"
            aria-label="Find a source composition" title="Site, country or record ID" autoComplete="off" spellCheck={false}/>
          <label className="sx-filter sx-icon" title="Filter">
            <Icon name="filter"/><i className="sx-dot" data-on={filter !== 'all'}/>
            <select aria-label="Filter compositions" value={filter} onChange={e => setFilter(e.target.value)}>
              <option value="all">all compositions</option><option value="multi">multiple elements</option><option value="flagged">flagged for review</option><option value="agreement">trace agreement available</option>
            </select>
          </label>
        </div>
        <div className="sx-list" ref={listRef} role="group" aria-label="Source compositions">
          {list.map(s => <Tile key={s.id} scene={s} active={s.id === sceneId} observe={observe} pick={pick}/>)}
          {index && !list.length && <p className="sx-none">No matches</p>}
        </div>
      </aside>
      <section className="sx-main" aria-label="Source composition" aria-busy={!current && !problem && !failed}>
        <header className="sx-head">
          <button className="sx-icon" onClick={() => step(-1)} disabled={!list.length} aria-label="Previous composition" title="Previous composition (←)"><Icon name="prev"/></button>
          <div className="sx-title">
            <h1 title={scene?.site}>{scene?.site || ' '}</h1>
            <p className="sx-meta">{meta.length ? meta.map(([text, title], i) => <Fragment key={title}>{i ? ' · ' : ''}<span title={title}>{text}</span></Fragment>) : ' '}</p>
          </div>
          <button className="sx-icon" onClick={() => step(1)} disabled={!list.length} aria-label="Next composition" title="Next composition (→)"><Icon name="next"/></button>
        </header>
        <div className="sx-stage">
          {empty || (mode === 'composition' ?
            <SceneCanvas key={current.id} payload={current} selected={selected} setSelected={setSelected} monochrome={monochrome}/> :
            <div className={'scene-element-grid' + (monochrome ? ' monochrome' : '')} role="group" aria-label="Individual source elements">
              {current.elements.map(e => <button key={e.id} data-element={e.id} aria-label={labels[e.family] + ' tracing'} title={e.id} aria-pressed={selected === e.id} onClick={() => setSelected(selected === e.id ? null : e.id)}>
                <svg viewBox={padded(e.bounds).join(' ')}><path d={e.path} fillRule={e.fill_rule} className={'scene-path family-' + e.family}/></svg>
              </button>)}
            </div>)}
          <div className="sx-tools" role="toolbar" aria-label="Display">
            <div className="sx-pill">
              <button className="sx-icon" aria-label="composition" title="Composition" aria-pressed={mode === 'composition'} onClick={() => setMode('composition')}><Icon name="composition"/></button>
              <button className="sx-icon" aria-label="elements" title="Elements" aria-pressed={mode === 'elements'} onClick={() => setMode('elements')}><Icon name="elements"/></button>
            </div>
            <div className="sx-pill">
              <button className="sx-icon" aria-label="motif colours" title="Motif colours" aria-pressed={!monochrome} onClick={() => setMonochrome(v => !v)}><Icon name="colours"/></button>
            </div>
          </div>
          {element && <div className="sx-detail" title={element.id} aria-live="polite">
            <b>{labels[element.family]}</b> · {qaLabels[element.qa_status] || 'trace status unknown'}{element.trace_iou != null ? ' · IoU ' + Number(element.trace_iou).toFixed(3) : ''}{element.review_reason ? ' · ' + element.review_reason.replaceAll('_', ' ') : ''}
            <br/>{year(element.date_from)} – {year(element.date_to)} · {String(element.geo_level || 'location unknown').replaceAll('_', ' ')}
          </div>}
        </div>
        <footer className="sx-foot">
          <div className="sx-credit">
            {credits && <button aria-expanded={credit} onClick={() => setCredit(v => !v)} title={credits} aria-label={'Credit: ' + credits}><span>{credits}</span></button>}
            {credit && credits && <div className="sx-credit-full" role="note">
              {current.rights_holder}<br/>
              {licence && (licences[licence] ? <a href={licences[licence]} target="_blank" rel="noreferrer">{licence}</a> : licence)}{licence ? ' · ' : ''}coverage partial or unknown
            </div>}
          </div>
          <div className="sx-actions">
            {selected !== null && <button className="sx-icon" onClick={() => setSelected(null)} aria-label="Clear selection" title="Clear selection"><Icon name="clear"/></button>}
            <button className="sx-icon svg-export" disabled={!current} onClick={() => current && saveSvg(current, element)}
              aria-label={element ? 'Export element SVG' : 'Export composition SVG'} title={element ? 'Export element SVG' : 'Export composition SVG'}><Icon name="export"/></button>
            {scene && <Link className="sx-icon" href={'/?scene=' + encodeURIComponent(scene.id)} aria-label="Show on map" title="Show on map"><Icon name="map"/></Link>}
            {scene && reliefSources.has(scene.source_id) && <Link className="sx-icon" href={'/reconstructions/?source=' + encodeURIComponent(scene.source_id)}
              aria-label="Relief reconstruction (candidate, not approved)" title="Relief reconstruction: candidate, not archaeologically approved"><Icon name="relief"/></Link>}
            {safeSource && <a className="sx-icon" href={safeSource} target="_blank" rel="noreferrer" aria-label="Source record" title={'Source record ' + scene.source_id}><Icon name="source"/></a>}
          </div>
        </footer>
      </section>
    </div>
  </main>;
}
