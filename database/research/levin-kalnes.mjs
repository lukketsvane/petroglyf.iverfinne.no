// From the repository root: node research/levin-kalnes.mjs [output.json]
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';

const sharp = createRequire(new URL('../../website/package.json', import.meta.url))('sharp');

const median = values => {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return (sorted[mid] + sorted[sorted.length - 1 - mid]) / 2;
};
const windows = [[240, 1080], [250, 1060], [265, 1050]];
const width = 1377, height = 770;

async function alpha(element, source) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${source.viewBox}" fill="none">${source.defs}${element.svg}</svg>`;
  return sharp(Buffer.from(svg)).ensureAlpha().extractChannel(3).raw().toBuffer();
}

function landmark(mask, threshold, depth) {
  const x = [], y = [];
  let lowest;
  for (let row = height - 1; row >= 0; row--) {
    if (lowest !== undefined && row <= lowest - depth) break;
    for (let col = 0; col < width; col++) {
      if (mask[row * width + col] < threshold) continue;
      lowest ??= row;
      x.push(col + .5);
      y.push(row + .5);
    }
  }
  if (!x.length) throw Error('Empty crew layer');
  return {x: median(x), y: median(y)};
}

function rail(mask, x, threshold) {
  const column = Math.floor(x);
  // The cropped band contains the upper rail between the stems, above the keel.
  const runs = [];
  for (let y = 445; y <= 535; y++) {
    if (mask[y * width + column] < threshold) continue;
    if (!runs.length || runs.at(-1).at(-1) !== y - .5) runs.push([]);
    runs.at(-1).push(y + .5);
  }
  // Tiny detached specks are common in the tracing. Require a single full rail-width run.
  const eligible = runs.filter(ys => ys.length >= 8 && ys[0] > 445.5 && ys.at(-1) < 535.5);
  if (eligible.length !== 1) {
    throw Error('Ambiguous rail section at x=' + x);
  }
  const [ys] = eligible;
  return {top: ys[0], centre: median(ys), thickness: ys.length};
}

function compare(mask, feet, threshold, [left, right], edge) {
  const first = rail(mask, left, threshold)[edge], last = rail(mask, right, threshold)[edge];
  const points = feet.map(({x, y}, i) => {
    if (x <= left || x >= right) throw Error('Foot outside rail window');
    const section = rail(mask, x, threshold);
    const chordY = first + (last - first) * (x - left) / (right - left);
    return {figure: i + 1, x, y, railY: section[edge], chordY, thickness: section.thickness,
      railError: Math.abs(y-section[edge]), chordError: Math.abs(y-chordY)};
  });
  return {points, railError: median(points.map(p => p.railError)), chordError: median(points.map(p => p.chordError)),
    pairedGain: median(points.map(p => p.chordError-p.railError))};
}

async function measure(id) {
  const path = 'public/reconstruction-data/' + id + '.json';
  const bytes = fs.readFileSync(new URL('../../website/' + path, import.meta.url)), source = JSON.parse(bytes);
  if (source.viewBox !== '0 0 1377 770') throw Error('Unrecognised coordinate system');
  const hull = source.elements.find(e => /^(new-)?boat-hull$/.test(e.id));
  const crew = source.elements.filter(e => /^(new-)?occupant-[1-5]$/.test(e.id)).sort((a,b) => a.id.localeCompare(b.id));
  if (!hull || crew.length !== 5) throw Error('Missing labelled geometry');
  const [hullMask, ...crewMasks] = await Promise.all([hull, ...crew].map(e => alpha(e, source)));
  const sensitivity = [];
  let primary;
  for (const threshold of [64, 128, 192]) {
    for (const rows of [1, 3, 5]) {
      const feet = crewMasks.map(mask => landmark(mask, threshold, rows));
      for (const anchors of windows) {
        for (const edge of ['centre', 'top']) {
          const result = compare(hullMask, feet, threshold, anchors, edge);
          if (threshold === 128 && rows === 3 && anchors === windows[0] && edge === 'centre') primary = result;
          sensitivity.push({threshold, rows, anchors, edge, gain: result.pairedGain});
        }
      }
    }
  }
  const gains = sensitivity.map(r => r.gain);
  return {id, source: source.metadata.source_id, path,
    sha256: createHash('sha256').update(bytes.toString().replaceAll('\r\n','\n')).digest('hex'),
    primary, sensitivity: {n: gains.length, min: Math.min(...gains), max: Math.max(...gains),
      positive: gains.filter(g => g > 0).length, settings: sensitivity}};
}

const traces = await Promise.all(['6-19','9-153'].map(measure));
if (new Set(traces.map(t => t.source)).size !== 1) throw Error('Variants belong to different sources');
const output = process.argv[2] || 'research/results/levin-kalnes.json';
fs.writeFileSync(output, JSON.stringify({unit: 'drawing pixels', traces}, null, 2) + '\n');
