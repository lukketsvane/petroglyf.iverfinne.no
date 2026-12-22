export function englishPlace(site) {
  return (site || '')
    .replace(/^Land: Sverige, Län: (.*), Kommun: (.*), Socken: (.*), Ort: (.*)$/, '$4, $3 Parish, $2 Municipality, $1 County, Sweden')
    .replace(/^Enligt AB Flygtrafik Bengtsfors: "Tanum Vitlycke hällristn\. vid stugan Bohuslän"\.$/, 'Vitlycke, Tanum, Bohuslän — rock carvings by the cottage (AB Flygtrafik Bengtsfors)')
    .replace('Aspeberget Tanum baksidan', 'Aspeberget Tanum (reverse side)')
    .replace(/^Hällristning - avritning\s+Fröskog/, 'Fröskog — drawing of a rock carving')
    .replace(/^Ort: Torrböle/, 'Torrböle')
    .replace(/\bTillæg V /, 'Appendix V ')
    .replace(/\bRoccia (?=\d)/g, 'Rock ')
    .replace('soutbhern Nevada', 'southern Nevada');
}

export function englishRegion(region) {
  return englishPlace(region).replace(/s? län\b/, ' County');
}

const tracingNotes = new Map([
  ['Fornlämning', 'Archaeological site'],
  ['Foto etter kalkering.', 'Photograph of a tracing.'],
  ['Helleristning, tegnet i blekk, kopi', 'Copy of an ink drawing of a rock carving'],
  ['Helleristningene på Ausevik. Kalkering.', 'Tracing of the rock carvings at Ausevik.'],
  ['Tegning av helleristning', 'Drawing of a rock carving'],
  ['Nedskalering av kalkering av helleristningene på Stykket.', 'Reduced-scale tracing of the rock carvings at Stykket.'],
  ['Kalkering av ristningar i Vingelva av Vingen.', 'Tracing of the rock carvings at Vingelva, Vingen.'],
  ['Kalkering av helleristninger: skipsfigurer og skålgroper', 'Tracing of ships and cup marks'],
  ['Kalkering av helleristninger: skipsfigurer, menneskefigurer og skålgroper.', 'Tracing of ships, human figures and cup marks.'],
  ['Kalkering av helleristninger: skipsfigurer, mulig menneskefigur og skålgroper', 'Tracing of ships, a possible human figure and cup marks'],
  ['Gärstad, Rystads socken, hällristningar', 'Gärstad, Rystad Parish, rock carvings']
]);

export function englishCaption(value) {
  if (tracingNotes.has(value)) return tracingNotes.get(value);
  return englishPlace(value)
    .replace(/^Helleristninger\. Kalkering/, 'Rock carvings. Tracing')
    .replace(/(Rolvsøyveien \d+) og (\d+)/, '$1 and $2')
    .replace('Helleristning kalkering', 'rock carving tracing')
    .replace(/^Helleristningene på Hell /, 'Rock carvings at Hell ')
    .replace(/^Kalkering Strand /, 'Tracing, Strand ')
    .replace(/ kalkering (?=\d)/, ' tracing ')
    .replace('Helleristning imellem Allinge og Sandvig', 'Rock carving between Allinge and Sandvig')
    .replace('Helleristning ved Allinge', 'Rock carving near Allinge')
    .replace('Helleristning nord for Allinge', 'Rock carving north of Allinge')
    .replace('Helleristning paa “Haldene” ved Brogaard i Olsker Sogn', 'Rock carving at “Haldene” near Brogaard in Olsker Parish')
    .replace('(nu ødelagt)', '(now destroyed)')
    .replace(/\b(Tanum|Brastad)s (?=Härad|Socken|och Lyse)/g, '$1 ')
    .replace(/\bHärad\b/g, 'District')
    .replace(/\boch (?=(?:Socken|Brastad|Bottna|Lyse|Tunge)\b)/g, 'and ')
    .replace(/\b[Ss]ocken\b/g, 'Parish')
    .replace(/\bSocknar\b/g, 'Parishes')
    .replace(/\bTafel (?=[\dIVXLCDMl])/g, 'Plate ')
    .replace(/\bAbb\. (?=\d)/g, 'Fig. ')
    .replace(/\bAbbildung (?=\d)/g, 'Figure ')
    .replace(/\bFotografía (?=\d)/g, 'Photograph ')
    .replace(/\bscheda (?=NAQ)/g, 'record ')
    .replace(/\bZona (?=\d)/g, 'Zone ')
    .replace(/\bTabla (?=\d)/g, 'Table ');
}

function collectionLabel(label) {
  return label
    .replace('Skandinaviens hällristningar', 'Scandinavian rock carvings')
    .replace('Försök till förklaringar öfver hällristningar', 'Interpretations of rock carvings')
    .replace('Bohuslän Hällristningar', 'Bohuslän rock carvings')
    .replace('Tafeln ', 'Plates ')
    .replace('Steine ', 'Stones ');
}

export function englishCollection(group) {
  const {archive} = group;
  return {
    ...group,
    label: collectionLabel(group.label),
    archive: archive && {...archive, label: collectionLabel(archive.label)}
  };
}

export function isValidDate(value) {
  return Number.isInteger(value) && value >= -100000 && value <= 2050 && value !== -9999 && value !== -99999;
}

const ancientYear = new Intl.NumberFormat('en');
function yearLabel(year) {
  if (year === 0) return 'BCE/CE boundary';
  return year < 0 ? ancientYear.format(-year) + ' BCE' : year + ' CE';
}

export function formatDateRange(from, to) {
  if (!isValidDate(from)) return isValidDate(to) ? 'Up to ' + yearLabel(to) : '';
  if (!isValidDate(to)) return 'From ' + yearLabel(from);
  if (from === to) return yearLabel(from);
  if (from === 0 || to === 0) return yearLabel(from) + ' to ' + yearLabel(to);
  return yearLabel(from) + '–' + yearLabel(to);
}
