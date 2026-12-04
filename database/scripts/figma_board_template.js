// Builds or reuses source review boards and verifies each native candidate export.
// Generate the runnable script with figma_board_code.py, then run through use_figma.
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

const { boards: configs, sectionId } = __CFGS__;
const intakePageId = '3:2';
const intakeSectionId = '247:4';
const destinationPages = new Set([intakePageId, '156:2', '172:2', '184:2', '186:2', '153:2']);
const page = await figma.getNodeByIdAsync(intakePageId);
if (page?.type !== 'PAGE') throw new Error('Tracing review page 3:2 is unavailable');
const requested = await figma.getNodeByIdAsync(sectionId || intakeSectionId);
const validSection = requested?.type === 'SECTION' && requested.parent?.type === 'PAGE' &&
  destinationPages.has(requested.parent.id);
if (sectionId && !validSection) throw new Error('Expected a native destination section directly on a recognized review page');
const target = validSection && (sectionId || requested.parent.id === intakePageId) ? requested : page;
const targetPage = target.type === 'SECTION' ? target.parent : target;

const svg = { format: 'SVG', suffix: '', contentsOnly: true, svgIdAttribute: true, svgOutlineText: false, svgSimplifyStroke: false, colorProfile: 'DOCUMENT' };
const candidateName = id => 'CANDIDATE | ' + id;
const originalName = id => 'ORIGINAL | ' + id;
const boardName = id => 'Review / ' + id;
const matchesSource = (node, id) => node.type === 'FRAME' && (
  node.name === boardName(id) ||
  (node.children.some(child => child.type === 'FRAME' && child.name === candidateName(id)) &&
   node.children.some(child => child.name === originalName(id)))
);
function containedFrames(container) {
  return container.children.flatMap(node => node.type === 'SECTION' ? containedFrames(node) : node.type === 'FRAME' ? [node] : []);
}
const sourceIds = new Set(configs.map(config => config.sourceId));
const indexed = new Map(Array.from(sourceIds, id => [id, new Map()]));
function indexBoard(node) {
  const identities = [
    node.name.startsWith('Review / ') ? node.name.slice('Review / '.length) : '',
    ...node.children.filter(child => child.type === 'FRAME' && child.name.startsWith('CANDIDATE | '))
      .map(child => child.name.slice('CANDIDATE | '.length)),
  ];
  for (const id of new Set(identities)) {
    if (sourceIds.has(id) && matchesSource(node, id)) indexed.get(id).set(node.id, node);
  }
}
const explicit = new Map();
const pages = new Map();
for (const config of configs.filter(item => item.boardId)) {
  const board = await figma.getNodeByIdAsync(config.boardId);
  let owner = board?.parent;
  while (owner?.type === 'SECTION') owner = owner.parent;
  if (board?.type === 'FRAME' && owner?.type === 'PAGE') {
    explicit.set(config.boardId, board);
    pages.set(owner.id, owner);
  }
}
pages.set(page.id, page);
pages.set(targetPage.id, targetPage);
const searchBySource = configs.some(config => !config.boardId);
if (searchBySource) for (const owner of figma.root.children) pages.set(owner.id, owner);
for (const owner of pages.values()) {
  await owner.loadAsync();
  if (searchBySource) for (const node of containedFrames(owner)) indexBoard(node);
}
function findBoard(config) {
  const { sourceId, boardId } = config;
  if (boardId) {
    const board = explicit.get(boardId);
    if (!board || !matchesSource(board, sourceId))
      throw new Error('Explicit board ID is missing or belongs to a different source');
    return board;
  }
  const known = indexed.get(sourceId);
  if (known.size > 1)
    throw new Error('Multiple boards for source: ' + [...known.keys()].join(', '));
  return known.values().next().value;
}
function verifyPlate(board, config) {
  const digests = board.children.filter(node => node.type === 'TEXT' && /^SHA-256:/i.test(node.characters))
    .map(node => /^SHA-256:\s*([0-9a-f]{64})\s*$/i.exec(node.characters)?.[1]?.toLowerCase());
  if (digests.some(digest => digest !== config.sha.toLowerCase()))
    throw new Error('Board source plate SHA-256 does not match the prepared source: ' + board.id);
}
function inspectCandidate(node, config) {
  if (node?.type !== 'FRAME' || Math.abs(node.width - config.width) > 0.01 || Math.abs(node.height - config.height) > 0.01)
    throw new Error('Candidate frame does not match the native dimensions');
  const names = new Set(node.children.map(child => child.name));
  if (!node.children.length || node.children.some(child => child.type !== 'VECTOR') || names.size !== node.children.length)
    throw new Error('Candidate must contain independently named vectors only');
}
async function receipt(board, config, created, original) {
  verifyPlate(board, config);
  const candidates = board.children.filter(child => child.type === 'FRAME' && child.name === candidateName(config.sourceId));
  if (candidates.length !== 1) throw new Error('Existing board has no unique candidate frame: ' + board.id);
  const candidate = candidates[0];
  inspectCandidate(candidate, config);
  const bytes = await candidate.exportAsync(svg);
  const sha = sha256(bytes);
  const verified = sha === config.expectedSha && bytes.length === config.expectedBytes && candidate.children.length === config.paths;
  return {
    source: config.sourceId, status: created ? 'created' : 'reused',
    createdNodeIds: created || [], mutatedNodeIds: created ? [candidate.id, original.id] : [],
    board: { id: board.id, name: board.name, x: board.x, y: board.y, w: board.width, h: board.height },
    original: original ? { id: original.id, parent: original.parent.id, w: original.width, h: original.height, locked: original.locked } : null,
    candidate: { id: candidate.id, parent: board.id, children: candidate.children.length, vectors: candidate.children.length,
      uniqueNames: candidate.children.length, w: candidate.width, h: candidate.height, exportBytes: bytes.length,
      exportSha256: sha, matchesLocalCandidate: verified },
  };
}

