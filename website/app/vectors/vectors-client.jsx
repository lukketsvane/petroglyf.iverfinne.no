'use client';

import {useEffect, useMemo, useRef, useState} from 'react';
import Link from 'next/link';

const base = '/vector-data/';
const pageSize = 24;
const format = new Intl.NumberFormat('en');
const validFillRules = new Set(['nonzero', 'evenodd']);
const regionNames = typeof Intl?.DisplayNames === 'function' ? new Intl.DisplayNames(['en'], {type: 'region'}) : null;
const FAMILY_LABELS = {
  animal: 'Animal',
  human: 'Human',
  vessel: 'Boat / vessel',
  symbol: 'Symbol',
  scene_or_unclassified: 'Unclassified'
};

function formatCountry(code, {forSelect = false} = {}) {
  if (!code) return '';
  if (code === 'NON_NORDIC') return forSelect ? 'Other / non-Nordic' : '';
  if (/^[A-Z]{2}$/.test(code) && regionNames) {
    try {
      return regionNames.of(code) || code;
    } catch {
      return code;
    }
  }
  return code;
}

function formatFamily(fam) {
  return FAMILY_LABELS[fam] || humanizeToken(fam);
}

function isGenericLabel(value) {
  return !value || /^(?:unclassified(?:[ _-]motif)?|scene[ _-]or[ _-]unclassified|historical rock-art illustration)$/i.test(String(value).trim());
}

function normalizeFillRule(fillRule) {
  return validFillRules.has(fillRule) ? fillRule : 'evenodd';
}

function escapeAttr(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

export function buildSvgMarkup([viewBox, pathD, fillRule]) {
  const vb = escapeAttr(Array.isArray(viewBox) ? viewBox.join(' ') : viewBox);
  const d = escapeAttr(pathD);
  const rule = normalizeFillRule(fillRule);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb}"><path d="${d}" fill="#000000" fill-rule="${rule}"/></svg>`;
}

function download(id, data) {
  const url = URL.createObjectURL(new Blob([buildSvgMarkup(data)], {type: 'image/svg+xml'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = id.replace(/[^a-z0-9._-]/gi, '-') + '.svg';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fall back to textarea copy when clipboard API fails.
    }
  }
  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  document.body.append(textarea);
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } catch {
    ok = false;
  }
  textarea.remove();
  return ok;
}

function clampPage(page, pageCount) {
  return Math.max(0, Math.min(page, Math.max(1, pageCount) - 1));
}

function humanizeToken(value) {
  return value ? String(value).replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim() : '';
}

function lookupDict(list, idx) {
  return Number.isInteger(idx) && idx >= 0 && Array.isArray(list) ? (list[idx] || '') : '';
}

function resolveMeta(metadata, id) {
  const row = metadata?.items?.[id];
  if (!row) return null;
  return {
    country: lookupDict(metadata.countries, row[0]),
    region: lookupDict(metadata.regions, row[1]),
    site: lookupDict(metadata.sites, row[2]),
    family: lookupDict(metadata.families, row[3]),
    motifClass: lookupDict(metadata.classes, row[4]),
    period: lookupDict(metadata.periods, row[5]),
    technique: lookupDict(metadata.techniques, row[6]),
    dateFrom: row[7] ?? null,
    dateTo: row[8] ?? null,
    lat: row[9] ?? null,
    lon: row[10] ?? null,
    locator: row[11] || ''
  };
}

function formatDateRange(dateFrom, dateTo) {
  const validFrom = typeof dateFrom === 'number' && Number.isFinite(dateFrom) && dateFrom > -9000;
  const validTo = typeof dateTo === 'number' && Number.isFinite(dateTo) && dateTo > -9000;
  if (!validFrom && !validTo) return '';
  const fmtYear = y => (y < 0 ? `${format.format(Math.abs(y))} BCE` : `${format.format(y)} CE`);
  if (validFrom && validTo && dateFrom !== dateTo) return `${fmtYear(dateFrom)}–${fmtYear(dateTo)}`;
  return fmtYear(validFrom ? dateFrom : dateTo);
}

