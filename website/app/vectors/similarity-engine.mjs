export const DEFAULT_SIMILARITY_BASE = '/vector-data/similarity/';

const GAUSS_KERNEL_9 = (() => {
  const weights = new Float64Array(9);
  let sum = 0;
  for (let k = -4; k <= 4; k++) {
    const w = Math.exp(-0.5 * k * k);
    weights[k + 4] = w;
    sum += w;
  }
  for (let i = 0; i < 9; i++) weights[i] /= sum;
  return weights;
})();

const manifestCache = new Map();
const verifiedManifestRecords = new WeakMap();
const shardCache = new Map();
const embeddingsCache = new Map();
const pcaCache = new Map();

function normalizeBase(baseUrl) {
  const b = baseUrl || DEFAULT_SIMILARITY_BASE;
  return b.endsWith('/') ? b : `${b}/`;
}

async function gunzipBytes(bytes) {
  if (bytes.length >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b) {
    if (typeof DecompressionStream === 'function') {
      const ds = new DecompressionStream('gzip');
      const stream = new Blob([bytes]).stream().pipeThrough(ds);
      const ab = await new Response(stream).arrayBuffer();
      return new Uint8Array(ab);
    }
    const {gunzipSync} = await import('node:zlib');
    return new Uint8Array(gunzipSync(bytes));
  }
  return bytes;
}

async function fetchBytes(url, signal) {
  const res = await fetch(url, signal ? {signal} : undefined);
  if (!res.ok) throw new Error(`Request failed (${res.status}): ${url}`);
  return new Uint8Array(await res.arrayBuffer());
}

async function fetchGzipJson(url, signal) {
  const raw = await fetchBytes(url, signal);
  const plain = await gunzipBytes(raw);
  return JSON.parse(new TextDecoder('utf-8').decode(plain));
}

async function computeIdsSha256(records) {
  const joined = records.map(row => row[0]).join('\n');
  const encoded = new TextEncoder().encode(joined);
  if (typeof globalThis.crypto?.subtle?.digest === 'function') {
    const hashBuf = await globalThis.crypto.subtle.digest('SHA-256', encoded);
    return Array.from(new Uint8Array(hashBuf), b => b.toString(16).padStart(2, '0')).join('');
  }
  try {
    const {createHash} = await import('node:crypto');
    return createHash('sha256').update(encoded).digest('hex');
  } catch {
    return null;
  }
}

export async function loadManifest(baseUrl = DEFAULT_SIMILARITY_BASE, index = null, signal = undefined) {
  const base = normalizeBase(baseUrl);
  let manifest = manifestCache.get(base);
  if (!manifest) {
    const res = await fetch(`${base}manifest.json`, signal ? {signal} : undefined);
    if (!res.ok) throw new Error(`Similarity manifest request failed (${res.status})`);
    manifest = await res.json();
    if (!manifest || manifest.version !== 1 || !Array.isArray(manifest.shards)) {
      throw new Error('Invalid similarity manifest');
    }
    manifestCache.set(base, manifest);
  }
  if (index && Array.isArray(index.records)) {
    if (manifest.total !== index.records.length) {
      throw new Error(`Similarity manifest total (${manifest.total}) does not match index (${index.records.length})`);
    }
    if (manifest.ids_sha256) {
      let verifiedSet = verifiedManifestRecords.get(index.records);
      if (!verifiedSet || !verifiedSet.has(manifest.ids_sha256)) {
        const digest = await computeIdsSha256(index.records);
        if (digest && digest !== manifest.ids_sha256) {
          throw new Error('Similarity manifest ids_sha256 mismatch');
        }
        if (digest) {
          if (!verifiedSet) {
            verifiedSet = new Set();
            verifiedManifestRecords.set(index.records, verifiedSet);
          }
          verifiedSet.add(manifest.ids_sha256);
        }
      }
    }
  }
  return manifest;
}

export async function loadNeighborsForIndex(idx, manifest, baseUrl = DEFAULT_SIMILARITY_BASE, signal = undefined) {
  if (!manifest || !Array.isArray(manifest.shards)) {
    throw new Error('Valid similarity manifest is required');
  }
  const shardSize = manifest.shard_size || 1024;
  const shardIdx = Math.floor(idx / shardSize);
  const shardMeta = manifest.shards[shardIdx];
  if (!shardMeta) {
    throw new Error(`No similarity shard for index ${idx}`);
  }
  const base = normalizeBase(baseUrl);
  const key = `${base}${shardMeta.file}`;
  let shardData = shardCache.get(key);
  if (!shardData) {
    shardData = await fetchGzipJson(key, signal);
    shardCache.set(key, shardData);
  }
  const localIdx = idx - (shardMeta.offset ?? shardIdx * shardSize);
  return shardData[localIdx] || [];
}

