'use client';

import {useEffect, useLayoutEffect, useRef, useState} from 'react';
import Link from 'next/link';
import drawings from './drawings.json';
import {READERS} from '../for/readers';
import {MAKER} from '../site.mjs';
import {CLOSEST, FIELD, MEMORY, SHOWN, cut, maskOf} from './front.mjs';
import {lightsOver} from './lights.mjs';
import './front-door.css';

const EXAMPLES = [['ship', 'Ship'], ['stupa', 'Stupa'], ['goat', 'Goat'], ['spiral', 'Spiral'], ['deer', 'Deer'], ['person', 'Person']];
const BRUSH = 8.5; // width of the painted line in the field of the examples
const focused = () => /[?&](scene|figure|register)=/.test(location.search);
const wanted = () => { try { return localStorage.getItem(MEMORY) !== 'closed' && !focused(); } catch { return !focused(); } };
// Before the first paint: people who closed the pad, or follow a link to one carving, see the map at once.
const early = `try{document.documentElement.dataset.front=localStorage.getItem('${MEMORY}')==='closed'||/[?&](scene|figure|register)=/.test(location.search)?'closed':'open'}catch(e){document.documentElement.dataset.front='open'}`;

// What a person drew, how far down the card they had read, and the library they drew against. They are here when the person comes back.
const kept = {strokes: [], top: 0};
let library = null, loading = null;

const regions = new Intl.DisplayNames('en', {type: 'region'});
const country = code => /^[A-Z]{2}$/.test(code) ? regions.of(code) : '';
const inCountry = code => country(code).replace(/^(?=United )/, 'the ');
const number = new Intl.NumberFormat('en');

// [[country, number of drawings]], most first
function byCountry(places) {
  const counts = new Map();
  for (const [, , , code] of places) if (country(code)) counts.set(code, (counts.get(code) || 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1]);
}

function Answer({places}) {
  const counts = byCountry(places), [first, second, third] = counts;
  if (!first) return null;
  const rest = [second, third].filter(Boolean).map(([code, n]) => `${n} from ${inCountry(code)}`).join(' and ');
  return first[1] >= CLOSEST / 2
    ? <><strong>{first[1]} of the {CLOSEST} closest drawings come from {inCountry(first[0])}</strong>{rest && `, ${rest}`}.</>
    : <><strong>The {CLOSEST} closest drawings come from {counts.length} countries</strong>, {first[1]} of them from {inCountry(first[0])}{rest && `, ${rest}`}.</>;
}