function formatCardTitle(id, rawLabel, meta, groupKey) {
  const label = (rawLabel || '').trim();
  const siteLabel = meta?.site || '';
  const classLabel = meta?.motifClass && !isGenericLabel(meta.motifClass)
    ? humanizeToken(meta.motifClass)
    : '';
  if (groupKey !== 'figures' && !isGenericLabel(label) && label.toLocaleLowerCase() !== classLabel.toLocaleLowerCase()) {
    if (siteLabel && !label.toLocaleLowerCase().includes(siteLabel.toLocaleLowerCase()) && label.length < 48) {
      return `${siteLabel} — ${label}`;
    }
    return label;
  }
  if (siteLabel && classLabel) return `${siteLabel} — ${classLabel}`;
  if (siteLabel) return !isGenericLabel(label) ? `${siteLabel} — ${label}` : siteLabel;
  return classLabel || (!isGenericLabel(label) ? label : '') || label || id;
}

function buildMetaBadges(meta, title) {
  if (!meta) return [];
  const badges = [];
  const inTitle = text => Boolean(text && title && title.toLocaleLowerCase().includes(text.toLocaleLowerCase()));
  const countryText = formatCountry(meta.country);
  if (countryText && !inTitle(countryText)) badges.push(countryText);
  if (meta.region && meta.region !== countryText && meta.region !== meta.site && !inTitle(meta.region)) {
    badges.push(meta.region);
  }
  const dateText = formatDateRange(meta.dateFrom, meta.dateTo);
  const periodText = humanizeToken(meta.period);
  if (periodText && dateText && !periodText.includes(dateText)) badges.push(`${periodText} (${dateText})`);
  else if (periodText || dateText) badges.push(periodText || dateText);
  const clsText = !isGenericLabel(meta.motifClass) ? humanizeToken(meta.motifClass) : '';
  const famText = !isGenericLabel(meta.family) ? formatFamily(meta.family) : '';
  if (clsText && !inTitle(clsText)) badges.push(clsText);
  else if (famText && !inTitle(famText)) badges.push(famText);
  if (meta.locator && !inTitle(meta.locator)) badges.push(meta.locator);
  return badges;
}

function filterVectorRecords(records, {group, country, family, search, metadata}) {
  if (!group && !country && !family && !search) return records;
  return records.filter(([id, label, key]) => {
    if (group && key !== group) return false;
    const meta = resolveMeta(metadata, id);
    if (country && (!meta || meta.country !== country)) return false;
    if (family && (!meta || meta.family !== family)) return false;
    if (!search) return true;
    const parts = [id, label];
    if (meta) {
      parts.push(
        meta.site,
        meta.region,
        meta.country,
        formatCountry(meta.country),
        meta.motifClass,
        humanizeToken(meta.motifClass),
        meta.family,
        formatFamily(meta.family),
        humanizeToken(meta.family),
        meta.period,
        humanizeToken(meta.period),
        meta.locator
      );
    }
    return parts.filter(Boolean).join(' ').toLocaleLowerCase().includes(search);
  });
}

function Pagination({idPrefix, page, pageCount, total, onPageChange, announce, scrollTop}) {
  const [jump, setJump] = useState(String(page + 1));
  useEffect(() => { setJump(String(page + 1)); }, [page]);

  const start = page * pageSize;
  const goTo = (nextPage, targetEl) => {
    const clamped = clampPage(nextPage, pageCount);
    onPageChange(clamped);
    if (scrollTop) targetEl?.closest('.catalogue')?.scrollTo({top: 0, behavior: 'auto'});
  };

  const statusText = total
    ? `Page ${format.format(page + 1)} of ${format.format(pageCount)} · ${format.format(start + 1)}–${format.format(Math.min(start + pageSize, total))} of ${format.format(total)}`
    : 'No matching vectors';

  return <div className="catalogue-pagination" role="group" aria-label="Vector pages">
    <div className="catalogue-pagination-nav">
      {pageCount > 1 && <button type="button" disabled={page === 0} onClick={e => goTo(0, e.currentTarget)}>First</button>}
      <button type="button" disabled={page === 0} onClick={e => goTo(page - 1, e.currentTarget)}>Previous</button>
    </div>
    <p role={announce ? 'status' : undefined}>{statusText}</p>
    {pageCount > 1 && <form className="catalogue-jump" onSubmit={e => {
      e.preventDefault();
      const parsed = Number.parseInt(jump, 10);
      if (Number.isFinite(parsed)) goTo(parsed - 1, e.currentTarget);
      else setJump(String(page + 1));
    }}>
      <label htmlFor={`${idPrefix}-jump`}>Page
        <input id={`${idPrefix}-jump`} type="number" min={1} max={pageCount} inputMode="numeric"
          value={jump} onChange={e => setJump(e.target.value)} aria-label="Jump to page"/>
      </label>
      <button type="submit">Go</button>
    </form>}
    <div className="catalogue-pagination-nav">
      <button type="button" disabled={page >= pageCount - 1} onClick={e => goTo(page + 1, e.currentTarget)}>Next</button>
      {pageCount > 1 && <button type="button" disabled={page >= pageCount - 1} onClick={e => goTo(pageCount - 1, e.currentTarget)}>Last</button>}
    </div>
  </div>;
}

