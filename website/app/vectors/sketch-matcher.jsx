'use client';

import {useEffect, useRef, useState} from 'react';
import {maskOf} from '../front/front.mjs';
import plainNames from './plain-names.json';
import {
  DEFAULT_SIMILARITY_BASE,
  extractFeaturesFromMask,
  loadEmbeddings,
  loadManifest,
  loadPcaModel,
  parseSvgInput,
  projectFeatures,
  rankByVector,
  rasterizeSvgPathToMask64
} from './similarity-engine.mjs';

const FIELD = [300, 220]; // the stone's own coordinates, so a stroke stays put when the screen turns
const BRUSH = 8.5; // the same painted line as on the front page
const NO_NAME = /unclassified|unreadable|composite|non_motif/;
const number = new Intl.NumberFormat('en');

export default function SketchMatcher({
  open,
  onClose,
  index,
  metadata,
  allowedIndices,
  hasActiveFilters,
  getGeometry,
  resolveMeta,
  formatCardTitle,
  formatCountry,
  normalizeFillRule,
  onInspectResult,
  onResultsRecordsChange
}) {
  const canvasRef = useRef(null);
  const closeBtnRef = useRef(null);
  const strokesRef = useRef([]);
  const handRef = useRef(null);
  const libraryRef = useRef(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  const [drawn, setDrawn] = useState(0); // strokes on the stone
  const [svgInput, setSvgInput] = useState('');
  const [query, setQuery] = useState(null); // the 64 by 64 picture that is searched for
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [results, setResults] = useState(null);
  const [onlyFiltered, setOnlyFiltered] = useState(false);
  const pool = onlyFiltered && hasActiveFilters ? allowedIndices : null;

  const paint = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ratio = Math.min(3, devicePixelRatio || 1), box = canvas.getBoundingClientRect();
    const w = Math.round(box.width * ratio), h = Math.round(box.height * ratio);
    if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, {width: w, height: h});
    const pen = canvas.getContext('2d');
    pen.setTransform(w / FIELD[0], 0, 0, h / FIELD[1], 0, 0);
    pen.clearRect(0, 0, FIELD[0], FIELD[1]);
    pen.strokeStyle = getComputedStyle(canvas).color;
    pen.lineWidth = BRUSH;
    pen.lineCap = pen.lineJoin = 'round';
    pen.beginPath();
    for (const stroke of strokesRef.current) stroke.forEach(([x, y], i) => { if (!i) pen.moveTo(x, y); pen.lineTo(x, y); });
    pen.stroke();
  };

  // Focus goes into the dialog, stays there, and goes back to where it came from.
  useEffect(() => {
    if (!open) return undefined;
    const opener = document.activeElement;
    closeBtnRef.current?.focus();
    const size = new ResizeObserver(paint);
    size.observe(canvasRef.current);
    const onKeyDown = e => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onCloseRef.current?.();
        return;
      }
      if (e.key !== 'Tab') return;
      const dialog = closeBtnRef.current.closest('[role="dialog"]');
      const stops = [...dialog.querySelectorAll('button, input, textarea, summary')].filter(el => !el.closest('details:not([open]) form'));
      const edge = e.shiftKey ? stops[0] : stops.at(-1);
      if (document.activeElement === edge || !dialog.contains(document.activeElement)) {
        e.preventDefault();
        (e.shiftKey ? stops.at(-1) : stops[0]).focus();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      size.disconnect();
      handRef.current = null;
      if (opener?.isConnected) opener.focus();
    };
  }, [open]);

  useEffect(() => {
    if (!open || !query) return undefined;
    let stale = false;
    setBusy(true);
    (async () => {
      try {
        // Fetched once. A new stroke must not stop the download and start it again.
        libraryRef.current ??= loadManifest(DEFAULT_SIMILARITY_BASE, index)
          .then(manifest => Promise.all([loadPcaModel(manifest), loadEmbeddings(manifest)]));
        const [pcaModel, embeddings] = await libraryRef.current;
        if (stale) return;
        const {alpha64, inkW, inkH} = query;
        const top = rankByVector(projectFeatures(extractFeaturesFromMask(alpha64, inkW, inkH), pcaModel), embeddings, pool, 24);
        setResults(top);
        setErrorMsg('');
        setBusy(false);
        onResultsRecordsChange?.(top.map(r => index.records[r.idx]).filter(Boolean));
      } catch {
        libraryRef.current = null;
        if (stale) return;
        setErrorMsg('The drawings could not be fetched. Draw again to try once more.');
        setResults(null);
        setBusy(false);
        onResultsRecordsChange?.([]);
      }
    })();
    return () => { stale = true; };
  }, [open, query, pool, index, onResultsRecordsChange]);

  const forget = message => {
    setQuery(null);
    setResults(null);
    setBusy(false);
    setErrorMsg(message || '');
    onResultsRecordsChange?.([]);
  };

  const search = () => {
    setDrawn(strokesRef.current.length);
    if (strokesRef.current.length) setQuery(maskOf(strokesRef.current));
    else forget();
  };

  const spot = event => {
    const box = canvasRef.current.getBoundingClientRect();
    return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height]
      .map((v, i) => Math.round(Math.max(0, Math.min(1, v)) * FIELD[i] * 10) / 10);
  };

  const handlePointerDown = event => {
    if (handRef.current != null || event.button) return;
    event.preventDefault();
    handRef.current = event.pointerId;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    strokesRef.current = [...strokesRef.current, [spot(event)]];
    setDrawn(strokesRef.current.length);
    paint();
  };

  const handlePointerMove = event => {
    if (event.pointerId !== handRef.current) return;
    const stroke = strokesRef.current.at(-1), p = spot(event), q = stroke.at(-1);
    if (Math.hypot(p[0] - q[0], p[1] - q[1]) < 1.5) return;
    stroke.push(p);
    paint();
  };

  const finishStroke = event => {
    if (event.pointerId !== handRef.current) return;
    handRef.current = null;
    search();
  };

  const handleUndo = () => {
    if (!strokesRef.current.length) return;
    strokesRef.current = strokesRef.current.slice(0, -1);
    paint();
    search();
  };

  const handleClear = () => {
    strokesRef.current = [];
    handRef.current = null;
    paint();
    setDrawn(0);
    setSvgInput('');
    forget();
  };

  // A file takes the place of the drawing, so the stone is emptied: what stands there is what was searched for.
  const searchSvg = (text, message) => {
    const parsed = parseSvgInput(text);
    strokesRef.current = [];
    paint();
    setDrawn(0);
    try {
      if (!parsed) throw new Error(message);
      setQuery(rasterizeSvgPathToMask64(parsed.viewBox, parsed.pathD, parsed.fillRule));
    } catch {
      forget(message);
    }
  };

  const handleSvgFile = async event => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const text = await file.text();
    setSvgInput(text);
    searchSvg(text, 'We found no path in that file. Choose an SVG file with at least one path.');
  };

  const handleSvgMatchSubmit = event => {
    event.preventDefault();
    searchSvg(svgInput, 'We cannot read that as SVG code. One path is enough, for example M 10 10 L 80 80.');
  };

  const status = errorMsg
    || (results ? (results.length > 1 ? `The ${results.length} closest drawings` : results.length ? 'The closest drawing' : 'Your search and filters leave no drawing to compare with. Untick the box under the stone.')
      : busy ? 'Looking for drawings like yours …' : 'Drawings like yours show up here.');

  if (!open) return null;

  return (
    <div
      className="vector-modal-backdrop"
      onClick={event => {
        if (event.target === event.currentTarget) onClose?.();
      }}
    >
      <div className="vector-modal sketch-modal" role="dialog" aria-modal="true" aria-labelledby="vector-sketch-title" aria-describedby="sketch-lead">
        <div className="vector-modal-head">
          <div className="vector-modal-title-wrap">
            <h2 id="vector-sketch-title">Draw a carving and find ones like it</h2>
            <p id="sketch-lead" className="vector-sim-sub">Draw the outline you remember. Rough is fine.</p>
          </div>
          <button ref={closeBtnRef} type="button" className="vector-modal-close" onClick={onClose} aria-label="Close sketch matcher">
            Close
          </button>
        </div>

        <div className="sketch-layout">
          <div className="sketch-inputs">
            <div className="sketch-stone">
              <canvas
                ref={canvasRef}
                role="img"
                aria-label="Stone to draw on, with a finger, a pen or a mouse. Without one, use an SVG file."
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={finishStroke}
                onPointerCancel={finishStroke}
              />
              {!drawn && <p aria-hidden="true">Draw here</p>}
              <div>
                <button type="button" aria-disabled={!drawn} onClick={handleUndo}>Undo</button>
                <button type="button" aria-disabled={!drawn && !query && !svgInput} onClick={handleClear}>Clear</button>
              </div>
            </div>

            {hasActiveFilters && (
              <label className="sketch-only">
                <input type="checkbox" checked={onlyFiltered} onChange={e => setOnlyFiltered(e.target.checked)}/>
                <span>{`Only among the ${number.format(allowedIndices?.length ?? 0)} you have filtered`}</span>
              </label>
            )}

            <details className="sketch-file">
              <summary>Or use an SVG file</summary>
              <form onSubmit={handleSvgMatchSubmit}>
                <label htmlFor="sketch-svg-file">
                  Choose a file
                  <input id="sketch-svg-file" type="file" accept=".svg,image/svg+xml" onChange={handleSvgFile} />
                </label>
                <label htmlFor="sketch-svg-text">
                  Or paste the SVG code
                  <textarea
                    id="sketch-svg-text"
                    rows={4}
                    value={svgInput}
                    onChange={e => setSvgInput(e.target.value)}
                    placeholder="M 20 80 L 96 20 L 172 80 Z"
                  />
                </label>
                <button type="submit">Find ones like it</button>
              </form>
            </details>
          </div>

          <div className="sketch-results">
            <div className="vector-sketch-results-head">
              <p className="vector-sim-status" role="status">{status}</p>
            </div>

            {results?.length > 0 && (
              <>
                <ul className="vector-sim-grid vector-sketch-grid" aria-label="Closest drawings">
                  {results.map(({idx}) => {
                    const rec = index.records[idx];
                    if (!rec) return null;
                    const [id, , , chunk] = rec;
                    const meta = resolveMeta(metadata, id);
                    const word = (!NO_NAME.test(meta?.motifClass || '') && plainNames[meta?.motifClass]?.name) || '';
                    const name = word.charAt(0).toUpperCase() + word.slice(1);
                    // Only the site and region: without them the card title falls back on labels that are not places.
                    const known = meta?.site || meta?.region ? formatCardTitle(id, '', {site: meta.site, region: meta.region}) : '';
                    const place = known === id || /^plate\s+\d+$/i.test(known) ? '' : known;
                    const country = formatCountry(meta?.country);
                    const title = name || place || 'Unnamed place';
                    const lines = [name && place, country].filter(Boolean);
                    const data = getGeometry(id, chunk);
                    return (
                      <li key={id} className="vector-sim-card">
                        <button
                          type="button"
                          className="vector-sim-card-btn"
                          onClick={() => onInspectResult?.(id)}
                          aria-label={`Open drawing: ${[title, ...lines].join(', ')}`}
                        >
                          <div className="vector-sim-thumb">
                            {data ? (
                              <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} aria-hidden="true">
                                <path d={data[1]} fillRule={normalizeFillRule(data[2])} />
                              </svg>
                            ) : (
                              <span className="vector-sim-thumb-empty">Loading …</span>
                            )}
                          </div>
                          <div className="vector-sim-card-body">
                            <strong>{title}</strong>
                            {lines.map(line => <span key={line} className="vector-sim-card-meta">{line}</span>)}
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ul>
                <p className="sketch-note">Alike in outline. That says nothing about age, meaning or contact between the people who carved.</p>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
