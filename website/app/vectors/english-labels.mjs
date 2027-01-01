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
    .replace(/ (fig|pl)-?0*(\d+)\b/g, (_, kind, number) => (kind === 'pl' ? ' plate ' : ' figure ') + number) // "Mallery 1893, pl12"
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
    .replace(/\bTabla (?=\d)/g, 'Table ')
    .replace(/ [·—] /g, ', ').replace(/\.—(?=\S)/g, '. ');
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

// The words of the library page for what the data hold as codes. Kinds of motif:
export const FAMILIES = {
  animal: 'Animals', human: 'People', vessel: 'Ships and boats', symbol: 'Signs and symbols', scene_or_unclassified: 'Scenes, or no name yet'
};

export const TECHNIQUES = {
  pecking: 'Pecked', engraving: 'Carved or engraved', painting: 'Painted', engraved_and_painted: 'Engraved and painted',
  incised: 'Cut in fine lines', pecked_and_incised: 'Pecked and cut in fine lines', charcoal_drawing: 'Drawn with charcoal'
};

// Who or what gave a drawing its name: "named" in collections.json.
export const NAMED = {
  source: 'Named in the source itself.',
  spot: 'The source names the figure at this spot on the rock. The outline was cut from the plan afterwards and can show its neighbour.',
  plate: 'The name was given to a whole plate or collection, so it can be wrong for this drawing.',
  archive: 'The name came with the archive picture. How it was set is not recorded.',
  model: 'Suggested by an AI model that saw a small picture of it, not checked by a person.',
  unknown: 'Who or what set this name is not recorded.'
};

// What a date hangs on: "dated" in collections.json.
export const DATED = {
  figure: 'The source gives this date for this very figure.',
  name: 'The date follows from the name above. If the name is wrong, the date is wrong too.',
  collection: 'The range is for a tradition, a region, a site or a whole collection, not for this figure alone.'
};

// The picture archives behind the archive drawings, and the kinds of picture there.
export const ARCHIVES = {
  altarockart: 'the tracing archive of Alta Museum, Norway',
  shfa: 'SHFA, the Swedish Rock Art Research Archives at the University of Gothenburg',
  unimus: 'Unimus, the photo portal of the Norwegian university museums',
  wikimedia: 'Wikimedia Commons',
  zenodo_shfa: 'the 3D data of SHFA on Zenodo',
  museovirasto_europeana: 'the collections of the Finnish Heritage Agency, through Europeana',
  kuas_europeana: 'the collections of the Danish heritage agency, through Europeana',
  digitaltmuseum: 'the collections of Bohuslän Museum, Sweden',
  europeana: 'the collections of the Museum of World Culture, Sweden, through Europeana'
};
// In tables, in front of the number of the picture.
export const ARCHIVE_PICTURES = {
  altarockart: 'Alta Museum tracing', shfa: 'SHFA image', unimus: 'Unimus picture', wikimedia: 'Wikimedia Commons picture',
  zenodo_shfa: 'SHFA 3D data, Zenodo', digitaltmuseum: 'Bohuslän Museum picture',
  museovirasto_europeana: 'Finnish Heritage Agency, Europeana item', kuas_europeana: 'Danish heritage agency, Europeana item',
  europeana: 'Museum of World Culture, Europeana item'
};
export const PICTURE_KINDS = {bw_tracing: 'a tracing', rubbing_frottage: 'a rubbing', rti_3d: 'an image of a 3D scan', svg_vector: 'an SVG file'};
