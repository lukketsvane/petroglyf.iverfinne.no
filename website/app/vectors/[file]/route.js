import {readFileSync} from 'node:fs';
import {join} from 'node:path';

// Two small files for the library page, made from large ones at every build.
export const dynamic = 'force-static';
export const dynamicParams = false;
export const generateStaticParams = () => ['pictures.json', 'review.json'].map(file => ({file}));

const read = (...path) => JSON.parse(readFileSync(join(process.cwd(), ...path), 'utf8'));
const records = () => read('public', 'vector-data', 'index.json').records;

// The picture behind each archive drawing, whose ID is "hr_<picture>_<number>": [archive, its number there, kind of picture,
// the numbers of the drawings that an AI model gave a name]. For the Swedish archive also who made the picture, its year and what it is.
function pictures() {
  const {fields, rows, archives, media_types, url_prefixes, motif_sources} = read('atlas', 'figures.json');
  const [ID, ARCHIVE, KIND, PREFIX, NUMBER, NAMED] = ['id', 'archive', 'media_type', 'url_prefix', 'url_id', 'motif_source']
    .map(name => fields.indexOf(name));
  const wanted = new Set(records().filter(([, , group]) => group === 'figures').map(([id]) => id));
  const list = {}, links = {};
  for (const row of rows) {
    if (!wanted.delete(row[ID])) continue;
    const end = row[ID].lastIndexOf('_');
    const entry = list[row[ID].slice(0, end)] ??= [row[ARCHIVE], row[NUMBER], row[KIND], []];
    links[archives[row[ARCHIVE]]] = url_prefixes[row[PREFIX]];
    if (motif_sources[row[NAMED]] !== 'archive') entry[3].push(Number(row[ID].slice(end + 1)));
  }
  if (wanted.size) throw Error('No picture is known for ' + [...wanted].slice(0, 3));
  const {makers, kinds, pictures} = read('..', 'database', 'research', 'results', 'shfa-pictures-20270101.json');
  return {archives, kinds: media_types, links, pictures: list, shfa: {makers, kinds, pictures}};
}

// What our own review of December 2026 said about every drawing, in the order of the index, two bits each:
// 0 not looked at, 1 recognisable, 2 not recognisable, 3 near-copy of another drawing.
function review() {
  const {discernible, not_discernible, duplicate} = read('..', 'database', 'research', 'results', 'legibility-20261209.json');
  const said = new Map([discernible, not_discernible, duplicate].flatMap((ids, k) => ids.map(id => [id, k + 1])));
  const rows = records(), bits = Buffer.alloc(Math.ceil(rows.length / 4));
  rows.forEach(([id], i) => { bits[i >> 2] |= (said.get(id) || 0) << (i % 4 * 2); });
  return {total: rows.length, bits: bits.toString('base64')};
}

export async function GET(_, {params}) {
  return Response.json((await params).file === 'review.json' ? review() : pictures());
}
