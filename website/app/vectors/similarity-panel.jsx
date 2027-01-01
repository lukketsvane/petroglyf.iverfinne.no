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

export default function SimilarityPanel({
  inspectedId,
  inspectedIdx,
  inspectedRecord,
  inspectedMeta,
  index,
  metadata,
  getGeometry,
  resolveMeta,
  formatCardTitle,
  formatCardSubtitle,
  normalizeFillRule,
  onPivot,
  onRankSimilar,
  onVisibleNeighborsChange,
  chosen,
  onChoose
}) {
  const [scope, setScope] = useState('all');
  const [status, setStatus] = useState('loading');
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
          const [nbIdx] = tuple;
          if (!matchesScope(nbIdx) || seen.has(nbIdx)) continue;
          seen.add(nbIdx);
          collected.push({idx: nbIdx});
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
            for (const {idx: nbIdx} of ranked) {
              if (seen.has(nbIdx)) continue;
              seen.add(nbIdx);
              collected.push({idx: nbIdx});
              if (collected.length >= 12) break;
            }
          }
        }

        if (!active || controller.signal.aborted) return;
        setItems(collected);
        setStatus('ready');
        onVisibleNeighborsChange?.(collected.map(it => index.records[it.idx]).filter(Boolean));
      } catch {
        if (!active || controller.signal.aborted) return;
        setItems([]);
        setStatus('error');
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
          <h3 id="vector-sim-heading">Most alike</h3>
          <p className="vector-sim-sub">Alike in outline. That says nothing about age, meaning or contact between the people who carved.</p>
        </div>
        <button
          type="button"
          className="vector-sim-rank-btn"
          onClick={() => onRankSimilar?.(inspectedId)}
          disabled={status === 'error'}
        >
          Show the whole library in this order
        </button>
      </div>

      <div className="vector-sim-scope" role="group" aria-label="Where to look">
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
          title={!inspectedCountry ? 'The country of this drawing is not recorded' : undefined}
          onClick={() => setScope('other-countries')}
        >
          Other countries
        </button>
      </div>

      {status === 'loading' && (
        <p className="vector-sim-status" role="status">Finding drawings like this one</p>
      )}
      {status === 'error' && (
        <p className="vector-sim-status" role="status">
          The drawings like this one could not be fetched.
        </p>
      )}
      {status === 'ready' && items.length === 0 && (
        <p className="vector-sim-status" role="status">There is nothing to compare with here.</p>
      )}

      {items.length > 0 && (
        <ul className="vector-sim-grid">
          {items.map(item => {
            const rec = index.records[item.idx];
            if (!rec) return null;
            const [nbId, nbLabel, , nbChunk] = rec;
            const nbMeta = resolveMeta(metadata, nbId);
            const nbTitle = formatCardTitle(nbId, nbLabel, nbMeta);
            const nbLine = formatCardSubtitle(nbMeta, nbTitle);
            const data = getGeometry(nbId, nbChunk);

            return (
              <li key={nbId} className={'vector-sim-card' + (chosen.has(nbId) ? ' is-chosen' : '')}>
                <button
                  type="button"
                  className="vector-sim-card-btn"
                  onClick={() => onPivot?.(nbId)}
                  aria-label={`Open ${[nbTitle, nbLine].filter(Boolean).join(', ')}`}
                >
                  <div className="vector-sim-thumb">
                    {data ? (
                      <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-hidden="true">
                        <path d={data[1]} fillRule={normalizeFillRule(data[2])} />
                      </svg>
                    ) : (
                      <span className="vector-sim-thumb-empty">Fetching</span>
                    )}
                  </div>
                  <div className="vector-sim-card-body">
                    <strong>{nbTitle}</strong>
                    {nbLine && <span className="vector-sim-card-meta">{nbLine}</span>}
                  </div>
                </button>
                <label className="vector-tick" title="Choose this drawing">
                  <input type="checkbox" value={nbId} checked={chosen.has(nbId)} onChange={() => onChoose(nbId)} aria-label={`Choose ${nbTitle}, ${nbId}`}/>
                </label>
              </li>
            );
          })}
        </ul>
      )}

      <details className="vector-more">
        <summary>How is likeness measured?</summary>
        <ul>
          <li>Numbers: 128 numbers sum up the shape of each outline, and the computer compares the numbers of two drawings. Counts for 45 per cent.</li>
          <li>Overlap: the two outlines are laid on top of each other. How much do they share? Counts for 35 per cent.</li>
          <li>Distance: how far does the edge of one outline lie from the edge of the other? Counts for 20 per cent.</li>
          <li>Together: of the 50 drawings whose numbers come closest, the twelve with the highest sum of the three stand here. In other collections or other countries the list is filled up by 64 of the numbers alone, and the whole library in this order follows them too.</li>
        </ul>
      </details>
    </section>
  );
}
