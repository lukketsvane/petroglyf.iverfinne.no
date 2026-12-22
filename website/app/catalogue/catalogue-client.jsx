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

function validSort(kind, mode) {
  if (mode === 'place') return ['uk', 'ireland', 'bohuslan'].includes(kind);
  if (mode === 'diameter') return kind === 'ireland';
  if (mode === 'count') return kind !== 'uk';
  return mode === 'class' || mode === 'id';
}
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
    ? `${format.format(start + 1)}–${format.format(Math.min(start + pageSize, total))} of ${format.format(total)}`
    : 'No matching records';

  return <div className="catalogue-pagination" aria-label="Record pages" role="group">
    <button type="button" disabled={page === 0} onClick={e => goTo(page - 1, e.currentTarget)} aria-label="Previous page">‹ Prev</button>
    <p role={announce ? 'status' : undefined}>{statusText}</p>
    {pageCount > 1 && <form className="catalogue-jump" onSubmit={e => {
      e.preventDefault();
      const parsed = Number.parseInt(jump, 10);
      if (Number.isFinite(parsed)) goTo(parsed - 1, e.currentTarget);
      else setJump(String(page + 1));
    }}>
      <label htmlFor={`${idPrefix}-jump`}><span className="catalogue-sr-only">Page</span>
        <input id={`${idPrefix}-jump`} type="number" min={1} max={pageCount} inputMode="numeric"
          value={jump} onChange={e => setJump(e.target.value)} aria-label="Jump to page"/>
      </label>
      <span className="catalogue-jump-total">/ {format.format(pageCount)}</span>
    </form>}
    <button type="button" disabled={page >= pageCount - 1} onClick={e => goTo(page + 1, e.currentTarget)} aria-label="Next page">Next ›</button>
  </div>;
}

function description(value) {
  const text = value.replace(/^PANEL_SUB_TYPE_/, '').replaceAll('_', ' ');
  if (text !== text.toUpperCase()) return text;
  return text.toLowerCase().replace(/\b(neolithic|mesolithic|palaeolithic|iron age|bronze age|stone age|pictish|roman)\b/g,
    word => word.replace(/\b[a-z]/g, c => c.toUpperCase())).replace(/^[a-z]/, c => c.toUpperCase());
}

function SurveyEntry({id, data, onSite}) {
  if (data.panel_id) return <div className="catalogue-entry">
    <strong>County {data.name}</strong>
    <span>{data.scope === 'measured_motif' ? 'Measured motif' : 'Reported group'}</span>
    {data.diameter_mm && <span>Diameter {data.diameter_mm} mm</span>}
    {data.cup_diameter_mm && data.cup_diameter_mm !== data.diameter_mm &&
      <span>Cup diameter {data.cup_diameter_mm} mm</span>}
    {data.cup_depth_mm && <span>Cup depth {data.cup_depth_mm} mm</span>}
    {data.explicit_rings && <span>{data.explicit_rings} {data.explicit_rings === 1 ? 'ring' : 'rings'}</span>}
    {data.panel_records > 1 && <button type="button" onClick={() => onSite(data.panel_id)}>
      View panel records ({data.panel_records})
    </button>}
    <code>{id}</code>
  </div>;
  const panel = data.record_kind === 'rock_art_surface';
  const group = data.site_observation_id || (data.linked_panels ? id : null);
  const kind = panel ? 'Panel' : 'Site';
  return <div className="catalogue-entry">
    <strong>{data.name}{panel && data.number ? ' · ' + data.number : ''}</strong>
    {data.survey
      ? <span>{[data.region, kind, data.survey, data.reported_protection].filter(Boolean).join(' · ')}</span>
      : <span>{label(data.scope)}</span>}
    {data.recorded_period && <span>Site period · {data.recorded_period}</span>}
    {data.source_type && <span>{description(data.source_type)}</span>}
    {data.reported_rock_type && <span>{label(data.reported_rock_type.toLowerCase())}</span>}
    {data.reported_stones && <span>{data.reported_stones} stones · {data.reported_group.replaceAll('_', ' ')}</span>}
    {group && <button type="button" onClick={() => onSite(group)}>
      {panel ? 'View linked site and panels' : 'View site with linked panels (' + data.linked_panels + ')'}
    </button>}
    <code>{id}</code>
  </div>;
}