export function embeddingsFrom(plain, manifest) {
  const dim = manifest.embeddings.dim || 64;
  const count = manifest.embeddings.count || Math.floor(plain.byteLength / dim);
  const data = new Int8Array(plain.buffer, plain.byteOffset, count * dim);
  const rowNorms = new Float32Array(count);
  const invRowNorms = new Float32Array(count);
  for (let r = 0; r < count; r++) {
    const off = r * dim;
    let sumSq = 0;
    for (let d = 0; d < dim; d++) {
      const v = data[off + d];
      sumSq += v * v;
    }
    const norm = Math.sqrt(sumSq);
    rowNorms[r] = norm;
    invRowNorms[r] = norm > 1e-8 ? 1.0 / norm : 0.0;
  }
  return {
    data,
    dim,
    count,
    scale: manifest.embeddings.scale || 127,
    rowNorms,
    invRowNorms
  };
}

export async function loadEmbeddings(manifest, baseUrl = DEFAULT_SIMILARITY_BASE, signal = undefined) {
  if (!manifest?.embeddings?.file) {
    throw new Error('Similarity manifest missing embeddings metadata');
  }
  const base = normalizeBase(baseUrl);
  const key = `${base}${manifest.embeddings.file}`;
  const cached = embeddingsCache.get(key);
  if (cached) return cached;

  const bundle = embeddingsFrom(await gunzipBytes(await fetchBytes(key, signal)), manifest);
  embeddingsCache.set(key, bundle);
  return bundle;
}

function decodeBase64Int16(b64) {
  let bytes;
  if (typeof atob === 'function') {
    const bin = atob(b64);
    bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  } else {
    bytes = new Uint8Array(Buffer.from(b64, 'base64'));
  }
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const count = Math.floor(bytes.byteLength / 2);
  const out = new Int16Array(count);
  for (let i = 0; i < count; i++) {
    out[i] = view.getInt16(i * 2, true);
  }
  return out;
}

export function pcaModelFrom(json) {
  const componentsI16 = decodeBase64Int16(json.components_i16_b64);
  return {
    version: json.version,
    inputDim: json.input_dim || 2094,
    dim: json.dim || 64,
    descMean: Float32Array.from(json.desc_mean),
    descStd: Float32Array.from(json.desc_std),
    pcaMean: Float32Array.from(json.pca_mean),
    compScale: Number(json.comp_scale),
    componentsI16
  };
}

export async function loadPcaModel(manifest, baseUrl = DEFAULT_SIMILARITY_BASE, signal = undefined) {
  if (!manifest?.pca_model?.file) {
    throw new Error('Similarity manifest missing pca_model metadata');
  }
  const base = normalizeBase(baseUrl);
  const key = `${base}${manifest.pca_model.file}`;
  const cached = pcaCache.get(key);
  if (cached) return cached;

  const model = pcaModelFrom(await fetchGzipJson(key, signal));
  pcaCache.set(key, model);
  return model;
}

function parseViewBox(viewBoxStr) {
  if (Array.isArray(viewBoxStr) && viewBoxStr.length >= 4) {
    const vals = viewBoxStr.slice(0, 4).map(Number);
    if (vals.every(Number.isFinite) && vals[2] > 0 && vals[3] > 0) return vals;
  }
  if (typeof viewBoxStr === 'string') {
    const parts = viewBoxStr.trim().split(/[\s,]+/).map(Number);
    if (parts.length >= 4 && parts.slice(0, 4).every(Number.isFinite) && parts[2] > 0 && parts[3] > 0) {
      return parts.slice(0, 4);
    }
  }
  return [0, 0, 100, 100];
}

