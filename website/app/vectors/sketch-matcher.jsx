'use client';

import {useCallback, useEffect, useRef, useState} from 'react';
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

function strokesToPathD(strokes) {
  const parts = [];
  for (const stroke of strokes) {
    const pts = stroke.points;
    if (!pts || pts.length === 0) continue;
    const r = Math.max(1, (stroke.width || 6) * 0.5);
    if (pts.length === 1) {
      const [x, y] = pts[0];
      parts.push(
        `M ${(x - r).toFixed(2)} ${y.toFixed(2)} A ${r.toFixed(2)} ${r.toFixed(2)} 0 1 0 ${(x + r).toFixed(2)} ${y.toFixed(2)} A ${r.toFixed(2)} ${r.toFixed(2)} 0 1 0 ${(x - r).toFixed(2)} ${y.toFixed(2)} Z`
      );
      continue;
    }
    let hasSegment = false;
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, y0] = pts[i];
      const [x1, y1] = pts[i + 1];
      const dx = x1 - x0;
      const dy = y1 - y0;
      const len = Math.hypot(dx, dy);
      if (len < 0.25) continue;
      hasSegment = true;
      const ux = dx / len;
      const uy = dy / len;
      const nx = -uy;
      const ny = ux;
      const p0ax = (x0 + nx * r).toFixed(2);
      const p0ay = (y0 + ny * r).toFixed(2);
      const p1ax = (x1 + nx * r).toFixed(2);
      const p1ay = (y1 + ny * r).toFixed(2);
      const p1bx = (x1 - nx * r).toFixed(2);
      const p1by = (y1 - ny * r).toFixed(2);
      const p0bx = (x0 - nx * r).toFixed(2);
      const p0by = (y0 - ny * r).toFixed(2);
      const rs = r.toFixed(2);
      parts.push(
        `M ${p0ax} ${p0ay} L ${p1ax} ${p1ay} A ${rs} ${rs} 0 0 0 ${p1bx} ${p1by} L ${p0bx} ${p0by} A ${rs} ${rs} 0 0 0 ${p0ax} ${p0ay} Z`
      );
    }
    if (!hasSegment) {
      const [x, y] = pts[0];
      parts.push(
        `M ${(x - r).toFixed(2)} ${y.toFixed(2)} A ${r.toFixed(2)} ${r.toFixed(2)} 0 1 0 ${(x + r).toFixed(2)} ${y.toFixed(2)} A ${r.toFixed(2)} ${r.toFixed(2)} 0 1 0 ${(x - r).toFixed(2)} ${y.toFixed(2)} Z`
      );
    }
  }
  return parts.join(' ');
}

