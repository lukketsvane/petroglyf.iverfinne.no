import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const template = readFileSync(new URL('../scripts/figma_board_template.js', import.meta.url), 'utf8');
const candidateBytes = Buffer.from('<svg><path id="motif"/></svg>');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const config = {
  sourceId: 'legacy:1', title: 'Source 1', url: 'https://example.test/a', sha: sha(Buffer.from('original plate')),
  width: 100, height: 100, paths: 1, expectedBytes: candidateBytes.length, expectedSha: sha(candidateBytes),
};

function model() {
  let seq = 0;
  const nodes = new Map();
  const pageLoads = [];
  class Node {
    constructor(type, name, id = 'node-' + ++seq) {
      this.type = type;
      this.name = name;
      this.id = id;
      this.children = [];
      this.parent = null;
      this.fills = [];
      this.width = this.height = 100;
      this.x = this.y = 0;
      nodes.set(id, this);
    }
    appendChild(node) {
      if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1);
      node.parent = this;
      this.children.push(node);
    }
    remove() {
      while (this.children.length) this.children[0].remove();
      if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
      this.parent = null;
      nodes.delete(this.id);
    }
    clone() {
      const copy = new Node(this.type, this.name);
      copy.fills = this.fills;
      copy.bytes = this.bytes;
      for (const child of this.children) copy.appendChild(child.clone());
      figma.currentPage.appendChild(copy);
      return copy;
    }
    resize(w, h) { this.width = w; this.height = h; }
    findAll(predicate) { return this.children.flatMap(n => [...(predicate(n) ? [n] : []), ...n.findAll(predicate)]); }
    async loadAsync() { assert.equal(this.type, 'PAGE'); pageLoads.push(this.id); }
    async exportAsync() { return this.bytes || candidateBytes; }
  }
  const add = (parent, type, name, id) => {
    const node = new Node(type, name, id);
    parent.appendChild(node);
    return node;
  };
  const doc = new Node('DOCUMENT', 'Document');
  const canonical = add(doc, 'PAGE', 'Renamed tracing', '3:2');
  const legacy = add(doc, 'PAGE', 'Review batch legacy');
  const unrelated = add(doc, 'PAGE', 'Review batch newest');
  function makeSection(page, name, id) {
    const section = add(page, 'SECTION', name, id);
    section.resize = undefined;
    section.resizeCalls = [];
    section.resizeWithoutConstraints = (width, height) => {
      section.resizeCalls.push([width, height]);
      section.width = width;
      section.height = height;
    };
    return section;
  }
  const section = makeSection(canonical, 'Review 01');
  const figma = {
    root: doc, currentPage: canonical,
    async setCurrentPageAsync(page) { this.currentPage = page; },
    async loadFontAsync() {},
    async getNodeByIdAsync(id) { return nodes.get(id) || null; },
    createFrame() { return add(this.currentPage, 'FRAME', 'Frame'); },
    createText() { return add(this.currentPage, 'TEXT', 'Text'); },
    createPage() { throw new Error('Review import must not create pages'); },
    ungroup(group) {
      const target = group.parent;
      while (group.children.length) target.appendChild(group.children[0]);
      group.remove();
    },
  };
  const created = (target, combined) => {
    const frame = add(target, 'FRAME', 'Upload');
    const fields = [config.sourceId, '0', config.title, config.url, config.sha, config.expectedSha, String(config.expectedBytes)];
    const group = add(frame, 'GROUP', 'CANDIDATE | ' + (combined ? fields.map(encodeURIComponent).join('|') : config.sourceId));
    const vector = add(group, 'VECTOR', 'motif');
    const orig = add(combined ? add(frame, 'FRAME', 'Image wrapper') : target, 'RECTANGLE', 'Upload image');
    orig.fills = [{ type: 'IMAGE' }];
    return { frame, orig, vector, group };
  };
  async function run(cfg, sectionId = null) {
    const sandbox = Object.getPrototypeOf(async function () {}).constructor;
    return new sandbox('figma', template.replace('__CFGS__', JSON.stringify({ boards: [cfg], sectionId })))(figma);
  }
  return { add, doc, canonical, legacy, unrelated, section, makeSection, run, created, pageLoads };
}

