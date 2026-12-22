'use client';

import {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import Link from 'next/link';
import ukSiteLinks from '../../public/catalogue-data/britain-links.json';
import SimilarityPanel from './similarity-panel';
import SketchMatcher from './sketch-matcher';
import {englishCaption, englishCollection, englishPlace, englishRegion, formatDateRange, isValidDate} from './english-labels.mjs';
import {imageLayouts, layoutMarkup} from './image-layout.mjs';
import {
  DEFAULT_SIMILARITY_BASE,
  extractQueryVectorFromEmbeddings,
  loadEmbeddings,
  loadManifest
} from './similarity-engine.mjs';

const base = '/vector-data/';
const ukDrawings = new Map(ukSiteLinks);
const ukSiteOf = new Map(ukSiteLinks.flatMap(([site, ids]) => ids.map(id => [id, site])));
const ukSiteUrl = site => '/catalogue/?kind=uk&q=' + encodeURIComponent(site);
const pageSize = 24;
const format = new Intl.NumberFormat('en');
const collator = new Intl.Collator('en', {sensitivity: 'base'});
const validFillRules = new Set(['nonzero', 'evenodd']);
const SORT_OPTIONS = new Set(['', 'site', 'oldest', 'newest', 'similar']);
const SCOPE_OPTIONS = new Set(['', 'coords', 'dated']);
const EXCLUDED_CLASSES = new Set([
  '',
  'unclassified_motif',
  'fragment_unreadable',
  'scene_composite',
  'non_motif_artifact'
]);
const regionNames = typeof Intl?.DisplayNames === 'function' ? new Intl.DisplayNames(['en'], {type: 'region'}) : null;
const FAMILY_LABELS = {
  animal: 'Animal',
  human: 'Human',
  vessel: 'Boat / vessel',
  symbol: 'Symbol',
  scene_or_unclassified: 'Unclassified'
};

const pendingFiles = new Map();

async function fetchVectorFile(file, retry) {
  const response = await fetch(base + file, {cache: retry ? 'reload' : 'default'});
  if (!response.ok) throw new Error('Vector data unavailable');
  if (file === 'index.json') return response.json();
  const bytes = new Uint8Array(await response.arrayBuffer());
  const body = bytes[0] === 0x1f && bytes[1] === 0x8b
    ? new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')))
    : new Response(bytes);
  return body.json();
}

function useVectorFile(file, total) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    if (!pendingFiles.has(file)) {
      pendingFiles.set(file, fetchVectorFile(file, attempt).finally(() => pendingFiles.delete(file)));
    }
    pendingFiles.get(file).then(value => {
      if (!active) return;
      const valid = file === 'index.json'
        ? Array.isArray(value?.records) && value.records.length === total && Array.isArray(value.chunks)
        : value?.version === 1 && value.items
          && ['countries', 'regions', 'sites', 'families', 'classes', 'periods', 'techniques'].every(key => Array.isArray(value[key]));
      if (valid && value.total === total) setData(value);
      else setError(true);
    }).catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [file, total, attempt]);
  return {data, error, retry: () => { setError(false); setAttempt(n => n + 1); }};
}

function formatCountry(code, {forSelect = false} = {}) {
  if (!code) return '';
  if (code === 'NO/SE') return 'Norway / Sweden';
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
  saveSvg(id, buildSvgMarkup(data));
}

