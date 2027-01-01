import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import {embeddingsFrom, extractFeaturesFromMask, pcaModelFrom, projectFeatures, rankByVector} from '../../vectors/similarity-engine.mjs';
import {englishPlace} from '../../vectors/english-labels.mjs';
import drawings from '../drawings.json';
import {CLOSEST, SHOWN, cut, maskOf} from '../front.mjs';

// The small files behind the drawing pad on the front page, made from the published library at every build:
// places.json says where each drawing comes from, and one file per example holds the answers while the pad draws it.
export const dynamic = 'force-static';
export const dynamicParams = false;
export const generateStaticParams = () => ['places', ...Object.keys(drawings)].map(name => ({file: name + '.json'}));

const STEPS = 14;
const folder = join(process.cwd(), 'public', 'vector-data');
const results = file => JSON.parse(readFileSync(join(process.cwd(), '..', 'database', 'research', 'results', file), 'utf8'));
const read = file => JSON.parse(file.endsWith('.gz') ? gunzipSync(readFileSync(join(folder, file))) : readFileSync(join(folder, file), 'utf8'));
const placeName = site => englishPlace(site).replace(/\s*[(—[].*$/, '').split(' / ')[0].trim();
let library;

function load() {
  if (library) return library;
  const index = read('index.json'), meta = read('metadata.json.gz');
  const guessed = results('names-withdrawn-20270101.json').collections, unreadable = new Set(results('legibility-20261209.json').not_discernible);
  const places = [], known = new Map(), at = [], starts = [], skip = [], legible = [];
  index.records.forEach(([id, , group, chunk], row) => {
    if (chunk === starts.length) starts.push(row);
    else if (chunk !== starts.length - 1) throw Error('The files of the library are not in the order of its index at ' + id);
    const [country, , site, family, motif, , , , , lat, lon] = meta.items[id];
    // Two decimals, about a kilometre, are more than the lights need.
    const place = [lat && Math.round(lat * 100) / 100, lon && Math.round(lon * 100) / 100, placeName(meta.sites[site] || ''), meta.countries[country] || ''], key = place.join();
    if (!known.has(key)) known.set(key, places.push(place) - 1);
    at.push(known.get(key));
    // The pad compares with drawings that show a figure: those with a name, and those from the books whose names were
    // only guesses. The others are listed as runs of rows: [first, length].
    const named = meta.families[family] !== 'scene_or_unclassified' && !/^(unclassified_motif|non_motif_artifact)$/.test(meta.classes[motif]);
    if ((named || guessed[group]) && !unreadable.has(id)) legible.push(row);
    else if (skip.length && skip.at(-1)[0] + skip.at(-1)[1] === row) skip.at(-1)[1]++;
    else skip.push([row, 1]);
  });
  return library = {files: index.chunks.map(chunk => chunk.file), starts, places, at, skip, legible};
}

function example(strokes) {
  const {files, starts, places, at, legible} = load(), manifest = read('similarity/manifest.json');
  library.embeddings ??= embeddingsFrom(gunzipSync(readFileSync(join(folder, 'similarity', manifest.embeddings.file))), manifest);
  library.pca ??= pcaModelFrom(read('similarity/' + manifest.pca_model.file));
  const closest = drawn => {
    const {alpha64, inkW, inkH} = maskOf(drawn);
    return rankByVector(projectFeatures(extractFeaturesFromMask(alpha64, inkW, inkH), library.pca), library.embeddings, legible, CLOSEST).map(hit => hit.idx);
  };
  const used = [], number = place => used.includes(place) ? used.indexOf(place) : used.push(place) - 1;
  const points = strokes.flat().length;
  const steps = Array.from({length: STEPS}, (_, i) => Math.round(points * (i + 1) / STEPS)).map(n => [n, closest(cut(strokes, n)).map(row => number(at[row]))]);
  const figures = closest(strokes).slice(0, SHOWN).map(row => {
    const chunk = starts.findLastIndex(first => first <= row);
    const [id, [box, d, rule]] = Object.entries(read(files[chunk]))[row - starts[chunk]];
    return [id, [box].flat().join(' '), d, rule, number(at[row])];
  });
  return {steps, figures, places: used.map(place => places[place])};
}

export async function GET(_, {params}) {
  const name = (await params).file.replace(/\.json$/, '');
  if (drawings[name]) return Response.json(example(drawings[name]));
  const {files, starts, places, at, skip} = load();
  return Response.json({files, starts, places, at, skip});
}
