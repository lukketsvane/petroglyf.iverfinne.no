'use client';

import {useMemo, useState} from 'react';
import Link from 'next/link';

const FAMILY_ORDER = ['animal', 'human', 'vessel', 'symbol', 'scene_or_unclassified'];
const FAMILY_NAMES = {
  animal: 'Animal',
  human: 'Human',
  vessel: 'Boat',
  symbol: 'Symbol',
  scene_or_unclassified: 'Unclassified'
};

export default function SimilarityPairs({pairs}) {
  const [family, setFamily] = useState('all');
  const [crossCountryOnly, setCrossCountryOnly] = useState(false);

  const familyCounts = useMemo(() => {
    const counts = new Map();
    for (const pair of pairs) {
      if (crossCountryOnly && !pair.crossCountry) continue;
      for (const fam of pair.families) {
        counts.set(fam, (counts.get(fam) || 0) + 1);
      }
    }
    return counts;
  }, [pairs, crossCountryOnly]);

  const crossCountryCount = useMemo(
    () => pairs.filter(p => p.crossCountry && (family === 'all' || p.families.includes(family))).length,
    [pairs, family]
  );

  const visible = useMemo(
    () => pairs.filter(p => (!crossCountryOnly || p.crossCountry) && (family === 'all' || p.families.includes(family))),
    [pairs, family, crossCountryOnly]
  );

  if (!pairs || pairs.length === 0) return null;

  const availableFamilies = FAMILY_ORDER.filter(f => pairs.some(p => p.families.includes(f)));
  const totalInScope = crossCountryOnly ? pairs.filter(p => p.crossCountry).length : pairs.length;

  return <div className="pr-pairs-wrap">
    <div className="pr-pairs-head">
      <div>
        <h3>Top cross-corpus match pairs</h3>
        <p className="pr-note">Side-by-side silhouette pairs ranked by combined embedding, soft-IoU and Chamfer similarity. Open either motif in the vector browser.</p>
      </div>
      <div className="pr-pair-filters" role="group" aria-label="Filter match pairs">
        <button
          type="button"
          className="pr-pill"
          aria-pressed={family === 'all'}
          onClick={() => setFamily('all')}
        >All ({totalInScope})</button>
        {availableFamilies.map(f => {
          const count = familyCounts.get(f) || 0;
          return <button
            key={f}
            type="button"
            className="pr-pill"
            aria-pressed={family === f}
            disabled={count === 0 && family !== f}
            onClick={() => setFamily(f)}
          >{FAMILY_NAMES[f] || f} ({count})</button>;
        })}
        {pairs.some(p => p.crossCountry) && <button
          type="button"
          className="pr-pill pr-pill-accent"
          aria-pressed={crossCountryOnly}
          onClick={() => setCrossCountryOnly(v => !v)}
        >Cross-country ({crossCountryCount})</button>}
      </div>
    </div>
    <div className="pr-pairs-grid">
      {visible.map(pair => <article key={pair.a.id + '--' + pair.b.id} className="pr-pair-card">
        <header className="pr-pair-meta">
          <span className="pr-pair-rank">#{pair.rank} · Combined {(pair.sim * 100).toFixed(1)}%</span>
          <span className="pr-pair-scope">
            {pair.crossCountry && pair.a.country && pair.b.country
              ? pair.a.country + ' ↔ ' + pair.b.country
              : (pair.a.country || pair.b.country || 'Cross-collection')}
          </span>
        </header>
        {(typeof pair.cosine === 'number' || typeof pair.softIou === 'number' || typeof pair.chamfer === 'number') && (
          <div className="pr-pair-scores" aria-label="Similarity breakdown">
            {typeof pair.cosine === 'number' && <span>Cosine <strong>{(pair.cosine * 100).toFixed(1)}%</strong></span>}
            {typeof pair.softIou === 'number' && <span>Soft-IoU <strong>{(pair.softIou * 100).toFixed(1)}%</strong></span>}
            {typeof pair.chamfer === 'number' && <span>Chamfer <strong>{(pair.chamfer * 100).toFixed(1)}%</strong></span>}
          </div>
        )}
        <div className="pr-pair-sides">
          {[pair.a, pair.b].map((side, idx) => {
            const cleanSite = side.site
              ? side.site
                .replace(/\s*\([^()]*\b(?:18\d\d|19\d\d|20\d\d|p\.\s*\d+)\b[^()]*\)\s*$/i, '')
                .replace(/^(.+?)\s+\/\s+[^/]+\b\d+:\d+\s*$/u, '$1')
                .trim()
              : '';
            return <Link
              key={side.id + '-' + idx}
              href={'/vectors/?q=' + encodeURIComponent(side.id) + '&inspect=' + encodeURIComponent(side.id)}
              prefetch={false}
              className="pr-pair-side"
            >
              <span className="pr-pair-svg">
                <svg viewBox={side.svg[0]} role="img" aria-label={side.familyLabel + (cleanSite ? ' from ' + cleanSite : '')}>
                  <path d={side.svg[1]} fill="currentColor" fillRule={side.svg[2]} />
                </svg>
              </span>
              <span className="pr-pair-info">
                <strong>{side.familyLabel}{side.motifClass ? ' · ' + side.motifClass : ''}</strong>
                {cleanSite && <span className="pr-pair-site">{cleanSite}</span>}
                {side.country && <span className="pr-pair-sub">{side.country}</span>}
              </span>
            </Link>;
          })}
        </div>
      </article>)}
    </div>
    {visible.length === 0 && <p className="pr-note">No pairs match the selected filters.</p>}
  </div>;
}
