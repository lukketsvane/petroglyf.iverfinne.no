'use client';

import {useEffect, useMemo, useState} from 'react';

const base = '/catalogue-data/';
const pageSize = 50;
const format = new Intl.NumberFormat('en');
const label = kind => kind.replace(/[_-]+/g, ' ').replace(/^./, first => first.toUpperCase());

function fileUrl(file) {
  return base + file.replace(/^\/?catalogue-data\//, '');
}

async function fetchJson(url, signal) {
  const response = await fetch(url, {signal});
  if (!response.ok) throw new Error('Catalogue request failed');
  return response.json();
}

function clampPage(page, pageCount) {
  return Math.max(0, Math.min(page, Math.max(1, pageCount) - 1));
}

function Pagination({idPrefix, page, pageCount, total, onPageChange, announce, scrollTop}) {
  const [jump, setJump] = useState(String(page + 1));
  useEffect(() => { setJump(String(page + 1)); }, [page]);

  const start = page * pageSize;
  const goTo = (nextPage, targetEl) => {
    onPageChange(clampPage(nextPage, pageCount));
    if (scrollTop) targetEl?.closest('.catalogue')?.scrollTo({top: 0, behavior: 'auto'});
  };

  const statusText = total
    ? `Page ${format.format(page + 1)} of ${format.format(pageCount)} · ${format.format(start + 1)}–${format.format(Math.min(start + pageSize, total))} of ${format.format(total)}`
    : 'No matching records';

  return <div className="catalogue-pagination" aria-label="Record pages" role="group">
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

export default function Catalogue({manifest}) {
  const defaultKind = manifest.kinds[0]?.kind ?? '';
  const [kind, setKind] = useState(defaultKind);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const [urlReady, setUrlReady] = useState(false);

  const kindSet = useMemo(() => new Set(manifest.kinds.map(item => item.kind)), [manifest.kinds]);

  useEffect(() => {
    const applyFromUrl = () => {
      const params = new URLSearchParams(window.location.search);
      const rawKind = params.get('kind') ?? '';
      const nextKind = kindSet.has(rawKind) ? rawKind : defaultKind;
      const nextQuery = params.get('q') ?? '';
      const parsedPage = Number.parseInt(params.get('page') ?? '1', 10);
      const nextPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage - 1 : 0;
      setKind(prev => {
        if (prev !== nextKind) setResult(null);
        return nextKind;
      });
      setQuery(nextQuery);
      setPage(nextPage);
      setUrlReady(true);
    };
    applyFromUrl();
    window.addEventListener('popstate', applyFromUrl);
    return () => window.removeEventListener('popstate', applyFromUrl);
  }, [kindSet, defaultKind]);

  const category = manifest.kinds.find(item => item.kind === kind);
  useEffect(() => {
    if (!category) return;
    const request = new AbortController();
    fetchJson(fileUrl(category.file), request.signal)
      .then(rows => setResult({kind: category.kind, rows}))
      .catch(() => {
        if (!request.signal.aborted) setResult({kind: category.kind, rows: null});
      });
    return () => request.abort();
  }, [category, retry]);

  const rows = result?.kind === kind ? result.rows : undefined;
  const search = query.trim().toLocaleLowerCase();
  const filtered = useMemo(() => {
    if (!rows) return undefined;
    if (!search) return rows;
    return rows.filter(([id, classification]) =>
      id.toLocaleLowerCase().includes(search) ||
      (classification ? classification.toLocaleLowerCase().includes(search) : false));
  }, [rows, search]);

  const pageCount = filtered ? Math.max(1, Math.ceil(filtered.length / pageSize)) : 1;
  const safePage = filtered ? clampPage(page, pageCount) : page;
  const start = safePage * pageSize;

  useEffect(() => {
    if (!urlReady) return;
    const params = new URLSearchParams();
    if (kind && kind !== defaultKind) params.set('kind', kind);
    if (query) params.set('q', query);
    const pageToSync = filtered ? safePage : page;
    if (pageToSync > 0) params.set('page', String(pageToSync + 1));
    const qs = params.toString();
    const next = window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash;
    const current = window.location.pathname + window.location.search + window.location.hash;
    if (next !== current) window.history.replaceState(null, '', next);
  }, [urlReady, kind, defaultKind, query, page, safePage, filtered]);

  return <>
    <p className="catalogue-coverage">
      <strong>{format.format(manifest.total)} public records.</strong>{' '}
      {format.format(manifest.under_review)} records are under review.
      Each row represents a source observation.
    </p>
    <a href={base + 'catalogue.csv'} download>Download complete catalogue (CSV)</a>
    <p><a href="/vectors/">Browse and download published vectors (SVG)</a></p>
    {category && <>
      <div className="catalogue-controls">
        <label htmlFor="catalogue-category">Category
          <select id="catalogue-category" value={kind} onChange={event => {
            setKind(event.target.value);
            setResult(null);
            setPage(0);
          }}>
            {manifest.kinds.map(item => <option key={item.kind} value={item.kind}>
              {item.label ?? label(item.kind)} ({format.format(item.count)})
            </option>)}
          </select>
        </label>
        <label htmlFor="catalogue-search">Search by ID or classification
          <input id="catalogue-search" type="search" value={query} autoComplete="off"
            spellCheck={false} onChange={event => {
              setQuery(event.target.value);
              setPage(0);
            }}/>
        </label>
        <a href={fileUrl(category.file)} download>Download category (JSON)</a>
      </div>
      {rows === undefined && <p role="status">Loading records…</p>}
      {rows === null && <div className="catalogue-alert" role="alert">
        <p>The category could not be loaded.</p>
        <button type="button" onClick={() => { setResult(null); setRetry(r => r + 1); }}>Retry</button>
      </div>}
      {filtered && <>
        <Pagination idPrefix="catalogue-top" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} announce/>
        {filtered.length === 0 ? <div className="catalogue-empty" role="status">
          <p>No records match your current search.</p>
          {query && <button type="button" onClick={() => { setQuery(''); setPage(0); }}>Clear filters</button>}
        </div> : <>
          <div className="catalogue-table-wrap">
            <table aria-label={category.label ?? label(kind)}>
              <thead><tr><th scope="col">Public ID</th><th scope="col">Classification</th><th scope="col">Reported count</th></tr></thead>
              <tbody>{filtered.slice(start, start + pageSize).map(([id, classification, count]) =>
                <tr key={id}><td><code>{id}</code></td><td>{classification ?? '—'}</td><td>{count ?? '—'}</td></tr>
              )}</tbody>
            </table>
          </div>
          {pageCount > 1 && <Pagination idPrefix="catalogue-bottom" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} scrollTop/>}
        </>}
      </>}
    </>}
  </>;
}
