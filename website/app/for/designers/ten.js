import {drawing, index, meta} from '../../library';
import {SITE} from '../../site.mjs';
import {ARCHIVES, englishCaption, formatDateRange} from '../../vectors/english-labels.mjs';
import {collections, resolveMeta} from '../../vectors/search.mjs';
import {workbook, zipPieces} from '../../vectors/zip.mjs';

// Deer and elk from ten countries, each chosen by eye, in the order they stand on the stone.
export const TEN = [
  'unimus-um-13120529-c6', 'minateda-breuil1920-p050-m03', 'sc-pictish-p226-c532', 'kalbak-tash-kubarev-w2-p304-01', 'namforsen-laxon-g1a-p033-01',
  'ind93-w1-p143-02', 'naquane-naq1-d4', 'eurasia-geghama1971-p076-04', 'ca-sher1980-p098-16', 'fdg-1910-t364-m01'
];
export const ZIP = 'petroglyf-ten-deer.zip';

// What the window of a drawing says about it, in the same words.
export function facts(id) {
  const {dateFrom, dateTo, locator} = resolveMeta(meta, id), [, , group] = index.records.find(record => record[0] === id);
  const [, museum, number] = id.match(/^unimus-([a-z]+)-(\d+)-/) || []; // an archive, where the number of the picture is the source
  const {source} = collections[group], author = locator.split(/\W/)[0]; // of several books, the drawing is from the one by this author
  return {
    ...drawing(id),
    when: formatDateRange(dateFrom, dateTo).replace('–', ' to ').replace(/\b(\d),(\d{3})\b/g, '$1$2'),
    source: number ? `Picture ${museum.toUpperCase()} ${number} in ${ARCHIVES.unimus}` : source.split('; ').find(book => book.startsWith(author)) ?? source,
    page: number ? '' : englishCaption(locator).replace(/(, fig-\d+\.jpg, w2|,) motif \d+$/, ''), address: SITE + '/vectors/?inspect=' + id
  };
}

// The ten as SVG files like those of the library page, and a table.
export function zip() {
  const files = TEN.map(facts).map(({box, d, rule, ...fact}) => ({
    ...fact, file: `deer-${fact.country.toLowerCase().replaceAll(' ', '-')}-${fact.id}.svg`,
    svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}"><path d="${d}" fill="#000000" fill-rule="${rule}"/></svg>`
  }));
  const table = workbook(files.map(({file, country, place, when, source, page, address}) => ({file, country, place, when, 'drawn from': source, page, address})));
  return new Blob(zipPieces([...files.map(({file, svg}) => [file, svg]), ['sources.xlsx', table]]), {type: 'application/zip'});
}
