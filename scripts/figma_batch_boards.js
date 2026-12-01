// Builds the review boards of one batch from combined uploads (scripts/batch_run.py) and verifies each candidate export.
// Set PART and PARTS and run through use_figma (mutating) on the newest page named "Review batch ...".
const PART = 0, PARTS = 1;
function sha256(bytes) {
  const p = [];
  for (let n = 2; p.length < 64; n++) if (p.every(q => n % q)) p.push(n);
  const frac = x => ((x - Math.floor(x)) * 4294967296) >>> 0;
  const K = p.map(q => frac(Math.cbrt(q))), H = p.slice(0, 8).map(q => frac(Math.sqrt(q)));
  const len = bytes.length, pad = new Uint8Array(((len + 72) >> 6) << 6);
  pad.set(bytes); pad[len] = 128;
  const view = new DataView(pad.buffer);
  view.setUint32(pad.length - 8, Math.floor(len / 536870912));
  view.setUint32(pad.length - 4, (len * 8) >>> 0);
  const w = new Uint32Array(64), r = (x, n) => (x >>> n) | (x << (32 - n));
  for (let i = 0; i < pad.length; i += 64) {
    for (let t = 0; t < 16; t++) w[t] = view.getUint32(i + t * 4);
    for (let t = 16; t < 64; t++) w[t] = (w[t - 16] + (r(w[t - 15], 7) ^ r(w[t - 15], 18) ^ (w[t - 15] >>> 3)) + w[t - 7] + (r(w[t - 2], 17) ^ r(w[t - 2], 19) ^ (w[t - 2] >>> 10))) >>> 0;
    let [a, b, c, d, e, f, g, h] = H;
    for (let t = 0; t < 64; t++) {
      const x = (h + (r(e, 6) ^ r(e, 11) ^ r(e, 25)) + ((e & f) ^ (~e & g)) + K[t] + w[t]) >>> 0;
      const y = ((r(a, 2) ^ r(a, 13) ^ r(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
      h = g; g = f; f = e; e = (d + x) >>> 0; d = c; c = b; b = a; a = (x + y) >>> 0;
    }
    [a, b, c, d, e, f, g, h].forEach((v, k) => { H[k] = (H[k] + v) >>> 0; });
  }
  return H.map(v => v.toString(16).padStart(8, '0')).join('');
}
if (sha256(new Uint8Array([97, 98, 99])) !== 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad') throw new Error('sha256 self-test failed');

const page = figma.root.children.filter(p => p.name.startsWith('Review batch ')).pop();
await figma.setCurrentPageAsync(page);
await figma.loadFontAsync({ family: 'Inter', style: 'Bold' });
await figma.loadFontAsync({ family: 'Inter', style: 'Medium' });
const groupOf = n => n.type === 'FRAME' && n.children.find(c => c.type === 'GROUP' && c.name.startsWith('CANDIDATE | ') && c.name.split('|').length === 8);
const todo = page.children.filter(groupOf).map(frame => {
  const f = groupOf(frame).name.slice(12).split('|').map(decodeURIComponent);
  return { frame, sid: f[0], index: +f[1], title: f[2], url: f[3], sha: f[4], expected: f[5], bytes: +f[6] };
}).filter(c => c.index % PARTS === PART).sort((a, b) => a.index - b.index);
const COLUMN = 20000 * PART;
let nextY = Math.max(0, ...page.children.filter(c => c.name.startsWith('Review / ') && c.x === COLUMN).map(c => c.y + c.height + 280));
const INK = { r: 0.0941176488995552, g: 0.0941176488995552, b: 0.10588235408067703 };
const rows = [], createdNodeIds = [], started = Date.now();
for (const c of todo) {
  try {
    if (page.children.some(n => n.name === 'Review / ' + c.sid)) throw new Error('board exists');
    const frame = c.frame, group = groupOf(frame), W = frame.width, H = frame.height;
    const others = frame.children.filter(n => n !== group);
    const holds = n => Array.isArray(n.fills) && n.fills.some(f => f.type === 'IMAGE');
    const images = others.flatMap(n => (holds(n) ? [n] : []).concat('findAll' in n ? n.findAll(holds) : []));
    if (images.length !== 1) throw new Error('expected one image, found ' + images.length);
    const orig = images[0];
    const paths = group.children.length;
    if (!paths || group.children.some(n => n.type !== 'VECTOR')) throw new Error('candidate holds non-vectors');
    if (Math.abs(orig.width - W) > 0.01 || Math.abs(orig.height - H) > 0.01) throw new Error('image is ' + orig.width + 'x' + orig.height);

    const PAD = 24, GAP = 40, TOP = 145;
    const boardW = Math.max(1400, PAD + W + GAP + W + PAD), notesTop = TOP + H + 28;
    const board = figma.createFrame();
    board.name = 'Review / ' + c.sid;
    board.x = COLUMN; board.y = nextY;
    board.resize(boardW, notesTop + 2 * 24 + 22);
    board.fills = [{ type: 'SOLID', color: { r: 0.9607843160629272, g: 0.9607843160629272, b: 0.95686274766922 } }];
    board.clipsContent = false;
    nextY += board.height + 280;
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
    };
    const full = boardW - 2 * PAD;
    text(c.title, 'Bold', 32, PAD, 16, full);
    text(c.sid, 'Medium', 16, PAD, 60, full);
    text('01 / Original plate (locked)', 'Bold', 18, PAD, 112, W);
    text('02 / Candidate composition · ' + paths + ' editable paths', 'Bold', 18, PAD + W + GAP, 112, W);
    text('Source: ' + c.url + '  |  Native frame: ' + W + ' × ' + H + ' px', 'Medium', 15, PAD, notesTop, full);
    text('SHA-256: ' + c.sha, 'Medium', 15, PAD, notesTop + 24, full);

    board.appendChild(orig);
    orig.name = 'ORIGINAL | ' + c.sid;
    orig.x = PAD; orig.y = TOP;
    orig.locked = true;
    board.appendChild(frame);
    frame.name = 'CANDIDATE | ' + c.sid;
    frame.x = PAD + W + GAP; frame.y = TOP;
    figma.ungroup(group);
    for (const n of frame.children.filter(n => n.type !== 'VECTOR')) n.remove(); // empty import wrappers of the image
    frame.fills = [];
    frame.clipsContent = false;
    frame.exportSettings = [{ format: 'SVG', suffix: '', contentsOnly: true, svgIdAttribute: true, svgOutlineText: false, svgSimplifyStroke: false, colorProfile: 'DOCUMENT' }];
    const out = await frame.exportAsync({ ...frame.exportSettings[0] });
    const sha = sha256(out);
    createdNodeIds.push(board.id);
    rows.push([c.sid, board.id, frame.id, paths, sha === c.expected && out.length === c.bytes, sha]);
  } catch (e) {
    rows.push([c.sid, null, null, 0, false, String(e && e.message || e).slice(0, 160)]);
  }
}
return { batchRows: rows, createdNodeIds, ms: Date.now() - started };
