import {deflateSync} from 'node:zlib';
import {drawing, meta} from '../../library';
import {SITE} from '../../site.mjs';

// Whole figures that a class can argue about, each chosen by eye, in the order they stand on the sheet.
const TWELVE = ['hr_68a8103474fd_001', 'ca-sher1980-p198-03', 'nubia-verner-p083-06', 'bom08-p372-03', 'aspeberget-moyano-0242dfb62a', 'sc-pictish-p224-c165',
  'naquane-naq1-a3', 'aspeberget-moyano-777352061a', 'onega-tul22-p05-003', 'whitesea-rav1938-pl04-007', 'manp3-t066-08', 'onega-pe2019-bp7-053'];
export const ASK = [['en', 'What do you see?'], ['nb', 'Hva ser du?'], ['sv', 'Vad ser du?']];
export const TELL = 'Nobody can ask the people who made them, so these names are guesses too.';
export const HEADS = ['Name in the library', 'Where', 'When'];
export const NOTES = ['Most of these dates are for a place or a style as a whole.', SITE.replace('https://', '') + '/for/teachers/'];
export const PDF = 'petroglyf-sheet.pdf';

export const yearsOf = id => meta.items[id].slice(7, 9);
export const inWords = ([from, to]) => to < 0 ? `${-from} to ${-to} BCE` : from < 0 ? `${-from} BCE to ${to} CE` : `${from} to ${to} CE`;
// A place without its number in a register. The book leaves one of the twelve between two places, and puts a question mark after one name.
const BETWEEN = {'sc-pictish-p224-c165': 'Scotland'}, DOUBTED = {'manp3-t066-08': '?'};
export const placeOf = id => BETWEEN[id] ?? drawing(id).place.replace(/ ?\d+(:\d+)?/g, '');

export const sheet = TWELVE.map(id => {
  const {name, country, ...figure} = drawing(id), place = placeOf(id);
  return {...figure, name: name[0].toUpperCase() + name.slice(1) + (DOUBTED[id] ?? ''), where: place.includes(country) ? place : `${place}, ${country}`, when: inWords(yearsOf(id))};
});

// The same two pages as a PDF, to save on a phone. Every length is in millimetres from the upper left corner of the paper.
const text = (words, x, y, size, font = 'R') => {
  if (/[^\x20-\x7e\xa0-\xff]/.test(words)) throw Error('The PDF has no letters for: ' + words);
  return `BT /${font} ${size} Tf 1 0 0 -1 ${x} ${y} Tm (${words.replace(/[\\()]/g, '\\$&')}) Tj ET`;
};
const rule = (x, y, width) => `${x} ${y} m ${x + width} ${y} l S`;
function figure({id, box, d, rule}, x, y, width, height) {
  if (/[^MLHVZ\d\s.,-]/.test(d)) throw Error('The PDF draws straight lines only: ' + id);
  const [left, top, w, h] = box.split(' ').map(Number), scale = Math.min(width / w, height / h);
  let a, b;
  const path = [...d.matchAll(/([MLHVZ])([^A-Z]*)/g)].map(([, command, numbers]) => {
    if (command === 'Z') return 'h';
    const [first, second = first] = numbers.trim().split(/[\s,]+/).map(Number);
    if (command !== 'V') a = first;
    if (command !== 'H') b = second;
    return `${a} ${b} ${command === 'M' ? 'm' : 'l'}`;
  });
  return `q ${scale} 0 0 ${scale} ${x + (width - w * scale) / 2 - left * scale} ${y + (height - h * scale) / 2 - top * scale} cm ${path.join(' ')} ${rule === 'evenodd' ? 'f*' : 'f'} Q`;
}

export function pdf() {
  const pupils = [text(ASK.map(([, words]) => words).join('   '), 15, 21, 7.4, 'B'), ...sheet.flatMap((row, i) => {
    const x = 15 + i % 3 * 63, y = 31 + Math.floor(i / 3) * 59;
    return [text(String(i + 1), x, y + 4, 5, 'B'), figure(row, x + 6, y, 42, 36), rule(x, y + 45, 54), rule(x, y + 54, 54)];
  })];
  const teacher = [text(TELL, 15, 20, 4.7, 'B'), ...HEADS.map((words, i) => text(words, [48, 99, 164][i], 30, 3.7)), rule(15, 32, 180), ...sheet.flatMap((row, i) => {
    const y = 32 + i * 17.5;
    return [text(String(i + 1), 15, y + 10, 3.7), figure(row, 22, y + 2, 22, 13.5), text(row.name, 48, y + 10, 3.7, 'B'), text(row.where, 99, y + 10, 3.7), text(row.when, 164, y + 10, 3.7), rule(15, y + 17.5, 180)];
  }), ...NOTES.map((words, i) => text(words, 15, 250 + i * 5.5, 3.7))];
  const content = lines => {
    const bytes = deflateSync(Buffer.from(['2.834646 0 0 -2.834646 0 841.89 cm .25 w .5 G', ...lines].join('\n'), 'latin1'));
    return Buffer.concat([Buffer.from(`<</Length ${bytes.length}/Filter/FlateDecode>>stream\n`), bytes, Buffer.from('\nendstream')]);
  };
  const font = name => `<</Type/Font/Subtype/Type1/BaseFont/${name}/Encoding/WinAnsiEncoding>>`;
  const page = n => `<</Type/Page/Parent 2 0 R/MediaBox[0 0 595.28 841.89]/Resources<</Font<</R 3 0 R/B 4 0 R>>>>/Contents ${n} 0 R>>`;
  const objects = ['<</Type/Catalog/Pages 2 0 R/Lang(en)>>', '<</Type/Pages/Kids[5 0 R 6 0 R]/Count 2>>', font('Helvetica'), font('Helvetica-Bold'), page(7), page(8), content(pupils), content(teacher)];
  const pieces = [Buffer.from('%PDF-1.4\n%\xe2\xe3\xcf\xd3\n', 'latin1')], starts = [];
  let length = pieces[0].length;
  objects.forEach((object, i) => {
    const piece = Buffer.concat([Buffer.from(`${i + 1} 0 obj\n`), Buffer.from(object), Buffer.from('\nendobj\n')]);
    starts.push(length);
    length += piece.length;
    pieces.push(piece);
  });
  const entries = starts.map(start => String(start).padStart(10, '0') + ' 00000 n \n').join('');
  return new Blob([...pieces, `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${entries}trailer\n<</Size ${objects.length + 1}/Root 1 0 R>>\nstartxref\n${length}\n%%EOF\n`], {type: 'application/pdf'});
}
