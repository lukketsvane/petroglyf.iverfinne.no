import { readFile, readdir } from 'node:fs/promises';
import { join } from 'node:path';
import { mapFigures, pointNames } from '../library';

export const dynamic = 'force-static';
export const dynamicParams = false;
const directory = join(process.cwd(), 'atlas');
const isAsset = name => /^(figures|best-figures|outline|sites|register|global-sites|excluded-figures|review-figures|shape-metrics|forms-lite|scenes|towns|thumbs-\d+)\.json$/.test(name);

// The register file calls every Swedish place a carving. The types noted at each place (the Swedish survey on the
// catalogue page) say where there are cup marks, alone (2) or beside something else (3). They are put in here, when the
// site is built, so that the map loads nothing more.
async function registerWithCupMarks() {
  const register = JSON.parse(await readFile(join(directory, 'register.json'), 'utf8'));
  const types = JSON.parse(await readFile(join(process.cwd(), 'public', 'catalogue-data', 'sweden-map.json'), 'utf8'));
  for (const row of register.rows) if (row[6] === 1 && types[row[3]]?.includes('Cup mark')) row[6] = types[row[3]].length > 1 ? 3 : 2;
  const count = kind => register.rows.filter(row => row[2] === 'SE' && row[6] & kind).length;
  Object.assign(register.summary.SE, { carvings: count(1), cup_marks: count(2) });
  return JSON.stringify(register);
}

// What only the place search needs, so that it is not fetched before: the towns, and the other names of the points.
async function townsAndNames() {
  const { rows } = JSON.parse(await readFile(join(directory, 'towns.json'), 'utf8'));
  return JSON.stringify({ rows, names: await pointNames() });
}

const made = { 'register.json': registerWithCupMarks, 'figures.json': () => JSON.stringify(mapFigures()), 'towns.json': townsAndNames };

export async function generateStaticParams() {
  return (await readdir(directory)).filter(isAsset).map(asset => ({ asset }));
}

export async function GET(_, { params }) {
  const { asset } = await params;
  if (!isAsset(asset)) return new Response(null, { status: 404 });
  return new Response(made[asset] ? await made[asset]() : await readFile(join(directory, asset)), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' }
  });
}
