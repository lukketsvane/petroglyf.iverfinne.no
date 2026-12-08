'use client';

import {useEffect, useMemo, useRef, useState} from 'react';

const base = '/vector-data/';
const pageSize = 24;
const format = new Intl.NumberFormat('en');
const validFillRules = new Set(['nonzero', 'evenodd']);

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

function filterVectorRecords(records, group, search) {
  if (!group && !search) return records;
  return records.filter(([id, label, key]) =>
    (!group || key === group) && (!search || `${id} ${label}`.toLocaleLowerCase().includes(search)));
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
  const [page, setPage] = useState(0);
  const [urlReady, setUrlReady] = useState(false);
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
    const applyFromUrl = () => {
      const params = new URLSearchParams(window.location.search);
      const nextQuery = params.get('q') ?? '';
      const rawGroup = params.get('group') ?? '';
      const nextGroup = groupSet.has(rawGroup) ? rawGroup : '';
      const parsedPage = Number.parseInt(params.get('page') ?? '1', 10);
      const nextFiltered = filterVectorRecords(index.records, nextGroup, nextQuery.trim().toLocaleLowerCase());
      const nextPageCount = Math.max(1, Math.ceil(nextFiltered.length / pageSize));
      const nextPage = clampPage(Number.isFinite(parsedPage) ? parsedPage - 1 : 0, nextPageCount);
      setQuery(nextQuery);
      setGroup(nextGroup);
      setPage(nextPage);
      setUrlReady(true);
    };
    applyFromUrl();
    window.addEventListener('popstate', applyFromUrl);
    return () => window.removeEventListener('popstate', applyFromUrl);
  }, [groupSet, index.records]);

  const search = query.trim().toLocaleLowerCase();
  const filtered = useMemo(() => filterVectorRecords(index.records, group, search), [index.records, group, search]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = clampPage(page, pageCount);

  useEffect(() => {
    if (!urlReady) return;
    const params = new URLSearchParams();
    if (query) params.set('q', query);
    if (group) params.set('group', group);
    if (safePage > 0) params.set('page', String(safePage + 1));
    const qs = params.toString();
    const next = window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash;
    const current = window.location.pathname + window.location.search + window.location.hash;
    if (next !== current) window.history.replaceState(null, '', next);
  }, [urlReady, query, group, safePage]);

  const visible = filtered.slice(safePage * pageSize, (safePage + 1) * pageSize);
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

  const clearFilters = () => {
    setQuery('');
    setGroup('');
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
      <label htmlFor="vector-search">Search by name or ID
        <input id="vector-search" type="search" value={query} onChange={event => { setQuery(event.target.value); setPage(0); }}/>
      </label>
      <label htmlFor="vector-group">Collection
        <select id="vector-group" value={group} onChange={event => { setGroup(event.target.value); setPage(0); }}>
          <option value="">All collections ({format.format(index.total)})</option>
          {index.groups.map(item => <option key={item.key} value={item.key}>{item.label} ({format.format(item.count)})</option>)}
        </select>
      </label>
    </div>
    <Pagination idPrefix="vectors-top" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} announce/>
    {failed.length > 0 && <div className="catalogue-alert" role="alert">
      <p>Some previews could not be loaded.</p>
      <button type="button" onClick={() => { setFailed([]); setRetry(r => r + 1); }}>Retry</button>
    </div>}
    <span className="catalogue-sr-only" role="status" aria-live="polite">
      {copiedId ? `Copied SVG for ${copiedId}` : ''}
    </span>
    {filtered.length === 0 ? <div className="catalogue-empty" role="status">
      <p>No vectors match your current search or collection filter.</p>
      {(query || group) && <button type="button" onClick={clearFilters}>Clear filters</button>}
    </div> : <>
      <ul className="vector-grid">
        {visible.map(([id, label, key, chunk]) => {
          const chunkKey = String(chunk);
          const data = cache.current[chunkKey]?.[id] ?? geometry[id];
          const isFailed = !data && failedSet.has(chunkKey);
          const isCopied = copiedId === id;
          return <li key={id}>
            {data ? <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-label={label || id}>
              <path d={data[1]} fillRule={normalizeFillRule(data[2])}/>
            </svg> : <div className="vector-placeholder" role="status">{isFailed ? 'Preview unavailable' : 'Loading preview…'}</div>}
            <h2>{label || id}</h2><code>{id}</code>
            <div className="vector-actions">
              <button type="button" disabled={!data} onClick={() => download(id, data)} aria-label={`Download SVG: ${label || id}`}>Download SVG</button>
              <button type="button" disabled={!data} onClick={() => handleCopy(id, data)}
                aria-label={`${isCopied ? 'Copied SVG' : 'Copy SVG'}: ${label || id}`}>{isCopied ? 'Copied' : 'Copy SVG'}</button>
            </div>
          </li>;
        })}
      </ul>
      {pageCount > 1 && <Pagination idPrefix="vectors-bottom" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} scrollTop/>}
    </>}
  </>;
}
