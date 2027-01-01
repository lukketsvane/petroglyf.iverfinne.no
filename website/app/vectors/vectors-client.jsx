'use client';

import {useCallback, useDeferredValue, useEffect, useMemo, useRef, useState} from 'react';
import Link from 'next/link';
import ukSiteLinks from '../../public/catalogue-data/britain-links.json';
import SimilarityPanel from './similarity-panel';
import SketchMatcher from './sketch-matcher';
import {
  ARCHIVES, ARCHIVE_PICTURES, DATED, FAMILIES, NAMED, PICTURE_KINDS, TECHNIQUES,
  englishCaption, englishCollection, englishPlace, englishRegion, formatDateRange, isValidDate
} from './english-labels.mjs';
import {imageLayouts, layoutMarkup} from './image-layout.mjs';
import plainNames from './plain-names.json';
import {collections, countChoices, filterVectorRecords, foldSearch, lookupDict, prepareSearch, resolveMeta, sameWork, searchWords, thingWords} from './search.mjs';
import {workbook, WORKBOOK, zipPieces} from './zip.mjs';
import {CONTACT, MAKER, SITE, reportUrl} from '../site.mjs';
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
const TICKED = 'petroglyf.ticked'; // where the browser remembers the ticked drawings until it is closed
const scrolled = new Map(); // how far down each list was read, for those who go to another page and come back
const here = () => window.location.pathname + window.location.search;
const validFillRules = new Set(['nonzero', 'evenodd']);
const SORT_OPTIONS = new Set(['', 'countries', 'site', 'oldest', 'newest', 'collection', 'similar']);
const SCOPE_OPTIONS = new Set(['', 'coords', 'dated', 'nameless']);
const EXCLUDED_CLASSES = new Set([
  '',
  'unclassified_motif',
  'fragment_unreadable',
  'scene_composite',
  'non_motif_artifact'
]);
// A search for a deer also finds no drawing that is only called "four-legged animal", and some of those are deer.
const FOUR_LEGGED = new Set(['caprid', 'elk_moose', 'deer', 'bovid', 'canid', 'horse', 'feline_predator', 'reindeer', 'camel', 'antelope', 'bear', 'elephant', 'bison', 'giraffe', 'equid', 'boar']);
const today = () => new Date().toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'});
const regionNames = typeof Intl?.DisplayNames === 'function' ? new Intl.DisplayNames(['en'], {type: 'region'}) : null;
// More drawings than this are saved as a table only: packing them would take too long in a browser.
const MOST_FILES = 3000;

const pendingFiles = new Map();

