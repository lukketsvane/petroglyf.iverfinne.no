import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdtempSync, readFileSync, rmSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {gunzipSync, gzipSync} from 'node:zlib';
import assert from 'node:assert/strict';

import {
  extractFeaturesFromMask,
  extractQueryVectorFromEmbeddings,
  loadEmbeddings,
  loadManifest,
  loadNeighborsForIndex,
  parseSvgInput,
  projectFeatures,
  rankByVector,
  rasterizeSvgPathToMask64
} from '../app/vectors/similarity-engine.mjs';

import collections from '../app/collections.json' with {type: 'json'};

const __dirname = dirname(fileURLToPath(import.meta.url));
const WEBSITE_ROOT = resolve(__dirname, '..');
const REPO_ROOT = resolve(WEBSITE_ROOT, '..');
const VECTOR_DATA_DIR = join(WEBSITE_ROOT, 'public', 'vector-data');
const LOCAL_SIM_DIR = join(REPO_ROOT, 'database', '.local', 'vector-similarity-v4');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const formatNum = n => n.toLocaleString('en-US');

function readJsonGz(filePath) {
  return JSON.parse(gunzipSync(readFileSync(filePath)).toString('utf8'));
}

function decodeBase64Int16(b64) {
  const buf = Buffer.from(b64, 'base64');
  const view = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  const out = new Int16Array(Math.floor(buf.byteLength / 2));
  for (let i = 0; i < out.length; i++) out[i] = view.getInt16(i * 2, true);
  return out;
}

function makeSyntheticHoledMask() {
  const alpha = new Uint8Array(4096);
  for (let y = 10; y < 26; y++) {
    for (let x = 10; x < 26; x++) {
      if (y >= 15 && y < 21 && x >= 15 && x < 21) continue;
      alpha[y * 64 + x] = 255;
    }
  }
  for (let y = 38; y < 46; y++) {
    for (let x = 36; x < 48; x++) {
      alpha[y * 64 + x] = 255;
    }
  }
  return alpha;
}

