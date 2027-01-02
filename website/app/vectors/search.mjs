// The search and the filters of the library page, without React. Pages that are built on the server use the same
// functions, so that a number printed there is the number a visitor meets behind the link:
//   const searchIndex = await prepareSearch(index.records, metadata);
//   filterVectorRecords(index.records, {search: foldSearch('Hodar dog'), country: 'PK', metadata, searchIndex}).length
import plainNames from './plain-names.json' with {type: 'json'};
import collections from '../collections.json' with {type: 'json'};
import {ARCHIVE_PICTURES, TECHNIQUES, englishPlace, englishRegion, isValidDate} from './english-labels.mjs';

// Classes that say that a drawing has no name. Their words are for the eye, and a search for "no" must not find them.
const NAMELESS = new Set(['', 'unclassified_motif', 'fragment_unreadable', 'non_motif_artifact']);
// Small words, and words that are true of every drawing. The search does not look for them.
const IGNORED = new Set(('a an and at from in of on or the to with i og på fra frå med och från und aus ' +
  'art rock carved carving carvings drawing drawings figure figures motif motifs petroglyph petroglyphs picture pictures ' +
  'helleristning helleristninger helleristningar hällristning hällristningar').split(' ').map(foldSearch));
export {collections};
// The first places lie in Alta in Norway, and not every entry says so. The others are known under two names.
const PLACES = [[/^(Hjemmeluft|Amtmannsn|Storsteinen|Transfarelv|Isnestoften)/, 'Alta'],
  [/Mont Bego/, 'Monte Bego'], [/Murujuga|Gum Tree Valley/, 'Burrup Peninsula Murujuga'], [/Côa/, 'Coa Valley']];
// What people also say for a country, by the part of the world it lies in.
const WORLD = {
  'Europe European': {CH: 'Swiss', ES: 'Spanish', FR: 'French', GB: 'Great Britain British', IE: '', IM: '', IT: 'Italian', MT: 'Maltese', PT: 'Portuguese', RU: 'Russian'},
  'Europe European Nordic': {FI: 'Finnish'},
  'Europe European Nordic Scandinavia Scandinavian': {DK: 'Danish', NO: 'Norwegian', 'NO/SE': '', SE: 'Swedish'},
  'Asia Asian': {AM: 'Armenian', AZ: 'Azerbaijani', CN: 'Chinese', ID: 'Indonesian', IN: 'Indian', IR: '', JO: '', KG: '', KH: 'Cambodian', KR: 'Korean', KZ: '', LA: 'Lao', MM: 'Burmese', MN: '', MY: 'Malaysian', PK: 'Pakistani', RU: '', SA: '', TH: 'Thai', TJ: '', TR: 'Turkey Turkish', UZ: ''},
  'Africa African': {DJ: 'Djiboutian', DZ: '', EG: 'Egyptian', ER: 'Eritrean', ET: 'Ethiopian', LS: '', LY: '', MA: 'Moroccan', MW: 'Malawian', NA: 'Namibian', NE: '', SD: 'Sudanese', SO: 'Somali', TZ: 'Tanzanian', ZA: '', ZW: 'Zimbabwean'},
  'America American': {CA: 'Canadian', MX: 'Mexican', NI: '', SV: 'Salvadoran', US: ''},
  'America American Caribbean': {AW: 'Aruban', BQ: 'Bonaire', BS: '', CU: 'Cuban', CW: 'Curacao', DO: 'Dominican', GD: '', GP: '', PR: '', VC: ''},
  'South America American': {AR: 'Argentinian', BO: 'Bolivian', BR: 'Brazilian', CL: 'Chilean', CO: '', GY: '', PE: 'Peruvian', SR: '', VE: ''},
  Oceania: {AU: 'Australian', FJ: 'Fijian', PF: 'French Polynesian', PG: '', TO: 'Tongan', VU: ''}
};
const LANGUAGES = ['en', 'nb', 'nn', 'sv', 'da', 'de'];

