'use client';

import {useEffect, useMemo, useState} from 'react';
import Link from 'next/link';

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

const sortModes = new Set(['count', 'class', 'id']);
const csvCell = value => {
  const text = value == null ? '' : String(value);
  return /[",\r\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
};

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
  const [classification, setClassification] = useState('');
  const [sort, setSort] = useState('');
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
      const nextClassification = params.get('class') ?? '';
      const parsedPage = Number.parseInt(params.get('page') ?? '1', 10);
      const nextPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage - 1 : 0;
      setKind(prev => {
        if (prev !== nextKind) setResult(null);
        return nextKind;
      });
      setQuery(nextQuery);
      const rawSort = params.get('sort') ?? '';
      setSort(sortModes.has(rawSort) ? rawSort : '');
      setClassification(nextClassification);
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
  const classStats = useMemo(() => {
    if (!rows) return {options: [], set: new Set(), classifiedCount: 0, unclassifiedCount: 0};
    const counts = new Map();
    let classifiedCount = 0;
    let unclassifiedCount = 0;
    for (const [, cls] of rows) {
      if (cls) {
        classifiedCount++;
        counts.set(cls, (counts.get(cls) || 0) + 1);
      } else {
        unclassifiedCount++;
      }
    }
    const options = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    return {
      options,
      set: new Set(options.map(([k]) => k)),
      classifiedCount,
      unclassifiedCount
    };
  }, [rows]);

  const activeClassification = !rows
    ? classification
    : (classification === '__classified__' || classification === '__unclassified__' || classStats.set.has(classification)
      ? classification
      : '');

  const search = query.trim().toLocaleLowerCase();
  const searchIndex = useMemo(
    () => (rows ? rows.map(([id, cls]) => (cls ? `${id} ${cls}` : id).toLocaleLowerCase()) : null),
    [rows]
  );
  const filtered = useMemo(() => {
    if (!rows) return undefined;
    if (!search && !activeClassification) return rows;
    const out = [];
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      const cls = row[1];
      if (activeClassification === '__classified__' && !cls) continue;
      if (activeClassification === '__unclassified__' && cls) continue;
      if (activeClassification && activeClassification !== '__classified__' && activeClassification !== '__unclassified__' && cls !== activeClassification) continue;
      if (search && !searchIndex[i].includes(search)) continue;
      out.push(row);
    }
    return out;
  }, [rows, searchIndex, search, activeClassification]);

  const sorted = useMemo(() => {
    if (!filtered || !sort) return filtered;
    const copy = filtered.slice();
    if (sort === 'count') copy.sort((a, b) => (b[2] ?? -1) - (a[2] ?? -1));
    else if (sort === 'id') copy.sort((a, b) => a[0].localeCompare(b[0]));
    else copy.sort((a, b) => (!a[1] - !b[1]) || (a[1] || '').localeCompare(b[1] || ''));
    return copy;
  }, [filtered, sort]);

  const exportCsv = () => {
    if (!filtered) return;
    const lines = ['public_id,category,classification,reported_count'];
    for (const [id, cls, count] of (sorted ?? filtered)) lines.push([id, kind, cls, count].map(csvCell).join(','));
    const url = URL.createObjectURL(new Blob([lines.join('\r\n') + '\r\n'], {type: 'text/csv;charset=utf-8'}));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `catalogue-${kind}-filtered.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const pageCount = filtered ? Math.max(1, Math.ceil(filtered.length / pageSize)) : 1;
  const safePage = filtered ? clampPage(page, pageCount) : page;
  const start = safePage * pageSize;

  useEffect(() => {
    if (!urlReady) return;
    const params = new URLSearchParams();
    if (kind && kind !== defaultKind) params.set('kind', kind);
    if (query) params.set('q', query);
    if (activeClassification) params.set('class', activeClassification);
    if (sort) params.set('sort', sort);
    const pageToSync = filtered ? safePage : page;
    if (pageToSync > 0) params.set('page', String(pageToSync + 1));
    const qs = params.toString();
    const next = window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash;
    const current = window.location.pathname + window.location.search + window.location.hash;
    if (next !== current) window.history.replaceState(null, '', next);
  }, [urlReady, kind, defaultKind, query, activeClassification, sort, page, safePage, filtered]);

  const hasFilters = Boolean(query || activeClassification || sort);
  const clearFilters = () => {
    setQuery('');
    setSort('');
    setClassification('');
    setPage(0);
  };

  return <>
    <p className="catalogue-coverage">
      <strong>{format.format(manifest.total)} public records</strong>{' · '}
      {format.format(manifest.under_review)} under review. Each row represents a source observation.
    </p>
    <div className="catalogue-downloads">
      <a href={base + 'catalogue.csv'} download>Complete CSV</a>
      {category && <a href={fileUrl(category.file)} download>Category JSON</a>}
      <Link href="/vectors/" prefetch={false}>Browse vectors</Link>
      {filtered && <button type="button" className="catalogue-export" onClick={exportCsv}>Export filtered CSV</button>}
    </div>
    {category && <>
      <div className="catalogue-controls">
        <label htmlFor="catalogue-category"><span className="catalogue-sr-only">Category</span>
          <select id="catalogue-category" value={kind} onChange={event => {
            setKind(event.target.value);
            setClassification('');
            setResult(null);
            setPage(0);
          }}>
            {manifest.kinds.map(item => <option key={item.kind} value={item.kind}>
              {item.label ?? label(item.kind)} ({format.format(item.count)})
            </option>)}
          </select>
        </label>
        {rows && classStats.options.length > 0 && <label htmlFor="catalogue-classification"><span className="catalogue-sr-only">Classification</span>
          <select id="catalogue-classification" value={activeClassification} onChange={event => {
            setClassification(event.target.value);
            setPage(0);
          }}>
            <option value="">All records ({format.format(rows.length)})</option>
            {classStats.unclassifiedCount > 0 && <>
              <option value="__classified__">Classified only ({format.format(classStats.classifiedCount)})</option>
              <option value="__unclassified__">Unclassified only ({format.format(classStats.unclassifiedCount)})</option>
            </>}
            {classStats.options.map(([cls, count]) => <option key={cls} value={cls}>
              {cls} ({format.format(count)})
            </option>)}
          </select>
        </label>}
        <label htmlFor="catalogue-search"><span className="catalogue-sr-only">Search by ID or classification</span>
          <span className="catalogue-search-wrap">
            <input id="catalogue-search" type="search" value={query} placeholder="Search ID or class…" autoComplete="off"
              spellCheck={false} onChange={event => {
                setQuery(event.target.value);
                setPage(0);
              }}/>
            {query && <button type="button" className="catalogue-search-clear" aria-label="Clear search" onClick={() => {
              setQuery('');
              setPage(0);
            }}>Clear</button>}
          </span>
        </label>
        <label htmlFor="catalogue-sort"><span className="catalogue-sr-only">Sort</span>
          <select id="catalogue-sort" value={sort} onChange={event => {
            setSort(event.target.value);
            setPage(0);
          }}>
            <option value="">Default order</option>
            <option value="id">Public ID A–Z</option>
            <option value="count">Highest count first</option>
            <option value="class">Classification A–Z</option>
          </select>
        </label>
        {hasFilters && <button type="button" onClick={clearFilters}>Clear filters</button>}
      </div>
      {filtered && <p className="catalogue-filter-summary" role="status">
        {hasFilters
          ? `${format.format(filtered.length)} of ${format.format(rows.length)} matching records`
          : `${format.format(rows.length)} records in ${category.label ?? label(kind)}`}
        {activeClassification ? ` · class: ${activeClassification === '__classified__' ? 'classified' : activeClassification === '__unclassified__' ? 'unclassified' : activeClassification}` : ''}
        {query.trim() ? ` · query: "${query.trim()}"` : ''}
        {sort ? ` · sorted by ${sort === 'id' ? 'Public ID A–Z' : sort === 'count' ? 'Reported count' : 'Classification A–Z'}` : ''}
      </p>}
      {rows === undefined && <p role="status">Loading records…</p>}
      {rows === null && <div className="catalogue-alert" role="alert">
        <p>The category could not be loaded.</p>
        <button type="button" onClick={() => { setResult(null); setRetry(r => r + 1); }}>Retry</button>
      </div>}
      {filtered && <>
        <Pagination idPrefix="catalogue-top" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} announce/>
        {filtered.length === 0 ? <div className="catalogue-empty" role="status">
          <p>No records match your current search or filters.</p>
          {hasFilters && <button type="button" onClick={clearFilters}>Clear filters</button>}
        </div> : <>
          <div className="catalogue-table-wrap">
            <table aria-label={category.label ?? label(kind)}>
              <thead><tr>
                <th scope="col" aria-sort={sort === 'id' ? 'ascending' : 'none'}>Public ID</th>
                <th scope="col" aria-sort={sort === 'class' ? 'ascending' : 'none'}>Classification</th>
                <th scope="col" aria-sort={sort === 'count' ? 'descending' : 'none'}>Reported count</th>
              </tr></thead>
              <tbody>{(sorted ?? filtered).slice(start, start + pageSize).map(([id, cls, count]) =>
                <tr key={id}><td><code>{id}</code></td><td>{cls ? <button type="button" className="catalogue-tag" aria-pressed={activeClassification === cls} onClick={() => { setClassification(prev => prev === cls ? '' : cls); setPage(0); }}>{cls}</button> : '—'}</td><td>{count ?? '—'}</td></tr>
              )}</tbody>
            </table>
          </div>
          {pageCount > 1 && <Pagination idPrefix="catalogue-bottom" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} scrollTop/>}
        </>}
      </>}
    </>}
  </>;
}
