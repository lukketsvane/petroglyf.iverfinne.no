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

export default function Catalogue({manifest}) {
  const [kind, setKind] = useState(manifest.kinds[0]?.kind ?? '');
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);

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
  }, [category]);

  const rows = result?.kind === kind ? result.rows : undefined;
  const prefix = query.trim().toLowerCase();
  const filtered = useMemo(() => rows?.filter(([id]) => id.startsWith(prefix)), [rows, prefix]);
  const start = page * pageSize;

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
        <label htmlFor="catalogue-search">Search by ID prefix
          <input id="catalogue-search" type="search" value={query} maxLength={32} autoComplete="off"
            spellCheck={false} onChange={event => {
              setQuery(event.target.value);
              setPage(0);
            }}/>
        </label>
        <a href={fileUrl(category.file)} download>Download category (JSON)</a>
      </div>
      {rows === undefined && <p role="status">Loading records…</p>}
      {rows === null && <p role="alert">The category could not be loaded. Reload to try again.</p>}
      {filtered && <>
        <div className="catalogue-pagination" aria-label="Record pages" role="group">
          <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <p role="status">{filtered.length
            ? `${format.format(start + 1)}–${format.format(Math.min(start + pageSize, filtered.length))} of ${format.format(filtered.length)}`
            : 'No matching records'}</p>
          <button type="button" disabled={start + pageSize >= filtered.length} onClick={() => setPage(page + 1)}>Next</button>
        </div>
        {filtered.length > 0 && <table aria-label={category.label ?? label(kind)}>
          <thead><tr><th scope="col">Public ID</th><th scope="col">Classification</th><th scope="col">Reported count</th></tr></thead>
          <tbody>{filtered.slice(start, start + pageSize).map(([id, classification, count]) =>
            <tr key={id}><td><code>{id}</code></td><td>{classification ?? '—'}</td><td>{count ?? '—'}</td></tr>
          )}</tbody>
        </table>}
      </>}
    </>}
  </>;
}
