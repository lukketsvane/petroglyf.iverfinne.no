// A small ZIP writer for saving many drawings at once. The files are stored as they are, without compression.
const encoder = new TextEncoder();
const CRC = Uint32Array.from({length: 256}, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n;
});

function crc32(bytes) {
  let crc = -1;
  for (let i = 0; i < bytes.length; i++) crc = CRC[(crc ^ bytes[i]) & 255] ^ (crc >>> 8);
  return ~crc >>> 0;
}

// Numbers as the ZIP format writes them, the low byte first: [value, how many bytes].
function pack(...fields) {
  const out = new Uint8Array(fields.reduce((sum, [, size]) => sum + size, 0));
  let at = 0;
  for (const [value, size] of fields) for (let k = 0; k < size; k++) out[at++] = Math.floor(value / 256 ** k) & 255;
  return out;
}

// files: [[name, text or bytes], ...]. Returns the pieces of the archive, ready for new Blob(pieces).
export function zipPieces(files, when = new Date()) {
  const time = when.getHours() << 11 | when.getMinutes() << 5 | when.getSeconds() >> 1;
  const date = (when.getFullYear() - 1980) << 9 | (when.getMonth() + 1) << 5 | when.getDate();
  const pieces = [], list = [];
  let offset = 0;
  for (const [name, content] of files) {
    const path = encoder.encode(name), bytes = typeof content === 'string' ? encoder.encode(content) : content;
    // Version 2.0, names in UTF-8, stored, time, date, checksum, size twice, length of the name, nothing extra.
    const entry = [[20, 2], [0x800, 2], [0, 2], [time, 2], [date, 2], [crc32(bytes), 4], [bytes.length, 4], [bytes.length, 4], [path.length, 2], [0, 2]];
    const head = pack([0x04034b50, 4], ...entry);
    pieces.push(head, path, bytes);
    list.push(pack([0x02014b50, 4], [20, 2], ...entry, [0, 2], [0, 2], [0, 2], [0, 4], [offset, 4]), path);
    offset += head.length + path.length + bytes.length;
  }
  const size = list.reduce((sum, piece) => sum + piece.length, 0), count = list.length / 2;
  return [...pieces, ...list, pack([0x06054b50, 4], [0, 2], [0, 2], [count, 2], [count, 2], [size, 4], [offset, 4], [0, 2])];
}

const SHEETS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main', OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const PACKAGE = 'http://schemas.openxmlformats.org/package/2006', KIND = 'application/vnd.openxmlformats-officedocument.spreadsheetml';
const MARKS = {'&': '&amp;', '<': '&lt;', '>': '&gt;'};
export const WORKBOOK = KIND + '.sheet';

// rows: objects with the same keys, which become the headings. Returns the bytes of a workbook with one sheet.
// Excel opens it right in every language, while a CSV file with commas ends up in one column where the comma is the decimal sign.
// Every text stands once in the file, and a cell holds its number.
export function workbook(rows) {
  const names = Object.keys(rows[0]), strings = new Map(), widest = names.map(name => name.length);
  const cell = (value, column, row) => {
    const at = `r="${String.fromCharCode(65 + column)}${row}"`;
    if (typeof value === 'number') return `<c ${at}><v>${value}</v></c>`;
    if (!value) return '';
    if (!strings.has(value)) strings.set(value, strings.size);
    widest[column] = Math.max(widest[column], Math.min(value.length, 60));
    return `<c ${at} t="s"><v>${strings.get(value)}</v></c>`;
  };
  const lines = [names, ...rows.map(row => names.map(name => row[name]))]
    .map((values, i) => `<row r="${i + 1}">${values.map((value, column) => cell(value, column, i + 1)).join('')}</row>`).join('');
  const xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', links = `<Relationships xmlns="${PACKAGE}/relationships">`;
  const pieces = zipPieces([
    ['[Content_Types].xml', `${xml}<Types xmlns="${PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>`
      + [['workbook', 'sheet.main'], ['sheet', 'worksheet'], ['strings', 'sharedStrings']].map(([name, kind]) => `<Override PartName="/xl/${name}.xml" ContentType="${KIND}.${kind}+xml"/>`).join('') + '</Types>'],
    ['_rels/.rels', `${xml}${links}<Relationship Id="rId1" Type="${OFFICE}/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ['xl/_rels/workbook.xml.rels', `${xml}${links}<Relationship Id="rId1" Type="${OFFICE}/worksheet" Target="sheet.xml"/><Relationship Id="rId2" Type="${OFFICE}/sharedStrings" Target="strings.xml"/></Relationships>`],
    ['xl/workbook.xml', `${xml}<workbook xmlns="${SHEETS}" xmlns:r="${OFFICE}"><sheets><sheet name="Drawings" sheetId="1" r:id="rId1"/></sheets></workbook>`],
    ['xl/sheet.xml', `${xml}<worksheet xmlns="${SHEETS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>`
      + `<cols>${widest.map((width, i) => `<col min="${i + 1}" max="${i + 1}" width="${width + 2}" customWidth="1"/>`).join('')}</cols><sheetData>${lines}</sheetData></worksheet>`],
    ['xl/strings.xml', `${xml}<sst xmlns="${SHEETS}" uniqueCount="${strings.size}">${[...strings.keys()].map(text => `<si><t xml:space="preserve">${text.replace(/[&<>]/g, mark => MARKS[mark])}</t></si>`).join('')}</sst>`]
  ]);
  const bytes = new Uint8Array(pieces.reduce((sum, piece) => sum + piece.length, 0));
  pieces.reduce((at, piece) => (bytes.set(piece, at), at + piece.length), 0);
  return bytes;
}