const cupLabels = new Map([
  ['MINI CUP (?2CM)', 'Mini cup (under 2 cm)'],
  ['LARGE CUP (?6CM) / DISC', 'Large cup (over 6 cm) / disc'],
  ['LARGE OVAL CUP (?6CM LENGTH)', 'Large oval cup']
]);

function quantity(r) {
  switch (r.qualifier) {
    case 'exact': return String(r.reported_count);
    case 'approximate': return 'About ' + r.estimate;
    case 'at_least': return 'At least ' + r.low;
    case 'more_than': return 'More than ' + r.low;
    case 'up_to': return 'Up to ' + r.high;
    case 'at_most': return 'At most ' + r.high;
    case 'range': return r.low + '–' + r.high;
    case 'alternatives': return r.low + ' or ' + r.high;
  }
}

function diameter(r) {
  if (r.diameter_mm) {
    const qualifier = r.qualifier === 'approximate' ? 'about ' : r.qualifier === 'nearly' ? 'nearly ' : '';
    return qualifier + r.diameter_mm + ' mm';
  }
  if (r.diameter_min_mm && r.diameter_max_mm) return r.diameter_min_mm + '–' + r.diameter_max_mm + ' mm';
  if (r.diameter_max_mm) return 'up to ' + r.diameter_max_mm + ' mm';
  if (r.diameter_min_mm) return 'at least ' + r.diameter_min_mm + ' mm';
  return '';
}

function measurement(r) {
  const name = r.subject === 'ringed_cup_as_reported' ? 'Ringed cup' : label(r.subject);
  const reference = r.reference === 'individual' ? '' : label(r.reference);
  return [name + ' diameter ' + diameter(r), r.depth_mm && 'Depth ' + r.depth_mm + ' mm', reference,
    r.subject === 'ringed_cup_as_reported' && 'Measurement endpoints unspecified'].filter(Boolean).join(' · ');
}

function SiteDetails({data}) {
  const support = r => r.item ? 'Rock ' + r.item : data.rock_dimensions.length > 1
    ? 'Rock ' + (data.rock_dimensions.indexOf(r) + 1) : 'Rock';
  return <>
    {data.rock_dimensions.length > 0 && <details>
      <summary>Rock dimensions ({data.rock_dimensions.length})</summary>
      <dl className="catalogue-features">{data.rock_dimensions.map(r => <div key={r.record_id}>
        <dt>{[support(r), r.extent !== 'as_reported' && label(r.extent),
          !['reported', 'as_reported'].includes(r.precision) && label(r.precision)].filter(Boolean).join(' · ')}</dt>
        <dd>{[r.axis_1_mm, r.axis_2_mm, r.axis_3_mm].filter(Boolean).join(' × ')} mm</dd>
      </div>)}</dl>
    </details>}
    {data.cup_reports.length > 0 && <details>
      <summary>Cup reports ({data.cup_reports.length})</summary>
      <dl className="catalogue-features">{data.cup_reports.map(r => {
        const rock = data.rock_dimensions.find(s => s.record_id === r.support_record_id);
        const d = diameter(r);
        const rings = r.explicit_rings ? r.explicit_rings + (r.explicit_rings === 1 ? ' ring' : ' rings')
          : r.ring_reference && 'Ring reference · ' + label(r.ring_reference);
        return <div key={r.record_id}>
          <dt>{rock ? support(rock) + ' · ' : r.item ? 'Panel ' + r.item + ' · ' : ''}
            {quantity(r)} {r.reported_count === 1 ? 'cup' : 'cups'}</dt>
          {rings && <dd>{rings}</dd>}
          {d && <dd>Cup diameter {d}</dd>}
          {data.cup_measurements.filter(m => m.cup_report_id === r.record_id).map(m =>
            <dd key={m.record_id}>{measurement(m)}</dd>
          )}
        </div>;
      })}</dl>
    </details>}
  </>;
}