test('moves only specified legacy upload, preserves IDs and reuses the same board after edits', async () => {
  const figma = model();
  const placement = figma.created(figma.legacy, true);
  const unrelated = figma.created(figma.unrelated, true);
  const input = { ...config, combined: true, index: 0, candidateUpload: placement.frame.id };
  const first = await figma.run(input, figma.section.id);
  const [id] = first.createdNodeIds;
  assert.ok(id, first.results[0].error);
  assert.deepEqual(first.batchRows[0], [config.sourceId, id, placement.frame.id, 1, true, config.expectedSha]);
  assert.equal(placement.orig.parent.id, id);
  assert.equal(placement.vector.parent.id, placement.frame.id);
  assert.equal(figma.section.children.length, 1);
  assert.equal(unrelated.frame.parent.id, figma.unrelated.id);
  assert.equal(figma.doc.children.length, 3);

  const repeated = await figma.run({ ...input, boardId: id }, figma.section.id);
  assert.deepEqual(repeated.batchRows, first.batchRows);
  assert.deepEqual(repeated.createdNodeIds, []);
  placement.frame.bytes = Buffer.from('edited candidate');
  const edited = await figma.run(input);
  assert.equal(edited.results[0].status, 'reused');
  assert.equal(edited.batchRows[0][4], false);
  assert.equal(placement.frame.bytes.toString(), 'edited candidate');
  assert.equal(figma.section.children.length, 1);
});

test('legacy revisions require explicit disambiguation and verify the source plate hash', async () => {
  const figma = model();
  const a = figma.add(figma.legacy, 'FRAME', 'Review / ' + config.sourceId);
  const candidate = figma.add(a, 'FRAME', 'CANDIDATE | ' + config.sourceId);
  figma.add(candidate, 'VECTOR', 'motif');
  const result = await figma.run({ ...config, boardId: a.id });
  assert.equal(result.batchRows[0][1], a.id);
  assert.equal(result.batchRows[0][4], true);
  assert.equal(a.parent.id, figma.legacy.id);
  assert.match((await figma.run({ ...config, boardId: candidate.id })).results[0].error, /different source/);
  const other = figma.add(figma.canonical, 'FRAME', 'Review / ' + config.sourceId);
  const otherCandidate = figma.add(other, 'FRAME', 'CANDIDATE | ' + config.sourceId);
  figma.add(otherCandidate, 'VECTOR', 'motif');
  const digest = figma.add(other, 'TEXT', 'Original SHA');
  digest.characters = 'SHA-256: ' + config.sha;
  assert.match((await figma.run(config)).results[0].error, /Multiple boards/);

  figma.pageLoads.length = 0;
  const exact = await figma.run({ ...config, boardId: other.id });
  assert.deepEqual(exact.batchRows[0], [config.sourceId, other.id, otherCandidate.id, 1, true, config.expectedSha]);
  assert.deepEqual(figma.pageLoads, [figma.canonical.id]);
  assert.deepEqual(exact.createdNodeIds, []);
  digest.characters = 'SHA-256: ' + '1'.repeat(64);
  assert.match((await figma.run({ ...config, boardId: other.id })).results[0].error, /plate SHA-256/);
});

test('failed verification preserves staged nodes and permits reusing the upload', async () => {
  const figma = model();
  const { frame, orig, group } = figma.created(figma.canonical, false);
  const input = { ...config, candidateUpload: frame.id, originalUpload: orig.id };
  frame.bytes = Buffer.from('incorrect upload');
  const failed = await figma.run(input, figma.section.id);
  assert.match(failed.results[0].error, /differs/);
  assert.deepEqual(figma.canonical.children, [figma.section, frame, orig]);
  assert.equal(group.parent, frame);
  assert.equal(figma.section.children.length, 0);
  frame.bytes = candidateBytes;
  assert.equal((await figma.run(input)).batchRows[0][4], true);
  assert.equal((await figma.run(input)).createdNodeIds.length, 0);
});