export default function SketchMatcher({
  open,
  onClose,
  index,
  metadata,
  allowedIndices,
  hasActiveFilters,
  groupMap,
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
  const activeStrokeRef = useRef(null);
  const runAbortRef = useRef(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  const [strokes, setStrokes] = useState([]);
  const [strokeWidth, setStrokeWidth] = useState(6);
  const [svgInput, setSvgInput] = useState('');
  const [status, setStatus] = useState('idle');
  const [errorMsg, setErrorMsg] = useState('');
  const [elapsedMs, setElapsedMs] = useState(null);
  const [results, setResults] = useState([]);
  const [respectFilters, setRespectFilters] = useState(true);

  const redrawCanvas = useCallback(list => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, 192, 192);
    ctx.strokeStyle = ctx.fillStyle = getComputedStyle(canvas).color;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    for (const s of list) {
      const pts = s.points;
      if (!pts || pts.length === 0) continue;
      if (pts.length === 1) {
        ctx.beginPath();
        ctx.arc(pts[0][0], pts[0][1], s.width * 0.5, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.lineWidth = s.width;
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
        ctx.stroke();
      }
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    closeBtnRef.current?.focus();
    const theme = matchMedia('(prefers-color-scheme: dark)');
    const repaint = () => redrawCanvas(strokesRef.current);
    repaint();
    theme.addEventListener('change', repaint);
    return () => theme.removeEventListener('change', repaint);
  }, [open, redrawCanvas]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = e => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onCloseRef.current?.();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      runAbortRef.current?.abort();
    };
  }, [open]);

  const runMatch = useCallback(async (viewBox, pathD, fillRule) => {
    runAbortRef.current?.abort();
    const controller = new AbortController();
    runAbortRef.current = controller;

    setStatus('matching');
    setErrorMsg('');
    try {
      const t0 = performance.now();
      const {alpha64, inkW, inkH} = rasterizeSvgPathToMask64(viewBox, pathD, fillRule);
      const raw = extractFeaturesFromMask(alpha64, inkW, inkH);

      const manifest = await loadManifest(DEFAULT_SIMILARITY_BASE, index, controller.signal);
      const [pcaModel, embeddings] = await Promise.all([
        loadPcaModel(manifest, DEFAULT_SIMILARITY_BASE, controller.signal),
        loadEmbeddings(manifest, DEFAULT_SIMILARITY_BASE, controller.signal)
      ]);
      if (controller.signal.aborted) return;

      const tMatchStart = performance.now();
      const qVec = projectFeatures(raw, pcaModel);
      const filterPool = respectFilters && hasActiveFilters && allowedIndices ? allowedIndices : null;
      const top = rankByVector(qVec, embeddings, filterPool, 24);
      const dt = Math.round(performance.now() - tMatchStart);

      if (controller.signal.aborted) return;
      setElapsedMs(Math.max(1, dt || Math.round(performance.now() - t0)));
      setResults(top);
      setStatus('ready');
      onResultsRecordsChange?.(top.map(r => index.records[r.idx]).filter(Boolean));
    } catch (err) {
      if (controller.signal.aborted) return;
      setStatus('error');
      setErrorMsg(err?.message || 'Could not match sketch');
      setResults([]);
      onResultsRecordsChange?.([]);
    }
  }, [index, respectFilters, hasActiveFilters, allowedIndices, onResultsRecordsChange]);

  const getCanvasPoint = event => {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / Math.max(rect.width, 1)) * 192;
    const y = ((event.clientY - rect.top) / Math.max(rect.height, 1)) * 192;
    return [Math.max(0, Math.min(192, x)), Math.max(0, Math.min(192, y))];
  };

  const handlePointerDown = event => {
    event.preventDefault();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    const pt = getCanvasPoint(event);
    const nextStroke = {width: strokeWidth, points: [pt]};
    activeStrokeRef.current = nextStroke;
    const nextList = [...strokesRef.current, nextStroke];
    strokesRef.current = nextList;
    redrawCanvas(nextList);
  };

  const handlePointerMove = event => {
    if (!activeStrokeRef.current) return;
    const pt = getCanvasPoint(event);
    const pts = activeStrokeRef.current.points;
    const prev = pts[pts.length - 1];
    if (Math.hypot(pt[0] - prev[0], pt[1] - prev[1]) < 1.5) return;
    pts.push(pt);
    redrawCanvas(strokesRef.current);
  };

  const finishStroke = () => {
    if (!activeStrokeRef.current) return;
    activeStrokeRef.current = null;
    const snapshot = strokesRef.current.map(s => ({width: s.width, points: [...s.points]}));
    setStrokes(snapshot);
    const pathD = strokesToPathD(snapshot);
    if (pathD) runMatch('0 0 192 192', pathD, 'nonzero');
  };

  const handleUndo = () => {
    if (strokesRef.current.length === 0) return;
    const nextList = strokesRef.current.slice(0, -1);
    strokesRef.current = nextList;
    setStrokes(nextList);
    redrawCanvas(nextList);
    const pathD = strokesToPathD(nextList);
    if (pathD) {
      runMatch('0 0 192 192', pathD, 'nonzero');
    } else {
      setResults([]);
      setStatus('idle');
      onResultsRecordsChange?.([]);
    }
  };

  const handleClear = () => {
    strokesRef.current = [];
    activeStrokeRef.current = null;
    setStrokes([]);
    redrawCanvas([]);
    setSvgInput('');
    setResults([]);
    setStatus('idle');
    setErrorMsg('');
    setElapsedMs(null);
    onResultsRecordsChange?.([]);
  };

  const handleSvgFile = async event => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const text = await file.text();
    setSvgInput(text);
    const parsed = parseSvgInput(text);
    if (!parsed) {
      setStatus('error');
      setErrorMsg('No valid SVG <path d="..."> found in uploaded file.');
      return;
    }
    runMatch(parsed.viewBox, parsed.pathD, parsed.fillRule);
  };

  const handleSvgMatchSubmit = event => {
    event.preventDefault();
    const parsed = parseSvgInput(svgInput);
    if (!parsed) {
      setStatus('error');
      setErrorMsg('Enter an SVG document or valid SVG path d string (e.g. M 10 10 L 80 80).');
      return;
    }
    runMatch(parsed.viewBox, parsed.pathD, parsed.fillRule);
  };

  if (!open) return null;

  return (
    <div
      className="vector-modal-backdrop"
      onClick={event => {
        if (event.target === event.currentTarget) onClose?.();
      }}
    >
      <div className="vector-modal vector-sketch-modal" role="dialog" aria-modal="true" aria-labelledby="vector-sketch-title">
        <div className="vector-modal-head">
          <div className="vector-modal-title-wrap">
            <h2 id="vector-sketch-title">Match by sketch or SVG</h2>
            <p className="vector-sim-sub">
              Draw a motif or upload/paste an SVG path to search 64-D morphological embeddings client-side.
            </p>
          </div>
          <button ref={closeBtnRef} type="button" className="vector-modal-close" onClick={onClose} aria-label="Close sketch matcher">
            Close
          </button>
        </div>

        <div className="vector-sketch-layout">
          <div className="vector-sketch-inputs">
            <div className="vector-sketch-pad-wrap">
              <canvas
                ref={canvasRef}
                width={192}
                height={192}
                className="vector-sketch-canvas"
                aria-label="192 by 192 motif drawing pad"
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={finishStroke}
                onPointerCancel={finishStroke}
              />
              <div className="vector-sketch-pad-controls">
                <label htmlFor="sketch-stroke-width">
                  {`Stroke ${strokeWidth}px`}
                  <input
                    id="sketch-stroke-width"
                    type="range"
                    min={2}
                    max={14}
                    step={1}
                    value={strokeWidth}
                    onChange={e => setStrokeWidth(Number(e.target.value))}
                  />
                </label>
                <div className="vector-sketch-btn-row">
                  <button type="button" disabled={strokes.length === 0} onClick={handleUndo}>Undo</button>
                  <button type="button" disabled={strokes.length === 0 && !svgInput} onClick={handleClear}>Clear</button>
                </div>
              </div>
            </div>

            <form className="vector-sketch-svg-form" onSubmit={handleSvgMatchSubmit}>
              <label htmlFor="sketch-svg-file" className="vector-sketch-file-label">
                Upload SVG file
                <input id="sketch-svg-file" type="file" accept=".svg,image/svg+xml" onChange={handleSvgFile} />
              </label>
              <label htmlFor="sketch-svg-text">
                Or paste SVG markup / path <code>d</code>
                <textarea
                  id="sketch-svg-text"
                  rows={4}
                  value={svgInput}
                  onChange={e => setSvgInput(e.target.value)}
                  placeholder="M 20 80 L 96 20 L 172 80 Z"
                />
              </label>
              <div className="vector-sketch-submit-row">
                <button type="submit">Match SVG / path</button>
                {hasActiveFilters && (
                  <label className="vector-sketch-filter-toggle">
                    <input
                      type="checkbox"
                      checked={respectFilters}
                      onChange={e => setRespectFilters(e.target.checked)}
                    />
                    <span>{`Use active filters (${allowedIndices?.length ?? 0})`}</span>
                  </label>
                )}
              </div>
            </form>
          </div>

          <div className="vector-sketch-results">
            <div className="vector-sketch-results-head">
              <h3>Top 24 matches</h3>
              {status === 'ready' && elapsedMs !== null && (
                <span className="vector-sim-sub" role="status">
                  {`${results.length} matches in ${elapsedMs} ms`}
                </span>
              )}
              {status === 'matching' && <span className="vector-sim-sub" role="status">Matching…</span>}
            </div>

            {status === 'error' && <p className="vector-sim-status" role="status">{errorMsg}</p>}
            {status === 'idle' && (
              <p className="vector-sim-status">Draw on the pad or upload/paste an SVG path to find similar petroglyphs.</p>
            )}
            {status === 'ready' && results.length === 0 && (
              <p className="vector-sim-status" role="status">No matching vectors found under the active filters.</p>
            )}

            {results.length > 0 && (
              <ul className="vector-sim-grid vector-sketch-grid">
                {results.map(({idx, score}) => {
                  const rec = index.records[idx];
                  if (!rec) return null;
                  const [id, label, groupKey, chunk] = rec;
                  const meta = resolveMeta(metadata, id);
                  const title = formatCardTitle(id, label, meta, groupKey);
                  const groupLabel = groupMap.get(groupKey)?.label || groupKey;
                  const countryLabel = formatCountry(meta?.country);
                  const data = getGeometry(id, chunk);
                  return (
                    <li key={id} className="vector-sim-card">
                      <button
                        type="button"
                        className="vector-sim-card-btn"
                        onClick={() => onInspectResult?.(id)}
                        aria-label={`Inspect match: ${title}`}
                      >
                        <div className="vector-sim-thumb">
                          {data ? (
                            <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-hidden="true">
                              <path d={data[1]} fillRule={normalizeFillRule(data[2])} />
                            </svg>
                          ) : (
                            <span className="vector-sim-thumb-empty">Loading…</span>
                          )}
                        </div>
                        <div className="vector-sim-card-body">
                          <strong>{title}</strong>
                          <span className="vector-sim-card-meta">
                            {countryLabel || groupLabel}
                          </span>
                          <div className="vector-sim-scores">
                            <span>{`Match ${Math.round(Math.max(0, Math.min(1, score)) * 100)}%`}</span>
                          </div>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