export default function Vectors({index}) {
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState('');
  const [country, setCountry] = useState('');
  const [family, setFamily] = useState('');
  const [page, setPage] = useState(0);
  const [urlReady, setUrlReady] = useState(false);
  const [metadata, setMetadata] = useState(null);
  const [metaStatus, setMetaStatus] = useState('loading');
  const [geometry, setGeometry] = useState({});
  const [failed, setFailed] = useState([]);
  const [retry, setRetry] = useState(0);
  const [copiedId, setCopiedId] = useState(null);
  const cache = useRef({});
  const copyTimer = useRef(null);

  const groupSet = useMemo(() => new Set(index.groups.map(item => item.key)), [index.groups]);
  const supplements = useMemo(() => index.groups.filter(item => item.archive), [index.groups]);
  const supplementTotal = useMemo(() => supplements.reduce((sum, item) => sum + item.count, 0), [supplements]);
  const selectedGroup = useMemo(() => index.groups.find(item => item.key === group) || null, [index.groups, group]);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        const response = await fetch(base + 'metadata.json.gz', {signal: controller.signal});
        if (!response.ok) throw new Error('Vector metadata request failed');
        const bytes = new Uint8Array(await response.arrayBuffer());
        const body = bytes[0] === 0x1f && bytes[1] === 0x8b
          ? new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')))
          : new Response(bytes);
        const parsed = await body.json();
        if (!controller.signal.aborted && parsed?.version === 1 && parsed?.items) {
          setMetadata(parsed);
          setMetaStatus('ready');
        } else if (!controller.signal.aborted) {
          setMetaStatus('error');
        }
      } catch {
        if (!controller.signal.aborted) setMetaStatus('error');
      }
    })();
    return () => controller.abort();
  }, []);

  const {countryOptions, familyOptions, countrySet, familySet} = useMemo(() => {
    if (!metadata) {
      return {countryOptions: [], familyOptions: [], countrySet: new Set(), familySet: new Set()};
    }
    const cCounts = new Map();
    const fCounts = new Map();
    for (const [id] of index.records) {
      const row = metadata.items[id];
      if (!row) continue;
      const c = lookupDict(metadata.countries, row[0]);
      const f = lookupDict(metadata.families, row[3]);
      if (c) cCounts.set(c, (cCounts.get(c) || 0) + 1);
      if (f) fCounts.set(f, (fCounts.get(f) || 0) + 1);
    }
    const cOpts = [...cCounts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    const fOpts = [...fCounts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    return {
      countryOptions: cOpts,
      familyOptions: fOpts,
      countrySet: new Set(cOpts.map(([k]) => k)),
      familySet: new Set(fOpts.map(([k]) => k))
    };
  }, [metadata, index.records]);

  useEffect(() => {
    const applyFromUrl = () => {
      const params = new URLSearchParams(window.location.search);
      const nextQuery = params.get('q') ?? '';
      const rawGroup = params.get('group') ?? '';
      const nextGroup = groupSet.has(rawGroup) ? rawGroup : '';
      const nextCountry = params.get('country') ?? '';
      const nextFamily = params.get('family') ?? '';
      const parsedPage = Number.parseInt(params.get('page') ?? '1', 10);
      const nextPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage - 1 : 0;
      setQuery(nextQuery);
      setGroup(nextGroup);
      setCountry(nextCountry);
      setFamily(nextFamily);
      setPage(nextPage);
      setUrlReady(true);
    };
    applyFromUrl();
    window.addEventListener('popstate', applyFromUrl);
    return () => window.removeEventListener('popstate', applyFromUrl);
  }, [groupSet]);

  const activeCountry = metadata ? (countrySet.has(country) ? country : '') : (metaStatus === 'error' ? '' : country);
  const activeFamily = metadata ? (familySet.has(family) ? family : '') : (metaStatus === 'error' ? '' : family);
  const waitingMeta = metaStatus === 'loading' && Boolean(activeCountry || activeFamily);

  const search = query.trim().toLocaleLowerCase();
  const filtered = useMemo(() => filterVectorRecords(index.records, {
    group,
    country: metadata ? activeCountry : '',
    family: metadata ? activeFamily : '',
    search,
    metadata
  }), [index.records, group, activeCountry, activeFamily, search, metadata]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = waitingMeta ? page : clampPage(page, pageCount);

  useEffect(() => {
    if (!urlReady) return;
    const params = new URLSearchParams();
    if (query) params.set('q', query);
    if (group) params.set('group', group);
    if (activeCountry) params.set('country', activeCountry);
    if (activeFamily) params.set('family', activeFamily);
    if (safePage > 0) params.set('page', String(safePage + 1));
    const qs = params.toString();
    const next = window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash;
    const current = window.location.pathname + window.location.search + window.location.hash;
    if (next !== current) window.history.replaceState(null, '', next);
  }, [urlReady, query, group, activeCountry, activeFamily, safePage]);

  const visible = waitingMeta ? [] : filtered.slice(safePage * pageSize, (safePage + 1) * pageSize);
  const chunks = [...new Set(visible.map(row => String(row[3])))].sort((a, b) => Number(a) - Number(b)).join(',');

  useEffect(() => {
    let active = true;
    const chunkList = chunks ? chunks.split(',') : [];
    const missing = chunkList.filter(key => !cache.current[key]);
    if (missing.length === 0) {
      setFailed(prev => prev.length ? [] : prev);
      return () => { active = false; };
    }
    setFailed([]);
    Promise.all(missing.map(async key => {
      try {
        const response = await fetch(base + index.chunks[key].file);
        if (!response.ok) throw new Error('Vector request failed');
        const bytes = new Uint8Array(await response.arrayBuffer());
        const body = bytes[0] === 0x1f && bytes[1] === 0x8b
          ? new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')))
          : new Response(bytes);
        cache.current[key] = await body.json();
        return [key, true];
      } catch {
        return [key, false];
      }
    })).then(results => {
      if (!active) return;
      const loaded = chunkList.map(key => cache.current[key]).filter(Boolean);
      if (loaded.length > 0) setGeometry(Object.assign({}, ...loaded));
      setFailed(results.filter(([, ok]) => !ok).map(([key]) => key));
    });
    return () => { active = false; };
  }, [chunks, index.chunks, retry]);

  useEffect(() => () => {
    if (copyTimer.current) clearTimeout(copyTimer.current);
  }, []);

  const failedSet = useMemo(() => new Set(failed), [failed]);
  const coreCount = index.archive_count ?? index.total;
  const isExternalArchive = /^https?:\/\//i.test(index.archive || '');
  const archiveHref = isExternalArchive
    ? index.archive
    : base + String(index.archive || '').replace(/^\/?vector-data\//, '');

  const hasFilters = Boolean(query || group || activeCountry || activeFamily);
  const clearFilters = () => {
    setQuery('');
    setGroup('');
    setCountry('');
    setFamily('');
    setPage(0);
  };

  const handleCopy = async (id, data) => {
    const ok = await copyText(buildSvgMarkup(data));
    if (!ok) return;
    setCopiedId(id);
    if (copyTimer.current) clearTimeout(copyTimer.current);
    copyTimer.current = setTimeout(() => setCopiedId(prev => prev === id ? null : prev), 1800);
  };

  return <>
    <p className="catalogue-coverage"><strong>{`${format.format(index.total)} published vectors across ${format.format(index.groups.length)} collections.`}</strong>{' '}
      {`The core archive includes ${format.format(coreCount)} vectors, and ${format.format(supplementTotal)} additional tracings are packaged in the ${format.format(supplements.length)} supplement archives below. Download or copy any tracing as a single-path SVG with its original viewBox and fill rule.`}</p>
    <div className="vector-downloads">
      <div className="vector-downloads-bar">
        <a href={archiveHref} target={isExternalArchive ? '_blank' : undefined}
          rel={isExternalArchive ? 'noreferrer' : undefined} download={!isExternalArchive || undefined}>
          {`Download core collection: ${format.format(coreCount)} of ${format.format(index.total)} vectors (ZIP)`}
        </a>
        <a href={base + 'metadata.json.gz'} download="petroglyf-vector-metadata.json.gz">
          Download rich metadata (JSON.GZ)
        </a>
        {selectedGroup?.archive && <a href={selectedGroup.archive.url} download>
          {`Download selected: ${selectedGroup.archive.label} (ZIP)`}
        </a>}
      </div>
      <details className="vector-archives">
        <summary>{`Supplement collection ZIPs (${format.format(supplements.length)} archives · ${format.format(supplementTotal)} tracings)`}</summary>
        <ul className="vector-archive-list">
          {supplements.map(item => <li key={item.key}>
            <a href={item.archive.url} download>{item.archive.label}</a>
            <span>{format.format(item.count)}</span>
          </li>)}
        </ul>
      </details>
    </div>
    <div className="catalogue-controls">
      <label htmlFor="vector-search">Search by site, motif, or ID
        <input id="vector-search" type="search" value={query} onChange={event => { setQuery(event.target.value); setPage(0); }}/>
      </label>
      <label htmlFor="vector-group">Collection
        <select id="vector-group" value={group} onChange={event => { setGroup(event.target.value); setPage(0); }}>
          <option value="">All collections ({format.format(index.total)})</option>
          {index.groups.map(item => <option key={item.key} value={item.key}>{item.label} ({format.format(item.count)})</option>)}
        </select>
      </label>
      <label htmlFor="vector-country">Country
        <select id="vector-country" value={activeCountry} disabled={!metadata}
          onChange={event => { setCountry(event.target.value); setPage(0); }}>
          <option value="">{metadata ? 'All countries' : (metaStatus === 'error' ? 'Unavailable' : 'Loading countries…')}</option>
          {countryOptions.map(([code, count]) => <option key={code} value={code}>{formatCountry(code, {forSelect: true})} ({format.format(count)})</option>)}
        </select>
      </label>
      <label htmlFor="vector-family">Motif family
        <select id="vector-family" value={activeFamily} disabled={!metadata}
          onChange={event => { setFamily(event.target.value); setPage(0); }}>
          <option value="">{metadata ? 'All families' : (metaStatus === 'error' ? 'Unavailable' : 'Loading families…')}</option>
          {familyOptions.map(([fam, count]) => <option key={fam} value={fam}>{formatFamily(fam)} ({format.format(count)})</option>)}
        </select>
      </label>
      {hasFilters && <button type="button" className="catalogue-clear" onClick={clearFilters}>Clear filters</button>}
    </div>
    {waitingMeta ? <p role="status">Loading vector metadata…</p> : <>
      <Pagination idPrefix="vectors-top" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} announce/>
      {failed.length > 0 && <div className="catalogue-alert" role="alert">
        <p>Some previews could not be loaded.</p>
        <button type="button" onClick={() => { setFailed([]); setRetry(r => r + 1); }}>Retry</button>
      </div>}
      <span className="catalogue-sr-only" role="status" aria-live="polite">
        {copiedId ? `Copied SVG for ${copiedId}` : ''}
      </span>
      {filtered.length === 0 ? <div className="catalogue-empty" role="status">
        <p>No vectors match your current search or filters.</p>
        {hasFilters && <button type="button" onClick={clearFilters}>Clear filters</button>}
      </div> : <>
        <ul className="vector-grid">
          {visible.map(([id, label, key, chunk]) => {
            const chunkKey = String(chunk);
            const data = cache.current[chunkKey]?.[id] ?? geometry[id];
            const isFailed = !data && failedSet.has(chunkKey);
            const isCopied = copiedId === id;
            const meta = resolveMeta(metadata, id);
            const title = formatCardTitle(id, label, meta, key);
            const badges = buildMetaBadges(meta, title);
            return <li key={id}>
              {data ? <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-label={title}>
                <path d={data[1]} fillRule={normalizeFillRule(data[2])}/>
              </svg> : <div className="vector-placeholder" role="status">{isFailed ? 'Preview unavailable' : 'Loading preview…'}</div>}
              <h2>{title}</h2>
              {badges.length > 0 && <div className="vector-meta" aria-label="Metadata">
                {badges.map((badge, idx) => <span key={`${idx}-${badge}`}>{badge}</span>)}
              </div>}
              <code>{id}</code>
              <div className="vector-actions">
                <button type="button" disabled={!data} onClick={() => download(id, data)} aria-label={`Download SVG: ${title}`}>Download SVG</button>
                <button type="button" disabled={!data} onClick={() => handleCopy(id, data)}
                  aria-label={`${isCopied ? 'Copied SVG' : 'Copy SVG'}: ${title}`}>{isCopied ? 'Copied' : 'Copy SVG'}</button>
                {key === 'figures' && <Link className="vector-map-link" href={'/?figure=' + encodeURIComponent(id)} prefetch={false} aria-label={`Show on map: ${title}`}>Map</Link>}
              </div>
            </li>;
          })}
        </ul>
        {pageCount > 1 && <Pagination idPrefix="vectors-bottom" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} scrollTop/>}
      </>}
    </>}
  </>;
}