test('expands only the necessary section dimensions without resizing existing children', async () => {
  const figma = model();
  const prior = figma.add(figma.section, 'FRAME', 'Prior work');
  prior.x = 40;
  prior.y = 25;
  prior.resize(123, 456);
  figma.section.width = 1800;
  const placement = figma.created(figma.canonical, true);
  const input = { ...config, combined: true, index: 0, candidateUpload: placement.frame.id };
  const result = await figma.run(input, figma.section.id);
  assert.equal(result.batchRows[0][4], true, result.results[0].error);
  assert.deepEqual(figma.section.resizeCalls, [[1800, result.results[0].board.y + result.results[0].board.h + 32]]);
  assert.deepEqual([prior.x, prior.y, prior.width, prior.height], [40, 25, 123, 456]);

  const roomy = model();
  roomy.section.width = roomy.section.height = 5000;
  const other = roomy.created(roomy.canonical, true);
  const next = await roomy.run({ ...input, candidateUpload: other.frame.id }, roomy.section.id);
  assert.equal(next.batchRows[0][4], true, next.results[0].error);
  assert.deepEqual(roomy.section.resizeCalls, []);
});

test('accepts explicit placements in a direct intake section and rejects deeper artwork wrappers', async () => {
  const figma = model();
  const incoming = figma.add(figma.canonical, 'SECTION', 'Incoming plate uploads');
  const artwork = figma.add(incoming, 'FRAME', 'Existing artwork');
  const nested = figma.created(artwork, true);
  const input = { ...config, combined: true, index: 0 };
  const rejected = await figma.run({ ...input, candidateUpload: nested.frame.id });
  assert.match(rejected.results[0].error, /pending candidate upload/);
  const placement = figma.created(incoming, true);
  const accepted = await figma.run({ ...input, candidateUpload: placement.frame.id }, figma.section.id);
  assert.equal(accepted.batchRows[0][4], true, accepted.results[0].error);
  assert.equal(nested.frame.parent, artwork);
  assert.equal(placement.frame.parent.parent, figma.section);
});

test('routes new boards to the live intake section and falls back for older copies', async () => {
  for (const live of [true, false]) {
    const figma = model();
    const target = live ? figma.makeSection(figma.canonical, 'New review', '247:4') : figma.canonical;
    const upload = figma.created(figma.canonical, true);
    const input = { ...config, combined: true, index: 0, candidateUpload: upload.frame.id };
    const result = await figma.run(input);
    assert.equal(result.batchRows[0][4], true, result.results[0].error);
    assert.equal(upload.frame.parent.parent, target);
  }
});

test('rejects an overlapping archive expansion before moving uploads and supports an intake retry', async () => {
  const figma = model();
  const intake = figma.makeSection(figma.canonical, 'Intake', '247:4');
  intake.x = 2000;
  const archive = figma.add(figma.doc, 'PAGE', 'SHFA', '156:2');
  const target = figma.makeSection(archive, 'Archive section');
  const other = figma.makeSection(archive, 'Neighbor');
  other.x = 1000;
  other.y = 300;
  const upload = figma.created(figma.canonical, true);
  const input = { ...config, combined: true, index: 0, candidateUpload: upload.frame.id };
  const failed = await figma.run(input, target.id);
  assert.match(failed.results[0].error, /would overlap Neighbor.*Use intake section 247:4/);
  assert.equal(upload.frame.parent, figma.canonical);
  assert.equal(upload.orig.parent.parent, upload.frame);
  assert.deepEqual(target.children, []);
  assert.deepEqual(target.resizeCalls, []);

  const result = await figma.run(input);
  assert.equal(result.batchRows[0][4], true, result.results[0].error);
  assert.equal(upload.frame.parent.parent, intake);
  other.x = 2000;
  const repeated = await figma.run(input, target.id);
  assert.deepEqual(result.batchRows, repeated.batchRows);
  assert.deepEqual(target.children, []);
});

test('places a new board in a free archive section on a recognized page', async () => {
  const figma = model();
  const archive = figma.add(figma.doc, 'PAGE', 'Unimus', '172:2');
  const target = figma.makeSection(archive, 'Archive section');
  const neighbor = figma.makeSection(archive, 'Neighbor');
  neighbor.x = 1800;
  const upload = figma.created(figma.canonical, true);
  const result = await figma.run({ ...config, combined: true, index: 0, candidateUpload: upload.frame.id }, target.id);
  assert.equal(result.batchRows[0][4], true, result.results[0].error);
  assert.equal(upload.frame.parent.parent, target);
  assert.ok(target.x + target.width < neighbor.x);
});