function measureSvgPathBBox(pathD, viewBoxStr) {
  if (typeof document !== 'undefined') {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.style.position = 'fixed';
    svg.style.left = '-9999px';
    svg.style.top = '-9999px';
    svg.style.visibility = 'hidden';
    svg.style.pointerEvents = 'none';
    const pathEl = document.createElementNS(ns, 'path');
    pathEl.setAttribute('d', pathD);
    svg.appendChild(pathEl);
    document.body.appendChild(svg);
    try {
      const bb = pathEl.getBBox();
      if (
        bb &&
        Number.isFinite(bb.x) &&
        Number.isFinite(bb.y) &&
        Number.isFinite(bb.width) &&
        Number.isFinite(bb.height) &&
        bb.width > 0 &&
        bb.height > 0
      ) {
        return [bb.x, bb.y, bb.x + bb.width, bb.y + bb.height];
      }
    } catch {
      // Fall back to viewBox below.
    } finally {
      svg.remove();
    }
  }
  const [vx, vy, vw, vh] = parseViewBox(viewBoxStr);
  return [vx, vy, vx + vw, vy + vh];
}

function isLikelySvgPathD(pathD) {
  if (typeof pathD !== 'string') return false;
  const trimmed = pathD.trim();
  if (!trimmed) return false;
  const tokenRe = /[\s,]+|([MmLlHhVvCcSsQqTtAaZz])|([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)/gy;
  let pos = 0;
  let firstCmd = '';
  let numCount = 0;
  while (pos < trimmed.length) {
    tokenRe.lastIndex = pos;
    const m = tokenRe.exec(trimmed);
    if (!m || m.index !== pos) return false;
    if (m[1]) {
      if (!firstCmd) {
        firstCmd = m[1];
        if (firstCmd !== 'M' && firstCmd !== 'm') return false;
      }
    } else if (m[2]) {
      numCount++;
    }
    pos = tokenRe.lastIndex;
  }
  return (firstCmd === 'M' || firstCmd === 'm') && numCount >= 2;
}

export function rasterizeSvgPathToMask64(viewBoxStr, pathD, fillRule = 'nonzero') {
  if (!isLikelySvgPathD(pathD)) {
    throw new Error('Invalid or empty SVG path data');
  }
  if (typeof document === 'undefined' || typeof Path2D === 'undefined') {
    throw new Error('Browser Canvas/Path2D API unavailable');
  }

  const [x1, y1, x2, y2] = measureSvgPathBBox(pathD, viewBoxStr);
  const inkW = Math.max(x2 - x1, 1e-6);
  const inkH = Math.max(y2 - y1, 1e-6);
  const size = 64;
  const scale = (size * 0.80) / Math.max(inkW, inkH);
  const tx = size * 0.5 - scale * 0.5 * (x1 + x2);
  const ty = size * 0.5 - scale * 0.5 * (y1 + y2);

  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  if (!ctx) throw new Error('Could not acquire 2D canvas context');

  const rule = fillRule === 'evenodd' ? 'evenodd' : 'nonzero';
  const p2d = new Path2D(pathD);
  ctx.clearRect(0, 0, size, size);
  ctx.setTransform(scale, 0, 0, scale, tx, ty);
  ctx.fillStyle = '#000000';
  ctx.fill(p2d, rule);

  let imgData = ctx.getImageData(0, 0, size, size).data;
  const alpha64 = new Uint8Array(size * size);
  let maxAlpha = 0;
  for (let i = 0; i < 4096; i++) {
    const a = imgData[i * 4 + 3];
    alpha64[i] = a;
    if (a > maxAlpha) maxAlpha = a;
  }

  if (maxAlpha === 0) {
    ctx.strokeStyle = '#000000';
    ctx.lineWidth = 1.5 / Math.max(scale, 1e-9);
    ctx.stroke(p2d);
    ctx.fill(p2d, rule);
    imgData = ctx.getImageData(0, 0, size, size).data;
    for (let i = 0; i < 4096; i++) {
      alpha64[i] = imgData[i * 4 + 3];
    }
  }

  return {alpha64, inkW, inkH};
}

function edt1dInBounds(f, n, out) {
  const INF = 1e9;
  const v = new Int32Array(n);
  const z = new Float64Array(n + 1);
  let k = -1;

  for (let q = 0; q < n; q++) {
    const fq = f[q];
    if (fq >= INF) continue;
    if (k < 0) {
      k = 0;
      v[0] = q;
      z[0] = -Infinity;
      z[1] = Infinity;
      continue;
    }
    let s = 0;
    while (true) {
      const vk = v[k];
      s = ((fq + q * q) - (f[vk] + vk * vk)) / (2 * (q - vk));
      if (s <= z[k]) {
        k--;
      } else {
        break;
      }
    }
    k++;
    v[k] = q;
    z[k] = s;
    z[k + 1] = Infinity;
  }

  if (k < 0) {
    for (let q = 0; q < n; q++) out[q] = INF;
    return;
  }

  let scan = 0;
  for (let q = 0; q < n; q++) {
    while (z[scan + 1] < q) scan++;
    const diff = q - v[scan];
    out[q] = diff * diff + f[v[scan]];
  }
}

function computeEdt32(mask32, targetVal) {
  const N = 32;
  const INF = 1e9;
  const grid = new Float64Array(N * N);
  let hasSeed = false;

  for (let i = 0; i < N * N; i++) {
    if (mask32[i] === targetVal) {
      grid[i] = 0;
      hasSeed = true;
    } else {
      grid[i] = INF;
    }
  }

  const out = new Float32Array(N * N);
  if (!hasSeed) {
    out.fill(8.0);
    return out;
  }

  const colIn = new Float64Array(N);
  const colOut = new Float64Array(N);
  for (let x = 0; x < N; x++) {
    for (let y = 0; y < N; y++) colIn[y] = grid[y * N + x];
    edt1dInBounds(colIn, N, colOut);
    for (let y = 0; y < N; y++) grid[y * N + x] = colOut[y];
  }

  const rowIn = new Float64Array(N);
  const rowOut = new Float64Array(N);
  for (let y = 0; y < N; y++) {
    const off = y * N;
    for (let x = 0; x < N; x++) rowIn[x] = grid[off + x];
    edt1dInBounds(rowIn, N, rowOut);
    for (let x = 0; x < N; x++) {
      const d = Math.sqrt(Math.max(0, rowOut[x]));
      out[off + x] = d > 8.0 ? 8.0 : d;
    }
  }
  return out;
}

function computeHuLogMoments(mask64) {
  let m00 = 0;
  let sumX = 0;
  let sumY = 0;
  for (let y = 0; y < 64; y++) {
    const row = y * 64;
    for (let x = 0; x < 64; x++) {
      if (mask64[row + x]) {
        m00 += 1;
        sumX += x;
        sumY += y;
      }
    }
  }
  const out = new Float32Array(7);
  if (m00 <= 0) return out;

  const cx = sumX / m00;
  const cy = sumY / m00;
  let mu20 = 0;
  let mu02 = 0;
  let mu11 = 0;
  let mu30 = 0;
  let mu12 = 0;
  let mu21 = 0;
  let mu03 = 0;

  for (let y = 0; y < 64; y++) {
    const row = y * 64;
    const dy = y - cy;
    const dy2 = dy * dy;
    const dy3 = dy2 * dy;
    for (let x = 0; x < 64; x++) {
      if (!mask64[row + x]) continue;
      const dx = x - cx;
      const dx2 = dx * dx;
      const dx3 = dx2 * dx;
      mu20 += dx2;
      mu02 += dy2;
      mu11 += dx * dy;
      mu30 += dx3;
      mu12 += dx * dy2;
      mu21 += dx2 * dy;
      mu03 += dy3;
    }
  }

  const s2 = m00 * m00; // m00 ** (1 + 0.5 * 2)
  const s3 = Math.pow(m00, 2.5); // m00 ** (1 + 0.5 * 3)
  const n20 = mu20 / s2;
  const n02 = mu02 / s2;
  const n11 = mu11 / s2;
  const n30 = mu30 / s3;
  const n12 = mu12 / s3;
  const n21 = mu21 / s3;
  const n03 = mu03 / s3;

  const a = n30 + n12;
  const b = n21 + n03;
  const a2 = a * a;
  const b2 = b * b;
  const c = n30 - 3 * n12;
  const d = 3 * n21 - n03;

  const raw = [
    n20 + n02,
    (n20 - n02) * (n20 - n02) + 4 * n11 * n11,
    c * c + d * d,
    a2 + b2,
    c * a * (a2 - 3 * b2) + d * b * (3 * a2 - b2),
    (n20 - n02) * (a2 - b2) + 4 * n11 * a * b,
    d * a * (a2 - 3 * b2) - c * b * (3 * a2 - b2)
  ];

  for (let k = 0; k < 7; k++) {
    const val = raw[k];
    if (val !== 0) {
      const v = -Math.sign(val) * Math.log10(Math.abs(val) + 1e-12);
      out[k] = Math.max(-12, Math.min(12, v));
    }
  }
  return out;
}

function countForeground8Conn(mask64) {
  const visited = new Uint8Array(4096);
  const stack = new Int32Array(4096);
  let count = 0;

  for (let start = 0; start < 4096; start++) {
    if (!mask64[start] || visited[start]) continue;
    count++;
    let sp = 0;
    stack[sp++] = start;
    visited[start] = 1;
    while (sp > 0) {
      const idx = stack[--sp];
      const y = idx >> 6;
      const x = idx & 63;
      const yMin = y > 0 ? y - 1 : 0;
      const yMax = y < 63 ? y + 1 : 63;
      const xMin = x > 0 ? x - 1 : 0;
      const xMax = x < 63 ? x + 1 : 63;
      for (let ny = yMin; ny <= yMax; ny++) {
        const row = ny * 64;
        for (let nx = xMin; nx <= xMax; nx++) {
          const nIdx = row + nx;
          if (mask64[nIdx] && !visited[nIdx]) {
            visited[nIdx] = 1;
            stack[sp++] = nIdx;
          }
        }
      }
    }
  }
  return count;
}

function countBackground4ConnPadded(mask64) {
  const W = 66;
  const inv = new Uint8Array(W * W);
  inv.fill(1);
  for (let y = 0; y < 64; y++) {
    const srcRow = y * 64;
    const dstRow = (y + 1) * W + 1;
    for (let x = 0; x < 64; x++) {
      inv[dstRow + x] = mask64[srcRow + x] ? 0 : 1;
    }
  }

  const visited = new Uint8Array(W * W);
  const stack = new Int32Array(W * W);
  let count = 0;

  for (let start = 0; start < W * W; start++) {
    if (!inv[start] || visited[start]) continue;
    count++;
    let sp = 0;
    stack[sp++] = start;
    visited[start] = 1;
    while (sp > 0) {
      const idx = stack[--sp];
      const y = Math.floor(idx / W);
      const x = idx - y * W;
      if (y > 0) {
        const up = idx - W;
        if (inv[up] && !visited[up]) {
          visited[up] = 1;
          stack[sp++] = up;
        }
      }
      if (y < W - 1) {
        const dn = idx + W;
        if (inv[dn] && !visited[dn]) {
          visited[dn] = 1;
          stack[sp++] = dn;
        }
      }
      if (x > 0) {
        const lf = idx - 1;
        if (inv[lf] && !visited[lf]) {
          visited[lf] = 1;
          stack[sp++] = lf;
        }
      }
      if (x < W - 1) {
        const rt = idx + 1;
        if (inv[rt] && !visited[rt]) {
          visited[rt] = 1;
          stack[sp++] = rt;
        }
      }
    }
  }
  return count;
}

export function extractFeaturesFromMask(alpha64, inkW, inkH) {
  if (!alpha64 || alpha64.length !== 4096) {
    throw new Error('alpha64 must have length 4096');
  }
  const mask64 = new Uint8Array(4096);
  let area = 0;
  let maxAlpha = 0;
  for (let i = 0; i < 4096; i++) {
    const a = alpha64[i];
    if (a > maxAlpha) maxAlpha = a;
    if (a >= 128) {
      mask64[i] = 1;
      area++;
    }
  }
  if (area === 0 && maxAlpha > 0) {
    const thresh = Math.max(1, Math.floor(maxAlpha / 2));
    for (let i = 0; i < 4096; i++) {
      if (alpha64[i] >= thresh) {
        mask64[i] = 1;
        area++;
      }
    }
  }
  if (area === 0) {
    throw new Error('Empty mask produced during feature extraction');
  }

  // 32x32 2x2 block mean of alpha64/255, then 9-tap separable Gaussian (sigma=1.0, cval=0)
  const down32 = new Float32Array(1024);
  for (let y = 0; y < 32; y++) {
    const y0 = y * 2;
    const r0 = y0 * 64;
    const r1 = (y0 + 1) * 64;
    for (let x = 0; x < 32; x++) {
      const x0 = x * 2;
      down32[y * 32 + x] = (
        alpha64[r0 + x0] +
        alpha64[r0 + x0 + 1] +
        alpha64[r1 + x0] +
        alpha64[r1 + x0 + 1]
      ) / (4.0 * 255.0);
    }
  }

  const tmp32 = new Float32Array(1024);
  for (let y = 0; y < 32; y++) {
    const row = y * 32;
    for (let x = 0; x < 32; x++) {
      let acc = 0;
      for (let k = -4; k <= 4; k++) {
        const sx = x + k;
        if (sx >= 0 && sx < 32) {
          acc += down32[row + sx] * GAUSS_KERNEL_9[k + 4];
        }
      }
      tmp32[row + x] = acc;
    }
  }

  const sil32 = new Float32Array(1024);
  for (let y = 0; y < 32; y++) {
    for (let x = 0; x < 32; x++) {
      let acc = 0;
      for (let k = -4; k <= 4; k++) {
        const sy = y + k;
        if (sy >= 0 && sy < 32) {
          acc += tmp32[sy * 32 + x] * GAUSS_KERNEL_9[k + 4];
        }
      }
      sil32[y * 32 + x] = acc;
    }
  }

  // 32x32 max-pooled binary mask & signed chamfer
  const mask32 = new Uint8Array(1024);
  for (let y = 0; y < 32; y++) {
    const r0 = (y * 2) * 64;
    const r1 = (y * 2 + 1) * 64;
    for (let x = 0; x < 32; x++) {
      const x0 = x * 2;
      mask32[y * 32 + x] = (
        mask64[r0 + x0] |
        mask64[r0 + x0 + 1] |
        mask64[r1 + x0] |
        mask64[r1 + x0 + 1]
      ) ? 1 : 0;
    }
  }
  const edtOut = computeEdt32(mask32, 1);
  const edtIn = computeEdt32(mask32, 0);
  const signedChamfer32 = new Float32Array(1024);
  for (let i = 0; i < 1024; i++) {
    signedChamfer32[i] = (edtOut[i] - edtIn[i]) / 8.0;
  }

  // 46-D shape descriptors
  let perim = 0;
  for (let y = 0; y < 64; y++) {
    const row = y * 64;
    perim += mask64[row]; // left edge 0 -> val
    for (let x = 0; x < 63; x++) {
      if (mask64[row + x] !== mask64[row + x + 1]) perim++;
    }
    perim += mask64[row + 63]; // right edge val -> 0
  }
  for (let x = 0; x < 64; x++) {
    perim += mask64[x]; // top edge
    for (let y = 0; y < 63; y++) {
      if (mask64[y * 64 + x] !== mask64[(y + 1) * 64 + x]) perim++;
    }
    perim += mask64[63 * 64 + x]; // bottom edge
  }

  const safeW = Math.max(inkW || 1, 1e-6);
  const safeH = Math.max(inkH || 1, 1e-6);
  const scale = 51.2 / Math.max(safeW, safeH);
  const logAspect = Math.log(Math.max(1e-3, Math.min(1e3, safeW / safeH)));
  const canvasFill = area / 4096.0;
  const bboxAreaPx = Math.max(1.0, (scale * safeW) * (scale * safeH));
  const bboxFill = Math.min(1.0, area / bboxAreaPx);
  const compactness = Math.max(0.0, Math.min(1.0, (4.0 * Math.PI * area) / Math.max(perim * perim, 1.0)));

  const nFg = countForeground8Conn(mask64);
  const nBg = countBackground4ConnPadded(mask64);
  const holeCount = Math.max(0, nBg - 1);
  const euler = nFg - holeCount;

  const hu = computeHuLogMoments(mask64);

  const desc = new Float32Array(46);
  desc[0] = logAspect;
  desc[1] = canvasFill;
  desc[2] = bboxFill;
  desc[3] = compactness;
  desc[4] = nFg;
  desc[5] = holeCount;
  desc[6] = euler;
  for (let k = 0; k < 7; k++) desc[7 + k] = hu[k];

  // proj_h: mask64.reshape(64, 16, 4).mean(axis=(0, 2))
  for (let b = 0; b < 16; b++) {
    let sum = 0;
    const xStart = b * 4;
    for (let y = 0; y < 64; y++) {
      const row = y * 64 + xStart;
      sum += mask64[row] + mask64[row + 1] + mask64[row + 2] + mask64[row + 3];
    }
    desc[14 + b] = sum / 256.0;
  }

  // proj_v: mask64.reshape(16, 4, 64).mean(axis=(1, 2))
  for (let b = 0; b < 16; b++) {
    let sum = 0;
    const yStart = b * 4;
    for (let dy = 0; dy < 4; dy++) {
      const row = (yStart + dy) * 64;
      for (let x = 0; x < 64; x++) sum += mask64[row + x];
    }
    desc[30 + b] = sum / 256.0;
  }

  return {
    sil32,
    signedChamfer32,
    desc
  };
}

function l2NormalizeInPlace(arr, scale = 1.0) {
  let sumSq = 0;
  for (let i = 0; i < arr.length; i++) sumSq += arr[i] * arr[i];
  const inv = scale / Math.max(Math.sqrt(sumSq), 1e-8);
  for (let i = 0; i < arr.length; i++) arr[i] *= inv;
  return arr;
}

export function projectFeatures(rawFeatures, pcaModel) {
  const sil32 = Float32Array.from(rawFeatures.sil32);
  const chamfer32 = Float32Array.from(rawFeatures.signedChamfer32 || rawFeatures.signed_chamfer32);
  const rawDesc = rawFeatures.desc;

  l2NormalizeInPlace(sil32, 1.0);
  l2NormalizeInPlace(chamfer32, 0.8);

  const descZ = new Float32Array(46);
  const {descMean, descStd, pcaMean, compScale, componentsI16, inputDim = 2094, dim = 64} = pcaModel;
  for (let i = 0; i < 46; i++) {
    const z = (rawDesc[i] - descMean[i]) / Math.max(descStd[i], 1e-6);
    descZ[i] = z < -5.0 ? -5.0 : (z > 5.0 ? 5.0 : z);
  }
  l2NormalizeInPlace(descZ, 0.6);

  const centered = new Float32Array(inputDim);
  for (let i = 0; i < 1024; i++) centered[i] = sil32[i] - pcaMean[i];
  for (let i = 0; i < 1024; i++) centered[1024 + i] = chamfer32[i] - pcaMean[1024 + i];
  for (let i = 0; i < 46; i++) centered[2048 + i] = descZ[i] - pcaMean[2048 + i];

  const proj = new Float32Array(dim);
  for (let k = 0; k < dim; k++) {
    const rowOff = k * inputDim;
    let acc = 0;
    for (let j = 0; j < inputDim; j++) {
      acc += centered[j] * (componentsI16[rowOff + j] * compScale);
    }
    proj[k] = acc;
  }

  return l2NormalizeInPlace(proj, 1.0);
}

export function rankByVector(queryVec64, embeddings, allowedIndices = null, topK = 24) {
  const {data, dim, count, rowNorms} = embeddings;
  if (!data || count === 0 || topK <= 0) return [];

  let invRowNorms = embeddings.invRowNorms;
  if (!invRowNorms || invRowNorms.length !== count) {
    invRowNorms = new Float32Array(count);
    for (let r = 0; r < count; r++) {
      const norm = rowNorms[r];
      invRowNorms[r] = norm > 1e-8 ? 1.0 / norm : 0.0;
    }
    if (Object.isExtensible(embeddings)) embeddings.invRowNorms = invRowNorms;
  }

  let qNormSq = 0;
  for (let d = 0; d < dim; d++) qNormSq += queryVec64[d] * queryVec64[d];
  const invQNorm = 1.0 / Math.max(Math.sqrt(qNormSq), 1e-8);
  const q = new Float32Array(dim);
  for (let d = 0; d < dim; d++) q[d] = queryVec64[d] * invQNorm;

  const heap = [];
  let minScore = -Infinity;
  let minIdx = -1;

  const pushCandidate = (idx, score) => {
    if (heap.length < topK) {
      heap.push({idx, score});
      let c = heap.length - 1;
      while (c > 0) {
        const p = (c - 1) >> 1;
        if (heap[p].score > heap[c].score || (heap[p].score === heap[c].score && heap[p].idx < heap[c].idx)) {
          const tmp = heap[p];
          heap[p] = heap[c];
          heap[c] = tmp;
          c = p;
        } else {
          break;
        }
      }
      if (heap.length === topK) {
        minScore = heap[0].score;
        minIdx = heap[0].idx;
      }
      return;
    }
    if (score > minScore || (score === minScore && idx < minIdx)) {
      heap[0] = {idx, score};
      let p = 0;
      const hLen = heap.length;
      while (true) {
        const l = p * 2 + 1;
        const r = l + 1;
        let smallest = p;
        if (l < hLen && (heap[l].score < heap[smallest].score || (heap[l].score === heap[smallest].score && heap[l].idx > heap[smallest].idx))) {
          smallest = l;
        }
        if (r < hLen && (heap[r].score < heap[smallest].score || (heap[r].score === heap[smallest].score && heap[r].idx > heap[smallest].idx))) {
          smallest = r;
        }
        if (smallest === p) break;
        const tmp = heap[p];
        heap[p] = heap[smallest];
        heap[smallest] = tmp;
        p = smallest;
      }
      minScore = heap[0].score;
      minIdx = heap[0].idx;
    }
  };

  if (dim === 64) {
    if (allowedIndices) {
      for (let i = 0; i < allowedIndices.length; i++) {
        const r = allowedIndices[i];
        if (r < 0 || r >= count) continue;
        const off = r << 6;
        let dot = 0;
        for (let d = 0; d < 64; d += 4) {
          dot +=
            q[d] * data[off + d] +
            q[d + 1] * data[off + d + 1] +
            q[d + 2] * data[off + d + 2] +
            q[d + 3] * data[off + d + 3];
        }
        const rawScore = dot * invRowNorms[r];
        const score = rawScore < -1 ? -1 : (rawScore > 1 ? 1 : rawScore);
        if (heap.length < topK || score > minScore || (score === minScore && r < minIdx)) {
          pushCandidate(r, score);
        }
      }
    } else {
      for (let r = 0; r < count; r++) {
        const off = r << 6;
        let dot = 0;
        for (let d = 0; d < 64; d += 4) {
          dot +=
            q[d] * data[off + d] +
            q[d + 1] * data[off + d + 1] +
            q[d + 2] * data[off + d + 2] +
            q[d + 3] * data[off + d + 3];
        }
        const rawScore = dot * invRowNorms[r];
        const score = rawScore < -1 ? -1 : (rawScore > 1 ? 1 : rawScore);
        if (heap.length < topK || score > minScore || (score === minScore && r < minIdx)) {
          pushCandidate(r, score);
        }
      }
    }
  } else if (allowedIndices) {
    for (let i = 0; i < allowedIndices.length; i++) {
      const r = allowedIndices[i];
      if (r < 0 || r >= count) continue;
      const off = r * dim;
      let dot = 0;
      for (let d = 0; d < dim; d++) dot += q[d] * data[off + d];
      const rawScore = dot * invRowNorms[r];
      const score = rawScore < -1 ? -1 : (rawScore > 1 ? 1 : rawScore);
      if (heap.length < topK || score > minScore || (score === minScore && r < minIdx)) {
        pushCandidate(r, score);
      }
    }
  } else {
    for (let r = 0; r < count; r++) {
      const off = r * dim;
      let dot = 0;
      for (let d = 0; d < dim; d++) dot += q[d] * data[off + d];
      const rawScore = dot * invRowNorms[r];
      const score = rawScore < -1 ? -1 : (rawScore > 1 ? 1 : rawScore);
      if (heap.length < topK || score > minScore || (score === minScore && r < minIdx)) {
        pushCandidate(r, score);
      }
    }
  }

  heap.sort((a, b) => (b.score - a.score) || (a.idx - b.idx));
  return heap;
}

export function extractQueryVectorFromEmbeddings(idx, embeddings) {
  const {data, dim} = embeddings;
  const off = idx * dim;
  const out = new Float32Array(dim);
  let sumSq = 0;
  for (let d = 0; d < dim; d++) {
    const v = data[off + d];
    out[d] = v;
    sumSq += v * v;
  }
  const inv = 1.0 / Math.max(Math.sqrt(sumSq), 1e-8);
  for (let d = 0; d < dim; d++) out[d] *= inv;
  return out;
}

export function parseSvgInput(rawText) {
  const text = String(rawText || '').trim();
  if (!text) return null;
  if (/<svg[\s>]/i.test(text) || /<path[\s>]/i.test(text)) {
    const vbMatch = text.match(/viewBox\s*=\s*["']([^"']+)["']/i);
    const viewBox = vbMatch ? vbMatch[1].trim() : '0 0 100 100';
    const dMatches = [...text.matchAll(/<path\b[^>]*\bd\s*=\s*["']([^"']+)["'][^>]*>/gi)];
    if (dMatches.length === 0) return null;
    const pathD = dMatches.map(m => m[1].trim()).filter(Boolean).join(' ');
    const frMatch = text.match(/fill-rule\s*=\s*["'](evenodd|nonzero)["']/i);
    const fillRule = frMatch ? frMatch[1].toLowerCase() : 'nonzero';
    if (!isLikelySvgPathD(pathD)) return null;
    return {viewBox, pathD, fillRule};
  }
  if (!isLikelySvgPathD(text)) return null;
  return {viewBox: '0 0 192 192', pathD: text, fillRule: 'nonzero'};
}
