'use client';

import {useEffect, useState} from 'react';
import {
  DEFAULT_SIMILARITY_BASE,
  extractQueryVectorFromEmbeddings,
  loadEmbeddings,
  loadManifest,
  loadNeighborsForIndex,
  rankByVector
} from './similarity-engine.mjs';

function pct(val) {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return `${Math.round(Math.max(0, Math.min(1, val)) * 100)}%`;
}

export default function SimilarityPanel({
  inspectedId,
  inspectedIdx,
  inspectedRecord,
  inspectedMeta,
  index,
  metadata,
  groupMap,
  getGeometry,
  resolveMeta,
  formatCardTitle,
  formatCountry,
  normalizeFillRule,
  onPivot,
  onRankSimilar,
  onVisibleNeighborsChange
}) {
  const [scope, setScope] = useState('all');
  const [status, setStatus] = useState('loading');
  const [errorMsg, setErrorMsg] = useState('');
  const [items, setItems] = useState([]);

  const inspectedCountry = inspectedMeta?.country || '';
  const inspectedGroup = inspectedRecord?.[2] || '';

  useEffect(() => {
    setScope('all');
  }, [inspectedId]);

  useEffect(() => {
    if (inspectedIdx == null || inspectedIdx < 0 || !inspectedRecord) {
      setItems([]);
      onVisibleNeighborsChange?.([]);
      return undefined;
    }

    const controller = new AbortController();
    let active = true;
    setStatus('loading');
    setErrorMsg('');

    (async () => {
      try {
        const manifest = await loadManifest(DEFAULT_SIMILARITY_BASE, index, controller.signal);
        const rawNeighbors = await loadNeighborsForIndex(inspectedIdx, manifest, DEFAULT_SIMILARITY_BASE, controller.signal);

        const matchesScope = candidateIdx => {
          if (candidateIdx === inspectedIdx) return false;
          const rec = index.records[candidateIdx];
          if (!rec) return false;
          if (scope === 'other-collections') {
            return rec[2] !== inspectedGroup;
          }
          if (scope === 'other-countries') {
            if (!inspectedCountry || !metadata) return false;
            const m = resolveMeta(metadata, rec[0]);
            return Boolean(m?.country && m.country !== inspectedCountry);
          }
          return true;
        };

        const collected = [];
        const seen = new Set();

        for (const tuple of rawNeighbors) {
          const [nbIdx, combQ, cosQ, siouQ, chamfQ] = tuple;
          if (!matchesScope(nbIdx) || seen.has(nbIdx)) continue;
          seen.add(nbIdx);
          collected.push({
            idx: nbIdx,
            combined: combQ / 1000,
            cosine: cosQ / 1000,
            softIou: siouQ / 1000,
            chamfer: chamfQ / 1000,
            fromEmbeddings: false
          });
          if (collected.length >= 12) break;
        }

        if (collected.length < 12 && (scope === 'all' || scope === 'other-collections' || (scope === 'other-countries' && inspectedCountry && metadata))) {
          const embeddings = await loadEmbeddings(manifest, DEFAULT_SIMILARITY_BASE, controller.signal);
          const allowed = [];
          for (let i = 0; i < index.records.length; i++) {
            if (seen.has(i)) continue;
            if (matchesScope(i)) allowed.push(i);
          }
          if (allowed.length > 0) {
            const qVec = extractQueryVectorFromEmbeddings(inspectedIdx, embeddings);
            const ranked = rankByVector(qVec, embeddings, allowed, 12 - collected.length);
            for (const {idx: nbIdx, score} of ranked) {
              if (seen.has(nbIdx)) continue;
              seen.add(nbIdx);
              collected.push({
                idx: nbIdx,
                combined: score,
                cosine: score,
                softIou: null,
                chamfer: null,
                fromEmbeddings: true
              });
              if (collected.length >= 12) break;
            }
          }
        }

        if (!active || controller.signal.aborted) return;
        setItems(collected);
        setStatus('ready');
        onVisibleNeighborsChange?.(collected.map(it => index.records[it.idx]).filter(Boolean));
      } catch (err) {
        if (!active || controller.signal.aborted) return;
        setItems([]);
        setStatus('error');
        setErrorMsg(err?.message || 'Similarity index unavailable');
        onVisibleNeighborsChange?.([]);
      }
    })();

    return () => {
      active = false;
      controller.abort();
    };
  }, [inspectedId, inspectedIdx, inspectedRecord, inspectedGroup, inspectedCountry, scope, index, metadata, resolveMeta, onVisibleNeighborsChange]);

  return (
    <section className="vector-sim-panel" aria-labelledby="vector-sim-heading">
      <div className="vector-sim-head">
        <div>
          <h3 id="vector-sim-heading">Similar motifs</h3>
          <p className="vector-sim-sub">Morphological nearest neighbors across published tracings</p>
        </div>
        <button
          type="button"
          className="vector-sim-rank-btn"
          onClick={() => onRankSimilar?.(inspectedId)}
          disabled={status === 'error'}
        >
          Rank grid by similarity
        </button>
      </div>

      <div className="vector-sim-scope" role="group" aria-label="Similarity scope">
        <button
          type="button"
          aria-pressed={scope === 'all'}
          onClick={() => setScope('all')}
        >
          All collections
        </button>
        <button
          type="button"
          aria-pressed={scope === 'other-collections'}
          onClick={() => setScope('other-collections')}
        >
          Other collections
        </button>
        <button
          type="button"
          aria-pressed={scope === 'other-countries'}
          disabled={!inspectedCountry || !metadata}
          title={!inspectedCountry ? 'Country metadata unavailable for this motif' : undefined}
          onClick={() => setScope('other-countries')}
        >
          Other countries
        </button>
      </div>

      {status === 'loading' && (
        <p className="vector-sim-status" role="status">Finding morphological parallels…</p>
      )}
      {status === 'error' && (
        <p className="vector-sim-status" role="status">
          {`Similarity matches unavailable (${errorMsg}).`}
        </p>
      )}
      {status === 'ready' && items.length === 0 && (
        <p className="vector-sim-status" role="status">No matching neighbors found for this scope.</p>
      )}

      {items.length > 0 && (
        <ul className="vector-sim-grid">
          {items.map(item => {
            const rec = index.records[item.idx];
            if (!rec) return null;
            const [nbId, nbLabel, nbGroupKey, nbChunk] = rec;
            const nbMeta = resolveMeta(metadata, nbId);
            const nbTitle = formatCardTitle(nbId, nbLabel, nbMeta, nbGroupKey);
            const nbGroup = groupMap.get(nbGroupKey)?.label || nbGroupKey;
            const nbCountry = formatCountry(nbMeta?.country);
            const data = getGeometry(nbId, nbChunk);

            return (
              <li key={nbId} className="vector-sim-card">
                <button
                  type="button"
                  className="vector-sim-card-btn"
                  onClick={() => onPivot?.(nbId)}
                  aria-label={`Inspect similar motif: ${nbTitle}`}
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
                    <strong>{nbTitle}</strong>
                    <span className="vector-sim-card-meta">
                      {[nbMeta?.site && nbMeta.site !== nbTitle ? nbMeta.site : '', nbCountry, nbGroup]
                        .filter(Boolean)
                        .join(' · ')}
                    </span>
                    <div className="vector-sim-scores" aria-label="Similarity scores">
                      <span>{`Combined ${pct(item.combined)}`}</span>
                      <span>{`Cosine ${pct(item.cosine)}`}</span>
                      {item.softIou !== null && <span>{`Soft-IoU ${pct(item.softIou)}`}</span>}
                      {item.chamfer !== null && <span>{`Chamfer ${pct(item.chamfer)}`}</span>}
                    </div>
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