const image = node => Array.isArray(node.fills) && node.fills.some(fill => fill.type === 'IMAGE');
function uploadAllowed(node) {
  const parent = node?.parent;
  return (parent?.type === 'PAGE' && (parent.id === page.id || parent.name.startsWith('Review batch '))) ||
    (parent?.type === 'SECTION' && parent.parent?.id === page.id);
}
function unpack(config, frame) {
  if (!uploadAllowed(frame) || frame.type !== 'FRAME') throw new Error('Expected an explicit pending candidate upload on the canonical or legacy review page');
  const prefix = 'CANDIDATE | ';
  const groups = frame.children.filter(node => node.type === 'GROUP' && node.name.startsWith(prefix));
  if (groups.length !== 1) throw new Error('Expected one candidate group in the upload');
  const group = groups[0];
  if (config.combined) {
    const fields = group.name.slice(prefix.length).split('|').map(decodeURIComponent);
    const expected = [config.sourceId, String(config.index), config.title, config.url, config.sha, config.expectedSha, String(config.expectedBytes)];
    if (fields.length !== expected.length || fields.some((value, i) => value !== expected[i]))
      throw new Error('Combined upload metadata does not match the prepared source');
    const originals = frame.children.filter(node => node !== group).flatMap(node => [node, ...(typeof node.findAll === 'function' ? node.findAll(image) : [])]).filter(image);
    if (originals.length !== 1) throw new Error('Expected one original image in the combined upload');
    const original = originals[0];
    for (let node = original; node.parent !== frame; node = node.parent) {
      if (node.parent.children.length !== 1) throw new Error('Original image wrapper contains additional content');
    }
    let wrapper = original;
    while (wrapper.parent !== frame) wrapper = wrapper.parent;
    if (frame.children.length !== 2) throw new Error('Combined upload contains additional content');
    return { group, original, wrapper };
  }
  if (frame.children.length !== 1 || group.name !== candidateName(config.sourceId))
    throw new Error('Separate upload has an unexpected candidate group');
  return { group };
}
function prepareCandidate(frame, group) {
  figma.ungroup(group);
  frame.fills = [];
  frame.clipsContent = false;
  frame.exportSettings = [svg];
}
function checkUpload(config, frame, group) {
  if (Math.abs(frame.width - config.width) > 0.01 || Math.abs(frame.height - config.height) > 0.01 ||
      group.children.length !== config.paths || group.children.some(node => node.type !== 'VECTOR'))
    throw new Error('Candidate upload does not match the native dimensions or vector count');
}
function sectionSize(section, x, y, boardW, boardH) {
  const width = Math.max(section.width, x + boardW + 32);
  const height = Math.max(section.height, y + boardH + 32);
  const occupied = [{ x: section.x + x, y: section.y + y, width: boardW, height: boardH }];
  if (width > section.width)
    occupied.push({ x: section.x + section.width, y: section.y, width: width - section.width, height });
  if (height > section.height)
    occupied.push({ x: section.x, y: section.y + section.height, width: section.width, height: height - section.height });
  const neighbor = section.parent.children.find(node => node.type === 'SECTION' && node.id !== section.id &&
    occupied.some(rect => rect.x < node.x + node.width && node.x < rect.x + rect.width &&
      rect.y < node.y + node.height && node.y < rect.y + rect.height));
  if (neighbor)
    throw new Error('Destination section would overlap ' + neighbor.name + ' (' + neighbor.id + '). Use intake section ' + intakeSectionId + ' or a section with more room.');
  return { width, height };
}
const INK = { r: 0.0941176488995552, g: 0.0941176488995552, b: 0.10588235408067703 };
async function build(config) {
  let board = findBoard(config);
  if (board) return receipt(board, config, null, board.children.find(child => child.name === originalName(config.sourceId)));

  const frame = await figma.getNodeByIdAsync(config.candidateUpload);
  const { group, original } = unpack(config, frame);
  const orig = original || await figma.getNodeByIdAsync(config.originalUpload);
  if (!orig || !image(orig) || (!config.combined && orig.parent?.id !== frame.parent?.id))
    throw new Error('Original upload is not an image associated with the candidate upload');
  if (config.combined && (Math.abs(orig.width - config.width) > 0.01 || Math.abs(orig.height - config.height) > 0.01))
    throw new Error('Combined upload original is not at native dimensions');
  checkUpload(config, frame, group);
  await figma.setCurrentPageAsync(page);

  // Validate a disposable copy before moving either native upload or changing its geometry.
  const preview = frame.clone();
  try {
    const copy = unpack(config, preview);
    if (copy.original) {
      copy.wrapper.remove();
    }
    preview.name = candidateName(config.sourceId);
    prepareCandidate(preview, copy.group);
    inspectCandidate(preview, config);
    const bytes = await preview.exportAsync(svg);
    if (bytes.length !== config.expectedBytes || sha256(bytes) !== config.expectedSha)
      throw new Error('Upload export differs from the prepared SVG; original uploads are untouched');
  } finally {
    preview.remove();
  }
  await figma.loadFontAsync({ family: 'Inter', style: 'Bold' });
  await figma.loadFontAsync({ family: 'Inter', style: 'Medium' });
  // Check the destination for a board added while the preview was exporting.
  for (const node of target.children) {
    if (matchesSource(node, config.sourceId)) indexed.get(config.sourceId).set(node.id, node);
  }
  board = findBoard(config);
  if (board) return receipt(board, config, null, board.children.find(child => child.name === originalName(config.sourceId)));
  // A parallel import can consume the pending nodes while the preview is exporting.
  const current = unpack(config, frame);
  if ((current.original && current.original.id !== orig.id) ||
      (!current.original && orig.parent?.id !== frame.parent?.id))
    throw new Error('Original upload moved during verification');
  checkUpload(config, frame, current.group);
  const W = config.width, H = config.height, PAD = 24, GAP = 40, TOP = 145;
  const boardW = Math.max(1400, PAD + W + GAP + W + PAD), notesTop = TOP + H + 28;
  const y = Math.max(0, ...target.children.filter(node => node.id !== frame.id && node.id !== orig.id).map(node => node.y + node.height)) + 280;
  const boardH = notesTop + 2 * 24 + 22;
  const x = target.type === 'SECTION' ? 32 : 0;
  const size = target.type === 'SECTION' ? sectionSize(target, x, y, boardW, boardH) : null;
  board = figma.createFrame();
  let startedMoving = false;
  const created = [board.id];
  try {
    target.appendChild(board);
    board.name = boardName(config.sourceId);
    board.resize(boardW, boardH);
    board.x = x;
    board.y = y;
    board.fills = [{ type: 'SOLID', color: { r: 0.9607843160629272, g: 0.9607843160629272, b: 0.95686274766922 } }];
    board.clipsContent = false;
    const addText = (chars, style, size, x, textY, width) => {
      const t = figma.createText();
      board.appendChild(t);
      created.push(t.id);
      t.fontName = { family: 'Inter', style };
      t.fontSize = size;
      t.characters = chars;
      t.fills = [{ type: 'SOLID', color: INK }];
      t.textAutoResize = 'HEIGHT';
      t.resize(width, t.height);
      t.x = x;
      t.y = textY;
    };
    const full = boardW - 2 * PAD;
    addText(config.title, 'Bold', 32, PAD, 16, full);
    addText(config.sourceId, 'Medium', 16, PAD, 60, full);
    addText('01 / Original plate (locked)', 'Bold', 18, PAD, 112, W);
    addText('02 / Candidate composition · ' + config.paths + ' editable paths', 'Bold', 18, PAD + W + GAP, 112, W);
    addText('Source: ' + config.url + '  |  Native frame: ' + W + ' × ' + H + ' px', 'Medium', 15, PAD, notesTop, full);
    addText('SHA-256: ' + config.sha, 'Medium', 15, PAD, notesTop + 24, full);

    startedMoving = true;
    board.appendChild(orig);
    orig.name = originalName(config.sourceId);
    if (orig.width !== W || orig.height !== H) orig.resize(W, H);
    orig.x = PAD;
    orig.y = TOP;
    orig.locked = true;
    board.appendChild(frame);
    frame.name = candidateName(config.sourceId);
    frame.x = PAD + W + GAP;
    frame.y = TOP;
    if (config.combined && current.wrapper !== orig) current.wrapper.remove();
    prepareCandidate(frame, current.group);
    if (size && (size.width > target.width || size.height > target.height))
      target.resizeWithoutConstraints(size.width, size.height);
    indexBoard(board);
    return await receipt(board, config, created, orig);
  } catch (error) {
    if (!startedMoving) board.remove();
    else throw new Error('Preserved board ' + board.id + ' and its current contents: ' + error.message);
    throw error;
  }
}
const results = [], batchRows = [], createdNodeIds = [];
for (const config of configs) {
  try {
    const result = await build(config);
    results.push(result);
    const { board, candidate } = result;
    batchRows.push([config.sourceId, board.id, candidate.id, candidate.vectors, candidate.matchesLocalCandidate, candidate.exportSha256]);
    if (result.status === 'created') createdNodeIds.push(board.id);
  } catch (error) {
    const message = String(error?.message || error);
    results.push({ source: config.sourceId, error: message });
    batchRows.push([config.sourceId, null, null, 0, false, message]);
  }
}
return { results, batchRows, createdNodeIds };
