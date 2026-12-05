'use client';

import {useEffect, useMemo, useRef, useState} from 'react';

const base = '/vector-data/';
const pageSize = 24;
const format = new Intl.NumberFormat('en');

function download(id, [viewBox, pathD, fillRule]) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('xmlns', ns);
  svg.setAttribute('viewBox', Array.isArray(viewBox) ? viewBox.join(' ') : viewBox);
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', pathD);
  path.setAttribute('fill-rule', fillRule);
  svg.append(path);
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], {type: 'image/svg+xml'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = id.replace(/[^a-z0-9._-]/gi, '-') + '.svg';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Vectors({index}) {
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState('');
  const [page, setPage] = useState(0);
  const [geometry, setGeometry] = useState({});
  const [failed, setFailed] = useState([]);
  const [retry, setRetry] = useState(0);
  const cache = useRef({});
  const search = query.trim().toLocaleLowerCase();
  const filtered = useMemo(() => index.records.filter(([id, label, key]) =>
    (!group || key === group) && `${id} ${label}`.toLocaleLowerCase().includes(search)), [index.records, group, search]);
  const visible = filtered.slice(page * pageSize, (page + 1) * pageSize);
  const chunks = [...new Set(visible.map(row => row[3]))].sort((a, b) => a - b).join(',');

  useEffect(() => {
    let active = true;
    setFailed([]);
    Promise.all(chunks.split(',').filter(Boolean).map(async key => {
      try {
        if (!cache.current[key]) {
          const response = await fetch(base + index.chunks[key].file);
          if (!response.ok) throw new Error('Vector request failed');
          const bytes = new Uint8Array(await response.arrayBuffer());
          const body = bytes[0] === 0x1f && bytes[1] === 0x8b
            ? new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')))
            : new Response(bytes);
          cache.current[key] = await body.json();
        }
        return [key, cache.current[key]];
      } catch {
        return [key, null];
      }
    })).then(results => {
      if (!active) return;
      setGeometry(Object.assign({}, ...results.filter(([, data]) => data).map(([, data]) => data)));
      setFailed(results.filter(([, data]) => !data).map(([key]) => key));
    });
    return () => { active = false; };
  }, [chunks, index.chunks, retry]);

  return <>
    <p className="catalogue-coverage"><strong>{format.format(index.total)} published vectors.</strong>{' '}
      Download a tracing with its original coordinates and fill rule, or get a collection below.</p>
    <a href={new URL(index.archive, 'https://petroglyf.iverfinne.no' + base).href}>Download core collection: {format.format(index.archive_count ?? index.total)} vectors (ZIP)</a>
    <p><a href="/vector-supplements/stow-1905.zip" download>15 Stow tracings + 3 panels</a></p>
    <p><a href="/vector-supplements/mallery-arizona-6-8.zip" download>8 Arizona tracings</a></p>
    <p><a href="/vector-supplements/stow-1930.zip" download>27 Stow 1930 tracings</a></p>
    <p><a href="/vector-supplements/roughting-linn.zip" download>1 Roughting Linn tracing</a></p>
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
    <div className="catalogue-pagination" role="group" aria-label="Vector pages">
      <button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
      <p role="status">{filtered.length ? `${format.format(page * pageSize + 1)}–${format.format(Math.min((page + 1) * pageSize, filtered.length))} of ${format.format(filtered.length)}` : 'No matching vectors'}</p>
      <button disabled={(page + 1) * pageSize >= filtered.length} onClick={() => setPage(page + 1)}>Next</button>
    </div>
    {failed.length > 0 && <p role="alert">Some previews could not be loaded. <button onClick={() => setRetry(retry + 1)}>Retry</button></p>}
    <ul className="vector-grid">
      {visible.map(([id, label, key]) => {
        const data = geometry[id];
        return <li key={id}>
          {data ? <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-label={label || id}>
            <path d={data[1]} fillRule={data[2]}/>
          </svg> : <div className="vector-placeholder" role="status">Loading preview…</div>}
          <h2>{label || id}</h2><code>{id}</code>
          <button disabled={!data} onClick={() => download(id, data)} aria-label={`Download SVG: ${label || id}`}>Download SVG</button>
        </li>;
      })}
    </ul>
  </>;
}