function scaleSvgPathAndViewBox(viewBox, pathD, factor) {
  const vbParts = (Array.isArray(viewBox) ? viewBox : String(viewBox).trim().split(/[\s,]+/)).map(Number);
  const scaledVb = vbParts.slice(0, 4).map(v => v * factor).join(' ');

  const numRe = /[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/g;
  const cmdSet = new Set('MmLlHhVvCcSsQqTtAaZz');
  const argCounts = {M: 2, m: 2, L: 2, l: 2, H: 1, h: 1, V: 1, v: 1, C: 6, c: 6, S: 4, s: 4, Q: 4, q: 4, T: 2, t: 2, A: 7, a: 7, Z: 0, z: 0};

  const out = [];
  let i = 0;
  const n = pathD.length;
  let cur = '';
  const skipSep = () => {
    while (i < n && ' \t\r\n,'.includes(pathD[i])) i++;
  };
  const readNum = () => {
    skipSep();
    numRe.lastIndex = i;
    const m = numRe.exec(pathD);
    if (!m || m.index !== i) throw new Error(`Bad number at ${i}`);
    i = m.index + m[0].length;
    return Number(m[0]);
  };
  const readFlag = () => {
    skipSep();
    const ch = pathD[i];
    if (ch !== '0' && ch !== '1') throw new Error(`Bad arc flag at ${i}`);
    i++;
    return ch;
  };
  const fmt = v => {
    const s = Number((v * factor).toFixed(4));
    return String(s);
  };

  while (i < n) {
    skipSep();
    if (i >= n) break;
    if (cmdSet.has(pathD[i])) {
      cur = pathD[i++];
      if (cur === 'Z' || cur === 'z') {
        out.push(cur);
        cur = '';
        continue;
      }
      out.push(cur);
    } else if (cur === 'M') {
      cur = 'L';
      out.push('L');
    } else if (cur === 'm') {
      cur = 'l';
      out.push('l');
    } else {
      out.push(cur);
    }

    const argc = argCounts[cur];
    let first = true;
    while (i < n) {
      skipSep();
      if (i >= n || cmdSet.has(pathD[i])) break;
      if (!first && (cur === 'M' || cur === 'm')) {
        cur = cur === 'M' ? 'L' : 'l';
      }
      first = false;
      if (cur === 'A' || cur === 'a') {
        const rx = fmt(readNum());
        const ry = fmt(readNum());
        const rot = String(readNum());
        const la = readFlag();
        const sw = readFlag();
        const x = fmt(readNum());
        const y = fmt(readNum());
        out.push(`${rx} ${ry} ${rot} ${la} ${sw} ${x} ${y}`);
      } else {
        const vals = [];
        for (let k = 0; k < argc; k++) vals.push(fmt(readNum()));
        out.push(vals.join(' '));
      }
    }
  }
  return {viewBox: scaledVb, pathD: out.join(' ')};
}

// ---------------------------------------------------------------------------
// 1. Node feature extraction, PCA projection, parity & performance checks
// ---------------------------------------------------------------------------
const synthAlpha = makeSyntheticHoledMask();
const synthFeat = extractFeaturesFromMask(synthAlpha, 38, 36);
assert.equal(synthFeat.sil32.length, 1024);
assert.equal(synthFeat.signedChamfer32.length, 1024);
assert.equal(synthFeat.desc.length, 46);
assert.equal(synthFeat.desc[4], 2, 'expected 2 foreground components');
assert.equal(synthFeat.desc[5], 1, 'expected 1 hole');
assert.equal(synthFeat.desc[6], 1, 'expected Euler = 1');
for (let i = 0; i < 46; i++) assert(Number.isFinite(synthFeat.desc[i]), `NaN/Inf in desc[${i}]`);

// Regression assertions for strict SVG path validation (parseSvgInput & rasterizeSvgPathToMask64)
assert.equal(parseSvgInput('not-a-path'), null);
assert.equal(parseSvgInput('L 10 20 Z'), null);
assert.throws(() => rasterizeSvgPathToMask64('0 0 100 100', 'not-a-path', 'nonzero'), /Invalid or empty SVG path data/);
const arcParsed = parseSvgInput('M 10 20 A 5 5 0 10 30 40');
assert(arcParsed && arcParsed.pathD.includes('A 5 5 0 10 30 40'), 'expected concatenated arc flags to parse');
const sciParsed = parseSvgInput('M 1e1 -2.5e-1 L 5e1 4e1 Z');
assert(sciParsed && sciParsed.pathD.includes('1e1'), 'expected scientific notation path to parse');

// Boundary regression checks: extractFeaturesFromMask, rankByVector, loadManifest, gzip/plain buffers
{
  assert.throws(() => extractFeaturesFromMask(new Uint8Array(4096), 10, 10), /Empty mask/);
  assert.throws(() => extractFeaturesFromMask(new Uint8Array(100), 10, 10), /length 4096/);
  const allFg = new Uint8Array(4096).fill(255);
  const fAll = extractFeaturesFromMask(allFg, 100, 100);
  assert.equal(fAll.desc[4], 1);
  assert.equal(fAll.desc[5], 0);
  const faint = new Uint8Array(4096);
  for (let y = 20; y < 40; y++) for (let x = 20; x < 40; x++) faint[y * 64 + x] = 10;
  assert.equal(extractFeaturesFromMask(faint, 20, 20).desc[4], 1);

  const dim = 64;
  const count = 6;
  const data = new Int8Array(count * dim);
  const rowNorms = new Float32Array(count);
  for (const r of [0, 2, 4, 5]) {
    data[r * dim + 0] = 100;
    rowNorms[r] = 100;
  }
  data[3 * dim + 0] = 80;
  data[3 * dim + 1] = 60;
  rowNorms[3] = 100;
  const mockEmb = {data, dim, count, scale: 127, rowNorms};
  const q = new Float32Array(dim);
  q[0] = 1.0;
  assert.deepEqual(rankByVector(q, mockEmb, new Int32Array(0), 10), []);
  assert.deepEqual(rankByVector(q, mockEmb, null, 0), []);
  assert.equal(rankByVector(q, mockEmb, null, 100).length, count);
  assert.deepEqual(rankByVector(q, mockEmb, null, 2).map(x => x.idx), [0, 2]);
  assert.deepEqual(rankByVector(q, mockEmb, new Int32Array([5, 4, 3, 2, 0, -1, 999]), 3).map(x => x.idx), [0, 2, 4]);

  const origFetch = globalThis.fetch;
  try {
    const records = [['id-a', 'A', 'g1', 0], ['id-b', 'B', 'g1', 0]];
    const idsSha = createHash('sha256').update('id-a\nid-b').digest('hex');
    const goodManifest = {
      version: 1,
      total: 2,
      ids_sha256: idsSha,
      shard_size: 1024,
      shards: [{file: 'nn-000.json.gz', offset: 0, count: 2}],
      embeddings: {file: 'embeddings-64d-int8.bin.gz', dtype: 'int8', dim: 64, count: 2, scale: 127},
      pca_model: {file: 'pca-64d.json.gz', input_dim: 2094, dim: 64}
    };
    const embBytes = new Uint8Array(new Int8Array(2 * 64).fill(1).buffer);
    const shardBytes = Buffer.from(JSON.stringify([[[1, 500, 500, 500, 500]], [[0, 500, 500, 500, 500]]]), 'utf8');
    const mkFetch = (manifestObj, gzipped) => async url => {
      const u = String(url);
      if (u.endsWith('manifest.json')) return new Response(JSON.stringify(manifestObj), {status: 200});
      if (u.endsWith('embeddings-64d-int8.bin.gz')) return new Response(gzipped ? gzipSync(embBytes) : embBytes, {status: 200});
      if (u.endsWith('nn-000.json.gz')) return new Response(gzipped ? gzipSync(shardBytes) : shardBytes, {status: 200});
      return new Response('not found', {status: 404});
    };
    globalThis.fetch = mkFetch({...goodManifest, total: 99}, true);
    await assert.rejects(() => loadManifest('/test-bad-total/', {records}), /does not match index/);
    globalThis.fetch = mkFetch({...goodManifest, ids_sha256: '0'.repeat(64)}, true);
    await assert.rejects(() => loadManifest('/test-bad-sha/', {records}), /ids_sha256 mismatch/);
    globalThis.fetch = mkFetch(goodManifest, true);
    const mGz = await loadManifest('/test-gz/', {records});
    assert.equal((await loadEmbeddings(mGz, '/test-gz/')).count, 2);
    assert.equal((await loadNeighborsForIndex(0, mGz, '/test-gz/'))[0][0], 1);
    globalThis.fetch = mkFetch(goodManifest, false);
    const mPlain = await loadManifest('/test-plain/', {records});
    assert.equal((await loadEmbeddings(mPlain, '/test-plain/')).count, 2);
    assert.equal((await loadNeighborsForIndex(0, mPlain, '/test-plain/'))[0][0], 1);
  } finally {
    globalThis.fetch = origFetch;
  }
  console.log('PASS Node boundary & manifest alignment checks');
}

const vectorIndex = JSON.parse(readFileSync(join(VECTOR_DATA_DIR, 'index.json'), 'utf8'));
const vectorMeta = readJsonGz(join(VECTOR_DATA_DIR, 'metadata.json.gz'));
const simManifest = JSON.parse(readFileSync(join(VECTOR_DATA_DIR, 'similarity', 'manifest.json'), 'utf8'));
assert.equal(simManifest.total, vectorIndex.total);
assert.equal(simManifest.total, vectorIndex.records.length);
const expectedIdsSha = createHash('sha256').update(vectorIndex.records.map(r => r[0]).join('\n')).digest('hex');
assert.equal(simManifest.ids_sha256, expectedIdsSha, 'similarity manifest ids_sha256 mismatch vs live index.json');

const embRaw = gunzipSync(readFileSync(join(VECTOR_DATA_DIR, 'similarity', simManifest.embeddings.file)));
const embDim = simManifest.embeddings.dim || 64;
const embCount = simManifest.embeddings.count;
const embData = new Int8Array(embRaw.buffer, embRaw.byteOffset, embCount * embDim);
const rowNorms = new Float32Array(embCount);
for (let r = 0; r < embCount; r++) {
  let s = 0;
  const off = r * embDim;
  for (let d = 0; d < embDim; d++) {
    const v = embData[off + d];
    s += v * v;
  }
  rowNorms[r] = Math.sqrt(s);
}
const embeddings = {data: embData, dim: embDim, count: embCount, scale: 127, rowNorms};

const pcaJson = readJsonGz(join(VECTOR_DATA_DIR, 'similarity', simManifest.pca_model.file));
const pcaModel = {
  version: pcaJson.version,
  inputDim: pcaJson.input_dim,
  dim: pcaJson.dim,
  descMean: Float32Array.from(pcaJson.desc_mean),
  descStd: Float32Array.from(pcaJson.desc_std),
  pcaMean: Float32Array.from(pcaJson.pca_mean),
  compScale: Number(pcaJson.comp_scale),
  componentsI16: decodeBase64Int16(pcaJson.components_i16_b64)
};

const parityPath = join(LOCAL_SIM_DIR, 'parity_fixture_50.json');
assert(existsSync(parityPath), `Missing Python parity fixture at ${parityPath}`);
const paritySamples = JSON.parse(readFileSync(parityPath, 'utf8'));
assert.equal(paritySamples.length, 50, 'Expected 50 samples in parity_fixture_50.json');

let maxFeatureDiff = 0;
let nodeSelfMatches = 0;
let minNodeCos = 1;
let sampleQueryVec = null;

for (const s of paritySamples) {
  const alpha64 = new Uint8Array(Buffer.from(s.alpha64_b64, 'base64'));
  const jsFeat = extractFeaturesFromMask(alpha64, s.ink_w, s.ink_h);

  for (let i = 0; i < 1024; i++) {
    maxFeatureDiff = Math.max(maxFeatureDiff, Math.abs(jsFeat.sil32[i] - s.sil32[i]));
    maxFeatureDiff = Math.max(maxFeatureDiff, Math.abs(jsFeat.signedChamfer32[i] - s.signed_chamfer32[i]));
  }
  for (let i = 0; i < 46; i++) {
    maxFeatureDiff = Math.max(maxFeatureDiff, Math.abs(jsFeat.desc[i] - s.desc[i]));
  }

  const qVec = projectFeatures(jsFeat, pcaModel);
  if (!sampleQueryVec) sampleQueryVec = qVec;

  // Cosine against quantized stored embedding
  let dot = 0;
  let pyNormSq = 0;
  for (let d = 0; d < 64; d++) {
    dot += qVec[d] * s.emb64_i8[d];
    pyNormSq += s.emb64_i8[d] * s.emb64_i8[d];
  }
  const cos = dot / Math.max(Math.sqrt(pyNormSq), 1e-8);
  minNodeCos = Math.min(minNodeCos, cos);

  const top = rankByVector(qVec, embeddings, null, 1);
  if (top[0]?.idx === s.index && top[0]?.score >= 0.98) {
    nodeSelfMatches++;
  }
}

assert(maxFeatureDiff < 1e-3, `JS/Python feature max diff ${maxFeatureDiff} >= 1e-3`);
const nodeSelfRate = nodeSelfMatches / paritySamples.length;
assert(nodeSelfRate >= 0.95, `Node Rank #1 self-match rate ${nodeSelfRate} < 0.95`);
assert(minNodeCos >= 0.98, `Node/Python min cosine ${minNodeCos} < 0.98`);
console.log(
  `PASS Node parity: 50 samples, maxFeatureDiff=${maxFeatureDiff.toExponential(2)}, ` +
  `selfMatch=${nodeSelfMatches}/50 (${(nodeSelfRate * 100).toFixed(1)}%), minCos=${minNodeCos.toFixed(4)}`
);

// Performance: scan N x 64 Int8Array in < 50 ms per query
for (let w = 0; w < 2; w++) rankByVector(sampleQueryVec, embeddings, null, 24);
const tPerf0 = performance.now();
const perfIters = 10;
for (let it = 0; it < perfIters; it++) {
  rankByVector(sampleQueryVec, embeddings, null, 24);
}
const avgScanMs = (performance.now() - tPerf0) / perfIters;
assert(avgScanMs < 50, `rankByVector scan took ${avgScanMs.toFixed(2)} ms (>= 50 ms)`);
console.log(`PASS Performance: rankByVector over ${embCount} x 64 Int8Array averaged ${avgScanMs.toFixed(2)} ms`);

// ---------------------------------------------------------------------------
// 2. Headless Chrome Browser E2E checks
// ---------------------------------------------------------------------------
async function canReach(url) {
  try {
    const r = await fetch(url);
    return r.ok;
  } catch {
    return false;
  }
}

let baseUrl = process.env.ATLAS_URL || 'http://127.0.0.1:3000/';
let server = null;
if (!process.env.ATLAS_URL && !(await canReach(new URL('vector-data/index.json', baseUrl).href))) {
  const srvPort = 18900 + (process.pid % 500);
  baseUrl = `http://127.0.0.1:${srvPort}/`;
  const pyExe = existsSync(join(REPO_ROOT, 'database', '.venv', 'Scripts', 'python.exe'))
    ? join(REPO_ROOT, 'database', '.venv', 'Scripts', 'python.exe')
    : 'python';
  server = spawn(pyExe, ['-m', 'http.server', String(srvPort), '--bind', '127.0.0.1', '--directory', join(WEBSITE_ROOT, 'out')], {stdio: 'ignore'});
  let ready = false;
  for (let i = 0; i < 60; i++) {
    if (await canReach(new URL('vector-data/index.json', baseUrl).href)) {
      ready = true;
      break;
    }
    await sleep(150);
  }
  assert(ready, 'Local static server failed to start');
}

const debugPort = Number(process.env.SIMILARITY_DEBUG_PORT || (18800 + (process.pid % 1000)));
const profile = mkdtempSync(join(tmpdir(), 'petroglyf-sim-'));
const chromeBin = process.env.CHROME_BIN || (process.platform === 'win32'
  ? 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
  : 'chromium');
const chrome = spawn(chromeBin, [
  '--headless=new',
  '--disable-gpu',
  '--no-first-run',
  '--no-default-browser-check',
  '--remote-debugging-port=' + debugPort,
  '--user-data-dir=' + profile,
  'about:blank'
], {stdio: 'ignore'});

let ws;
try {
  let pages;
  for (let i = 0; i < 80; i++) {
    try {
      pages = await (await fetch(`http://127.0.0.1:${debugPort}/json/list`)).json();
      if (pages.some(p => p.type === 'page')) break;
    } catch {}
    await sleep(150);
  }
  assert(pages?.some(p => p.type === 'page'), 'Chrome debugger unavailable');
  ws = new WebSocket(pages.find(p => p.type === 'page').webSocketDebuggerUrl);
  await new Promise((r, j) => {
    ws.onopen = r;
    ws.onerror = j;
  });

  let seq = 0;
  const pending = new Map();
  const errors = [];
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) {
      const p = pending.get(m.id);
      if (p) {
        pending.delete(m.id);
        m.error ? p.reject(Error(m.error.message)) : p.resolve(m.result);
      }
    } else if (m.method === 'Runtime.exceptionThrown') {
      errors.push(m.params.exceptionDetails.text + ' ' + (m.params.exceptionDetails.exception?.description || ''));
    } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
      errors.push('console.error: ' + m.params.args.map(a => a.value ?? a.description ?? '').join(' '));
    }
  };

  const send = (method, params = {}) => new Promise((resolvePromise, rejectPromise) => {
    const id = ++seq;
    pending.set(id, {resolve: resolvePromise, reject: rejectPromise});
    ws.send(JSON.stringify({id, method, params}));
  });
  const ev = async expression => {
    const x = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
    if (x.exceptionDetails) {
      throw Error(x.exceptionDetails.exception?.description || x.exceptionDetails.text);
    }
    return x.result.value;
  };
  const until = async (expr, maxTries = 120) => {
    for (let i = 0; i < maxTries; i++) {
      if (await ev(expr)) return;
      await sleep(150);
    }
    throw Error(`Timeout waiting for: ${expr} (errors=${JSON.stringify(errors)})`);
  };
  const setReactValue = async (selector, value, eventName = 'input') => {
    const ok = await ev(`(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) return false;
      const proto = el.tagName === 'SELECT'
        ? HTMLSelectElement.prototype
        : el.tagName === 'TEXTAREA'
          ? HTMLTextAreaElement.prototype
          : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(String(value))});
      el.dispatchEvent(new Event(${JSON.stringify(eventName)}, {bubbles: true}));
      if (${JSON.stringify(eventName)} === 'input') {
        el.dispatchEvent(new Event('change', {bubbles: true}));
      }
      return true;
    })()`);
    assert(ok, `Element not found: ${selector}`);
  };

  await send('Runtime.enable');
  await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', {width: 1366, height: 900, deviceScaleFactor: 1, mobile: false});

  // 2a. Navigate to /vectors/ and run browser SVG rasterization + 2.5x scale transform parity test
  await send('Page.navigate', {url: new URL('vectors/', baseUrl).href});
  await until("document.querySelectorAll('.vector-grid li').length > 0 && !document.querySelector('#vector-class').disabled");

  const engineSrc = readFileSync(join(WEBSITE_ROOT, 'app', 'vectors', 'similarity-engine.mjs'), 'utf8');
  const scaledBatch = paritySamples.map(s => {
    const scaled = scaleSvgPathAndViewBox(s.viewBox, s.pathD, 2.5);
    return {
      index: s.index,
      id: s.id,
      viewBox: s.viewBox,
      pathD: s.pathD,
      fillRule: s.fillRule,
      scaledViewBox: scaled.viewBox,
      scaledPathD: scaled.pathD
    };
  });

  const browserRasterResult = await ev(`(async () => {
    const modUrl = URL.createObjectURL(new Blob([${JSON.stringify(engineSrc)}], {type: 'text/javascript'}));
    try {
      const eng = await import(modUrl);
      const idxRes = await fetch('/vector-data/index.json');
      const idx = await idxRes.json();
      const manifest = await eng.loadManifest('/vector-data/similarity/', idx);
      const [pca, emb] = await Promise.all([
        eng.loadPcaModel(manifest, '/vector-data/similarity/'),
        eng.loadEmbeddings(manifest, '/vector-data/similarity/')
      ]);
      const samples = ${JSON.stringify(scaledBatch)};
      let invalidThrew = false;
      try {
        eng.rasterizeSvgPathToMask64('0 0 100 100', 'not-a-path', 'nonzero');
      } catch (e) {
        invalidThrew = /Invalid or empty SVG path data/.test(String(e?.message || e));
      }
      if (!invalidThrew) throw new Error('Expected rasterizeSvgPathToMask64 to reject not-a-path in browser');
      let origMatch = 0;
      let origCosOk = 0;
      let scaledMatch = 0;
      let scaledCosOk = 0;
      let minOrigCos = 1;
      let minScaleCos = 1;
      let sumOrigCos = 0;
      let sumScaleCos = 0;
      const mismatches = [];

      for (const s of samples) {
        const m1 = eng.rasterizeSvgPathToMask64(s.viewBox, s.pathD, s.fillRule);
        const f1 = eng.extractFeaturesFromMask(m1.alpha64, m1.inkW, m1.inkH);
        const v1 = eng.projectFeatures(f1, pca);
        const top1 = eng.rankByVector(v1, emb, null, 1)[0];
        if (top1 && top1.idx === s.index) origMatch++;
        if (top1 && top1.score >= 0.98) origCosOk++;
        if (top1) {
          minOrigCos = Math.min(minOrigCos, top1.score);
          sumOrigCos += top1.score;
        }
        if (!top1 || top1.idx !== s.index || top1.score < 0.98) {
          mismatches.push({id: s.id, idx: s.index, topIdx: top1?.idx, score: top1?.score});
        }

        const m2 = eng.rasterizeSvgPathToMask64(s.scaledViewBox, s.scaledPathD, s.fillRule);
        const f2 = eng.extractFeaturesFromMask(m2.alpha64, m2.inkW, m2.inkH);
        const v2 = eng.projectFeatures(f2, pca);
        const top2 = eng.rankByVector(v2, emb, null, 1)[0];
        if (top2 && top2.idx === s.index) scaledMatch++;
        let scaleCos = 0;
        for (let d = 0; d < 64; d++) scaleCos += v1[d] * v2[d];
        if (scaleCos >= 0.95) scaledCosOk++;
        minScaleCos = Math.min(minScaleCos, scaleCos);
        sumScaleCos += scaleCos;
      }
      return {
        total: samples.length,
        origMatch,
        origCosOk,
        meanOrigCos: sumOrigCos / samples.length,
        scaledMatch,
        scaledCosOk,
        meanScaleCos: sumScaleCos / samples.length,
        minOrigCos,
        minScaleCos,
        mismatches
      };
    } finally {
      URL.revokeObjectURL(modUrl);
    }
  })()`);
  if (browserRasterResult.mismatches.length) {
    console.log('Browser raster <0.98 details:', JSON.stringify(browserRasterResult.mismatches));
  }

  assert(browserRasterResult.origMatch / browserRasterResult.total >= 0.95,
    `Browser Rank #1 self-match ${browserRasterResult.origMatch}/50 < 95%`);
  assert(browserRasterResult.meanOrigCos >= 0.98,
    `Browser mean self-match cos ${browserRasterResult.meanOrigCos.toFixed(4)} < 0.98`);
  assert(browserRasterResult.scaledMatch / browserRasterResult.total >= 0.95,
    `Browser 2.5x scaled Rank #1 self-match ${browserRasterResult.scaledMatch}/50 < 95%`);
  assert(browserRasterResult.scaledCosOk / browserRasterResult.total >= 0.95,
    `Browser 2.5x scale cos >= 0.95 rate ${browserRasterResult.scaledCosOk}/50 < 95%`);
  console.log(
    `PASS Browser raster + 2.5x scale invariance: orig=${browserRasterResult.origMatch}/50 ` +
    `(meanCos=${browserRasterResult.meanOrigCos.toFixed(4)}, minCos=${browserRasterResult.minOrigCos.toFixed(4)}, >=0.98=${browserRasterResult.origCosOk}/50), ` +
    `scaled=${browserRasterResult.scaledMatch}/50 (meanScaleCos=${browserRasterResult.meanScaleCos.toFixed(4)}, minScaleCos=${browserRasterResult.minScaleCos.toFixed(4)})`
  );

  // 2a-bis. Browser rasterization boundary cases (empty path, degenerate viewBox, 1px hairline, evenodd holes)
  const boundaryRaster = await ev(`(async () => {
    const modUrl = URL.createObjectURL(new Blob([${JSON.stringify(engineSrc)}], {type: 'text/javascript'}));
    try {
      const eng = await import(modUrl);
      let emptyThrew = false;
      try { eng.rasterizeSvgPathToMask64('0 0 100 100', '', 'nonzero'); } catch { emptyThrew = true; }
      const rect0 = eng.rasterizeSvgPathToMask64('0 0 0 0', 'M 10 10 L 90 10 L 90 90 L 10 90 Z', 'nonzero');
      const hair = eng.rasterizeSvgPathToMask64('0 0 100 100', 'M 0 0 L 100 0', 'nonzero');
      const fHair = eng.extractFeaturesFromMask(hair.alpha64, hair.inkW, hair.inkH);
      const holedD = 'M 10 10 L 90 10 L 90 90 L 10 90 Z M 30 30 L 70 30 L 70 70 L 30 70 Z';
      const mEo = eng.rasterizeSvgPathToMask64('0 0 100 100', holedD, 'evenodd');
      const fEo = eng.extractFeaturesFromMask(mEo.alpha64, mEo.inkW, mEo.inkH);
      const mNz = eng.rasterizeSvgPathToMask64('0 0 100 100', holedD, 'nonzero');
      const fNz = eng.extractFeaturesFromMask(mNz.alpha64, mNz.inkW, mNz.inkH);
      return {emptyThrew, rect0Max: Math.max(...rect0.alpha64), hairNFg: fHair.desc[4], eoHoles: fEo.desc[5], nzHoles: fNz.desc[5]};
    } finally {
      URL.revokeObjectURL(modUrl);
    }
  })()`);
  assert.equal(boundaryRaster.emptyThrew, true);
  assert(boundaryRaster.rect0Max > 0);
  assert.equal(boundaryRaster.hairNFg, 1);
  assert.equal(boundaryRaster.eoHoles, 1);
  assert.equal(boundaryRaster.nzHoles, 0);
  console.log('PASS Browser rasterization boundary checks (empty path, 0000 viewBox, hairline, evenodd holes)');

  // 2b. /vectors/ filters & URL sync
  const classValues = await ev("Array.from(document.querySelectorAll('#vector-class option')).map(o => o.value)");
  for (const excluded of ['unclassified_motif', 'fragment_unreadable', 'scene_composite', 'non_motif_artifact']) {
    assert(!classValues.includes(excluded), `Excluded class present in #vector-class: ${excluded}`);
  }
  // Parts of one work are one choice, and every collection has its place in the list
  const titles = new Set(vectorIndex.groups.map(({key}) => collections[key].title));
  assert.equal(await ev("document.querySelectorAll('#vector-group option').length"), titles.size + 1, 'Collections missing in #vector-group');
  const firstTech = await ev("document.querySelectorAll('#vector-tech option')[1]?.value || ''");
  const firstClass = await ev("document.querySelectorAll('#vector-class option')[1]?.value || ''");
  assert(firstTech && firstClass, 'Expected non-empty technique and class options');

  await setReactValue('#vector-tech', firstTech, 'change');
  await until(`new URLSearchParams(location.search).get('tech') === ${JSON.stringify(firstTech)}`);
  await setReactValue('#vector-class', firstClass, 'change');
  await until(`new URLSearchParams(location.search).get('class') === ${JSON.stringify(firstClass)}`);
  await setReactValue('#vector-scope', 'coords', 'change');
  await until("new URLSearchParams(location.search).get('scope') === 'coords'");
  await ev("document.querySelector('.catalogue-controls .catalogue-clear').click()");
  await until("!new URLSearchParams(location.search).has('tech') && !new URLSearchParams(location.search).has('class') && !new URLSearchParams(location.search).has('scope')");
  console.log('PASS /vectors/ Technique, Motif class (excluding unclassified_motif), and Coverage filters + URL sync');

  // Invalid ?inspect=&similar= params handled gracefully with role="status" and URL cleanup
  await send('Page.navigate', {url: new URL('vectors/?inspect=does-not-exist&similar=also-missing', baseUrl).href});
  await until("document.querySelectorAll('.vector-grid li').length > 0 && !!document.querySelector('.vector-notice[role=\"status\"]')");
  const invalidParamState = await ev("({notice: document.querySelector('.vector-notice[role=\"status\"]')?.textContent || '', search: location.search, hasModal: !!document.querySelector('.vector-modal')})");
  assert(invalidParamState.notice.includes('does-not-exist') && invalidParamState.notice.includes('also-missing'));
  assert(!invalidParamState.search.includes('inspect=') && !invalidParamState.search.includes('similar='));
  assert.equal(invalidParamState.hasModal, false);

  // Pick a record with country & non-excluded motif class metadata for ?inspect=
  const excludedClasses = new Set(['', 'unclassified_motif', 'fragment_unreadable', 'scene_composite', 'non_motif_artifact']);
  const inspectCandidate = vectorIndex.records.find(([id]) => {
    const row = vectorMeta.items[id];
    const c = row ? vectorMeta.countries[row[0]] : '';
    const cls = row ? vectorMeta.classes[row[4]] : '';
    return c && c !== 'NON_NORDIC' && !excludedClasses.has(cls);
  }) || vectorIndex.records.find(([id]) => {
    const row = vectorMeta.items[id];
    const c = row ? vectorMeta.countries[row[0]] : '';
    return c && c !== 'NON_NORDIC';
  });
  assert(inspectCandidate, 'Expected a vector record with country metadata');
  const inspectId = inspectCandidate[0];

  await send('Page.navigate', {url: new URL(`vectors/?inspect=${encodeURIComponent(inspectId)}`, baseUrl).href});
  await until("!!document.querySelector('.vector-modal') && !!document.querySelector('.vector-inspector-preview svg path')");
  await until("document.querySelectorAll('.vector-sim-panel .vector-sim-grid .vector-sim-card').length === 12");

  // Scope toggles: Other collections, Other countries, Back to All collections
  await ev("Array.from(document.querySelectorAll('.vector-sim-scope button')).find(b => b.textContent.includes('Other collections')).click()");
  await until("document.querySelector('.vector-sim-scope button[aria-pressed=\"true\"]')?.textContent.includes('Other collections') && !document.querySelector('.vector-sim-status')?.textContent.includes('Finding')");
  assert(await ev("document.querySelectorAll('.vector-sim-panel .vector-sim-grid .vector-sim-card').length > 0"), 'Other collections returned 0 neighbors');

  await ev("Array.from(document.querySelectorAll('.vector-sim-scope button')).find(b => b.textContent.includes('Other countries')).click()");
  await until("document.querySelector('.vector-sim-scope button[aria-pressed=\"true\"]')?.textContent.includes('Other countries') && !document.querySelector('.vector-sim-status')?.textContent.includes('Finding')");
  assert(await ev("document.querySelectorAll('.vector-sim-panel .vector-sim-grid .vector-sim-card').length > 0"), 'Other countries returned 0 neighbors');

  await ev("Array.from(document.querySelectorAll('.vector-sim-scope button')).find(b => b.textContent.includes('All collections')).click()");
  await until("document.querySelectorAll('.vector-sim-panel .vector-sim-grid .vector-sim-card').length === 12");

  // Pivot + Back stack + name chip + ArrowRight
  await ev("document.querySelector('.vector-sim-panel .vector-sim-card-btn').click()");
  await until(`document.querySelector('.vector-modal-title-wrap code')?.textContent !== ${JSON.stringify(inspectId)} && !!document.querySelector('button[aria-label="Back to the drawing before"]')`);
  await ev("document.querySelector('button[aria-label=\"Back to the drawing before\"]').click()");
  await until(`document.querySelector('.vector-modal-title-wrap code')?.textContent === ${JSON.stringify(inspectId)}`);

  const clickedClassChip = await ev(`(() => {
    const rows = Array.from(document.querySelectorAll('.vector-inspector-meta > div'));
    for (const row of rows) {
      if (row.querySelector('dt')?.textContent === 'What it shows') {
        const btn = row.querySelector('button.vector-chip');
        if (btn) { btn.focus(); btn.click(); return true; }
      }
    }
    return false;
  })()`);
  if (clickedClassChip) {
    await until("!!new URLSearchParams(location.search).get('class')");
    assert(await ev("!!document.activeElement?.closest('.vector-modal')"), 'Focus escaped modal on name chip click');
    const beforeStep = await ev("({id: document.querySelector('.vector-modal-title-wrap code')?.textContent, canNext: !document.querySelector('button[aria-label=\"Next drawing in the list\"]')?.disabled})");
    if (beforeStep.canNext) {
      await send('Input.dispatchKeyEvent', {type: 'keyDown', key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39});
      await send('Input.dispatchKeyEvent', {type: 'keyUp', key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39});
      await until(`document.querySelector('.vector-modal-title-wrap code')?.textContent !== ${JSON.stringify(beforeStep.id)}`);
    }
  }

  // Rank grid by similarity (?similar=<id>)
  await ev("document.querySelector('.vector-sim-rank-btn').click()");
  await until("!document.querySelector('.vector-modal') && new URLSearchParams(location.search).get('sort') === 'similar' && document.querySelectorAll('.vector-grid li').length > 0 && document.querySelector('.vector-similar-banner')?.textContent.includes('Most alike first')");
  const ranking = await ev("({target: new URLSearchParams(location.search).get('similar'), ids: Array.from(document.querySelectorAll('.vector-grid .vector-tick input')).map(input => input.value)})");
  const rankingVec = extractQueryVectorFromEmbeddings(vectorIndex.records.findIndex(([id]) => id === ranking.target), embeddings);
  const cosines = new Map(rankByVector(rankingVec, embeddings, null, embCount).map(({idx, score}) => [vectorIndex.records[idx][0], score]));
  assert.equal(ranking.ids[0], ranking.target, 'The drawing itself is not the most alike');
  assert(ranking.ids.every((id, i) => cosines.has(id) && (i === 0 || cosines.get(id) <= cosines.get(ranking.ids[i - 1]) + 1e-6)), 'Grid is not in order of likeness');
  console.log('PASS /vectors/ ?inspect=, 12 neighbors, Other collections/countries, Pivot + Back, and ?similar= ranking');

  // Sketch / SVG matcher (also verifies focus remains on #sketch-svg-text across match updates)
  await ev("document.querySelector('button.vector-sketch-launch').click()");
  await until("!!document.querySelector('#sketch-svg-text')");
  await ev("document.querySelector('.sketch-file').open = true");
  await ev("document.querySelector('#sketch-svg-text').focus()");
  await setReactValue('#sketch-svg-text', paritySamples[0].pathD, 'input');
  await ev("document.querySelector('#sketch-svg-text').form.dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}))");
  await until("document.querySelectorAll('.vector-sketch-grid .vector-sim-card').length > 0 && document.querySelector('.vector-sketch-results-head [role=\"status\"]')?.textContent?.includes('closest drawing')");
  await sleep(300);
  assert.equal(await ev("document.activeElement?.id"), 'sketch-svg-text', 'Focus stolen from #sketch-svg-text during match');
  const sketchCount = await ev("document.querySelectorAll('.vector-sketch-grid .vector-sim-card').length");
  assert(sketchCount > 0 && sketchCount <= 24, `Unexpected sketch match count: ${sketchCount}`);
  await ev("document.querySelector('button[aria-label=\"Close sketch matcher\"]').click()");
  await until("!document.querySelector('#sketch-svg-text')");
  console.log(`PASS /vectors/ Sketch/SVG matcher returned ${sketchCount} matches`);

  // 2c. /catalogue/ ID sort, aria-sort, and Clear button
  await send('Page.navigate', {url: new URL('catalogue/', baseUrl).href});
  await until("document.querySelectorAll('.catalogue-table-wrap tbody tr').length > 0");
  await setReactValue('#catalogue-sort', 'id', 'change');
  await until("new URLSearchParams(location.search).get('sort') === 'id' && document.querySelector('.catalogue-table-wrap thead th:nth-child(1)')?.getAttribute('aria-sort') === 'ascending'");
  const ariaSorts = await ev("Array.from(document.querySelectorAll('.catalogue-table-wrap thead th')).map(th => th.getAttribute('aria-sort'))");
  assert.deepEqual(ariaSorts, ['ascending', 'none', 'none']);

  await setReactValue('#catalogue-search', 'cup_mark', 'input');
  await until("!!document.querySelector('.catalogue-search-clear')");
  await ev("document.querySelector('.catalogue-search-clear').click()");
  await until("document.querySelector('#catalogue-search').value === '' && !document.querySelector('.catalogue-search-clear')");
  console.log('PASS /catalogue/ ?sort=id, aria-sort attributes, and inline Clear button');

  // 2d. /research/ counts and look-alike pairs
  await send('Page.navigate', {url: new URL('research/', baseUrl).href});
  await until("document.querySelectorAll('.pr-pair').length > 0");
  const researchCheck = await ev(`(() => ({
    vecCount: document.querySelector('[data-count="drawings"]')?.textContent || '',
    compared: document.querySelector('[data-study="similarity-walks"]')?.textContent || '',
    links: Array.from(document.querySelectorAll('.pr-pair a')).map(a => new URL(a.href).searchParams.get('inspect'))
  }))()`);
  const formattedTotal = formatNum(vectorIndex.total);
  assert.equal(researchCheck.vecCount, formattedTotal);
  assert.equal(researchCheck.compared, formattedTotal, 'Number of compared drawings on /research/');
  const inLibrary = new Set(vectorIndex.records.map(([id]) => id));
  assert(researchCheck.links.length === 12 && researchCheck.links.every(id => inLibrary.has(id)), 'Expected two drawings from the library in each of the six pairs on /research/');
  console.log('PASS /research/ dynamic total, number of compared drawings, and look-alike pairs');

  assert.equal(errors.length, 0, `Console/page errors detected: ${JSON.stringify(errors)}`);
  console.log('PASS Zero console/page errors across all similarity & UI E2E checks');
} finally {
  ws?.close();
  try { chrome.kill('SIGKILL'); } catch {}
  try { server?.kill('SIGKILL'); } catch {}
  await sleep(400);
  try {
    rmSync(profile, {recursive: true, force: true});
  } catch {}
}
