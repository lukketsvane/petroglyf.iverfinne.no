// Builds one review board from two uploads (candidate SVG, original image) and verifies the candidate export.
// __CFGS__ is replaced by figma_board_code.py with one entry per source. Run through use_figma (mutating).
function sha256(bytes) {
  const primes = [];
  for (let n = 2; primes.length < 64; n++) { if (primes.every(p => n % p)) primes.push(n); }
  const frac = x => ((x - Math.floor(x)) * 4294967296) >>> 0;
  const K = primes.map(p => frac(Math.pow(p, 1 / 3)));
  const H = primes.slice(0, 8).map(p => frac(Math.pow(p, 1 / 2)));
  const length = bytes.length;
  const padded = new Uint8Array(((length + 9 + 63) >> 6) << 6);
  padded.set(bytes);
  padded[length] = 0x80;
  const view = new DataView(padded.buffer);
  view.setUint32(padded.length - 8, Math.floor((length * 8) / 4294967296));
  view.setUint32(padded.length - 4, (length * 8) >>> 0);
  const w = new Uint32Array(64);
  const rot = (x, n) => (x >>> n) | (x << (32 - n));
  for (let i = 0; i < padded.length; i += 64) {
    for (let t = 0; t < 16; t++) w[t] = view.getUint32(i + t * 4);
    for (let t = 16; t < 64; t++) {
      const s0 = rot(w[t - 15], 7) ^ rot(w[t - 15], 18) ^ (w[t - 15] >>> 3);
      const s1 = rot(w[t - 2], 17) ^ rot(w[t - 2], 19) ^ (w[t - 2] >>> 10);
      w[t] = (w[t - 16] + s0 + w[t - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let t = 0; t < 64; t++) {
      const t1 = (h + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + ((e & f) ^ (~e & g)) + K[t] + w[t]) >>> 0;
      const t2 = ((rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    [a, b, c, d, e, f, g, h].forEach((v, k) => { H[k] = (H[k] + v) >>> 0; });
  }
  return H.map(v => v.toString(16).padStart(8, '0')).join('');
}
if (sha256(new Uint8Array([97, 98, 99])) !== 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad') throw new Error('sha256 self-test failed');

const CFGS = __CFGS__;
const page = await figma.getNodeByIdAsync('3:2');
await figma.setCurrentPageAsync(page);
await figma.loadFontAsync({ family: 'Inter', style: 'Bold' });
await figma.loadFontAsync({ family: 'Inter', style: 'Medium' });
const build = async CFG => {
  if (page.children.some(c => c.name === 'Review / ' + CFG.sourceId)) throw new Error('A board for this source already exists; nothing changed');
  const cand = await figma.getNodeByIdAsync(CFG.candidateUpload);
  const orig = await figma.getNodeByIdAsync(CFG.originalUpload);
  if (!cand || cand.type !== 'FRAME' || cand.parent.id !== page.id || cand.children.length !== 1 || cand.children[0].type !== 'GROUP' || cand.children[0].name !== 'CANDIDATE | ' + CFG.sourceId)
    throw new Error('Candidate upload is not in the expected state; nothing changed');
  if (cand.width !== CFG.width || cand.height !== CFG.height) throw new Error('Candidate upload is ' + cand.width + 'x' + cand.height + ', expected the native frame; nothing changed');
  const group = cand.children[0];
  if (group.children.length !== CFG.paths || group.children.some(c => c.type !== 'VECTOR')) throw new Error('Candidate upload holds ' + group.children.length + ' nodes, expected ' + CFG.paths + ' vectors; nothing changed');
  if (!orig || orig.parent.id !== page.id || !Array.isArray(orig.fills) || !orig.fills.some(f => f.type === 'IMAGE')) throw new Error('Original upload is not an image node on the page; nothing changed');

  const W = CFG.width, H = CFG.height, PAD = 24, GAP = 40, TOP = 145;
  const column = page.children.filter(c => c.x > -100 && c.x < 100 && c.id !== cand.id && c.id !== orig.id);
  const boardY = Math.max(...column.map(c => c.y + c.height)) + 280;
  const boardW = Math.max(1400, PAD + W + GAP + W + PAD);
  const notesTop = TOP + H + 28;
  const board = figma.createFrame();
  board.name = 'Review / ' + CFG.sourceId;
  board.x = 0; board.y = boardY;
  board.resize(boardW, notesTop + 4 * 24 + 22);
  board.fills = [{ type: 'SOLID', color: { r: 0.9607843160629272, g: 0.9607843160629272, b: 0.95686274766922 } }];
  board.clipsContent = false;
  const INK = { r: 0.0941176488995552, g: 0.0941176488995552, b: 0.10588235408067703 };
  const created = [board.id];
  const text = (chars, style, size, x, y, width) => {
    const t = figma.createText();
    t.fontName = { family: 'Inter', style };
    t.fontSize = size;
    t.characters = chars;
    t.fills = [{ type: 'SOLID', color: INK }];
    board.appendChild(t);
    t.textAutoResize = 'HEIGHT';
    t.resize(width, t.height);
    t.x = x; t.y = y;
    created.push(t.id);
    return t;
  };
  const full = boardW - 2 * PAD;
  text(CFG.title, 'Bold', 32, PAD, 16, full);
  text(CFG.identity, 'Medium', 16, PAD, 60, full);
  text('01 / Original plate (locked)', 'Bold', 18, PAD, 112, W);
  text('02 / Candidate composition · ' + CFG.paths + ' editable paths', 'Bold', 18, PAD + W + GAP, 112, W);
  text('Source: ' + CFG.url + '  |  Native frame: ' + W + ' × ' + H + ' px', 'Medium', 15, PAD, notesTop, full);
  text('SHA-256: ' + CFG.sha, 'Medium', 15, PAD, notesTop + 24, full);
  text(CFG.note, 'Medium', 15, PAD, notesTop + 48, full);
  text(CFG.contributor, 'Medium', 15, PAD, notesTop + 72, full);

  board.appendChild(orig);
  orig.name = 'ORIGINAL | ' + CFG.sourceId;
  if (orig.width !== W || orig.height !== H) orig.resize(W, H);
  orig.x = PAD; orig.y = TOP;
  orig.locked = true;
  board.appendChild(cand);
  cand.name = 'CANDIDATE | ' + CFG.sourceId;
  cand.x = PAD + W + GAP; cand.y = TOP;
  figma.ungroup(group);
  cand.fills = [];
  cand.clipsContent = false;
  cand.exportSettings = [{ format: 'SVG', suffix: '', contentsOnly: true, svgIdAttribute: true, svgOutlineText: false, svgSimplifyStroke: false, colorProfile: 'DOCUMENT' }];
  const vectors = cand.children.filter(c => c.type === 'VECTOR');
  const names = new Set(vectors.map(v => v.name));
  const bytes = await cand.exportAsync({ ...cand.exportSettings[0] });
  const sha = sha256(bytes);
  return {
    source: CFG.sourceId, createdNodeIds: created, mutatedNodeIds: [cand.id, orig.id],
    board: { id: board.id, name: board.name, x: board.x, y: board.y, w: board.width, h: board.height },
    original: { id: orig.id, parent: orig.parent.id, w: orig.width, h: orig.height, locked: orig.locked },
    candidate: { id: cand.id, parent: cand.parent.id, children: cand.children.length, vectors: vectors.length, uniqueNames: names.size, w: cand.width, h: cand.height,
      exportBytes: bytes.length, exportSha256: sha, matchesLocalCandidate: sha === CFG.expectedSha && bytes.length === CFG.expectedBytes },
  };
};
const results = [];
for (const cfg of CFGS) {
  try { results.push(await build(cfg)); }
  catch (e) { results.push({ source: cfg.sourceId, error: String(e && e.message || e) }); break; }
}
return { results };