export default function FrontDoor({total, countries, largest}) {
  const [open, setOpen] = useState(true);
  const [answer, setAnswer] = useState([]);
  const [figures, setFigures] = useState([]);
  const [state, setState] = useState('example'); // example, yours, empty, waiting, drawing, failed
  const asked = useRef(false), moved = useRef(false), again = useRef(null), card = useRef(null), stone = useRef(null), sky = useRef(null), labels = useRef(null), pad = useRef(null);

  const start = useRef(null); // asked once: the map takes the place out of the address when it has shown it
  useLayoutEffect(() => {
    const here = start.current ??= wanted();
    document.documentElement.dataset.front = here ? 'open' : 'closed';
    setOpen(here);
    return () => { delete document.documentElement.dataset.front; };
  }, []);

  const turn = (on, pressed) => {
    moved.current = !!pressed;
    document.documentElement.dataset.front = on ? 'open' : 'closed';
    try { localStorage.setItem(MEMORY, on ? 'open' : 'closed'); } catch {}
    setOpen(on);
  };
  // The button that was pressed is gone, so the focus goes to what came in its place.
  useEffect(() => {
    if (moved.current) (open ? card : again).current?.focus({preventScroll: true});
    moved.current = false;
  }, [open]);
  useEffect(() => {
    const home = () => turn(true);
    addEventListener('petroglyf:home', home);
    return () => removeEventListener('petroglyf:home', home);
  }, []);

  useEffect(() => {
    if (figures.length && kept.top) card.current.scrollTop = kept.top;
    if (figures.length) kept.top = 0;
  }, [figures]);

  // Everything that follows the hand lives outside React: the strokes, the lights and the library.
  useEffect(() => {
    if (!open || document.documentElement.dataset.front === 'closed') return;
    const canvas = stone.current, pen = canvas.getContext('2d'), still = matchMedia('(prefers-reduced-motion: reduce)'), beside = matchMedia('(min-width:776px),(min-width:560px) and (max-height:520px)');
    let strokes = [], lights = null, last = [], run = 0, busy = false, more = false, rest = 0, alive = true, map = null;

    const show = places => {
      last = places;
      setAnswer(places);
      const at = new Map();
      for (const place of places) if (place[0] != null) { const key = place.join(); at.get(key) ? at.get(key)[3]++ : at.set(key, [place[0], place[1], place[3], 1]); }
      lights?.show(at.values(), byCountry(places));
    };
    const paint = () => {
      const ratio = Math.min(3, devicePixelRatio || 1), box = canvas.getBoundingClientRect(), w = Math.round(box.width * ratio), h = Math.round(box.height * ratio);
      if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, {width: w, height: h});
      const scale = Math.min(w / FIELD[0], h / FIELD[1]);
      pen.setTransform(scale, 0, 0, scale, (w - FIELD[0] * scale) / 2, (h - FIELD[1] * scale) / 2);
      pen.clearRect(-FIELD[0], -FIELD[1], 3 * FIELD[0], 3 * FIELD[1]);
      pen.strokeStyle = getComputedStyle(canvas).color;
      pen.lineWidth = BRUSH; pen.lineCap = pen.lineJoin = 'round';
      pen.beginPath();
      for (const stroke of strokes) stroke.forEach(([x, y], i) => { if (!i) { pen.moveTo(x, y); pen.lineTo(x, y); } else pen.lineTo(x, y); });
      pen.stroke();
    };

    // The pad draws one of its own examples; the answers on the way were worked out when the site was built.
    async function play(name, time) {
      const mine = ++run;
      clearTimeout(rest);
      setState('example'); setFigures([]);
      const data = await fetch(`/front/${name}.json`).then(r => r.ok ? r.json() : Promise.reject(r.status));
      if (mine !== run || !alive) return;
      const whole = drawings[name], points = whole.flat().length, began = performance.now();
      let step = -1;
      const tick = now => {
        if (mine !== run || !alive) return;
        const part = still.matches ? 1 : Math.min(1, (now - began) / time), n = Math.max(1, Math.round(points * part));
        strokes = cut(whole, n);
        paint();
        const reached = data.steps.findLastIndex(([at]) => at <= n);
        if (reached > step) { step = reached; show(data.steps[step][1].map(place => data.places[place])); }
        if (part < 1) requestAnimationFrame(tick);
        else {
          setFigures(data.figures.map(([id, box, d, rule, place]) => ({id, box, d, rule, place: data.places[place]})));
          setState('yours');
        }
      };
      requestAnimationFrame(tick);
    }

    // The library to compare with: 5 MB, fetched when somebody starts to draw.
    function load() {
      return loading ??= (async () => {
        const engine = await import('../vectors/similarity-engine.mjs'), manifest = await engine.loadManifest();
        const [places, pca, embeddings] = await Promise.all([fetch('/front/places.json').then(r => r.ok ? r.json() : Promise.reject(r.status)), engine.loadPcaModel(manifest), engine.loadEmbeddings(manifest)]);
        const legible = new Uint8Array(embeddings.count).fill(1);
        for (const [first, length] of places.skip) legible.fill(0, first, first + length);
        library = {...places, engine, pca, embeddings, rows: Int32Array.from(legible.keys()).filter(row => legible[row])};
      })().catch(error => { loading = null; throw error; });
    }

    // The closest drawings to what stands on the stone right now.
    function compare() {
      const points = strokes.flat(), xs = points.map(p => p[0]), ys = points.map(p => p[1]);
      if (!library || points.length < 3 || Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) < 14) return null;
      const {engine, pca, embeddings, rows} = library, {alpha64, inkW, inkH} = maskOf(strokes);
      return engine.rankByVector(engine.projectFeatures(engine.extractFeaturesFromMask(alpha64, inkW, inkH), pca), embeddings, rows, CLOSEST).map(hit => hit.idx);
    }
    function follow() {
      if (busy) { more = true; return; }
      const began = performance.now(), closest = compare();
      if (!closest) return;
      show(closest.map(row => library.places[library.at[row]]));
      setState('drawing');
      busy = true;
      setTimeout(() => { busy = false; if (more && alive) { more = false; follow(); } }, Math.max(45, 2 * (performance.now() - began)));
    }
    async function settle() {
      const mine = run, closest = compare()?.slice(0, SHOWN);
      if (!closest) return;
      const found = await Promise.all(closest.map(async row => {
        const chunk = library.starts.findLastIndex(first => first <= row), file = library.files[chunk];
        library.chunks ??= {};
        const figures = await (library.chunks[file] ??= fetch('/vector-data/' + file).then(async r => {
          const plain = new Uint8Array(await r.arrayBuffer());
          const body = plain[0] === 31 ? new Response(new Blob([plain]).stream().pipeThrough(new DecompressionStream('gzip'))) : new Response(plain);
          return Object.entries(await body.json());
        }));
        const [id, [box, d, rule]] = figures[row - library.starts[chunk]];
        return {id, box: [box].flat().join(' '), d, rule, place: library.places[library.at[row]]};
      }));
      if (mine === run && alive) setFigures(found);
    }

    const spot = event => {
      const box = canvas.getBoundingClientRect(), scale = Math.min(box.width / FIELD[0], box.height / FIELD[1]);
      return [(event.clientX - box.left - (box.width - FIELD[0] * scale) / 2) / scale, (event.clientY - box.top - (box.height - FIELD[1] * scale) / 2) / scale].map(v => Math.round(v * 10) / 10);
    };
    let hand = null, own = false;
    const answerWhenReady = () => {
      if (!library) setState('waiting');
      load().then(() => { if (alive && own) { setState('empty'); follow(); if (hand == null) settle(); } }, () => { if (alive) setState('failed'); });
    };
    const down = event => {
      if (hand != null || event.button) return;
      hand = event.pointerId;
      canvas.setPointerCapture(hand);
      event.preventDefault();
      run++; clearTimeout(rest); asked.current = true;
      if (!own) { kept.strokes = strokes = []; own = true; show([]); }
      setFigures([]);
      strokes.push([spot(event)]);
      paint();
      if (!library) answerWhenReady();
    };
    const move = event => {
      if (event.pointerId !== hand) return;
      const stroke = strokes.at(-1);
      for (const e of event.getCoalescedEvents?.().length ? event.getCoalescedEvents() : [event]) {
        const p = spot(e), q = stroke.at(-1);
        if (Math.hypot(p[0] - q[0], p[1] - q[1]) > 1.5) stroke.push(p);
      }
      paint(); follow();
    };
    const up = event => {
      if (event.pointerId !== hand) return;
      hand = null;
      follow();
      rest = setTimeout(settle, 380);
    };
    canvas.addEventListener('pointerdown', down);
    canvas.addEventListener('pointermove', move);
    canvas.addEventListener('pointerup', up);
    canvas.addEventListener('pointercancel', up);

    // The world is fitted into the part of the map that the card leaves free.
    const place = () => {
      if (!card.current) return;
      const box = card.current.getBoundingClientRect(), bar = document.querySelector('.pg-bar').offsetHeight;
      map?.beside(beside.matches ? [box.right + 14, bar + 62, 20, 20] : [4, bar + 4, 4, document.getElementById('map').offsetHeight - box.top + 4]);
    };
    const begin = () => {
      map = window.petroglyfAtlas;
      place();
      lights = lightsOver(map, sky.current, labels.current, country);
      show(last);
    };
    if (window.petroglyfAtlas?.ready) begin(); else addEventListener('petroglyf:map', begin, {once: true});
    const aside = () => turn(false);
    addEventListener('petroglyf:card', aside);
    const size = new ResizeObserver(() => { paint(); place(); });
    size.observe(canvas);
    const theme = matchMedia('(prefers-color-scheme: dark)');
    theme.addEventListener('change', paint);

    pad.current = {
      example(name) { own = false; kept.strokes = []; asked.current = true; play(name, 1700).catch(() => setState('failed')); },
      clear() { run++; clearTimeout(rest); own = true; kept.strokes = strokes = []; paint(); show([]); setFigures([]); setState('empty'); }
    };
    if (kept.strokes.length) { strokes = kept.strokes; own = true; answerWhenReady(); } else play('ship', 5200).catch(() => setState('failed'));
    return () => {
      alive = false;
      clearTimeout(rest);
      size.disconnect();
      theme.removeEventListener('change', paint);
      removeEventListener('petroglyf:map', begin);
      removeEventListener('petroglyf:card', aside);
      for (const [name, act] of [['pointerdown', down], ['pointermove', move], ['pointerup', up], ['pointercancel', up]]) canvas.removeEventListener(name, act);
      lights?.stop();
      if (map && document.documentElement.dataset.front) map.beside(null);
    };
  }, [open]);

  if (!open) return <>
    <h1 className="pg-unseen">Map of places with rock art</h1>
    <button className="front-again" ref={again} type="button" onClick={() => turn(true, true)}><Strokes name="ship"/>Draw and compare</button>
  </>;

  return <>
    <script type={typeof window === 'undefined' ? 'text/javascript' : 'text/plain'} suppressHydrationWarning dangerouslySetInnerHTML={{__html: early}}/>
    <div className="front-sky" aria-hidden="true"><canvas ref={sky}/><div ref={labels}>{[0, 1, 2].map(i => <span key={i} hidden><i></i><b></b></span>)}</div></div>
    <main className="front" ref={card} id="pg-main" tabIndex={-1}>
      <button className="front-close" type="button" aria-label="Close and show the whole map" title="Close and show the whole map" onClick={() => turn(false, true)}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M6 18L18 6"/></svg>
      </button>
      <h1><span>Draw something. </span><span>See where people carved it.</span></h1>
      <p>Petroglyf is a free library of {number.format(total)} drawings of rock carvings and paintings from {countries} countries and territories, made by {MAKER}. <Link href="/about/" prefetch={false}>How far to trust it</Link></p>
      <div className="front-stone">
        <canvas ref={stone} role="img" aria-label="Stone to draw on, with a finger, a pen or a mouse. The buttons below draw examples."/>
        {(state === 'yours' || state === 'empty') && <p>{state === 'yours' ? <>Your turn<span>: draw on the stone</span></> : 'Draw here'}</p>}
        {state === 'drawing' && <button type="button" onClick={() => { pad.current.clear(); card.current.querySelector('.front-tools button').focus(); }}>Clear</button>}
      </div>
      <div className="front-tools" role="group" aria-label="Examples">
        {EXAMPLES.map(([name, label]) => <button key={name} type="button" onClick={() => pad.current.example(name)}><Strokes name={name}/>{label}</button>)}
      </div>
      <p className="front-answer">
        {state === 'waiting' ? 'Fetching the library to compare with (5 MB) …' : state === 'failed' ? 'The comparison could not be loaded. Draw again to try once more.' : answer.length ? <Answer places={answer}/> : 'Ships, animals, people, signs: try what you like.'}
      </p>
      <p className="pg-unseen" role="status">{asked.current && figures.length > 0 && <Answer places={answer}/>}</p>
      <ul className="front-figures" aria-label="The closest drawings" onClick={() => { kept.top = card.current.scrollTop; }}>
        {figures.map(({id, box, d, rule, place}) => <li key={id}><Link href={'/vectors/?inspect=' + encodeURIComponent(id)} prefetch={false}>
          <svg viewBox={box} aria-hidden="true"><path d={d} fillRule={rule}/></svg>
          <span>{place[2] || 'Unnamed place'}</span><small>{country(place[3])}</small>
        </Link></li>)}
      </ul>
      <p className="front-note">Compared by outline only. {number.format(largest[1])} of the drawings come from {inCountry(largest[0])}, so it lights up easily.</p>
    </main>
    <nav className="front-guides" aria-label="Guides for different readers">
      <span>Guides</span>
      {READERS.map(([slug, , name]) => <Link key={slug} href={`/for/${slug}/`} prefetch={false}>{name}</Link>)}
    </nav>
  </>;
}

function Strokes({name}) {
  return <svg className="front-strokes" viewBox={`0 0 ${FIELD[0]} ${FIELD[1]}`} aria-hidden="true">{drawings[name].map((stroke, i) => <polyline key={i} points={stroke.filter((_, j) => j % 3 === 0 || j === stroke.length - 1).join(' ')}/>)}</svg>;
}
