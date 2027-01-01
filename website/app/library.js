import {execSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import {englishPlace} from './vectors/english-labels.mjs';
import {imageLayouts} from './vectors/image-layout.mjs';
import plainNames from './vectors/plain-names.json';
import {collections, filterVectorRecords, foldSearch, prepareSearch, resolveMeta} from './vectors/search.mjs';
import {embeddingsFrom, extractQueryVectorFromEmbeddings, rankByVector} from './vectors/similarity-engine.mjs';

// The published library, for pages that are made when the site is built. Everything a page says about it is counted here,
// so a drawing that leaves the library stops the build instead of leaving a hole in a page.
const folder = join(process.cwd(), 'public', 'vector-data');
export const read = file => JSON.parse(file.endsWith('.gz') ? gunzipSync(readFileSync(join(folder, file))) : readFileSync(join(folder, file), 'utf8'));
export const index = read('index.json');
export const meta = read('metadata.json.gz');
export const number = n => n.toLocaleString('en-US');

// Which version of the site this is: the day it was made, and the version of the repository it was made from.
export const version = {
  day: new Date().toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'}),
  commit: process.env.VERCEL_GIT_COMMIT_SHA || execSync('git rev-parse HEAD').toString().trim()
};

const records = new Map(index.records.map(record => [record[0], record]));
const chunks = new Map();
const countryNames = new Intl.DisplayNames(['en'], {type: 'region'});
export const countryName = code => /^[A-Z]{2}$/.test(code) ? countryNames.of(code) : '';
export const placeName = site => englishPlace(site).replace(/\s*[(—[].*$/, '').split(' / ')[0].trim();

// A point as the files give it, to about a kilometre, so that the pages count the same points as whoever opens the files.
export const pointOf = row => row[9].toFixed(2) + ' ' + row[10].toFixed(2);

// How many drawings are in the collections where one fact is what we ask for, such as their kind or who named them.
export const drawingsWhere = (fact, value) => index.groups.reduce((sum, {key, count}) => collections[key]?.[fact] === value ? sum + count : sum, 0);

// Drawings per country, the largest first.
export const countries = Object.entries(Object.values(meta.items).reduce((counts, [country]) => {
  const code = meta.countries[country];
  if (countryName(code)) counts[code] = (counts[code] || 0) + 1;
  return counts;
}, {})).sort((a, b) => b[1] - a[1]);

// The Nordic pictures of the map, with the names of the library: a drawing that has none there, or has left it, has none on the map.
export function mapFigures() {
  const figures = JSON.parse(readFileSync(join(process.cwd(), 'atlas', 'figures.json'), 'utf8')), nameless = meta.families.indexOf('scene_or_unclassified');
  for (const row of figures.rows) if (row[6] && (meta.items[row[17]]?.[3] ?? nameless) === nameless) row[6] = row[7] = row[18] = row[19] = 0;
  return figures;
}

export function drawing(id) {
  const record = records.get(id);
  if (!record) throw Error('A page shows a drawing that is not in the library: ' + id);
  const chunk = record[3];
  if (!chunks.has(chunk)) chunks.set(chunk, read(index.chunks[chunk].file));
  const [box, d, rule] = chunks.get(chunk)[id];
  const {country, site, motifClass} = resolveMeta(meta, id);
  return {id, box: [box].flat().join(' '), d, rule, name: plainNames[motifClass]?.name || 'no name', place: placeName(site), country: countryName(country)};
}

// All drawings from the same picture, each at its own place on the page.
let layouts;
export function panel(id) {
  layouts ??= imageLayouts(readFileSync(join(folder, 'placements.csv'), 'ascii'), records);
  const {viewBox, items} = layouts.get(id);
  return {viewBox, items: items.map(({id, x, y, width, height}) => ({...drawing(id), x, y, width, height}))};
}

let searchIndex;
// For the place search of the map: every name that the library finds the drawings at a point by. The map has only the first of them.
export async function pointNames() {
  const {lists} = await (searchIndex ??= prepareSearch(index.records, meta)), names = {};
  for (const row of Object.values(meta.items)) if (Number.isFinite(row[9])) {
    const words = names[row[9].toFixed(4) + ',' + row[10].toFixed(4)] ??= new Set();
    for (const word of (lists.regions[row[1]] + ' ' + lists.sites[row[2]]).split(/[^\p{L}]+/u)) if (word.length > 2) words.add(word);
  }
  return Object.fromEntries(Object.entries(names).map(([point, words]) => [point, [...words].join(' ')]));
}

// What a visitor finds behind a link to the library, with the same words and filters: {q, country, family, tech, class, group, scope}.
export async function find(wanted) {
  searchIndex ??= prepareSearch(index.records, meta);
  const {q, class: motifClass, ...filters} = wanted;
  const found = filterVectorRecords(index.records, {...filters, motifClass, search: foldSearch(q), metadata: meta, searchIndex: await searchIndex});
  return {count: found.length, ids: found.map(([id]) => id), href: '/vectors/?' + new URLSearchParams(wanted)};
}

// The drawings with the closest outlines, ranked as on the library page behind ?similar=.
let embeddings;
export function closest(id, n) {
  const manifest = read('similarity/manifest.json'), row = index.records.indexOf(records.get(id));
  embeddings ??= embeddingsFrom(gunzipSync(readFileSync(join(folder, 'similarity', manifest.embeddings.file))), manifest);
  return rankByVector(extractQueryVectorFromEmbeddings(row, embeddings), embeddings, null, n + 1)
    .filter(hit => hit.idx !== row).slice(0, n).map(hit => index.records[hit.idx][0]);
}