// "Skålgroper, L1968:7760 (Tanum 146:1)" becomes "skalgroper l1968:7760 tanum 146:1"
export function foldSearch(text) {
  return String(text || '').toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/ø/g, 'o').replace(/æ/g, 'ae').replace(/ß/g, 'ss')
    .replace(/[^\p{L}\p{N}.:/_-]+/gu, ' ').trim().replace(/\bcat\.? (?=\d)/g, 'catalogue ') // "Cat. 193" is a number, not an animal
    .replace(/(^| )[a-z]+(-[a-z]+)+(?= |$)/g, word => word.replaceAll('-', ' ')).replace(/\bval camonica\b/g, 'valcamonica'); // "cup-marks" are cup marks
}

export function lookupDict(list, idx) {
  return Number.isInteger(idx) && idx >= 0 && Array.isArray(list) ? (list[idx] || '') : '';
}

export function resolveMeta(metadata, id) {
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

const hasPoint = row => Number.isFinite(row[9]) && Number.isFinite(row[10]);
const hasDate = row => isValidDate(row[7]) || isValidDate(row[8]);
const isNameless = (row, {classes}) => !classes[row[4]] || classes[row[4]] === 'unclassified_motif';

const isLetter = code => code > 96 && code < 123 || code > 47 && code < 58 || code > 127;
const isDigit = code => code > 47 && code < 58;

// At the start of a word, and never in the middle of a number: "146:1" does not find "146:12".
function startsIn(text, word) {
  const number = isDigit(word.charCodeAt(word.length - 1));
  for (let i = text.indexOf(word); i >= 0; i = text.indexOf(word, i + 1)) {
    if ((i === 0 || !isLetter(text.charCodeAt(i - 1))) && !(number && isDigit(text.charCodeAt(i + word.length)))) return true;
  }
  return false;
}

// As a whole word, also with an s behind it.
function standsIn(text, word) {
  for (let i = text.indexOf(word); i >= 0; i = text.indexOf(word, i + 1)) {
    if (i > 0 && isLetter(text.charCodeAt(i - 1))) continue;
    let end = i + word.length;
    if (!isLetter(text.charCodeAt(end))) return true;
    if (text.startsWith('es', end)) end += 2;
    else if (text[end] === 's') end++;
    if (!isLetter(text.charCodeAt(end))) return true;
  }
  return false;
}

// "Gunn and Murray 1887 and Dand 1885, in History of ...; Dymond 1880, in ..." becomes "Gunn and Murray 1887 Dymond 1880". The
// rest of the line names places, and would find drawings from other places in the same book.
const authorsOf = source => source.split(';').map(work => work.match(/^.*?\d{4}/)?.[0]).filter(Boolean).join(' ');

// Who made a picture of the Swedish archive, and when. Only the last names, because "Lasse" would find what "las" finds, and no
// museums, because one of them has Tanum in its name.
function makingOf(pictures, number) {
  const [maker, year] = pictures?.shfa.pictures[number] || [];
  return [/museum/.test(pictures?.shfa.makers[maker]) ? '' : pictures?.shfa.makers[maker]?.split(/, | and /).map(name => name.split(' ').pop()).join(' '), year];
}

// One short text for every entry in the lists of the metadata, and one for every drawing: ID, caption, locator, authors, and the
// archive and number of the picture it was drawn from, with its maker and year (pictures.json).
export async function prepareSearch(records, metadata, signal, pictures) {
  const join = (...words) => foldSearch(words.filter(Boolean).join(' | '));
  const regions = LANGUAGES.map(language => new Intl.DisplayNames([language], {type: 'region'}));
  regions.push(new Intl.DisplayNames(['en'], {type: 'region', style: 'short'}));
  const world = code => Object.entries(WORLD).flatMap(([part, countries]) => (code in countries ? [part, countries[code]] : []));
  const also = value => PLACES.filter(([place]) => place.test(value)).map(([, name]) => name);
  const lists = metadata && {
    countries: metadata.countries.map(code => join(code, ...(/^[A-Z]{2}$/.test(code) ? regions.map(names => names.of(code)) : [code && 'Norway Sweden']), ...world(code))),
    regions: metadata.regions.map(value => join(value, englishRegion(value), ...also(value))),
    sites: metadata.sites.map(value => join(value, englishPlace(value), ...also(value))),
    families: metadata.families.map(value => join(value, value === 'vessel' && 'boat')),
    classes: metadata.classes.map(key => {
      const {name, many, also = []} = plainNames[key] || {};
      return NAMELESS.has(key) ? join(key, ...also) : join(key, name, many, ...also);
    }),
    periods: metadata.periods.map(value => join(value)),
    techniques: metadata.techniques.map(value => join(value, TECHNIQUES[value], value.includes('paint') && 'paintings hellemaleri hällmålning Felsmalerei'))
  };
  if (lists) lists.things = lists.classes.filter((text, k) => !NAMELESS.has(metadata.classes[k]));
  // How many drawings each region, place and period has.
  const uses = lists ? [[1, lists.regions], [2, lists.sites], [5, lists.periods]].map(([k, texts]) => [k, texts, texts.map(() => 0)]) : [];
  const authors = Object.fromEntries(Object.entries(collections).map(([key, {source}]) => [key, authorsOf(source)]));
  const texts = new Array(records.length);
  let start = performance.now();
  for (let i = 0; i < records.length; i++) {
    if (i % 512 === 0 && performance.now() - start > 8) {
      if (globalThis.scheduler?.yield) await globalThis.scheduler.yield();
      else await new Promise(resolve => setTimeout(resolve, 0));
      if (signal?.aborted) return;
      start = performance.now();
    }
    const [id, label, group] = records[i];
    const [archive, number] = pictures?.pictures[id.slice(0, id.lastIndexOf('_'))] || [];
    const swedish = pictures?.archives[archive] === 'shfa' ? number : id.match(/^shfa-(\d+)-/)?.[1];
    texts[i] = join(id, label, metadata?.items[id]?.[11], authors[group], ARCHIVE_PICTURES[pictures?.archives[archive]],
      /^[\w.]*\d{5}[\w.]*$/.test(number) && number, // some are a file name, a code or an address
      ...makingOf(pictures, swedish));
    for (const [k, , counts] of uses) counts[metadata.items[id]?.[k]]++;
  }
  return {lists, texts, uses};
}

// The words of a search that are looked for.
export function searchWords(search) {
  return search.split(' ').map(word => word.replace(/^[.:/_-]+|[.:/_-]+$/g, '')).filter(word => word && !IGNORED.has(word));
}

const stands = (texts, word) => texts.some(text => standsIn(text, word));
const formsOf = word => [word, word.replace(/s$/, ''), word.replace(/es$/, '')].filter((form, i, list) => form.length > 1 && list.indexOf(form) === i);

// The words that name a thing, like "ship" in "Tanum ship". They find only drawings that have a name.
export function thingWords({lists}, search) {
  return searchWords(search).filter(word => lists
    && formsOf(word).some(form => stands(lists.things, form) && !stands(lists.countries, form) && !stands(lists.periods, form)));
}

// "Alta" would drown in "Altai" and "Bro" in "Bronze Age", so they are looked for as whole words. "Kivik" finds "Kiviksgraven" too.
function drowns(uses, word) {
  const count = found => uses.reduce((sum, [, texts, counts]) => texts.reduce((n, text, i) => n + (found(text, word) ? counts[i] : 0), sum), 0);
  const whole = count(standsIn);
  return whole > 0 && count(startsIn) > 3 * whole;
}

// Every word must be found somewhere. The name of a thing or a country ("cat", "hund", "ships", "UK") is looked for as a
// whole word, any other word at the start of a word.
function wordTests({lists, texts, uses}, search) {
  return searchWords(search).map(word => {
    const names = !lists ? [] : formsOf(word).filter(form => stands(lists.classes, form) || stands(lists.countries, form));
    if (lists && !names.length && drowns(uses, word)) names.push(word);
    const found = names.length ? text => names.some(name => standsIn(text, name)) : text => startsIn(text, word);
    const hits = lists && [lists.countries, lists.regions, lists.sites, lists.families, lists.classes, lists.periods, lists.techniques]
      .map(list => list.map(found));
    return (row, i) => Boolean(row && hits.some((list, k) => list[row[k]])) || found(texts[i]);
  });
}

// The collections that are parts of the same work have one title, and are one choice.
export const sameWork = (a, b) => a === b || Boolean(collections[a] && collections[a].title === collections[b]?.title);

export function filterVectorRecords(records, {group, ids, at, country, family, tech, motifClass, scope, search, metadata, searchIndex}) {
  if (!group && !ids && !at && !country && !family && !tech && !motifClass && !scope && !search) return records;
  if (search && !searchIndex) return [];
  const wanted = [[0, 'countries', country], [3, 'families', family], [6, 'techniques', tech]]
    .filter(([, , value]) => value).map(([k, list, value]) => [k, metadata[list].indexOf(value)]);
  // Two classes of the same plain name ("wheel cross") are one choice.
  const name = plainNames[motifClass]?.name;
  const classes = motifClass && new Set(metadata.classes.flatMap((key, k) => key === motifClass || name && plainNames[key]?.name === name ? [k] : []));
  const parts = new Map(); // does this collection belong to the work that was chosen?
  const tests = search ? wordTests(searchIndex, search) : [];
  return records.filter(([id, , key], i) => {
    if (group) {
      if (!parts.has(key)) parts.set(key, sameWork(key, group));
      if (!parts.get(key)) return false;
    }
    if (ids && !ids.has(id)) return false;
    const row = metadata?.items[id];
    if (at && !(row && at.every((value, k) => Math.abs(row[9 + k] - value) < 6e-5))) return false; // the map has four decimals
    if (wanted.some(([k, value]) => row?.[k] !== value)) return false;
    if (classes && !classes.has(row?.[4])) return false;
    if (scope === 'coords' && !(row && hasPoint(row))) return false;
    if (scope === 'dated' && !(row && hasDate(row))) return false;
    if (scope === 'nameless' && !(row && isNameless(row, metadata))) return false;
    return tests.every(test => test(row, i));
  });
}

// What each choice in the menus would find, with the search and the other menus as they are: whoever looks for deer is
// offered the countries that have one. `found` is what filterVectorRecords finds with all of them together.
const MENUS = {country: [0, 'countries'], family: [3, 'families'], motifClass: [4, 'classes'], tech: [6, 'techniques'], group: [], scope: []};
export function countChoices(records, filters, found) {
  const {metadata} = filters, menus = Object.keys(MENUS);
  const counts = Object.fromEntries(menus.map(menu => [menu, {}]));
  const count = (menus, list) => {
    const columns = menus.filter(menu => MENUS[menu].length).map(menu => [counts[menu], MENUS[menu][0], metadata[MENUS[menu][1]]]);
    const groups = menus.includes('group') && counts.group, scopes = menus.includes('scope') && counts.scope;
    for (const [id, , group] of list) {
      const row = metadata.items[id];
      if (!row) continue;
      for (const [tally, k, names] of columns) tally[names[row[k]]] = (tally[names[row[k]]] || 0) + 1;
      if (groups) groups[group] = (groups[group] || 0) + 1;
      if (scopes && hasPoint(row)) scopes.coords = (scopes.coords || 0) + 1;
      if (scopes && hasDate(row)) scopes.dated = (scopes.dated || 0) + 1;
      if (scopes && isNameless(row, metadata)) scopes.nameless = (scopes.nameless || 0) + 1;
    }
  };
  count(menus.filter(menu => !filters[menu]), found);
  for (const menu of menus) if (filters[menu]) count([menu], filterVectorRecords(records, {...filters, [menu]: ''}));
  return counts;
}