async function fetchVectorFile(file, retry, signal) {
  const response = await fetch(base + file, {cache: retry ? 'reload' : 'default', signal});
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

// The two small files that are made when the site is built: see [file]/route.js.
const smallFiles = new Map();
function loadSmallFile(name) {
  if (!smallFiles.has(name)) {
    smallFiles.set(name, fetch('/vectors/' + name)
      .then(response => { if (!response.ok) throw new Error(name + ' unavailable'); return response.json(); })
      .catch(error => { smallFiles.delete(name); throw error; }));
  }
  return smallFiles.get(name);
}

// undefined while it is on its way, null when it could not be fetched.
function useSmallFile(name, wanted = true) {
  const [data, setData] = useState();
  useEffect(() => {
    if (!wanted) return undefined;
    let active = true;
    loadSmallFile(name).then(value => { if (active) setData(value); }, () => { if (active) setData(null); });
    return () => { active = false; };
  }, [name, wanted]);
  return data;
}

function formatCountry(code, {forSelect = false} = {}) {
  if (!code) return '';
  if (code === 'NO/SE') return 'Norway or Sweden';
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

const fileName = name => name.replace(/[^a-z0-9._-]+/gi, '-');

function saveFile(name, blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName(name);
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

// A picture to print: black on white, 2000 pixels on the longest side, with a narrow white edge.
function savePicture(name, markup) {
  const [, , width, height] = markup.match(/viewBox="([^"]+)"/)[1].split(/[\s,]+/).map(Number);
  const edge = 60, scale = (2000 - 2 * edge) / Math.max(width, height);
  const w = Math.round(width * scale), h = Math.round(height * scale);
  const url = URL.createObjectURL(new Blob([markup.replace('<svg ', `<svg width="${w}" height="${h}" `)], {type: 'image/svg+xml'}));
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => {
      const canvas = Object.assign(document.createElement('canvas'), {width: w + 2 * edge, height: h + 2 * edge});
      const pen = canvas.getContext('2d');
      pen.fillStyle = '#fff';
      pen.fillRect(0, 0, canvas.width, canvas.height);
      pen.drawImage(image, edge, edge, w, h);
      URL.revokeObjectURL(url);
      canvas.toBlob(blob => { if (blob) resolve(saveFile(name + '.png', blob)); else reject(new Error('No picture')); }, 'image/png');
    };
    image.onerror = () => { URL.revokeObjectURL(url); reject(new Error('No picture')); };
    image.src = url;
  });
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

const capital = text => text.charAt(0).toUpperCase() + text.slice(1);

// The plain name of a drawing, and nothing when it has none.
function plainName(meta) {
  const key = meta?.motifClass;
  return !key || key === 'unclassified_motif' ? '' : plainNames[key]?.name || humanizeToken(key);
}

function formatCoordinates(lat, lon) {
  if (typeof lat !== 'number' || !Number.isFinite(lat) || typeof lon !== 'number' || !Number.isFinite(lon)) return '';
  return `${lat.toFixed(2)}, ${lon.toFixed(2)}`; // about a kilometre: more decimals would promise an exact spot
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

// "Kyzyl-Kel (Okladnikov 1985, p. 55)" without the book, and "Hallind Tanum / Tanum 465:1" without the number in the register.
const withoutBook = place => place.trim()
  .replace(/\s*\((?:[^()]*\b(?:18\d\d|19\d\d|20\d\d|p\.\s*\d+|pp\.\s*\d+|pdf|fig\.|figs\.|pl\.|plate|tafel|tab\.|vol\.|part\s+[ivx]+)\b[^()]*)\)\s*$/gi, '') || place;
const once = place => place.replace(/^(.+) \/ (?=\1(?: |$))/, ''); // "Leitet 8:5c / Leitet 8:5c (Vingen Leitet 5)" says the same twice
const placeOnly = place => once(withoutBook(place)
  .replace(/^(.+)\s+\/\s*(?:[^/]+\b\d+:\d+|As?k?e?l?a?d?d?e?n?[ \d-]*|\S+ \d+|)\s*$/u, '$1')); // some names are cut off at 70 letters

// "Västra Götaland County (Bohuslän) — Tanum" names the larger area first.
const smallFirst = region => region.replace(/^([^(]+(?:\([^)]*\))?) — (.+)$/, '$2, $1');

function cleanPlaceName(raw) {
  if (!raw) return '';
  return placeOnly(String(raw)).replace(/\s*\([^()]{28,}\)\s*$/, '').trim() || String(raw).trim();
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
  const site = placeOf(cleanPlaceName(englishPlace(meta?.site)));
  const country = formatCountry(meta?.country);
  if (site && !/^plate\s+\d+$/i.test(site)) return site;
  if (site && country) return `${site}, ${country}`;
  const region = cleanPlaceName(englishRegion(meta?.region)).split(' — ')[0].trim();
  if (region) return region;
  const cleanedLabel = cleanFallbackLabel(englishCaption(rawLabel));
  if (cleanedLabel && !isGenericLabel(cleanedLabel)) return cleanedLabel;
  return site || capital(plainName(meta)) || country || id;
}

function formatCardSubtitle(meta, title) {
  const country = formatCountry(meta?.country);
  return capital([plainName(meta), title.includes(country) ? '' : country].filter(Boolean).join(', '));
}

// The archive pictures have a list of their own (pictures.json).
const isFromArchive = ([id, , group]) => group === 'figures' || id.startsWith('shfa-');

// A picture of the Swedish archive: who made it, when, and what it is.
function makingOf(pictures, number) {
  const {makers, kinds, pictures: made} = pictures?.shfa || {}, [maker, year, kind] = made?.[number] || [];
  const who = makers?.[maker], by = [who, year].filter(Boolean).join(', ');
  return {
    short: `${ARCHIVE_PICTURES.shfa} ${number}${by && ` (${by})`}`,
    made: kinds?.[kind] && [kinds[kind] + (who ? ' by ' + who : ''), year].filter(Boolean).join(', ')
  };
}

// Who or what gave a drawing its name, and the picture it was cut from, as far as that is recorded.
// The list of pictures is undefined while it is on its way.
function originOf([id, , group], metadata, pictures) {
  const collection = collections[group] || {}, isArchive = group === 'figures', meta = resolveMeta(metadata, id);
  const end = id.lastIndexOf('_');
  const entry = isArchive ? pictures?.pictures[id.slice(0, end)] : null;
  const origin = {
    named: NAMED[collection.named] ? collection.named : 'unknown',
    dated: collection.dated === 'name' && !plainName(meta) ? 'collection' : collection.dated, // no name, so nothing follows from it
    source: collection.source || englishCollection({key: group, label: group}).label,
    kind: collection.kind
  };
  if (isArchive) origin.named = entry ? entry[3].includes(Number(id.slice(end + 1))) ? 'model' : 'archive' : pictures === undefined ? '' : 'unknown';
  if (/, engraving \d+:\d+ \(/.test(meta?.locator)) origin.named = 'source'; // read again in the book, whose own word stands in the brackets
  if (!plainName(meta)) origin.named = '';
  // Pictures from the same archives that were added later have their number in the ID.
  const [, later, museum = '', code] = id.match(/^(shfa|unimus|wikimedia)(?:-([a-z]+))?-(\d+)-/) || [];
  if (later) {
    const number = (museum.toUpperCase() + ' ' + code).trim();
    return {
      ...origin,
      number,
      source: `picture ${number} in ${ARCHIVES[later]}`,
      short: `${ARCHIVE_PICTURES[later]} ${number}`,
      link: {shfa: 'https://shfa.dh.gu.se/image/', wikimedia: 'https://commons.wikimedia.org/?curid='}[later]?.concat(code),
      ...(later === 'shfa' && {picture: 'bw_tracing', ...makingOf(pictures, code)})
    };
  }
  if (!entry) return origin;
  const [archive, number, kind] = entry;
  const readable = !/^https?:|^[0-9a-f-]{36}$/.test(number); // some archives number their pictures with an address or a code
  return {
    ...origin,
    number: readable ? number : '',
    source: `${readable ? 'picture ' + number : 'a picture'} in ${ARCHIVES[pictures.archives[archive]]}`,
    short: `${ARCHIVE_PICTURES[pictures.archives[archive]]} ${decodeURIComponent(number.replace(/^http.*\/(item|html)\/|\?.*/g, ''))}`,
    link: pictures.links[pictures.archives[archive]] + number,
    // In the small archives nobody has looked whether the picture is a tracing, a plate from a book or a photo.
    picture: pictures.kinds[kind] !== 'bw_tracing' || /^(altarockart|shfa|unimus)$/.test(pictures.archives[archive]) ? pictures.kinds[kind] : undefined,
    ...(pictures.archives[archive] === 'shfa' && makingOf(pictures, number))
  };
}

// The page, plate or site number behind a drawing, without the archive picture, which is named already.
const placeInSource = meta => (meta?.locator || '').replace(/^(?:\w+ \((?:shfa_|unimus:)[^)]*\), |shfa_\d+$)/, '');

// Names of places in one line, and nothing twice: "Ledum, Ledum 2" is "Ledum 2", and "Gerum Tanum, Tanum" is "Gerum Tanum".
// The last name is the country, and always stays.
function placeOf(...names) {
  return names.filter(Boolean).join(', ').replace(/ — /g, ', ').split(', ').filter((name, i, all) => all.indexOf(name) === i
    && !all[i + 1]?.startsWith(name + ' ') && (i === all.length - 1 || !all.slice(0, i).some(other => other.endsWith(' ' + name)))).join(', ');
}

// A collection can hold several works. The drawing is from the one whose year its own entry names, or that it begins with,
// or that is on its place ("Gunn and others 2011, on the Kybra site"). "Hamersley Station" is not "Pitcairn Station", so such words do not count.
function workOf(source, locator, site) {
  const text = foldSearch(locator), works = source.includes('; all in ') ? [] : source.split('; ');
  const dated = works.filter(work => work.match(/\b\d{4}\b/g)?.some(year => new RegExp(`(^|\\D)${year}(?!\\d)`).test(text)));
  const named = (dated.length ? dated : works).filter(work => text.startsWith(foldSearch(work).split(' ').slice(0, dated.length ? 1 : 2).join(' ') + ' '));
  const there = works.filter(work => work.split(', on ')[1]?.match(/\p{Lu}\p{L}{4,}/gu)?.some(name => !/^(Station|Spring|Range|Island)$/.test(name) && foldSearch(site).includes(foldSearch(name))));
  return [dated, named, there].find(found => found.length === 1)?.[0] || source;
}

// "Devlet 1976, p. 26" says too little to find the book, so its title goes in front, and nothing stands there twice.
function citationOf(source, page, site) {
  const work = workOf(source, page, site), years = work.match(/\b\d{4}\b/g) || [];
  if (work.includes('; ') && /\s/.test(page) && /\b(1[5-9]|20)\d\d\b/.test(page)) return page; // one of several works, named on its own
  const plain = text => text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
  const title = plain(work.replace(/^.*?\d{4}, /, '')), at = plain(page).indexOf(title);
  const rest = (years.length !== 1 ? page : at >= 0 ? page.slice(at + title.length) : page.replace(new RegExp(`^[^\\d,;]*\\(?${years[0]}\\)?`), ''))
    .replace(/^[\s,;:.-]+/, '');
  return work + (rest && (rest[0] === '(' ? ' ' : ', ') + rest);
}

const addressOf = id => SITE + '/vectors/?inspect=' + encodeURIComponent(id);

function referenceOf([id], meta, {source, short, made}, version) {
  const place = placeOf(once(withoutBook(englishPlace(meta?.site))), formatCountry(meta?.country));
  const from = citationOf(source + (made ? ` (${made})` : ''), short ? '' : englishCaption(meta?.locator), meta?.site).replace(/\.$/, '')
    .replace(/\bmotif \d+$/, '$& in our own count');
  return `${MAKER} (${version.slice(-4)}). ${['Petroglyf', 'drawing ' + id, place, 'drawn from ' + from].filter(Boolean).join(', ')}. ${addressOf(id)} (version of ${version}, read ${today()}).`;
}

const fileOf = id => 'drawings/' + id + '.svg';

// The table that goes with saved drawings: the columns of data-columns.json with the same words as in the large table
// (database/scripts/open_files.py), then the picture in the archive.
// Without files beside it, svg_file is the place of the drawing in the ZIP file with the whole library.
function tableOf(records, metadata, pictures, withFiles) {
  const round = value => (typeof value === 'number' ? Number(value.toFixed(2)) : '');
  return records.map(record => {
    const [id, , group] = record, meta = resolveMeta(metadata, id) || {}, origin = originOf(record, metadata, pictures);
    const size = metadata.sizes_mm?.[id], dated = isValidDate(meta.dateFrom) || isValidDate(meta.dateTo);
    return {
      id,
      country_code: meta.country,
      country: formatCountry(meta.country),
      region: meta.region,
      place: meta.site,
      name: plainName(meta) || 'no name yet',
      class: meta.motifClass || 'unclassified_motif',
      name_basis: origin.named === 'model' ? 'AI model' : origin.named || 'none',
      family: (FAMILIES[meta.family] || FAMILIES.scene_or_unclassified).toLowerCase(),
      period: meta.period || 'Unknown',
      date_from: meta.dateFrom,
      date_to: meta.dateTo,
      date_basis: dated ? origin.dated : 'none',
      technique: (TECHNIQUES[meta.technique] || '').toLowerCase(),
      latitude: round(meta.lat),
      longitude: round(meta.lon),
      source: origin.short ? [origin.short, placeInSource(meta)].filter(Boolean).join(', ')
        : / /.test(meta.locator) ? meta.locator : [origin.source, meta.locator].filter(Boolean).join(': '),
      collection: collections[group]?.title || group,
      height_mm: size?.height,
      width_mm: size?.width,
      svg_file: withFiles ? fileOf(id) : group + '/' + id + '.svg',
      picture_number: origin.number,
      picture_link: origin.link
    };
  });
}

function sortVectorRecords(records, sort, metadata, similarityScores, reviewOf) {
  if (sort === 'collection' || records.length < 2) return records;
  if (!sort) {
    // What our review could recognise, then what nobody has looked at, then what it could not recognise.
    const shelves = [[], [], []];
    if (reviewOf) for (const row of records) shelves[[1, 0, 2, 1][reviewOf(row[0])]].push(row);
    return reviewOf ? shelves.flat() : records;
  }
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
  if (sort === 'countries') {
    // One from each country, then a second from each: the first page shows how many peoples drew the same thing.
    const turns = new Map();
    return sortVectorRecords(records, '', metadata, null, reviewOf).map(row => {
      const country = metadata.items[row[0]]?.[0], turn = turns.get(country) || 0;
      turns.set(country, turn + 1);
      return [turn, row];
    }).sort((a, b) => a[0] - b[0]).map(([, row]) => row);
  }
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
    : 'No drawings';

  return <div className="catalogue-pagination" role="group" aria-label="Pages">
    <button type="button" disabled={page === 0} onClick={e => goTo(page - 1, e.currentTarget)} aria-label="Previous page">Previous</button>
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
    <button type="button" disabled={page >= pageCount - 1} onClick={e => goTo(page + 1, e.currentTarget)} aria-label="Next page">Next</button>
  </div>;
}

export default function Vectors({summary, version}) {
  const {data: loadedIndex, error: indexError, retry: retryIndex} = useVectorFile('index.json', summary.total);
  const {data: loadedMetadata, error: metaError, retry: retryMetadata} = useVectorFile('metadata.json.gz', summary.total);
  const index = useMemo(() => loadedIndex || {...summary, records: [], chunks: []}, [loadedIndex, summary]);
  const metadata = loadedIndex ? loadedMetadata : null;
  const metaStatus = metadata ? 'ready' : metaError ? 'error' : 'loading';
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState('');
  const [ukSite, setUkSite] = useState('');
  const [at, setAt] = useState(''); // a point on the map, "61.8457,5.3361"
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
  const [done, setDone] = useState(''); // the button that has just saved or copied something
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
  const [chosen, setChosen] = useState(() => new Set()); // the drawings that are ticked
  const [saving, setSaving] = useState(null); // {name, done, total}, and then {saved} or {failed}
  useEffect(() => { try { const ids = JSON.parse(sessionStorage.getItem(TICKED)); if (ids?.length) setChosen(new Set(ids)); } catch {} }, []);
  useEffect(() => { try { sessionStorage.setItem(TICKED, JSON.stringify([...chosen])); } catch {} }, [chosen]);

  const padRef = useRef(NaN); // the mark of the pad's step in the history
  const cache = useRef({});
  const doneTimer = useRef(null);
  const lastTriggerRef = useRef(null);
  const behindRef = useRef(''); // the address of the list behind the window
  const closeBtnRef = useRef(null);
  const modalRef = useRef(null);
  const menuRef = useRef(null);
  const savingRef = useRef(null);

  const review = useSmallFile('review.json');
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
  // One ZIP file for every part that was added later. Parts of one work have one title, so they get a number.
  const supplements = useMemo(() => {
    const parts = new Map();
    const list = groups.filter(item => item.archive).map(item => {
      const title = collections[item.key]?.title || item.label;
      parts.set(title, (parts.get(title) || 0) + 1);
      return {...item, title, part: parts.get(title)};
    });
    for (const item of list) if (parts.get(item.title) > 1) item.title += ', part ' + item.part;
    return list.sort((a, b) => collator.compare(a.title, b.title));
  }, [groups]);
  const supplementTotal = useMemo(() => supplements.reduce((sum, item) => sum + item.count, 0), [supplements]);
  const reviewOf = useMemo(() => {
    if (review?.total !== index.records.length) return null;
    const bits = Uint8Array.from(atob(review.bits), letter => letter.charCodeAt(0));
    return id => { const i = recordIndexMap.get(id); return bits[i >> 2] >> (i % 4 * 2) & 3; };
  }, [review, index.records, recordIndexMap]);
  // Parts of one work are one choice, under the key of the part that was chosen or else of its first part.
  const works = useMemo(() => {
    const list = [];
    for (const item of groups) {
      const work = list.find(other => sameWork(other.key, item.key));
      if (work) { work.count += item.count; work.keys.push(item.key); if (item.key === group) work.key = group; }
      else list.push({key: item.key, keys: [item.key], count: item.count, title: collections[item.key]?.title || item.label});
    }
    return list.sort((a, b) => collator.compare(a.title, b.title));
  }, [groups, group]);

  const search = useDeferredValue(foldSearch(query)); // typing goes before counting
  const activePoint = useMemo(() => {
    const point = at.split(',').map(Number);
    return at && point.length === 2 && point.every(Number.isFinite) ? point : null;
  }, [at]);
  const searchIndex = preparedSearch?.metadata === metadata ? preparedSearch.terms : null;
  const needsSearch = Boolean(loadedIndex && (search || activePoint) && !searchIndex && metaStatus !== 'loading');
  const archivePictures = useSmallFile('pictures.json', Boolean(search || activePoint)); // the search knows their numbers
  useEffect(() => {
    if (!needsSearch || archivePictures === undefined) return;
    const controller = new AbortController();
    prepareSearch(index.records, metadata, controller.signal, archivePictures).then(terms => {
      if (!controller.signal.aborted) setPreparedSearch({metadata, terms});
    });
    return () => controller.abort();
  }, [needsSearch, index.records, metadata, archivePictures]);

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
    datedCount,
    namelessCount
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
        datedCount: 0,
        namelessCount: 0
      };
    }
    const cCounts = new Map();
    const fCounts = new Map();
    const tCounts = new Map();
    const clCounts = new Map();
    let cCoords = 0;
    let cDated = 0;
    let cNameless = 0;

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
      if (!cl || cl === 'unclassified_motif') cNameless++;
      if (typeof row[9] === 'number' && Number.isFinite(row[9]) && typeof row[10] === 'number' && Number.isFinite(row[10])) {
        cCoords++;
      }
      if (isValidDate(row[7]) || isValidDate(row[8])) {
        cDated++;
      }
    }
    const byCountDesc = (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]);
    const cOpts = [...cCounts.entries()].sort((a, b) => collator.compare(formatCountry(a[0], {forSelect: true}), formatCountry(b[0], {forSelect: true})));
    const fOpts = [...fCounts.entries()].sort(byCountDesc);
    const tOpts = [...tCounts.entries()].sort(byCountDesc);
    // Two classes of the same plain name are one choice, under the key of the larger one.
    const names = new Map();
    for (const [key, count] of [...clCounts.entries()].sort(byCountDesc)) {
      const name = capital(plainNames[key]?.many || humanizeToken(key));
      if (names.has(name)) { names.get(name).count += count; names.get(name).keys.push(key); }
      else names.set(name, {key, keys: [key], name, count});
    }
    const clOpts = [...names.values()].sort((a, b) => collator.compare(a.name, b.name));
    return {
      countryOptions: cOpts,
      familyOptions: fOpts,
      techOptions: tOpts,
      classOptions: clOpts,
      countrySet: new Set(cOpts.map(([k]) => k)),
      familySet: new Set(fOpts.map(([k]) => k)),
      techSet: new Set(tOpts.map(([k]) => k)),
      classSet: new Set(clCounts.keys()),
      coordsCount: cCoords,
      datedCount: cDated,
      namelessCount: cNameless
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
      const rawClass = params.get('class') ?? '', hasNoName = rawClass === 'unclassified_motif';
      const nextClass = hasNoName ? '' : rawClass;
      const rawScope = params.get('scope') ?? (hasNoName ? 'nameless' : '');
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
      setAt(params.get('at') ?? '');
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
      behindRef.current = '';
    };
    applyFromUrl();
    const onStep = () => { applyFromUrl(); setSketchOpen(window.history.state?.pad === padRef.current); };
    window.addEventListener('popstate', onStep);
    return () => window.removeEventListener('popstate', onStep);
  }, [groupSet]);

  useEffect(() => {
    if (!loadedIndex || !urlReady) return;
    const warnings = [];
    if (ukSite && !ukDrawings.has(ukSite)) {
      warnings.push('This UK site has no linked drawings. The site filter was removed.');
      setUkSite('');
    }
    if (similarId && !recordMap.has(similarId)) {
      warnings.push(`There is no drawing "${similarId}" to compare with.`);
      setSimilarId('');
      setSort(prev => prev === 'similar' ? '' : prev);
    }
    if (inspectedId && !recordMap.has(inspectedId)) {
      warnings.push(`There is no drawing "${inspectedId}" in the library.`);
      setInspectedId(null);
      setViewTogether(false);
    }
    if (warnings.length) setNotice(warnings.join(' '));
  }, [loadedIndex, urlReady, similarId, inspectedId, ukSite, recordMap]);

  const activeUkSite = ukDrawings.has(ukSite) ? ukSite : '';
  const ukSiteLabel = useMemo(() => {
    if (!activeUkSite || !metadata) return '';
    const places = ukDrawings.get(activeUkSite).map(id => englishPlace(resolveMeta(metadata, id)?.site));
    return [...new Set(places.filter(Boolean))].join(', ');
  }, [activeUkSite, metadata]);
  // The links on the map ask for one point. Most places have more than one, so the library says how many it has by that name.
  const pointPlace = useMemo(() => {
    if (!activePoint || !metadata) return null;
    const here = filterVectorRecords(index.records, {at: activePoint, metadata}), sites = new Map();
    for (const [id] of here) sites.set(metadata.items[id][2], (sites.get(metadata.items[id][2]) || 0) + 1);
    const [most, times] = [...sites].sort((a, b) => b[1] - a[1])[0] || [];
    const meta = resolveMeta(metadata, here.find(([id]) => metadata.items[id][2] === most)?.[0]);
    // Many valleys in one point, as at Murujuga: then it is the area that has a name.
    const site = times * 2 > here.length ? placeOnly(englishPlace(meta?.site)) : '', region = smallFirst(englishRegion(meta?.region));
    const word = (site || region).split(/,| \/ | \(/)[0].replace(/ \d+(:\d+)?\w?$/, '').trim();
    return {
      count: here.length, name: placeOf(site, region, formatCountry(meta?.country)), word,
      all: word && searchIndex ? filterVectorRecords(index.records, {search: foldSearch(word), metadata, searchIndex}).length : 0
    };
  }, [activePoint, metadata, index.records, searchIndex]);
  const activeCountry = metadata && !countrySet.has(country) ? '' : country;
  const activeFamily = metadata && !familySet.has(family) ? '' : family;
  const activeTech = metadata && !techSet.has(tech) ? '' : tech;
  const activeClass = metadata && !classSet.has(motifClass) ? '' : motifClass;
  const activeScope = SCOPE_OPTIONS.has(scope) ? scope : '';
  const activeSimilar = similarId && recordMap.has(similarId) ? similarId : '';
  const activeSort = SORT_OPTIONS.has(sort) ? (sort === 'similar' && !activeSimilar ? '' : sort) : '';
  const needsMetadata = Boolean(
    activePoint || activeCountry || activeFamily || activeTech || activeClass || activeScope || (activeSort && activeSort !== 'similar')
  );
  const blocked = indexError || (metaError && needsMetadata);
  const loading = !urlReady || !loadedIndex || metaStatus === 'loading' || review === undefined || (search && !searchIndex)
    || (activeSort === 'similar' && similarityStatus !== 'ready' && similarityStatus !== 'error');
  const waiting = blocked || loading;

  useEffect(() => {
    if (waiting) return undefined;
    // Counted from the first row, because the lines above it come one by one.
    const list = document.querySelector('.catalogue'), rows = () => document.querySelector('.vector-grid')?.offsetTop || 0;
    if (scrolled.has(here())) list.scrollTop = rows() + scrolled.get(here());
    const keep = () => scrolled.set(here(), list.scrollTop - rows());
    list.addEventListener('scroll', keep, {passive: true});
    return () => list.removeEventListener('scroll', keep);
  }, [waiting]);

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

  const filters = useMemo(() => ({
    group,
    ids: activeUkSite ? new Set(ukDrawings.get(activeUkSite)) : null,
    at: metadata ? activePoint : null,
    country: metadata ? activeCountry : '',
    family: metadata ? activeFamily : '',
    tech: metadata ? activeTech : '',
    motifClass: metadata ? activeClass : '',
    scope: metadata ? activeScope : '',
    metadata,
    searchIndex
  }), [group, activeUkSite, activePoint, activeCountry, activeFamily, activeTech, activeClass, activeScope, metadata, searchIndex]);
  const filtered = useMemo(() => filterVectorRecords(index.records, {...filters, search}), [index.records, filters, search]);

  const hasSelection = Boolean(group || activeUkSite || activePoint || activeCountry || activeFamily || activeTech || activeClass || activeScope || search);
  // The numbers in the menus follow the search. They are counted when the typing rests.
  const [choices, setChoices] = useState(null);
  // Who looks for a ship finds only drawings with a name: how many more fit the rest of the search, and have none?
  const [nameless, setNameless] = useState(null);
  const [originsOpen, setOriginsOpen] = useState(false);
  useEffect(() => {
    if (!hasSelection) setChoices(null);
    if (!hasSelection || !metadata || waiting) return undefined;
    const timer = setTimeout(() => {
      setChoices(countChoices(index.records, {...filters, search}, filtered));
      const things = searchIndex ? thingWords(searchIndex, search) : [];
      if (!things.length && !filters.motifClass && (!filters.family || filters.family === 'scene_or_unclassified')) return;
      const rest = query.trim().split(/\s+/).filter(word => !things.includes(searchWords(foldSearch(word))[0])).join(' ');
      const others = {...filters, motifClass: '', family: '', scope: 'nameless', search: foldSearch(rest)};
      const [named] = filters.motifClass ? [] : filterVectorRecords(index.records, {metadata, searchIndex, search: things.join(' ')});
      const animal = FOUR_LEGGED.has(filters.motifClass || named && metadata.classes[metadata.items[named[0]][4]]);
      const count = other => filterVectorRecords(index.records, {...others, ...other}).length;
      setNameless({found: filtered, rest, count: count(), animals: animal ? count({scope: filters.scope, motifClass: 'quadruped_other'}) : 0});
    }, 400);
    return () => clearTimeout(timer);
  }, [hasSelection, metadata, waiting, index.records, filters, search, searchIndex, query, filtered]);
  const allowedIndices = useMemo(() => {
    if (!sketchOpen || !hasSelection) return null;
    const out = new Int32Array(filtered.length);
    for (let i = 0; i < filtered.length; i++) {
      out[i] = recordIndexMap.get(filtered[i][0]) ?? -1;
    }
    return out;
  }, [sketchOpen, filtered, hasSelection, recordIndexMap]);

  const sorted = useMemo(
    () => sortVectorRecords(filtered, activeSort, metadata, similarityScores, reviewOf),
    [filtered, activeSort, metadata, similarityScores, reviewOf]
  );
  // When nothing has all the words: how much each word finds alone. A word that finds nothing is tried with its ending off: "Ausevik" for "Ausevika".
  const wordCounts = useMemo(() => {
    const words = filtered.length || !searchIndex ? [] : searchWords(search);
    const count = word => filterVectorRecords(index.records, {...filters, search: word}).length;
    const shorter = word => [1, 2, 3].map(n => word.slice(0, -n)).find(part => part.length > 3 && count(part)) || word;
    const tried = words.map(word => count(word) ? word : shorter(word));
    return words.length < 2 && tried[0] === words[0] ? [] : tried.map(word => [word, count(word)]);
  }, [filtered, searchIndex, search, index.records, filters]);

  // Where the drawings of a search come from, counted when somebody asks for it.
  const origins = useMemo(() => {
    if (!originsOpen || !metadata) return null;
    const sites = new Map(), places = new Map(), titles = new Map(works.flatMap(work => work.keys.map(key => [key, work]))), counts = new Map();
    for (const [id, , key] of filtered) {
      const row = metadata.items[id] || [], site = [row[2], row[0], metadata.sites[row[2]] ? '' : row[1]].join('|');
      if (!sites.has(site)) sites.set(site, [id, 0]);
      sites.get(site)[1]++;
      const work = titles.get(key);
      if (work) counts.set(work, (counts.get(work) || 0) + 1);
    }
    for (const [id, count] of sites.values()) {
      const meta = resolveMeta(metadata, id), site = placeOnly(englishPlace(meta?.site));
      const name = placeOf(site || smallFirst(englishRegion(meta?.region)), formatCountry(meta?.country)) || 'Place not known';
      places.set(name, (places.get(name) || 0) + count);
    }
    const most = map => [...map].sort((a, b) => b[1] - a[1]);
    return {places: most(places), works: most(counts)};
  }, [originsOpen, metadata, filtered, works]);

  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = waiting ? page : clampPage(page, pageCount);

  useEffect(() => {
    if (waiting) return;
    const params = new URLSearchParams(window.location.search);
    for (const key of ['q', 'group', 'ukSite', 'at', 'country', 'family', 'tech', 'class', 'scope', 'sort', 'similar', 'inspect', 'layout', 'page']) {
      params.delete(key);
    }
    if (query) params.set('q', query);
    if (group) params.set('group', group);
    if (activeUkSite) params.set('ukSite', activeUkSite);
    if (activePoint) params.set('at', at);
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
  }, [waiting, query, group, activeUkSite, activePoint, at, activeCountry, activeFamily, activeTech, activeClass, activeScope, activeSort, activeSimilar, inspectedId, safePage, recordMap, viewTogether, layouts]);

  const visible = waiting ? [] : sorted.slice(safePage * pageSize, (safePage + 1) * pageSize);
  const inspectedRecord = inspectedId && metaStatus !== 'loading' ? recordMap.get(inspectedId) || null : null;
  const isInspectorOpen = Boolean(inspectedRecord);
  const pictures = useSmallFile('pictures.json', Boolean(inspectedRecord) && isFromArchive(inspectedRecord));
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
    clearTimeout(doneTimer.current);
    savingRef.current?.abort();
  }, []);

  // The Download menu closes with Escape and with a click beside it.
  useEffect(() => {
    const close = event => {
      const menu = menuRef.current, key = event.type === 'keydown';
      if (!menu?.open || (key ? event.key !== 'Escape' : menu.contains(event.target))) return;
      menu.open = false;
      if (key) menu.firstElementChild.focus();
    };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('pointerdown', close);
      document.removeEventListener('keydown', close);
    };
  }, []);

  const closeInspector = useCallback(() => {
    setInspectedId(null);
    setViewTogether(false);
    setPivotHistory([]);
    setNeighborRecords([]);
    // Take the step back that opening made, unless the list behind has changed since.
    const list = new URL(window.location.href);
    list.searchParams.delete('inspect');
    list.searchParams.delete('layout');
    if (behindRef.current === list.href) window.history.back();
    behindRef.current = '';
  }, []);

  const openInspector = useCallback((id, triggerEl) => {
    // A step in the browser's history, so that Back closes the window and does not leave the page.
    behindRef.current = window.location.href;
    window.history.pushState(null, '', window.location.href);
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

  // Every drawing is shown from the top, and the focus stays inside when the button that was pressed has gone.
  useEffect(() => {
    if (!isInspectorOpen) return;
    modalRef.current.scrollTop = 0;
    if (!modalRef.current.contains(document.activeElement)) closeBtnRef.current?.focus();
  }, [isInspectorOpen, inspectedId]);

  useEffect(() => {
    if (!isInspectorOpen) return undefined;
    return () => {
      const trigger = lastTriggerRef.current;
      lastTriggerRef.current = null;
      // The first drawing, when the one that was opened is no longer in the list.
      requestAnimationFrame(() => (trigger?.isConnected ? trigger : document.querySelector('.vector-card-btn'))?.focus({preventScroll: true}));
    };
  }, [isInspectorOpen]);

  useEffect(() => {
    if (!isInspectorOpen) return undefined;
    const onKeyDown = event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeInspector();
        return;
      }
      if (event.key === 'Tab') {
        const stops = [...modalRef.current.querySelectorAll('button:not(:disabled), a[href], input, select, summary')].filter(stop => stop.offsetParent);
        const edge = event.shiftKey ? stops[0] : stops.at(-1);
        if (document.activeElement === edge || !modalRef.current.contains(document.activeElement)) {
          event.preventDefault();
          (event.shiftKey ? stops.at(-1) : stops[0]).focus();
        }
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

  // The pad is a step in the browser's history too: Back closes it, and Back from a drawing that was found there opens it again.
  const openSketchMatcher = useCallback(() => {
    padRef.current = Date.now();
    window.history.pushState({pad: padRef.current}, '', window.location.href);
    setSketchOpen(true);
  }, []);
  const closeSketchMatcher = useCallback(() => {
    setSketchOpen(false);
    setSketchRecords([]);
    window.history.back();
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
    setAt('');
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

  const finish = key => {
    setDone(key);
    clearTimeout(doneTimer.current);
    doneTimer.current = setTimeout(() => setDone(''), 2400);
  };
  const handleCopy = async (key, text) => {
    if (await copyText(text)) finish(key);
  };

  const choose = useCallback(id => {
    setChosen(prev => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }, []);

  // One ZIP file with an SVG file for each drawing and a table of them all. Above the limit only the table.
  const saveDrawings = async (records, title) => {
    savingRef.current?.abort();
    const {signal} = savingRef.current = new AbortController();
    const total = records.length, asFiles = total <= MOST_FILES, name = fileName(title);
    setSaving({done: 0, total});
    try {
      const table = workbook(tableOf(records, metadata, records.some(isFromArchive) ? await loadSmallFile('pictures.json') : null, asFiles));
      if (asFiles) {
        const files = [[name + '.xlsx', table]], parts = new Map();
        records.forEach((record, i) => parts.set(record[3], [...parts.get(record[3]) || [], [record[0], i + 1]]));
        const queue = [...parts];
        let count = 0;
        const fetchParts = async () => {
          for (let part = queue.shift(); part; part = queue.shift()) {
            const [chunk, rows] = part, {file} = index.chunks[chunk];
            const drawings = cache.current[chunk] || await fetchVectorFile(file, false, signal).catch(error => {
              if (signal.aborted) throw error;
              return fetchVectorFile(file, true, signal);
            });
            for (const [id, place] of rows) files[place] = [fileOf(id), buildSvgMarkup(drawings[id])];
            count += rows.length;
            if (!signal.aborted) setSaving({done: count, total});
          }
        };
        await Promise.all(Array.from({length: 6}, fetchParts));
        if (signal.aborted) return;
        saveFile(name + '.zip', new Blob(zipPieces(files), {type: 'application/zip'}));
      } else {
        if (signal.aborted) return;
        saveFile(name + '.xlsx', new Blob([table], {type: WORKBOOK}));
      }
      setSaving({total, saved: name + (asFiles ? '.zip' : '.xlsx')});
    } catch {
      if (!signal.aborted) setSaving({total, failed: true});
    }
  };
  const stopSaving = () => {
    savingRef.current?.abort();
    setSaving(null);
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
  const inspectedName = plainName(inspectedMeta);
  const origin = inspectedRecord ? originOf(inspectedRecord, metadata, pictures) : {};
  const inspectedPlace = placeOf(placeOnly(englishPlace(inspectedMeta?.site)), smallFirst(englishRegion(inspectedMeta?.region)), formatCountry(inspectedMeta?.country));
  const inspectedDate = formatDateRange(inspectedMeta?.dateFrom, inspectedMeta?.dateTo).replace('–', ' to ').replace(/\b(\d),(\d{3})\b/g, '$1$2');
  // The years stand beside it, so those in the name of the period are left out.
  const inspectedPeriod = /^(Unknown|Mixed)?$/.test(inspectedMeta?.period || '') ? '' : inspectedMeta.period
    .replace(inspectedDate ? /(?: \((?:c\. )?\d[^()]*\)|,[^,()]*\b(?:BCE|CE)(?=\)))$|,[^,()]*\b(?:BCE|CE)(?=\)$)/ : '', '').replace(/ – /g, ' to ');
  const inspectedCoords = formatCoordinates(inspectedMeta?.lat, inspectedMeta?.lon);
  const reportedSize = metadata?.sizes_mm?.[inspectedId];
  const inspectedUkSite = ukSiteOf.get(inspectedId);
  const isArchiveDrawing = inspectedRecord?.[2] === 'figures';
  const isNameChosen = Boolean(activeClass) && plainNames[activeClass]?.name === inspectedName;
  const reference = inspectedRecord ? referenceOf(inspectedRecord, inspectedMeta, origin, version) : '';
  const inspectedDetails = inspectedRecord ? [
    ['ID', inspectedRecord[0]],
    ['Caption', englishCaption(inspectedRecord[1])],
    ['Name in the files', inspectedMeta?.motifClass],
    ['Collection', <>{supplements.find(item => item.key === inspectedGroup?.key)?.title || collections[inspectedRecord[2]]?.title || inspectedGroup?.label}{inspectedGroup?.archive && <>, <a href={inspectedGroup.archive.url} download>all of it as a ZIP file</a></>}</>],
    ['Outline', inspectedData && `${formatViewBoxDims(inspectedData[0])} units, ${countSubPaths(inspectedData[1])} closed ${countSubPaths(inspectedData[1]) === 1 ? 'line' : 'lines'}`],
    ['Reference', reference]
  ].filter(([, value]) => Boolean(value)) : [];

  const saveShown = async kind => {
    const [name, markup] = showLayout
      ? ['picture-' + layout.id, layoutMarkup(layout, getGeometry, buildSvgMarkup)]
      : [inspectedId, buildSvgMarkup(inspectedData)];
    if (kind === 'svg') saveFile(name + '.svg', new Blob([markup], {type: 'image/svg+xml'}));
    else await savePicture(name, markup);
    finish(kind);
  };

  const similarRecord = activeSimilar ? recordMap.get(activeSimilar) || null : null;
  const similarMeta = similarRecord ? resolveMeta(metadata, similarRecord[0]) : null;
  const similarTitle = similarRecord
    ? formatCardTitle(similarRecord[0], similarRecord[1], similarMeta, similarRecord[2])
    : activeSimilar;

  const activeFilterCount = [group, activeUkSite, activePoint, activeCountry, activeFamily, activeClass, activeTech, activeScope, activeSort].filter(Boolean).length;

  // A choice that finds nothing with this search is not offered (Safari shows it in grey).
  const choice = (menu, key, text, total, chosen, keys = [key]) => {
    const count = choices ? keys.reduce((sum, k) => sum + (choices[menu][k] || 0), 0) : total;
    return <option key={key} value={key} hidden={!count && key !== chosen} disabled={!count && key !== chosen}>{`${text} (${format.format(count)})`}</option>;
  };
  const chosenClass = classOptions.find(({keys}) => keys.includes(activeClass))?.key || '';
  const optionWord = word => metadata ? word : metaStatus === 'error' ? 'Unavailable' : 'Loading';
  const drawingsWord = n => `${format.format(n)} ${n === 1 ? 'drawing' : 'drawings'}`;
  const others = nameless?.found === filtered && [
    [nameless.animals, 'named only “four-legged animal”', 'quadruped_other', activeScope],
    [nameless.count, 'without a name', '', 'nameless']
  ].filter(([count]) => count > 0);
  const namelessLine = others && others.length > 0 && <div className="vector-others">
    <p>A search by name misses these. Some may be what you look for.</p>
    {others.map(([count, words, name, wanted]) => <button key={words} type="button" onClick={() => {
      setQuery(nameless.rest);
      setMotifClass(name);
      setFamily('');
      setScope(wanted);
      setPage(0);
    }}>{`${drawingsWord(count)}${nameless.rest && ` for “${nameless.rest}”`} ${words}`}</button>)}
  </div>;
  // Most of what was found is from Australia: then the same words stand here as beside each drawing, before the pictures.
  const australian = activeCountry ? activeCountry === 'AU' : choices?.country?.AU * 2 > filtered.length;
  const DONE = {svg: 'SVG file saved', png: 'Picture saved', reference: 'Reference copied', code: 'SVG code copied', id: 'ID copied'};
  // What a screen reader says, and the bar at the foot with what is ticked and what is being saved. Both stand inside the window while it is open.
  const said = <span className="catalogue-sr-only" role="status" aria-live="polite">
    {DONE[done] || (saving?.saved ? `Saved ${saving.saved}` : saving?.failed ? 'The drawings could not be fetched' : saving ? `Fetching ${drawingsWord(saving.total)}` : '')}
  </span>;
  const isSaving = saving?.done >= 0;
  const saveBar = (chosen.size > 0 || saving) && <div className="vector-savebar" role="group" aria-label="Drawings to save">
    {isSaving ? <>
      <label><span>{`Fetching ${format.format(saving.done)} of ${drawingsWord(saving.total)}`}</span><progress max={saving.total} value={saving.done}/></label>
      <button type="button" onClick={stopSaving}>Stop</button>
    </> : <>
      <p>{saving?.saved ? `Saved ${saving.saved.endsWith('.xlsx') ? 'a table of ' : ''}${drawingsWord(saving.total)} as ${saving.saved}. Look among your downloads.`
        : saving?.failed ? 'The drawings could not be fetched. Check the connection and try again.' : `${drawingsWord(chosen.size)} ticked`}{saving?.saved && <> <Link href="/for/data/#columns" prefetch={false}>What the columns mean</Link></>}</p>
      {saving ? <button type="button" onClick={() => setSaving(null)}>Close</button> : <>
        <button type="button" onClick={() => setChosen(new Set())}>Untick all</button>
        <button type="button" className="vector-save-main" onClick={() => saveDrawings(index.records.filter(([id]) => chosen.has(id)), `petroglyf-${chosen.size}-drawings`)}>
          {`Save ${drawingsWord(chosen.size)}`}
        </button>
      </>}
    </>}
  </div>;
  return <>
    <div className="vector-topbar">
      <div className="vector-heading">
        <h1>Drawings</h1>
        <span className="vector-count">{`${format.format(index.total)} drawings`}</span>
      </div>
      <div className="vector-topbar-actions">
        <details className="vector-archives" ref={menuRef}>
          <summary>Download</summary>
          <div className="vector-archives-body">
            <p className="vector-archives-lead">Files everybody can open</p>
            <ul className="vector-files">
              <li><a href="/data/petroglyf.xlsx" download>Excel workbook</a>: all drawings and all Nordic places</li>
              <li><a href="/data/petroglyf-drawings.csv" download>Table of all drawings</a> (CSV)</li>
              <li><a href="/data/petroglyf-drawing-places.geojson" download>Places of the drawings</a>, a map layer for QGIS</li>
              <li><a href="/data/petroglyf-nordic-places.geojson" download>Nordic places with rock art</a>, a map layer for QGIS</li>
              <li><a href={base + 'tracings.zip'} download>{`All ${format.format(index.total)} drawings`}</a> as SVG files (ZIP)</li>
              <li><Link href="/for/data/#columns" prefetch={false}>What the columns mean</Link></li>
            </ul>
            <p className="vector-archives-lead">For people who program, or want to check</p>
            <ul className="vector-files">
              <li><a href={base + 'metadata.json.gz'} download="petroglyf-vector-metadata.json.gz">Name, place, date and technique of each drawing</a> (JSON.GZ)</li>
              <li><a href={base + 'placements.csv'} download>Where each drawing stood in its picture</a>, in pixels (CSV)</li>
              <li><a href={base + 'tracings.zip.sha256'} download>Checksum of the ZIP file with all drawings</a> (SHA-256)</li>
              <li><a href={archiveHref} target={isExternalArchive ? '_blank' : undefined}
                rel={isExternalArchive ? 'noreferrer' : undefined} download={!isExternalArchive || undefined}>Older version, 5 December 2026</a>{` (ZIP, ${format.format(coreCount)} drawings, ${format.format(coreCount - (index.total - supplementTotal))} of them since taken out)`}</li>
            </ul>
            <details className="vector-more">
              <summary>{`The parts added since then: ${format.format(supplementTotal)} drawings in ${format.format(supplements.length)} ZIP files`}</summary>
              <ul className="vector-archive-list">
                {supplements.map(item => <li key={item.key}>
                  <a href={item.archive.url} download>{item.title}</a>
                  <span>{format.format(item.count)}</span>
                </li>)}
              </ul>
            </details>
          </div>
        </details>
        <button type="button" className="vector-sketch-launch" disabled={waiting} onClick={openSketchMatcher}>
          Draw and find
        </button>
      </div>
    </div>
    <div className="catalogue-controls">
      <label htmlFor="vector-search" className="vector-search-field"><span className="catalogue-sr-only">Search by place, name or number</span>
        <input id="vector-search" type="search" value={query} placeholder="Try Tanum ship or Hodar dog" onChange={event => { setQuery(event.target.value); setPage(0); }}/>
      </label>
      <button type="button" className="vector-filters-toggle" aria-expanded={filtersOpen} onClick={() => setFiltersOpen(v => !v)}>
        {activeFilterCount ? `Filters (${activeFilterCount})` : 'Filters'}
      </button>
      {hasFilters && <button type="button" className="catalogue-clear" onClick={clearFilters}>Clear</button>}
      <div className="vector-filter-drawer" data-open={filtersOpen ? 'true' : 'false'}>
        <label htmlFor="vector-family"><span className="catalogue-sr-only">Kind</span>
          <select id="vector-family" value={activeFamily} disabled={!metadata}
            onChange={event => { setFamily(event.target.value); setPage(0); }}>
            <option value="">{optionWord('All kinds')}</option>
            {familyOptions.map(([fam, count]) => choice('family', fam, FAMILIES[fam] || humanizeToken(fam), count, activeFamily))}
          </select>
        </label>
        <label htmlFor="vector-class"><span className="catalogue-sr-only">Name</span>
          <select id="vector-class" value={chosenClass} disabled={!metadata}
            onChange={event => { setMotifClass(event.target.value); setPage(0); }}>
            <option value="">{optionWord('All names')}</option>
            {classOptions.map(({key, name, count, keys}) => choice('motifClass', key, name, count, chosenClass, keys))}
          </select>
        </label>
        <label htmlFor="vector-country"><span className="catalogue-sr-only">Country</span>
          <select id="vector-country" value={activeCountry} disabled={!metadata}
            onChange={event => { setCountry(event.target.value); setPage(0); }}>
            <option value="">{optionWord('All countries')}</option>
            {countryOptions.map(([code, count]) => choice('country', code, formatCountry(code, {forSelect: true}), count, activeCountry))}
          </select>
        </label>
        <label htmlFor="vector-group"><span className="catalogue-sr-only">Collection</span>
          <select id="vector-group" value={group} onChange={event => { setGroup(event.target.value); setPage(0); }}>
            <option value="">All collections</option>
            {works.map(({key, title, count, keys}) => choice('group', key, title, count, group, keys))}
          </select>
        </label>
        <label htmlFor="vector-tech"><span className="catalogue-sr-only">Technique</span>
          <select id="vector-tech" value={activeTech} disabled={!metadata}
            onChange={event => { setTech(event.target.value); setPage(0); }}>
            <option value="">{optionWord('All techniques')}</option>
            {techOptions.map(([t, count]) => choice('tech', t, TECHNIQUES[t] || humanizeToken(t), count, activeTech))}
          </select>
        </label>
        <label htmlFor="vector-scope"><span className="catalogue-sr-only">With a point or a date</span>
          <select id="vector-scope" value={activeScope} disabled={!metadata}
            onChange={event => { setScope(event.target.value); setPage(0); }}>
            <option value="">{optionWord('All drawings')}</option>
            {choice('scope', 'coords', 'With a point on the map', coordsCount, activeScope)}
            {choice('scope', 'dated', 'With a date', datedCount, activeScope)}
            {choice('scope', 'nameless', 'Without a name', namelessCount, activeScope)}
          </select>
        </label>
        <label htmlFor="vector-sort"><span className="catalogue-sr-only">Order</span>
          <select id="vector-sort" value={activeSort} onChange={event => { setSort(event.target.value); setPage(0); }}>
            <option value="">Clearest first</option>
            {activeSimilar && <option value="similar">Most alike first</option>}
            <option value="countries" disabled={!metadata}>Countries in turn</option>
            <option value="site" disabled={!metadata}>Places from A to Z</option>
            <option value="oldest" disabled={!metadata}>Oldest first</option>
            <option value="newest" disabled={!metadata}>Newest first</option>
            <option value="collection">Collection by collection</option>
          </select>
        </label>
      </div>
    </div>
    {activeUkSite && <div className="vector-site-filter" role="group" aria-label="UK site filter">
      <div>
        <strong>{ukSiteLabel || 'UK site drawings'}</strong>
        <span>Drawings from this place can come from different stones.</span>
      </div>
      <Link href={ukSiteUrl(activeUkSite)} prefetch={false}>What the catalogue says about it</Link>
      <button type="button" aria-label="Remove UK site filter" title="Remove UK site filter" onClick={() => {
        setUkSite('');
        setPage(0);
        document.getElementById('vector-search')?.focus({preventScroll: true});
      }}>×</button>
    </div>}
    {pointPlace?.count > 0 && <div className="vector-site-filter" role="group" aria-label="One point on the map">
      <div>
        <strong>{pointPlace.name}</strong>
        <span>{`${drawingsWord(pointPlace.count)} at this one point on the map`}</span>
      </div>
      {pointPlace.all > pointPlace.count && <button type="button" onClick={() => {
        setAt('');
        setQuery(pointPlace.word);
        setPage(0);
      }}>{`See all ${format.format(pointPlace.all)} from ${pointPlace.word}`}</button>}
      <button type="button" aria-label="Remove the point" title="Remove the point" onClick={() => {
        setAt('');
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
          {similarityStatus === 'loading' && `Looking for drawings like this one from ${similarTitle}.`}
          {similarityStatus === 'ready' && `Most alike first, compared with this drawing from ${similarTitle}: ${activeSimilar}.`}
          {similarityStatus === 'error' && `The drawings like this one from ${similarTitle} could not be fetched.`}
        </p>
        <button type="button" onClick={event => openInspector(activeSimilar, event.currentTarget)}>Show it</button>
        <button type="button" onClick={clearSimilarity}>Back to the usual order</button>
      </div>
    )}
    {(indexError || metaError) && <div className="catalogue-alert" role="alert">
      <p>{indexError ? 'The list of drawings could not be fetched. The files under Download still work.' : 'The places, names and dates could not be fetched.'}</p>
      <button type="button" onClick={() => {
        if (indexError) retryIndex();
        if (metaError) retryMetadata();
      }}>Retry</button>
    </div>}
    {blocked ? null : loading ? <>
      <p className="vector-loading" role="status">
        {!loadedIndex ? 'Fetching the drawings' : !metadata && !metaError ? 'Fetching the places and names' : needsSearch ? 'Searching' : 'Sorting'}
      </p>
      <div className="vector-grid vector-skeleton" aria-hidden="true">
        {Array.from({length: pageSize}, (_, i) => <div className="vector-skeleton-card" key={i}>
          <span className="vector-thumb"/>
          <span className="vector-caption"/>
        </div>)}
      </div>
    </> : <>
      <Pagination idPrefix="vectors-top" page={safePage} pageCount={pageCount} total={sorted.length} onPageChange={setPage} announce/>
      {hasSelection && sorted.length > 0 && <div className="vector-found">
        <button type="button" disabled={Boolean(saving?.done >= 0)} onClick={() => saveDrawings(sorted, ['petroglyf', search, sorted.length].filter(Boolean).join('-'))}>
          {sorted.length > MOST_FILES ? `Save a table of these ${format.format(sorted.length)} drawings`
            : sorted.length > 1 ? `Save these ${format.format(sorted.length)} drawings` : 'Save this drawing'}
        </button>
        <span>{sorted.length > MOST_FILES
          ? `Up to ${format.format(MOST_FILES)} drawings can be saved as files. The whole library is under Download.`
          : 'One ZIP file: an SVG file for each drawing, and a table.'}</span>
      </div>}
      {hasSelection && sorted.length > 0 && <details className="vector-origins" onToggle={event => setOriginsOpen(event.currentTarget.open)}>
        <summary>From which places and books?</summary>
        {origins && <div>
          <section><h2>{`${format.format(origins.places.length)} ${origins.places.length === 1 ? 'place' : 'places'}`}</h2>
            <ol>{origins.places.slice(0, 20).map(([name, count]) => <li key={name}><span>{name}</span> <span>{format.format(count)}</span></li>)}</ol>
            {origins.places.length > 20 && <p>The 20 with most drawings. The table has them all.</p>}</section>
          <section><h2>{`${format.format(origins.works.length)} ${origins.works.length === 1 ? 'book or archive' : 'books and archives'}`}</h2>
            <ol>{origins.works.slice(0, 20).map(([work, count]) => <li key={work.key}><button type="button" onClick={() => { setGroup(work.key); setPage(0); }}>{work.title}</button> <span>{format.format(count)}</span></li>)}</ol>
            {origins.works.length > 20 && <p>The 20 with most drawings. The table has them all.</p>}</section>
        </div>}
      </details>}
      {sorted.length > 0 && namelessLine}
      {australian && sorted.length > 0 && <p className="vector-asked">{activeCountry === 'AU' ? 'These' : 'Most of these'} are from Australia, and we have not asked the people of these places. <Link href="/for/communities/" prefetch={false}>What that means</Link></p>}
      {failed.length > 0 && <div className="catalogue-alert" role="alert">
        <p>Some pictures could not be fetched.</p>
        <button type="button" onClick={() => { setFailed([]); setRetry(r => r + 1); }}>Try again</button>
      </div>}
      {sorted.length === 0 ? <div className="catalogue-empty vector-empty" role="status">
        <p>{wordCounts.length > 1 ? 'No drawing has all these words.' : wordCounts.length ? 'No drawing has this word.' : 'No drawing fits this search and these filters.'}</p>
        {wordCounts.map(([word, count]) => <button key={word} type="button" disabled={!count} onClick={() => { setQuery(word); setPage(0); }}>
          {`${word}: ${format.format(count)} ${count === 1 ? 'drawing' : 'drawings'}`}
        </button>)}
        {namelessLine}
        {hasFilters && <button type="button" onClick={clearFilters}>Show all drawings</button>}
      </div> : <>
        <ul className="vector-grid">
          {visible.map(([id, label, , chunk]) => {
            const chunkKey = String(chunk);
            const data = cache.current[chunkKey]?.[id] ?? geometry[id];
            const isFailed = !data && failedSet.has(chunkKey);
            const meta = resolveMeta(metadata, id);
            const title = formatCardTitle(id, label, meta);
            const subtitle = formatCardSubtitle(meta, title);
            return <li key={id} className={chosen.has(id) ? 'is-chosen' : undefined}>
              <button
                type="button"
                className="vector-card-btn"
                onClick={event => openInspector(id, event.currentTarget)}
                aria-label={`Open ${title}${subtitle ? ` (${subtitle})` : ''}`}
                title={title}
              >
                <span className="vector-thumb">
                  {data ? <svg viewBox={Array.isArray(data[0]) ? data[0].join(' ') : data[0]} role="img" aria-hidden="true">
                    <path d={data[1]} fillRule={normalizeFillRule(data[2])}/>
                  </svg> : <span className="vector-placeholder" role="status">{isFailed ? 'Unavailable' : '…'}</span>}
                </span>
                <span className="vector-caption">
                  <h2>{title}</h2>
                  {subtitle && <span className="vector-sub">{subtitle}</span>}
                </span>
              </button>
              <label className="vector-tick" title="Choose this drawing">
                <input type="checkbox" value={id} checked={chosen.has(id)} onChange={() => choose(id)} aria-label={`Choose ${title}, ${id}`}/>
              </label>
            </li>;
          })}
        </ul>
        {pageCount > 1 && <Pagination idPrefix="vectors-bottom" page={safePage} pageCount={pageCount} total={sorted.length} onPageChange={setPage} scrollTop/>}
      </>}
    </>}
    {!isInspectorOpen && <>{said}{saveBar}</>}
    {inspectedRecord && <div className="vector-modal-backdrop" onClick={event => {
      if (event.target === event.currentTarget) closeInspector();
    }}>
      <div className="vector-modal" role="dialog" aria-modal="true" aria-labelledby="vector-inspector-title" ref={modalRef}>
        <div className="vector-modal-head">
          <div className="vector-modal-title-wrap">
            <h2 id="vector-inspector-title">{inspectedTitle}</h2>
            <code>{inspectedRecord[0]}</code>
          </div>
          <div className="vector-modal-nav">
            {pivotHistory.length > 0 && (
              <button type="button" onClick={popInspectorHistory} aria-label="Back to the drawing before">Back</button>
            )}
            <button type="button" disabled={!canPrev} onClick={() => stepInspector(-1)} aria-label="Previous drawing in the list">Previous</button>
            <button type="button" disabled={!canNext} onClick={() => stepInspector(1)} aria-label="Next drawing in the list">Next</button>
            <button ref={closeBtnRef} type="button" className="vector-modal-close" onClick={closeInspector}>Close</button>
          </div>
        </div>
        <div className="vector-inspector-grid">
          <div className="vector-inspector-stage">
            <div className={'vector-inspector-preview' + (inspectorTheme ? ' is-' + inspectorTheme : '')}>
              <div className="vector-theme-toggle" role="group" aria-label="Background">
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
                {layout.items.some(item => failedSet.has(String(item.chunk))) ? 'The picture could not be fetched' : 'Fetching the whole picture'}
              </div> : inspectedData ? <svg viewBox={Array.isArray(inspectedData[0]) ? inspectedData[0].join(' ') : inspectedData[0]} role="img" aria-label={inspectedTitle}>
                <path d={inspectedData[1]} fillRule={normalizeFillRule(inspectedData[2])}/>
              </svg> : <div className="vector-placeholder" role="status">{failedSet.has(String(inspectedRecord[3])) ? 'The drawing could not be fetched' : 'Fetching the drawing'}</div>}
            </div>
            {layout && <div className="vector-layout-tools">
              <button type="button" aria-pressed={showLayout} onClick={() => setViewTogether(!showLayout)}>
                {showLayout ? 'Show this drawing alone' : `Show all ${layout.items.length} drawings from the same picture`}
              </button>
              {showLayout && <>
                <select aria-label="Selected drawing in the picture" value={inspectedId} onChange={event => pivotInspector(event.target.value)}>
                  {layout.items.map(({id}, i) => <option key={id} value={id}>{i + 1}. {englishCaption(recordMap.get(id)[1])}</option>)}
                </select>
                <p>The box marks the selected drawing. Each drawing stands where it stood in the picture. One picture can hold carvings from several rocks.</p>
              </>}
            </div>}
            <div className="vector-inspector-actions">
              <button type="button" disabled={!(showLayout ? layoutReady : inspectedData)} onClick={() => saveShown('svg')}>{done === 'svg' ? 'Saved' : 'Save as SVG'}</button>
              <button type="button" disabled={!(showLayout ? layoutReady : inspectedData)} onClick={() => saveShown('png')}>{done === 'png' ? 'Saved' : 'Save as picture'}</button>
              <button type="button" disabled={isFromArchive(inspectedRecord) && pictures === undefined} onClick={() => handleCopy('reference', reference)}>{done === 'reference' ? 'Copied' : 'Copy reference'}</button>
              {isArchiveDrawing && <>
                <Link className="vector-action-link" href={'/?figure=' + encodeURIComponent(inspectedId)} prefetch={false}>Show on map</Link>
                <Link className="vector-action-link" href={'/view/?q=' + encodeURIComponent(inspectedId)} prefetch={false}>Show in Forms</Link>
              </>}
              <label className="vector-pick"><input type="checkbox" checked={chosen.has(inspectedId)} onChange={() => choose(inspectedId)}/>Choose this drawing</label>
            </div>
            <p className="vector-sure">We ask for no payment and no credit. Some books and archives have their own terms, so check the source before you print or sell it. <Link href="/about/#use" prefetch={false}>More about use</Link></p>
            <p className="vector-sure">Something wrong, or should this not be here? <a href={reportUrl('Drawing ' + inspectedId, 'What is wrong? If it should not be shown, you need not say why.')} target="_blank" rel="noreferrer">Tell us</a>{!CONTACT && ' (a public form on GitHub, which asks for an account there)'}</p>
          </div>
          <div className="vector-inspector-details">
            <dl className="vector-inspector-meta">
              <div>
                <dt>What it shows</dt>
                <dd>
                  <p>{inspectedName ? capital(inspectedName) : 'No name yet'}
                    {inspectedName && !EXCLUDED_CLASSES.has(inspectedMeta.motifClass) && <button type="button" className="vector-chip" aria-pressed={isNameChosen}
                      onClick={() => { setMotifClass(isNameChosen ? '' : inspectedMeta.motifClass); setPage(0); }}>{`Only ${plainNames[inspectedMeta.motifClass]?.many || inspectedName}`}</button>}
                  </p>
                  {isNameChosen && <p className="vector-sure">{`The list behind this window now holds only these: ${drawingsWord(sorted.length)}.`}</p>}
                  {origin.named && <p className="vector-sure">{NAMED[origin.named]}</p>}
                  {reviewOf?.(inspectedId) === 2 && <p className="vector-sure">In our own review this drawing could not be recognised.</p>}
                </dd>
              </div>
              <div>
                <dt>Where</dt>
                <dd>
                  <p>{inspectedPlace || 'No place is recorded'}</p>
                  {isArchiveDrawing && /^(L\d|Askeladden)/.test(inspectedMeta?.locator) && <p className="vector-sure">{`Number in the national register: ${inspectedMeta.locator.replace('Askeladden:', 'Askeladden ')}`}</p>}
                  <p className="vector-sure">{inspectedCoords ? `The point on the map stands for the place or region, not for the exact spot: ${inspectedCoords}` : 'It has no point on the map.'}</p>
                  {inspectedUkSite && <p className="vector-sure"><Link href={ukSiteUrl(inspectedUkSite)} prefetch={false}>What the catalogue says about this place</Link></p>}
                  {inspectedMeta?.country === 'AU' && <p className="vector-sure">We have not asked the people of this place. <Link href="/for/communities/" prefetch={false}>What that means</Link></p>}
                </dd>
              </div>
              <div>
                <dt>When</dt>
                <dd>
                  <p>{[inspectedDate, inspectedPeriod].filter(Boolean).join(', ') || 'No date is recorded'}</p>
                  {(inspectedDate || inspectedPeriod) && <p className="vector-sure">{inspectedDate && (DATED[origin.dated] || 'Most ranges are for a tradition, a region or a site, hardly ever for the single figure.')} <Link href="/about/#dates" prefetch={false}>How do we know?</Link></p>}
                </dd>
              </div>
              <div>
                <dt>Drawn from</dt>
                <dd>
                  <p>{capital(workOf(origin.source, inspectedMeta?.locator, inspectedMeta?.site))}</p>
                  {origin.link && <p><a href={origin.link} target="_blank" rel="noreferrer">Open that picture in the archive</a></p>}
                  {!isArchiveDrawing && inspectedMeta?.locator && <p className="vector-sure">{`Place in the source: ${englishCaption(placeInSource(inspectedMeta))}`}{/\bmotif \d+$/.test(inspectedMeta.locator) && '. The number of the motif is our own count on that page.'}</p>}
                  <p className="vector-sure">{origin.picture && `The picture is ${origin.made || PICTURE_KINDS[origin.picture]}. `}{origin.kind === 'model'
                    ? 'The outline is the one in that map file.'
                    : `The outline follows ${origin.picture === 'rti_3d' ? '' : 'the ink on '}that picture, not the ${inspectedMeta?.technique === 'painting' ? 'paint on' : 'groove in'} the rock.`} <Link href="/about/#made" prefetch={false}>How the drawings were made</Link></p>
                </dd>
              </div>
              {inspectedMeta?.technique && <div>
                <dt>How it was made</dt>
                <dd>
                  <p>{TECHNIQUES[inspectedMeta.technique] || humanizeToken(inspectedMeta.technique)}</p>
                  <p className="vector-sure">In most collections this was set for all drawings at once.</p>
                </dd>
              </div>}
              {reportedSize && <div>
                <dt>How big</dt>
                <dd><p>{[reportedSize.height && `${format.format(reportedSize.height)} mm high`, reportedSize.width && `${format.format(reportedSize.width)} mm wide`].filter(Boolean).join(', ')}</p></dd>
              </div>}
            </dl>
            <details className="vector-more">
              <summary>Details</summary>
              <dl>{inspectedDetails.map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}</dl>
              <div className="vector-inspector-actions">
                <button type="button" disabled={!inspectedData} onClick={() => handleCopy('code', buildSvgMarkup(inspectedData))}>{done === 'code' ? 'Copied' : 'Copy SVG code'}</button>
                <button type="button" onClick={() => handleCopy('id', inspectedId)}>{done === 'id' ? 'Copied' : 'Copy ID'}</button>
              </div>
            </details>
          </div>
        </div>
        <SimilarityPanel
          inspectedId={inspectedRecord[0]}
          inspectedIdx={inspectedIdx}
          inspectedRecord={inspectedRecord}
          inspectedMeta={inspectedMeta}
          index={index}
          metadata={metadata}
          getGeometry={getGeometry}
          resolveMeta={resolveMeta}
          formatCardTitle={formatCardTitle}
          formatCardSubtitle={formatCardSubtitle}
          normalizeFillRule={normalizeFillRule}
          onPivot={pivotInspector}
          onRankSimilar={handleRankSimilar}
          onVisibleNeighborsChange={setNeighborRecords}
          chosen={chosen}
          onChoose={choose}
        />
        {said}
        {saveBar}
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