function SurveyDetails({data}) {
  if (data.rock_dimensions?.length || data.cup_reports?.length) return <SiteDetails data={data}/>;
  if (data.tracings?.length) return <details>
    <summary>{format.format(data.tracings.length)} linked {data.tracings.length === 1 ? 'tracing' : 'tracings'}</summary>
    <div className="catalogue-traces">{data.tracings.map((key, i) =>
      <Link key={key} prefetch={false} href={'/vectors/?inspect=' + encodeURIComponent(key)}
        aria-label={data.name + ' tracing ' + (i + 1)}>{i + 1}</Link>
    )}</div>
  </details>;
  if (data.panel_counts?.length) return <>
    <details>
      <summary>Survey counts ({data.panel_counts.length})</summary>
      <dl>{data.panel_counts.map(([name, count], i) =>
        <div key={i}><dt title={name}>{cupLabels.get(name) ?? label(name.toLowerCase())}</dt><dd>{count}</dd></div>
      )}</dl>
    </details>
    {data.panel_features?.length > 0 && <details>
      <summary>Panel features ({data.panel_features.length})</summary>
      <dl className="catalogue-features">{[...new Set(data.panel_features.map(pair => pair[0]))].map(group =>
        <div key={group}><dt>{group}</dt>
          <dd>{data.panel_features.filter(pair => pair[0] === group).map(pair => label(pair[1].toLowerCase())).join(' · ')}</dd>
        </div>
      )}</dl>
    </details>}
  </>;
  return null;
}

function normalizeSearch(value) {
  return value.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replaceAll('ø', 'o').replaceAll('æ', 'ae').replace(/[’‘]/g, "'").replaceAll('_', ' ');
}