function saveSvg(id, markup) {
  const url = URL.createObjectURL(new Blob([markup], {type: 'image/svg+xml'}));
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

function hasValidCoords(meta) {
  return Boolean(meta && typeof meta.lat === 'number' && Number.isFinite(meta.lat) && typeof meta.lon === 'number' && Number.isFinite(meta.lon));
}

function hasValidDating(meta) {
  return Boolean(meta && (isValidDate(meta.dateFrom) || isValidDate(meta.dateTo)));
}

function formatCoordinates(lat, lon) {
  if (typeof lat !== 'number' || !Number.isFinite(lat) || typeof lon !== 'number' || !Number.isFinite(lon)) return '';
  return `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
}

function formatViewBoxDims(viewBox) {
  const parts = (Array.isArray(viewBox) ? viewBox : String(viewBox || '').trim().split(/[\s,]+/)).map(Number);
  if (parts.length < 4 || !Number.isFinite(parts[2]) || !Number.isFinite(parts[3])) return '';
  const fmt = v => (Number.isInteger(v) ? format.format(v) : Number(v.toFixed(2)));
  return `${fmt(parts[2])} × ${fmt(parts[3])}`;
}

function countSubPaths(pathD) {
  if (typeof pathD !== 'string' || !pathD) return 0;
  const matches = pathD.match(/[Mm]/g);
  return matches ? matches.length : 0;
}

function cleanPlaceName(raw) {
  if (!raw) return '';
  const cleaned = String(raw).trim()
    .replace(/\s*\((?:[^()]*\b(?:18\d\d|19\d\d|20\d\d|p\.\s*\d+|pp\.\s*\d+|pdf|fig\.|figs\.|pl\.|plate|tafel|tab\.|vol\.|part\s+[ivx]+)\b[^()]*)\)\s*$/gi, '')
    .replace(/^(.+?)\s+\/\s+[^/]+\b\d+:\d+\s*$/u, '$1')
    .replace(/\s*\([^()]{28,}\)\s*$/, '')
    .trim();
  return cleaned || String(raw).trim();
}

function cleanFallbackLabel(raw) {
  if (!raw) return '';
  return String(raw).trim()
    .replace(/\s*\[[^\]]*\]\s*/g, ' ')
    .replace(/\s*\((?:[^()]*\b(?:18\d\d|19\d\d|20\d\d|p\.\s*\d+|pdf|fig\.|figs\.|pl\.|plate|tafel|tab\.|shfa_|unimus:)[^()]*)\)\s*/gi, ' ')
    .replace(/[,;—-]?\s*(?:pdf\s*)?p\.\s*\d+(?:[,;\s]+m(?:otif)?\s*[#c]?\d+)?\s*$/i, '')
    .replace(/[,;—-]?\s*(?:motif|monochrome tracing)\s*[#c]?\d+\s*$/i, '')
    .replace(/\s+#\d+\s*$/, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function formatCardTitle(id, rawLabel, meta) {
  const site = cleanPlaceName(englishPlace(meta?.site));
  const country = formatCountry(meta?.country);
  if (site && !/^plate\s+\d+$/i.test(site)) return site;
  if (site && country) return `${country} — ${site}`;
  const region = cleanPlaceName(englishRegion(meta?.region)).split(' — ')[0].trim();
  if (region) return region;
  const cleanedLabel = cleanFallbackLabel(englishCaption(rawLabel));
  if (cleanedLabel && !isGenericLabel(cleanedLabel)) return cleanedLabel;
  const classLabel = meta?.motifClass && !isGenericLabel(meta.motifClass)
    ? humanizeToken(meta.motifClass).replace(/^quadruped other$/i, 'Quadruped')
    : '';
  return site || classLabel || country || id;
}

function formatCardSubtitle(meta, title) {
  if (!meta) return '';
  const parts = [];
  const lowerTitle = (title || '').toLocaleLowerCase();
  const country = formatCountry(meta.country);
  if (country && !lowerTitle.includes(country.toLocaleLowerCase())) parts.push(country);

  const clsRaw = !isGenericLabel(meta.motifClass) ? humanizeToken(meta.motifClass).replace(/^quadruped other$/i, 'Quadruped') : '';
  const famRaw = !isGenericLabel(meta.family) ? formatFamily(meta.family) : '';
  const periodRaw = meta.period ? humanizeToken(meta.period).replace(/\s*\([^()]*\)\s*/g, '').trim() : '';
  const regionRaw = meta.region ? cleanPlaceName(englishRegion(meta.region)).replace(/\s*\([^()]*\)\s*/g, '').split(' — ')[0].trim() : '';

  const detail = [clsRaw, famRaw, periodRaw, regionRaw].find(
    v => v && v.toLocaleLowerCase() !== country.toLocaleLowerCase() && !lowerTitle.includes(v.toLocaleLowerCase())
  );
  if (detail) parts.push(detail.charAt(0).toUpperCase() + detail.slice(1));
  return parts.join(' · ');
}

function sortVectorRecords(records, sort, metadata, similarityScores) {
  if (!sort || records.length < 2) return records;
  if (sort === 'similar' && similarityScores) {
    const decorated = records.map((row, idx) => ({
      row,
      score: similarityScores.get(row[0]) ?? -Infinity,
      idx
    }));
    decorated.sort((a, b) => {
      if (a.score !== b.score) return b.score - a.score;
      return a.idx - b.idx;
    });
    return decorated.map(entry => entry.row);
  }
  if (!metadata) return records;
  if (sort === 'site') {
    const decorated = records.map((row, idx) => {
      const item = metadata.items[row[0]];
      const site = item ? lookupDict(metadata.sites, item[2]) : '';
      return {row, site, idx};
    });
    decorated.sort((a, b) => {
      if (Boolean(a.site) !== Boolean(b.site)) return a.site ? -1 : 1;
      if (a.site !== b.site) {
        const cmp = collator.compare(a.site, b.site);
        if (cmp !== 0) return cmp;
      }
      return a.idx - b.idx;
    });
    return decorated.map(entry => entry.row);
  }
  if (sort === 'oldest' || sort === 'newest') {
    const newest = sort === 'newest';
    const decorated = records.map((row, idx) => {
      const item = metadata.items[row[0]];
      const df = item?.[7];
      const dt = item?.[8];
      const hasF = isValidDate(df);
      const hasT = isValidDate(dt);
      const primary = newest
        ? (hasT ? -dt : (hasF ? -df : Infinity))
        : (hasF ? df : (hasT ? dt : Infinity));
      const secondary = newest
        ? (hasF ? -df : (hasT ? -dt : Infinity))
        : (hasT ? dt : (hasF ? df : Infinity));
      return {row, primary, secondary, idx};
    });
    decorated.sort((a, b) => {
      if (a.primary !== b.primary) return a.primary < b.primary ? -1 : 1;
      if (a.secondary !== b.secondary) return a.secondary < b.secondary ? -1 : 1;
      return a.idx - b.idx;
    });
    return decorated.map(entry => entry.row);
  }
  return records;
}

function foldSearch(value) {
  return value.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/ø/g, 'o').replace(/æ/g, 'ae');
}

async function prepareSearch(records, metadata, signal) {
  const alias = (value, display) => display !== value ? display : '';
  const sites = metadata?.sites.map(value => alias(value, englishPlace(value)));
  const regions = metadata?.regions.map(value => alias(value, englishRegion(value)));
  const countries = metadata?.countries.map(value => formatCountry(value));
  const families = metadata?.families.map(value => formatFamily(value));
  const humanized = new Map();
  for (const values of [metadata?.classes, metadata?.families, metadata?.periods, metadata?.techniques]) {
    for (const value of values || []) humanized.set(value, humanizeToken(value));
  }
  const terms = new Array(records.length);
  let start = performance.now();
  for (let i = 0; i < records.length; i++) {
    if (i % 512 === 0 && performance.now() - start > 8) {
      if (globalThis.scheduler?.yield) await globalThis.scheduler.yield();
      else await new Promise(resolve => setTimeout(resolve, 0));
      if (signal.aborted) return;
      start = performance.now();
    }
    const [id, label] = records[i];
    const row = metadata?.items[id];
    const meta = resolveMeta(metadata, id);
    const parts = [id, label];
    if (meta) {
      parts.push(
        meta.site, meta.region, meta.country, countries[row[0]],
        meta.motifClass, humanized.get(meta.motifClass),
        meta.family, families[row[3]], humanized.get(meta.family),
        meta.period, humanized.get(meta.period), meta.technique, humanized.get(meta.technique),
        meta.locator, sites[row[2]], regions[row[1]]
      );
    }
    if (!meta?.site && !meta?.region) parts.push(alias(label, englishCaption(label)));
    terms[i] = foldSearch(parts.filter(Boolean).join(' '));
  }
  return terms;
}

function filterVectorRecords(records, {group, ukSite, country, family, tech, motifClass, scope, search, metadata, searchIndex}) {
  if (!group && !ukSite && !country && !family && !tech && !motifClass && !scope && !search) return records;
  if (search && !searchIndex) return [];
  return records.filter(([id, , key], i) => {
    if (group && key !== group) return false;
    if (ukSite && ukSiteOf.get(id) !== ukSite) return false;
    if (country || family || tech || motifClass || scope) {
      const meta = resolveMeta(metadata, id);
      if (country && (!meta || meta.country !== country)) return false;
      if (family && (!meta || meta.family !== family)) return false;
      if (tech && (!meta || meta.technique !== tech)) return false;
      if (motifClass && (!meta || meta.motifClass !== motifClass)) return false;
      if (scope === 'coords' && !hasValidCoords(meta)) return false;
      if (scope === 'dated' && !hasValidDating(meta)) return false;
    }
    return !search || searchIndex[i].includes(search);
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
    ? `${format.format(start + 1)}–${format.format(Math.min(start + pageSize, total))} of ${format.format(total)}`
    : 'No matching vectors';

  return <div className="catalogue-pagination" role="group" aria-label="Vector pages">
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

export default function Vectors({summary}) {
  const {data: loadedIndex, error: indexError, retry: retryIndex} = useVectorFile('index.json', summary.total);
  const {data: loadedMetadata, error: metaError, retry: retryMetadata} = useVectorFile('metadata.json.gz', summary.total);
  const index = useMemo(() => loadedIndex || {...summary, records: [], chunks: []}, [loadedIndex, summary]);
  const metadata = loadedIndex ? loadedMetadata : null;
  const metaStatus = metadata ? 'ready' : metaError ? 'error' : 'loading';
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState('');
  const [ukSite, setUkSite] = useState('');
  const [country, setCountry] = useState('');
  const [family, setFamily] = useState('');
  const [tech, setTech] = useState('');
  const [motifClass, setMotifClass] = useState('');
  const [scope, setScope] = useState('');
  const [sort, setSort] = useState('');
  const [similarId, setSimilarId] = useState('');
  const [page, setPage] = useState(0);
  const [urlReady, setUrlReady] = useState(false);
  const [preparedSearch, setPreparedSearch] = useState(null);
  const [geometry, setGeometry] = useState({});
  const [failed, setFailed] = useState([]);
  const [retry, setRetry] = useState(0);
  const [copiedKey, setCopiedKey] = useState(null);
  const [inspectedId, setInspectedId] = useState(null);
  const [layouts, setLayouts] = useState(null);
  const [viewTogether, setViewTogether] = useState(false);
  const [pivotHistory, setPivotHistory] = useState([]);
  const [inspectorTheme, setInspectorTheme] = useState(null);
  const [sketchOpen, setSketchOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [notice, setNotice] = useState('');
  const [neighborRecords, setNeighborRecords] = useState([]);
  const [sketchRecords, setSketchRecords] = useState([]);
  const [similarityScores, setSimilarityScores] = useState(null);
  const [similarityStatus, setSimilarityStatus] = useState('idle');

  const cache = useRef({});
  const copyTimer = useRef(null);
  const lastTriggerRef = useRef(null);
  const closeBtnRef = useRef(null);

  const groups = useMemo(() => summary.groups.map(englishCollection), [summary.groups]);
  const groupSet = useMemo(() => new Set(groups.map(item => item.key)), [groups]);
  const groupMap = useMemo(() => new Map(groups.map(item => [item.key, item])), [groups]);
  const {recordMap, recordIndexMap} = useMemo(() => {
    const recordMap = new Map();
    const recordIndexMap = new Map();
    index.records.forEach((row, i) => {
      recordMap.set(row[0], row);
      recordIndexMap.set(row[0], i);
    });
    return {recordMap, recordIndexMap};
  }, [index.records]);
  const supplements = useMemo(() => groups.filter(item => item.archive), [groups]);
  const supplementTotal = useMemo(() => supplements.reduce((sum, item) => sum + item.count, 0), [supplements]);
  const selectedGroup = useMemo(() => groupMap.get(group) || null, [groupMap, group]);

  const search = foldSearch(query.trim());
  const searchIndex = preparedSearch?.metadata === metadata ? preparedSearch.terms : null;
  const needsSearch = Boolean(loadedIndex && search && !searchIndex && metaStatus !== 'loading');
  useEffect(() => {
    if (!needsSearch) return;
    const controller = new AbortController();
    prepareSearch(index.records, metadata, controller.signal).then(terms => {
      if (!controller.signal.aborted) setPreparedSearch({metadata, terms});
    });
    return () => controller.abort();
  }, [needsSearch, index.records, metadata]);

  const {
    countryOptions,
    familyOptions,
    techOptions,
    classOptions,
    countrySet,
    familySet,
    techSet,
    classSet,
    coordsCount,
    datedCount
  } = useMemo(() => {
    if (!metadata) {
      return {
        countryOptions: [],
        familyOptions: [],
        techOptions: [],
        classOptions: [],
        countrySet: new Set(),
        familySet: new Set(),
        techSet: new Set(),
        classSet: new Set(),
        coordsCount: 0,
        datedCount: 0
      };
    }
    const cCounts = new Map();
    const fCounts = new Map();
    const tCounts = new Map();
    const clCounts = new Map();
    let cCoords = 0;
    let cDated = 0;

    for (const [id] of index.records) {
      const row = metadata.items[id];
      if (!row) continue;
      const c = lookupDict(metadata.countries, row[0]);
      const f = lookupDict(metadata.families, row[3]);
      const cl = lookupDict(metadata.classes, row[4]);
      const t = lookupDict(metadata.techniques, row[6]);
      if (c) cCounts.set(c, (cCounts.get(c) || 0) + 1);
      if (f) fCounts.set(f, (fCounts.get(f) || 0) + 1);
      if (t) tCounts.set(t, (tCounts.get(t) || 0) + 1);
      if (cl && !EXCLUDED_CLASSES.has(cl)) clCounts.set(cl, (clCounts.get(cl) || 0) + 1);
      if (typeof row[9] === 'number' && Number.isFinite(row[9]) && typeof row[10] === 'number' && Number.isFinite(row[10])) {
        cCoords++;
      }
      if (isValidDate(row[7]) || isValidDate(row[8])) {
        cDated++;
      }
    }
    const byCountDesc = (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]);
    const cOpts = [...cCounts.entries()].sort(byCountDesc);
    const fOpts = [...fCounts.entries()].sort(byCountDesc);
    const tOpts = [...tCounts.entries()].sort(byCountDesc);
    const clOpts = [...clCounts.entries()].sort(byCountDesc);
    return {
      countryOptions: cOpts,
      familyOptions: fOpts,
      techOptions: tOpts,
      classOptions: clOpts,
      countrySet: new Set(cOpts.map(([k]) => k)),
      familySet: new Set(fOpts.map(([k]) => k)),
      techSet: new Set(tOpts.map(([k]) => k)),
      classSet: new Set(clOpts.map(([k]) => k)),
      coordsCount: cCoords,
      datedCount: cDated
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
      const nextTech = params.get('tech') ?? '';
      const nextClass = params.get('class') ?? '';
      const rawScope = params.get('scope') ?? '';
      const nextScope = SCOPE_OPTIONS.has(rawScope) ? rawScope : '';
      const rawSimilar = params.get('similar') ?? '';
      const rawInspect = params.get('inspect') ?? '';
      const rawSort = params.get('sort') ?? '';

      let nextSort = SORT_OPTIONS.has(rawSort) ? rawSort : '';
      if (rawSimilar) {
        if (!nextSort || nextSort === 'similar') nextSort = 'similar';
      } else if (nextSort === 'similar') {
        nextSort = '';
      }

      const parsedPage = Number.parseInt(params.get('page') ?? '1', 10);
      const nextPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage - 1 : 0;

      setQuery(nextQuery);
      setGroup(nextGroup);
      setUkSite(params.get('ukSite') ?? '');
      setCountry(nextCountry);
      setFamily(nextFamily);
      setTech(nextTech);
      setMotifClass(nextClass);
      setScope(nextScope);
      setSimilarId(rawSimilar);
      setSort(nextSort);
      setInspectedId(rawInspect || null);
      setViewTogether(Boolean(rawInspect) && params.get('layout') === '1');
      setPivotHistory([]);
      setPage(nextPage);
      setNotice('');
      setUrlReady(true);
    };
    applyFromUrl();
    window.addEventListener('popstate', applyFromUrl);
    return () => window.removeEventListener('popstate', applyFromUrl);
  }, [groupSet]);

  useEffect(() => {
    if (!loadedIndex || !urlReady) return;
    const warnings = [];
    if (ukSite && !ukDrawings.has(ukSite)) {
      warnings.push('This UK site has no linked drawings. The site filter was removed.');
      setUkSite('');
    }
    if (similarId && !recordMap.has(similarId)) {
      warnings.push(`Similar target "${similarId}" was not found.`);
      setSimilarId('');
      setSort(prev => prev === 'similar' ? '' : prev);
    }
    if (inspectedId && !recordMap.has(inspectedId)) {
      warnings.push(`Vector "${inspectedId}" was not found.`);
      setInspectedId(null);
      setViewTogether(false);
    }
    if (warnings.length) setNotice(warnings.join(' '));
  }, [loadedIndex, urlReady, similarId, inspectedId, ukSite, recordMap]);

  const activeUkSite = ukDrawings.has(ukSite) ? ukSite : '';
  const ukSiteLabel = useMemo(() => {
    if (!activeUkSite || !metadata) return '';
    const places = ukDrawings.get(activeUkSite).map(id => englishPlace(resolveMeta(metadata, id)?.site));
    return [...new Set(places.filter(Boolean))].join(' · ');
  }, [activeUkSite, metadata]);
  const activeCountry = metadata && !countrySet.has(country) ? '' : country;
  const activeFamily = metadata && !familySet.has(family) ? '' : family;
  const activeTech = metadata && !techSet.has(tech) ? '' : tech;
  const activeClass = metadata && !classSet.has(motifClass) ? '' : motifClass;
  const activeScope = SCOPE_OPTIONS.has(scope) ? scope : '';
  const activeSimilar = similarId && recordMap.has(similarId) ? similarId : '';
  const activeSort = SORT_OPTIONS.has(sort) ? (sort === 'similar' && !activeSimilar ? '' : sort) : '';
  const needsMetadata = Boolean(
    activeCountry || activeFamily || activeTech || activeClass || activeScope || (activeSort && activeSort !== 'similar')
  );
  const blocked = indexError || (metaError && needsMetadata);
  const loading = !urlReady || !loadedIndex || metaStatus === 'loading' || (search && !searchIndex)
    || (activeSort === 'similar' && similarityStatus !== 'ready' && similarityStatus !== 'error');
  const waiting = blocked || loading;

  // Compute full-corpus similarity scores when ?similar=<id> is active
  useEffect(() => {
    if (!activeSimilar) {
      setSimilarityScores(null);
      setSimilarityStatus('idle');
      return undefined;
    }
    const qIdx = recordIndexMap.get(activeSimilar);
    if (qIdx == null) {
      setSimilarityScores(null);
      setSimilarityStatus('error');
      return undefined;
    }

    const controller = new AbortController();
    let active = true;
    setSimilarityStatus('loading');

    (async () => {
      try {
        const manifest = await loadManifest(DEFAULT_SIMILARITY_BASE, index, controller.signal);
        const embeddings = await loadEmbeddings(manifest, DEFAULT_SIMILARITY_BASE, controller.signal);
        if (!active || controller.signal.aborted) return;

        const qVec = extractQueryVectorFromEmbeddings(qIdx, embeddings);
        const {data, dim, count, rowNorms} = embeddings;
        const scores = new Map();
        for (let r = 0; r < count; r++) {
          const off = r * dim;
          let dot = 0;
          for (let d = 0; d < dim; d++) dot += qVec[d] * data[off + d];
          const rawScore = dot / Math.max(rowNorms[r], 1e-8);
          const clamped = rawScore < -1 ? -1 : (rawScore > 1 ? 1 : rawScore);
          const rec = index.records[r];
          if (rec) scores.set(rec[0], clamped);
        }
        setSimilarityScores(scores);
        setSimilarityStatus('ready');
      } catch {
        if (!active || controller.signal.aborted) return;
        setSimilarityScores(null);
        setSimilarityStatus('error');
      }
    })();

    return () => {
      active = false;
      controller.abort();
    };
  }, [activeSimilar, index, recordIndexMap]);

  const filtered = useMemo(() => filterVectorRecords(index.records, {
    group,
    ukSite: activeUkSite,
    country: metadata ? activeCountry : '',
    family: metadata ? activeFamily : '',
    tech: metadata ? activeTech : '',
    motifClass: metadata ? activeClass : '',
    scope: metadata ? activeScope : '',
    search,
    metadata,
    searchIndex
  }), [index.records, group, activeUkSite, activeCountry, activeFamily, activeTech, activeClass, activeScope, search, metadata, searchIndex]);

  const hasSelection = Boolean(group || activeUkSite || activeCountry || activeFamily || activeTech || activeClass || activeScope || search);
  const allowedIndices = useMemo(() => {
    if (!sketchOpen || !hasSelection) return null;
    const out = new Int32Array(filtered.length);
    for (let i = 0; i < filtered.length; i++) {
      out[i] = recordIndexMap.get(filtered[i][0]) ?? -1;
    }
    return out;
  }, [sketchOpen, filtered, hasSelection, recordIndexMap]);

  const sorted = useMemo(
    () => sortVectorRecords(filtered, activeSort, metadata, similarityScores),
    [filtered, activeSort, metadata, similarityScores]
  );

  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = waiting ? page : clampPage(page, pageCount);

  useEffect(() => {
    if (waiting) return;
    const params = new URLSearchParams(window.location.search);
    for (const key of ['q', 'group', 'ukSite', 'country', 'family', 'tech', 'class', 'scope', 'sort', 'similar', 'inspect', 'layout', 'page']) {
      params.delete(key);
    }
    if (query) params.set('q', query);
    if (group) params.set('group', group);
    if (activeUkSite) params.set('ukSite', activeUkSite);
    if (activeCountry) params.set('country', activeCountry);
    if (activeFamily) params.set('family', activeFamily);
    if (activeTech) params.set('tech', activeTech);
    if (activeClass) params.set('class', activeClass);
    if (activeScope) params.set('scope', activeScope);
    if (activeSort) params.set('sort', activeSort);
    if (activeSimilar) params.set('similar', activeSimilar);
    if (inspectedId && recordMap.has(inspectedId)) params.set('inspect', inspectedId);
    if (inspectedId && recordMap.has(inspectedId) && viewTogether && (!layouts || layouts.has(inspectedId))) params.set('layout', '1');
    if (safePage > 0) params.set('page', String(safePage + 1));
    const qs = params.toString();
    const next = window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash;
    const current = window.location.pathname + window.location.search + window.location.hash;
    if (next !== current) window.history.replaceState(null, '', next);
  }, [waiting, query, group, activeUkSite, activeCountry, activeFamily, activeTech, activeClass, activeScope, activeSort, activeSimilar, inspectedId, safePage, recordMap, viewTogether, layouts]);

  const visible = waiting ? [] : sorted.slice(safePage * pageSize, (safePage + 1) * pageSize);
  const inspectedRecord = inspectedId && metaStatus !== 'loading' ? recordMap.get(inspectedId) || null : null;
  const isInspectorOpen = Boolean(inspectedRecord);
  useEffect(() => {
    if (!isInspectorOpen) return;
    const dark = matchMedia('(prefers-color-scheme: dark)');
    const followDevice = () => setInspectorTheme(dark.matches ? 'dark' : 'paper');
    followDevice();
    dark.addEventListener('change', followDevice);
    return () => dark.removeEventListener('change', followDevice);
  }, [isInspectorOpen]);
  const layout = layouts?.get(inspectedId);
  const showLayout = viewTogether && Boolean(layout);

  useEffect(() => {
    if (!isInspectorOpen || layouts) return;
    const controller = new AbortController();
    fetch(base + 'placements.csv', {signal: controller.signal})
      .then(response => {
        if (!response.ok) throw new Error('Image positions unavailable');
        return response.text();
      })
      .then(text => {
        if (!controller.signal.aborted) setLayouts(imageLayouts(text, recordMap));
      })
      .catch(() => {
        if (!controller.signal.aborted) setLayouts(new Map());
      });
    return () => controller.abort();
  }, [isInspectorOpen, layouts, recordMap]);

  // Eagerly fetch geometry chunks for visible grid items, inspected record, neighbor previews, and sketch matcher results
  const neededChunks = useMemo(() => {
    const keys = new Set();
    for (const row of visible) keys.add(String(row[3]));
    if (inspectedRecord) keys.add(String(inspectedRecord[3]));
    if (showLayout) for (const item of layout.items) keys.add(String(item.chunk));
    for (const row of neighborRecords) if (row) keys.add(String(row[3]));
    for (const row of sketchRecords) if (row) keys.add(String(row[3]));
    return [...keys].sort((a, b) => Number(a) - Number(b)).join(',');
  }, [visible, inspectedRecord, neighborRecords, sketchRecords, layout, showLayout]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const chunkList = neededChunks ? neededChunks.split(',') : [];
    const missing = chunkList.filter(key => !cache.current[key]);
    if (missing.length === 0) {
      setFailed(prev => (prev.length ? [] : prev));
      return () => {
        active = false;
        controller.abort();
      };
    }
    setFailed([]);
    Promise.all(missing.map(async key => {
      try {
        const chunkMeta = index.chunks[key];
        if (!chunkMeta) return [key, false];
        const response = await fetch(base + chunkMeta.file, {signal: controller.signal});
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
      if (!active || controller.signal.aborted) return;
      const loaded = chunkList.map(key => cache.current[key]).filter(Boolean);
      if (loaded.length > 0) setGeometry(prev => Object.assign({}, prev, ...loaded));
      setFailed(results.filter(([, ok]) => !ok).map(([key]) => key));
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, [neededChunks, index.chunks, retry]);

  useEffect(() => () => {
    if (copyTimer.current) clearTimeout(copyTimer.current);
  }, []);

  const closeInspector = useCallback(() => {
    setInspectedId(null);
    setViewTogether(false);
    setPivotHistory([]);
    setNeighborRecords([]);
    const trigger = lastTriggerRef.current;
    lastTriggerRef.current = null;
    if (trigger && typeof trigger.focus === 'function') {
      requestAnimationFrame(() => trigger.focus());
    }
  }, []);

  const openInspector = useCallback((id, triggerEl) => {
    lastTriggerRef.current = triggerEl || null;
    setPivotHistory([]);
    setNotice('');
    setInspectedId(id);
  }, []);

  const pivotInspector = useCallback(neighborId => {
    if (!recordMap.has(neighborId)) return;
    setPivotHistory(prev => (inspectedId ? [...prev, inspectedId] : prev));
    setInspectedId(neighborId);
  }, [inspectedId, recordMap]);

  const popInspectorHistory = useCallback(() => {
    setPivotHistory(prev => {
      if (prev.length === 0) return prev;
      const target = prev[prev.length - 1];
      setInspectedId(target);
      return prev.slice(0, -1);
    });
  }, []);

  const inspectedPos = useMemo(
    () => (inspectedId ? sorted.findIndex(r => r[0] === inspectedId) : -1),
    [inspectedId, sorted]
  );
  const canPrev = inspectedPos > 0;
  const canNext = inspectedPos >= 0 && inspectedPos < sorted.length - 1;

  const stepInspector = useCallback(delta => {
    if (inspectedPos < 0) return;
    const nextIdx = inspectedPos + delta;
    if (nextIdx >= 0 && nextIdx < sorted.length) {
      setPivotHistory([]);
      setInspectedId(sorted[nextIdx][0]);
    }
  }, [inspectedPos, sorted]);

  useEffect(() => {
    if (isInspectorOpen) closeBtnRef.current?.focus();
  }, [isInspectorOpen]);

  useEffect(() => {
    if (!isInspectorOpen) return undefined;
    const onKeyDown = event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeInspector();
        return;
      }
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const tag = document.activeElement?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (event.key === 'ArrowLeft' && canPrev) {
        event.preventDefault();
        stepInspector(-1);
      } else if (event.key === 'ArrowRight' && canNext) {
        event.preventDefault();
        stepInspector(1);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isInspectorOpen, canPrev, canNext, stepInspector, closeInspector]);

  const getGeometry = useCallback(
    (id, chunk) => cache.current[String(chunk)]?.[id] ?? geometry[id] ?? null,
    [geometry]
  );

  const closeSketchMatcher = useCallback(() => {
    setSketchOpen(false);
    setSketchRecords([]);
  }, []);

  const inspectSketchResult = useCallback(id => {
    setSketchOpen(false);
    setSketchRecords([]);
    openInspector(id);
  }, [openInspector]);

  const handleRankSimilar = useCallback(targetId => {
    if (!recordMap.has(targetId)) return;
    setSimilarId(targetId);
    setSort('similar');
    setPage(0);
    setInspectedId(null);
    setViewTogether(false);
    setPivotHistory([]);
    setNeighborRecords([]);
    setNotice('');
  }, [recordMap]);

  const clearSimilarity = useCallback(() => {
    setSimilarId('');
    setSort(prev => (prev === 'similar' ? '' : prev));
    setPage(0);
  }, []);

  const failedSet = useMemo(() => new Set(failed), [failed]);
  const coreCount = index.archive_count ?? index.total;
  const isExternalArchive = /^https?:\/\//i.test(index.archive || '');
  const archiveHref = isExternalArchive
    ? index.archive
    : base + String(index.archive || '').replace(/^\/?vector-data\//, '');

  const hasFilters = Boolean(query || hasSelection || activeSort || activeSimilar);
  const clearFilters = () => {
    setQuery('');
    setGroup('');
    setUkSite('');
    setCountry('');
    setFamily('');
    setTech('');
    setMotifClass('');
    setScope('');
    setSimilarId('');
    setSort('');
    setPage(0);
    setNotice('');
  };

  const handleChipClick = badge => {
    if (badge.filterKind === 'country') {
      setCountry(prev => prev === badge.filterValue ? '' : badge.filterValue);
      setPage(0);
    } else if (badge.filterKind === 'family') {
      setFamily(prev => prev === badge.filterValue ? '' : badge.filterValue);
      setPage(0);
    } else if (badge.filterKind === 'tech') {
      setTech(prev => prev === badge.filterValue ? '' : badge.filterValue);
      setPage(0);
    } else if (badge.filterKind === 'class') {
      setMotifClass(prev => prev === badge.filterValue ? '' : badge.filterValue);
      setPage(0);
    } else if (badge.filterKind === 'query') {
      const target = badge.filterValue;
      setQuery(prev => prev.trim().toLocaleLowerCase() === target.toLocaleLowerCase() ? '' : target);
      setPage(0);
    }
  };

  const handleCopy = async (key, text) => {
    const ok = await copyText(text);
    if (!ok) return;
    setCopiedKey(key);
    if (copyTimer.current) clearTimeout(copyTimer.current);
    copyTimer.current = setTimeout(() => setCopiedKey(prev => prev === key ? null : prev), 1800);
  };

  const inspectedIdx = inspectedRecord ? (recordIndexMap.get(inspectedRecord[0]) ?? -1) : -1;
  const layoutReady = showLayout && layout.items.every(item => getGeometry(item.id, item.chunk));
  const inspectedChunk = inspectedRecord ? String(inspectedRecord[3]) : null;
  const inspectedData = inspectedRecord
    ? (cache.current[inspectedChunk]?.[inspectedRecord[0]] ?? geometry[inspectedRecord[0]] ?? null)
    : null;
  const inspectedMeta = inspectedRecord ? resolveMeta(metadata, inspectedRecord[0]) : null;
  const inspectedGroup = inspectedRecord ? groupMap.get(inspectedRecord[2]) || null : null;
  const inspectedTitle = inspectedRecord
    ? formatCardTitle(inspectedRecord[0], inspectedRecord[1], inspectedMeta, inspectedRecord[2])
    : '';
  const inspectedCountry = formatCountry(inspectedMeta?.country, {forSelect: true});
  const inspectedCoords = formatCoordinates(inspectedMeta?.lat, inspectedMeta?.lon);
  const inspectedDate = formatDateRange(inspectedMeta?.dateFrom, inspectedMeta?.dateTo);
  const reportedSize = metadata?.sizes_mm?.[inspectedId];
  const inspectedViewBoxDims = inspectedData ? formatViewBoxDims(inspectedData[0]) : '';
  const inspectedSubPaths = inspectedData ? countSubPaths(inspectedData[1]) : 0;
  const inspectedSvgStats = inspectedData
    ? [
      inspectedViewBoxDims ? `${inspectedViewBoxDims} viewBox` : '',
      `${inspectedSubPaths} sub-path${inspectedSubPaths === 1 ? '' : 's'}`
    ].filter(Boolean).join(' · ')
    : '';

  const inspectedUkSite = ukSiteOf.get(inspectedId);
  const inspectedMetaRows = inspectedRecord ? [
    ['Site', englishPlace(inspectedMeta?.site)],
    ['UK catalogue', inspectedUkSite && <Link href={ukSiteUrl(inspectedUkSite)} prefetch={false}>Related site record <span aria-hidden="true">→</span></Link>],
    ['Region', englishRegion(inspectedMeta?.region)],
    ['Country', inspectedCountry],
    ['Motif class', inspectedMeta?.motifClass ? humanizeToken(inspectedMeta.motifClass) : ''],
    ['Motif family', inspectedMeta?.family ? formatFamily(inspectedMeta.family) : ''],
    ['Period', inspectedMeta?.period ? humanizeToken(inspectedMeta.period) : ''],
    ['Dating', inspectedDate],
    ['Height', reportedSize?.height ? `${format.format(reportedSize.height)} mm` : ''],
    ['Width', reportedSize?.width ? `${format.format(reportedSize.width)} mm` : ''],
    ['Technique', inspectedMeta?.technique ? humanizeToken(inspectedMeta.technique) : ''],
    ['Coordinates', inspectedCoords],
    ['Locator', englishCaption(inspectedMeta?.locator)],
    ['Geometry', inspectedSvgStats],
    ['Collection', inspectedGroup?.label || inspectedRecord[2]]
  ].filter(([, value]) => Boolean(value)) : [];

  const similarRecord = activeSimilar ? recordMap.get(activeSimilar) || null : null;
  const similarMeta = similarRecord ? resolveMeta(metadata, similarRecord[0]) : null;
  const similarTitle = similarRecord
    ? formatCardTitle(similarRecord[0], similarRecord[1], similarMeta, similarRecord[2])
    : activeSimilar;

  const activeFilterCount = [group, activeUkSite, activeCountry, activeFamily, activeClass, activeTech, activeScope, activeSort].filter(Boolean).length;

  return <>
    <div className="vector-topbar">
      <div className="vector-heading">
        <h1>Vectors</h1>
        <span className="vector-count">{`${format.format(index.total)} published vectors`}</span>
      </div>
      <div className="vector-topbar-actions">
        <details className="vector-archives">
          <summary>Archives</summary>
          <div className="vector-archives-body">
            <p className="vector-archives-lead">
              {`${format.format(coreCount)} core vectors + ${format.format(supplementTotal)} additional tracings across ${format.format(supplements.length)} supplement archives.`}
            </p>
            <div className="vector-archives-primary">
              <a href={base + 'tracings.zip'} download="petroglyf-tracings.zip">
                {`All ${format.format(index.total)} SVGs (ZIP)`}
              </a>
              <a href={base + 'tracings.zip.sha256'} download>SHA-256 checksum</a>
              <a href={base + 'placements.csv'} download>Image positions in pixels (CSV)</a>
              <a href={archiveHref} target={isExternalArchive ? '_blank' : undefined}
                rel={isExternalArchive ? 'noreferrer' : undefined} download={!isExternalArchive || undefined}>
                {`Core collection ZIP (${format.format(coreCount)})`}
              </a>
              <a href={base + 'metadata.json.gz'} download="petroglyf-vector-metadata.json.gz">
                Download rich metadata (JSON.GZ)
              </a>
              {selectedGroup?.archive && <a href={selectedGroup.archive.url} download>
                {`${selectedGroup.archive.label} (ZIP)`}
              </a>}
            </div>
            <ul className="vector-archive-list">
              {supplements.map(item => <li key={item.key}>
                <a href={item.archive.url} download>{item.archive.label}</a>
                <span>{format.format(item.count)}</span>
              </li>)}
            </ul>
          </div>
        </details>
        <button type="button" className="vector-sketch-launch" disabled={waiting} onClick={() => setSketchOpen(true)}>
          Sketch / SVG
        </button>
      </div>
    </div>
    <div className="catalogue-controls">
      <label htmlFor="vector-search" className="vector-search-field"><span className="catalogue-sr-only">Search by site, motif, or ID</span>
        <input id="vector-search" type="search" value={query} placeholder="Search site, motif, or ID…" onChange={event => { setQuery(event.target.value); setPage(0); }}/>
      </label>
      <button type="button" className="vector-filters-toggle" aria-expanded={filtersOpen} onClick={() => setFiltersOpen(v => !v)}>
        {activeFilterCount ? `Filters (${activeFilterCount})` : 'Filters'}
      </button>
      {hasFilters && <button type="button" className="catalogue-clear" onClick={clearFilters}>Clear</button>}
      <div className="vector-filter-drawer" data-open={filtersOpen ? 'true' : 'false'}>
        <label htmlFor="vector-group"><span className="catalogue-sr-only">Collection</span>
          <select id="vector-group" value={group} onChange={event => { setGroup(event.target.value); setPage(0); }}>
            <option value="">All collections ({format.format(index.total)})</option>
            {groups.map(item => <option key={item.key} value={item.key}>{item.label} ({format.format(item.count)})</option>)}
          </select>
        </label>
        <label htmlFor="vector-country"><span className="catalogue-sr-only">Country</span>
          <select id="vector-country" value={activeCountry} disabled={!metadata}
            onChange={event => { setCountry(event.target.value); setPage(0); }}>
            <option value="">{metadata ? 'All countries' : (metaStatus === 'error' ? 'Unavailable' : 'Loading countries…')}</option>
            {countryOptions.map(([code, count]) => <option key={code} value={code}>{formatCountry(code, {forSelect: true})} ({format.format(count)})</option>)}
          </select>
        </label>
        <label htmlFor="vector-family"><span className="catalogue-sr-only">Motif family</span>
          <select id="vector-family" value={activeFamily} disabled={!metadata}
            onChange={event => { setFamily(event.target.value); setPage(0); }}>
            <option value="">{metadata ? 'All families' : (metaStatus === 'error' ? 'Unavailable' : 'Loading families…')}</option>
            {familyOptions.map(([fam, count]) => <option key={fam} value={fam}>{formatFamily(fam)} ({format.format(count)})</option>)}
          </select>
        </label>
        <label htmlFor="vector-class"><span className="catalogue-sr-only">Motif class</span>
          <select id="vector-class" value={activeClass} disabled={!metadata}
            onChange={event => { setMotifClass(event.target.value); setPage(0); }}>
            <option value="">{metadata ? 'All classes' : (metaStatus === 'error' ? 'Unavailable' : 'Loading classes…')}</option>
            {classOptions.map(([cls, count]) => <option key={cls} value={cls}>{humanizeToken(cls)} ({format.format(count)})</option>)}
          </select>
        </label>
        <label htmlFor="vector-tech"><span className="catalogue-sr-only">Technique</span>
          <select id="vector-tech" value={activeTech} disabled={!metadata}
            onChange={event => { setTech(event.target.value); setPage(0); }}>
            <option value="">{metadata ? 'All techniques' : (metaStatus === 'error' ? 'Unavailable' : 'Loading techniques…')}</option>
            {techOptions.map(([t, count]) => <option key={t} value={t}>{humanizeToken(t)} ({format.format(count)})</option>)}
          </select>
        </label>
        <label htmlFor="vector-scope"><span className="catalogue-sr-only">Coverage</span>
          <select id="vector-scope" value={activeScope} disabled={!metadata}
            onChange={event => { setScope(event.target.value); setPage(0); }}>
            <option value="">{metadata ? 'All records' : (metaStatus === 'error' ? 'Unavailable' : 'Loading coverage…')}</option>
            <option value="coords">{`Georeferenced (${format.format(coordsCount)})`}</option>
            <option value="dated">{`Dated (${format.format(datedCount)})`}</option>
          </select>
        </label>
        <label htmlFor="vector-sort"><span className="catalogue-sr-only">Sort</span>
          <select id="vector-sort" value={activeSort} onChange={event => { setSort(event.target.value); setPage(0); }}>
            <option value="">Collection order</option>
            {activeSimilar && <option value="similar">Similarity</option>}
            <option value="site" disabled={!metadata}>Site A–Z</option>
            <option value="oldest" disabled={!metadata}>Oldest first</option>
            <option value="newest" disabled={!metadata}>Newest first</option>
          </select>
        </label>
      </div>
    </div>
    {activeUkSite && <div className="vector-site-filter" role="group" aria-label="UK site filter">
      <div>
        <strong>{ukSiteLabel || 'UK site drawings'}</strong>
        <span>Drawings from this place may show different surfaces.</span>
      </div>
      <Link href={ukSiteUrl(activeUkSite)} prefetch={false}>View site record <span aria-hidden="true">→</span></Link>
      <button type="button" aria-label="Remove UK site filter" title="Remove UK site filter" onClick={() => {
        setUkSite('');
        setPage(0);
        document.getElementById('vector-search')?.focus({preventScroll: true});
      }}>×</button>
    </div>}
    {notice && (
      <div className="catalogue-alert vector-notice" role="status">
        <p>{notice}</p>
        <button type="button" onClick={() => setNotice('')}>Dismiss</button>
      </div>
    )}
    {activeSimilar && (
      <div className="catalogue-alert vector-similar-banner" role="status">
        <p>
          {similarityStatus === 'loading' && `Ranking similarity to ${similarTitle}…`}
          {similarityStatus === 'ready' && `Similarity scores active relative to ${similarTitle} (${activeSimilar}).`}
          {similarityStatus === 'error' && `Similarity scores unavailable for ${similarTitle}.`}
        </p>
        <button type="button" onClick={() => openInspector(activeSimilar)}>Inspect query</button>
        <button type="button" onClick={clearSimilarity}>Clear similarity</button>
      </div>
    )}
    {(indexError || metaError) && <div className="catalogue-alert" role="alert">
      <p>{indexError ? 'The vector list could not be loaded. Downloads are still available.' : 'Vector details and filters could not be loaded.'}</p>
      <button type="button" onClick={() => {
        if (indexError) retryIndex();
        if (metaError) retryMetadata();
      }}>Retry</button>
    </div>}
    {blocked ? null : loading ? <>
      <p className="vector-loading" role="status">
        {!loadedIndex ? 'Loading vectors…' : !metadata && !metaError ? 'Loading vector details…' : needsSearch ? 'Searching vectors…' : 'Ranking vectors…'}
      </p>
      <div className="vector-grid vector-skeleton" aria-hidden="true">
        {Array.from({length: pageSize}, (_, i) => <div className="vector-skeleton-card" key={i}>
          <span className="vector-thumb"/>
          <span className="vector-caption"/>
        </div>)}
      </div>
    </> : <>
      <Pagination idPrefix="vectors-top" page={safePage} pageCount={pageCount} total={sorted.length} onPageChange={setPage} announce/>
      {failed.length > 0 && <div className="catalogue-alert" role="alert">
        <p>Some previews could not be loaded.</p>
        <button type="button" onClick={() => { setFailed([]); setRetry(r => r + 1); }}>Retry</button>
      </div>}
      <span className="catalogue-sr-only" role="status" aria-live="polite">
        {copiedKey ? `Copied ${copiedKey.startsWith('id:') ? 'ID' : 'SVG'} for ${copiedKey.slice(copiedKey.indexOf(':') + 1)}` : ''}
      </span>
      {sorted.length === 0 ? <div className="catalogue-empty" role="status">
        <p>No vectors match your current search or filters.</p>
        {hasFilters && <button type="button" onClick={clearFilters}>Clear filters</button>}
      </div> : <>
        <ul className="vector-grid">
          {visible.map(([id, label, , chunk]) => {
            const chunkKey = String(chunk);
            const data = cache.current[chunkKey]?.[id] ?? geometry[id];
            const isFailed = !data && failedSet.has(chunkKey);
            const meta = resolveMeta(metadata, id);
            const title = formatCardTitle(id, label, meta);
            const subtitle = formatCardSubtitle(meta, title);
            const simScore = similarityScores?.get(id);
            return <li key={id}>
              <button
                type="button"
                className="vector-card-btn"
                onClick={event => openInspector(id, event.currentTarget)}
                aria-label={`Inspect ${title}${subtitle ? ` (${subtitle})` : ''}`}
                title={title}
              >
                <span className="vector-thumb">
                  {data ? <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-hidden="true">
                    <path d={data[1]} fillRule={normalizeFillRule(data[2])}/>
                  </svg> : <span className="vector-placeholder" role="status">{isFailed ? 'Unavailable' : '…'}</span>}
                  {typeof simScore === 'number' && Number.isFinite(simScore) && (
                    <span className="vector-sim-badge" title="Cosine morphological similarity">
                      {`${Math.round(Math.max(0, Math.min(1, simScore)) * 100)}%`}
                    </span>
                  )}
                </span>
                <span className="vector-caption">
                  <h2>{title}</h2>
                  {subtitle && <span className="vector-sub">{subtitle}</span>}
                </span>
              </button>
            </li>;
          })}
        </ul>
        {pageCount > 1 && <Pagination idPrefix="vectors-bottom" page={safePage} pageCount={pageCount} total={sorted.length} onPageChange={setPage} scrollTop/>}
      </>}
    </>}
    {inspectedRecord && <div className="vector-modal-backdrop" onClick={event => {
      if (event.target === event.currentTarget) closeInspector();
    }}>
      <div className="vector-modal" role="dialog" aria-modal="true" aria-labelledby="vector-inspector-title">
        <div className="vector-modal-head">
          <div className="vector-modal-title-wrap">
            <h2 id="vector-inspector-title">{inspectedTitle}</h2>
            <code>{inspectedRecord[0]}</code>
          </div>
          <div className="vector-modal-nav">
            {pivotHistory.length > 0 && (
              <button type="button" onClick={popInspectorHistory} aria-label="Back to previous inspected motif">
                ← Back
              </button>
            )}
            <button type="button" disabled={!canPrev} onClick={() => stepInspector(-1)} aria-label="Previous vector in filtered results">
              Prev
            </button>
            <button type="button" disabled={!canNext} onClick={() => stepInspector(1)} aria-label="Next vector in filtered results">
              Next
            </button>
            <button ref={closeBtnRef} type="button" className="vector-modal-close" onClick={closeInspector} aria-label="Close inspector">Close</button>
          </div>
        </div>
        <div className="vector-inspector-grid">
          <div className="vector-inspector-stage">
            <div className={'vector-inspector-preview' + (inspectorTheme ? ' is-' + inspectorTheme : '')}>
              <div className="vector-theme-toggle" role="group" aria-label="Preview background">
                <button type="button" aria-pressed={inspectorTheme === 'dark'} onClick={() => setInspectorTheme('dark')}>Dark</button>
                <button type="button" aria-pressed={inspectorTheme === 'paper'} onClick={() => setInspectorTheme('paper')}>Paper</button>
              </div>
              {showLayout ? layoutReady ? <svg className="vector-layout" viewBox={layout.viewBox} role="img"
                aria-label={`${layout.items.length} drawings in the source image. Selected drawing: ${inspectedTitle}`}>
                {layout.items.map(({id, x, y, width, height, chunk}) => {
                  const [box, path, rule] = getGeometry(id, chunk);
                  return <g key={id} className={id === inspectedId ? 'is-selected' : undefined}>
                    {id === inspectedId && <rect x={x} y={y} width={width} height={height}
                      fill="none" stroke="currentColor" vectorEffect="non-scaling-stroke"/>}
                    <svg x={x} y={y} width={width} height={height} viewBox={box} fill="currentColor">
                      <path d={path} fillRule={normalizeFillRule(rule)}/>
                    </svg>
                  </g>;
                })}
              </svg> : <div className="vector-placeholder" role="status">
                {layout.items.some(item => failedSet.has(String(item.chunk))) ? 'Layout unavailable' : 'Loading image layout…'}
              </div> : inspectedData ? <svg viewBox={Array.isArray(inspectedData[0]) ? inspectedData[0].join(' ') : inspectedData[0]} role="img" aria-label={inspectedTitle}>
                <path d={inspectedData[1]} fillRule={normalizeFillRule(inspectedData[2])}/>
              </svg> : <div className="vector-placeholder" role="status">{failedSet.has(String(inspectedRecord[3])) ? 'Preview unavailable' : 'Loading preview…'}</div>}
            </div>
            {layout && <div className="vector-layout-tools">
              <div className="vector-inspector-actions">
                <button type="button" aria-pressed={showLayout} onClick={() => setViewTogether(!showLayout)}>
                  {showLayout ? 'Show selected drawing' : `View ${layout.items.length} drawings together`}
                </button>
                {showLayout && <button type="button" disabled={!layoutReady}
                  onClick={() => saveSvg('layout-' + layout.id, layoutMarkup(layout, getGeometry, buildSvgMarkup))}>
                  Save layout SVG
                </button>}
              </div>
              {showLayout && <>
                <select aria-label="Selected drawing in image" value={inspectedId} onChange={event => pivotInspector(event.target.value)}>
                  {layout.items.map(({id}, i) => <option key={id} value={id}>{i + 1}. {englishCaption(recordMap.get(id)[1])}</option>)}
                </select>
                <p>The box marks the selected drawing. Positions are in source image pixels. One image can combine carvings from several rocks.</p>
              </>}
            </div>}
          </div>
          <div className="vector-inspector-details">
            <div className="vector-inspector-actions">
              <button type="button" disabled={!inspectedData} onClick={() => download(inspectedRecord[0], inspectedData)}>{showLayout ? 'Save selected SVG' : 'Download SVG'}</button>
              <button type="button" disabled={!inspectedData} onClick={() => handleCopy(`svg:${inspectedRecord[0]}`, buildSvgMarkup(inspectedData))}>
                {copiedKey === `svg:${inspectedRecord[0]}` ? 'Copied' : 'Copy SVG'}
              </button>
              <button type="button" onClick={() => handleCopy(`id:${inspectedRecord[0]}`, inspectedRecord[0])}>
                {copiedKey === `id:${inspectedRecord[0]}` ? 'Copied ID' : 'Copy ID'}
              </button>
              {inspectedRecord[2] === 'figures' && <>
                <Link className="vector-action-link" href={'/?figure=' + encodeURIComponent(inspectedRecord[0])} prefetch={false}>Show on map</Link>
                <Link className="vector-action-link" href={'/view/?q=' + encodeURIComponent(inspectedRecord[0])} prefetch={false}>Explore in Forms</Link>
              </>}
            </div>
            <dl className="vector-inspector-meta">
              {inspectedMetaRows.map(([term, val]) => <div key={term}>
                <dt>{term}</dt>
                <dd>
                  {term === 'Motif class' && inspectedMeta?.motifClass && !EXCLUDED_CLASSES.has(inspectedMeta.motifClass) ? (
                    <button
                      type="button"
                      className="vector-chip"
                      aria-pressed={activeClass === inspectedMeta.motifClass}
                      onClick={() => handleChipClick({filterKind: 'class', filterValue: inspectedMeta.motifClass})}
                    >
                      {val}
                    </button>
                  ) : term === 'Technique' && inspectedMeta?.technique ? (
                    <button
                      type="button"
                      className="vector-chip"
                      aria-pressed={activeTech === inspectedMeta.technique}
                      onClick={() => handleChipClick({filterKind: 'tech', filterValue: inspectedMeta.technique})}
                    >
                      {val}
                    </button>
                  ) : val}
                  {term === 'Collection' && inspectedGroup?.archive && <>
                    {' · '}
                    <a href={inspectedGroup.archive.url} download>{`${inspectedGroup.archive.label} (ZIP)`}</a>
                  </>}
                </dd>
              </div>)}
            </dl>
          </div>
        </div>
        <SimilarityPanel
          inspectedId={inspectedRecord[0]}
          inspectedIdx={inspectedIdx}
          inspectedRecord={inspectedRecord}
          inspectedMeta={inspectedMeta}
          index={index}
          metadata={metadata}
          groupMap={groupMap}
          getGeometry={getGeometry}
          resolveMeta={resolveMeta}
          formatCardTitle={formatCardTitle}
          formatCountry={formatCountry}
          normalizeFillRule={normalizeFillRule}
          onPivot={pivotInspector}
          onRankSimilar={handleRankSimilar}
          onVisibleNeighborsChange={setNeighborRecords}
        />
      </div>
    </div>}
    <SketchMatcher
      open={sketchOpen}
      onClose={closeSketchMatcher}
      index={index}
      metadata={metadata}
      allowedIndices={allowedIndices}
      hasActiveFilters={hasSelection}
      groupMap={groupMap}
      getGeometry={getGeometry}
      resolveMeta={resolveMeta}
      formatCardTitle={formatCardTitle}
      formatCountry={formatCountry}
      normalizeFillRule={normalizeFillRule}
      onInspectResult={inspectSketchResult}
      onResultsRecordsChange={setSketchRecords}
    />
  </>;
}