export default function Catalogue({manifest, surveys}) {
  const defaultKind = manifest.kinds[0]?.kind ?? '';
  const [kind, setKind] = useState(defaultKind);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState('');
  const [classification, setClassification] = useState('');
  const [sort, setSort] = useState('');
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const [urlReady, setUrlReady] = useState(false);

  const categories = useMemo(() => [...manifest.kinds, ...surveys], [manifest, surveys]);
  const kindSet = useMemo(() => new Set(categories.map(item => item.kind)), [categories]);
  const uk = kind === 'uk';
  const irish = kind === 'ireland';
  const survey = uk || irish || kind === 'bohuslan';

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
      setSort(validSort(nextKind, rawSort) ? rawSort : '');
      setClassification(nextClassification);
      setPage(nextPage);
      setUrlReady(true);
    };
    applyFromUrl();
    window.addEventListener('popstate', applyFromUrl);
    return () => window.removeEventListener('popstate', applyFromUrl);
  }, [kindSet, defaultKind]);

  const category = categories.find(item => item.kind === kind);
  useEffect(() => {
    if (!urlReady || !category) return;
    const request = new AbortController();
    fetchJson(fileUrl(category.file), request.signal)
      .then(rows => setResult({kind: category.kind, rows}))
      .catch(() => {
        if (!request.signal.aborted) setResult({kind: category.kind, rows: null});
      });
    return () => request.abort();
  }, [urlReady, category, retry]);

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

  const search = normalizeSearch(query.trim());
  const searchIndex = useMemo(
    () => (rows ? rows.map(([id, cls, , detail]) => normalizeSearch(
      [id, cls, ...(detail ? Object.values(detail).flat(2).flatMap(v =>
        v && typeof v === 'object' ? Object.values(v) : v) : [])].join(' ')
    )) : null),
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
    else if (sort === 'diameter') copy.sort((a, b) => (b[3]?.diameter_mm ?? -1) - (a[3]?.diameter_mm ?? -1));
    else if (sort === 'place') {
      const byPlace = new Intl.Collator('en', {numeric: true, sensitivity: 'base'});
      copy.sort((a, b) => byPlace.compare(a[3].name, b[3].name));
    }
    else if (sort === 'id') copy.sort((a, b) => a[0].localeCompare(b[0]));
    else copy.sort((a, b) => (!a[1] - !b[1]) || (a[1] || '').localeCompare(b[1] || ''));
    return copy;
  }, [filtered, sort]);

  const exportCsv = () => {
    if (!filtered) return;
    const fields = survey && rows.length ? Object.keys(rows[0][3]) : [];
    const lines = [['public_id', 'category', uk ? 'nation' : 'classification', 'reported_count', ...fields].join(',')];
    for (const [id, cls, count, detail] of (sorted ?? filtered)) {
      const extra = fields.map(field => Array.isArray(detail[field]) ? JSON.stringify(detail[field]) : detail[field]);
      lines.push([id, kind, cls, count, ...extra].map(csvCell).join(','));
    }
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
    if (next !== current) window.history.replaceState(window.history.state, '', next);
  }, [urlReady, kind, defaultKind, query, activeClassification, sort, page, safePage, filtered]);

  const hasFilters = Boolean(query || activeClassification || sort);
  const chooseCategory = next => {
    if (next === kind) return;
    setKind(next);
    setResult(null);
    clearFilters();
  };
  const showSite = id => {
    setClassification('');
    setQuery(id);
    setPage(0);
    document.querySelector('.catalogue')?.scrollTo({top: 0});
  };
  const clearFilters = () => {
    setQuery('');
    setSort('');
    setClassification('');
    setPage(0);
  };

  return <>
    <div className="catalogue-topbar">
      <div className="catalogue-heading">
        <h1>Catalogue</h1>
        <span className="catalogue-count">{`${format.format(manifest.total)} records`}</span>
      </div>
      <div className="catalogue-topbar-actions">
        <Link href={uk ? '/vectors/?country=GB' : irish ? '/vectors/?country=IE' : '/vectors/'} prefetch={false} className="catalogue-top-link">{uk ? 'UK drawings' : irish ? 'Irish drawings' : 'Vectors'}</Link>
        <details className="catalogue-downloads-menu">
          <summary>Downloads</summary>
          <div className="catalogue-downloads-list">
            <a href={base + 'catalogue.csv'} download>Complete catalogue (CSV)</a>
            <a href={base + 'britain.zip'} download>UK sites and panels (ZIP)</a>
            <a href={base + 'ireland.zip'} download>Irish motifs and measurements (ZIP)</a>
            <a href={base + 'bohuslan.zip'} download>Bohuslän counts and tracing links (ZIP)</a>
            {category && <a href={fileUrl(category.file)} download>Current category (JSON)</a>}
            {filtered && <button type="button" className="catalogue-export" onClick={exportCsv}>Export filtered CSV</button>}
          </div>
        </details>
      </div>
    </div>
    {category && <>
      <div className="catalogue-switch" role="group" aria-label="Browse surveys">
        <button type="button" aria-pressed={!survey} onClick={() => chooseCategory(defaultKind)}>By category</button>
        {surveys.map(({kind: key, label: name, count}) =>
          <button key={key} type="button" aria-pressed={kind === key} aria-label={name} onClick={() => chooseCategory(key)}>
            {{uk: 'UK', ireland: 'Ireland', bohuslan: 'Bohuslän'}[key]} <span>{format.format(count)}</span>
          </button>)}
      </div>
      <div className="catalogue-controls">
        <label htmlFor="catalogue-category"><span className="catalogue-sr-only">Category</span>
          <select id="catalogue-category" value={kind} onChange={event => {
            chooseCategory(event.target.value);
          }}>
            {manifest.kinds.map(item => <option key={item.kind} value={item.kind}>
              {item.label ?? label(item.kind)} ({format.format(item.count)})
            </option>)}
            <optgroup label="Survey views">
              {surveys.map(item => <option key={item.kind} value={item.kind}>
                {item.label} ({format.format(item.count)})
              </option>)}
            </optgroup>
          </select>
        </label>
        {rows && classStats.options.length > 0 && <label htmlFor="catalogue-classification"><span className="catalogue-sr-only">{uk ? 'Nation' : 'Classification'}</span>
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
        <label htmlFor="catalogue-search" className="catalogue-search-field"><span className="catalogue-sr-only">{survey ? 'Search place, survey or ID' : 'Search by ID or classification'}</span>
          <span className="catalogue-search-wrap">
            <input id="catalogue-search" type="search" value={query} placeholder={survey ? 'Search place, type or ID…' : 'Search ID or class…'} autoComplete="off"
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
            {survey && <option value="place">Place A–Z</option>}
            <option value="id">Public ID A–Z</option>
            {!uk && <option value="count">Highest count first</option>}
            {irish && <option value="diameter">Largest diameter first</option>}
            <option value="class">{uk ? 'Nation A–Z' : 'Classification A–Z'}</option>
          </select>
        </label>
        {hasFilters && <button type="button" onClick={clearFilters}>Clear filters</button>}
      </div>
      {survey && <p className="catalogue-filter-summary">{uk
        ? 'Register entries and survey panels can describe the same stone. Cup reports may describe only part of a rock. Counts can overlap.'
        : irish ? 'Diameter covers the entire motif. A reported group may cover only part of a panel. Most measured motifs are from Kerry.'
        : 'A survey entry can span several surfaces. Linked tracings are examples included in the reported count.'}</p>}
      {filtered && hasFilters && <p className="catalogue-filter-summary" role="status">
        {`${format.format(filtered.length)} of ${format.format(rows.length)} matching records`}
        {activeClassification ? ` · ${activeClassification === '__classified__' ? 'classified' : activeClassification === '__unclassified__' ? 'unclassified' : activeClassification}` : ''}
        {query.trim() ? ` · “${query.trim()}”` : ''}
        {sort ? ` · sorted by ${sort === 'place' ? 'Place A–Z' : sort === 'id' ? 'Public ID A–Z' : sort === 'count' ? 'Reported count' : sort === 'diameter' ? 'Diameter' : uk ? 'Nation A–Z' : 'Classification A–Z'}` : ''}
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
            <table className={survey ? 'catalogue-survey' : undefined} aria-label={category.label ?? label(kind)}>
              <thead><tr>
                <th scope="col" aria-sort={sort === 'id' || sort === 'place' ? 'ascending' : 'none'}>{survey ? 'Place and public ID' : 'Public ID'}</th>
                <th scope="col" aria-sort={sort === 'class' ? 'ascending' : 'none'}>{uk ? 'Nation' : 'Classification'}</th>
                {!uk && <th scope="col" aria-sort={sort === 'count' ? 'descending' : 'none'}><span className="catalogue-reported">Reported </span>count</th>}
              </tr></thead>
              <tbody>{(sorted ?? filtered).slice(start, start + pageSize).map(([id, cls, count, detail]) =>
                <tr key={id}>
                  <td>{detail ? <SurveyEntry id={id} data={detail} onSite={showSite}/> : <code>{id}</code>}</td>
                  <td>{cls ? <button type="button" className="catalogue-tag" aria-pressed={activeClassification === cls} onClick={() => { setClassification(prev => prev === cls ? '' : cls); setPage(0); }}>{cls}</button> : '—'}
                    {detail && <SurveyDetails data={detail}/>}
                  </td>
                  {!uk && <td>{count == null ? '—' : format.format(count)}</td>}
                </tr>
              )}</tbody>
            </table>
          </div>
          {pageCount > 1 && <Pagination idPrefix="catalogue-bottom" page={safePage} pageCount={pageCount} total={filtered.length} onPageChange={setPage} scrollTop/>}
        </>}
      </>}
    </>}
  </>;
}
