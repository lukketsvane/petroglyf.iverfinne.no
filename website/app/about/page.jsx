import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Link from 'next/link';
import {countries, countryName, drawing, drawingsWhere, find, index, meta, number, pointOf, version} from '../library';
import {pageMeta} from '../share.mjs';
import {MAKER, REPO, SITE} from '../site.mjs';
import {collections} from '../vectors/search.mjs';
import {Counts, Part, Refer, Report, Row, Stand} from '../for/reading';
import {Stone} from '../for/walkers/go';
import Ways from '../for/ways';
import plate from './plate-1848.webp';

const description = 'Who made Petroglyf, how the drawings of rock art in it were made, and how far to trust their names, dates and places.';
export const metadata = pageMeta('About Petroglyf', description, 'about');

const json = (...path) => JSON.parse(readFileSync(join(process.cwd(), ...path), 'utf8'));
// The same carving at Vitlycke, drawn three times. The last one has an empty margin, which is left out here so that all three stand equally tall.
const THREE = [['shfa-111040-c122', 'Book of 1848'], ['baltzer1911-p070-033', 'Book of 1911'], ['hr_d87e5b3c4aed_005', 'On plastic, 2015', {box: '122 122 534 867'}]];
// Countries with well known rock art that had no drawing here when this was written. Those that get one leave the sentence.
const WANTED = ['CN', 'SD', 'MA', 'NE', 'TD', 'ML', 'ZW', 'TZ', 'BO', 'TR', 'AZ', 'ID'];
const THIN = ['CN', 'CA', 'SA', 'DZ', 'MN'];
const list = words => words.slice(0, -1).join(', ') + ' and ' + words.at(-1);
const inHundred = (n, all) => Math.round(n / all * 100);
const record = (words, file) => <a href={`${REPO}/blob/${version.commit}/database/research/${file}`}>{words}</a>;
const SECTIONS = [['made', 'How they were made'], ['names', 'Names'], ['dates', 'Dates'], ['places', 'Places'], ['numbers', 'Numbers'], ['missing', 'What is missing'],
  ['use', 'What you may do'], ['refer', 'How to refer to it'], ['wrong', 'Mistakes and removal']];

// Every drawing with a date is a thin line from its earliest to its latest year, in three groups by the length of that line.
const LEFT = -12000;
function Ages({rows}) {
  const groups = [[0, 'Under 2,000 years'], [2000, '2,000 to 5,000 years'], [5000, 'Over 5,000 years']].map(([from, name], i, all) => {
    const ranges = new Map();
    for (const row of rows) {
      const length = row[8] - row[7];
      if (length >= from && length < (all[i + 1]?.[0] ?? Infinity)) ranges.set(row[7] + ' ' + row[8], (ranges.get(row[7] + ' ' + row[8]) || 0) + 1);
    }
    let count = 0;
    const d = [...ranges].map(([years, n]) => [...years.split(' ').map(Number), n]).sort((a, b) => a[1] - a[0] - b[1] + b[0] || a[0] - b[0])
      .map(([start, end, n]) => `M${Math.max(start, LEFT)} ${(count += n) - n}H${end}v${n}H${Math.max(start, LEFT)}z`).join('');
    return {name, count, d};
  });
  return <figure className="rd-ages">
    <figcaption><strong>How wide are the ranges?</strong></figcaption>
    <div style={{gridTemplateRows: groups.map(({count}) => count + 'fr').join(' ')}}>
      {groups.map(({name, count, d}) => <div key={name}>
        <p>{name} wide<small>{inHundred(count, rows.length)} in 100 drawings</small></p>
        <svg viewBox={`${LEFT} 0 14000 ${count}`} preserveAspectRatio="none" aria-hidden="true"><path d={d}/></svg>
      </div>)}
    </div>
    <ol aria-hidden="true"><li>10,000 BCE</li><li>5,000 BCE</li><li>1 CE</li></ol>
    <p>Each drawing with a date is a thin line from the earliest to the latest year it may be from. The right edge is the year 2000. A few ranges begin further back than the left edge.</p>
  </figure>;
}

export default async function Page() {
  const rows = Object.values(meta.items), dated = rows.filter(row => row[7] != null), placed = rows.filter(row => row[9] != null);
  const ranges = new Set(dated.map(row => row[7] + ' ' + row[8])).size;
  const points = placed.map(pointOf).reduce((found, point) => found.set(point, (found.get(point) || 0) + 1), new Map());
  const nameless = await find({scope: 'nameless'}), named = index.total - nameless.count;
  const vague = (await find({family: 'scene_or_unclassified'})).count - nameless.count;
  const each = index.records.filter(([id, , group]) => collections[group]?.dated === 'figure' && meta.items[id][7] != null).length;
  const counted = Object.fromEntries(countries), homeless = code => rows.filter(row => meta.countries[row[0]] === code).length;
  const review = json('..', 'database', 'research', 'results', 'legibility-20261209.json');
  const {names_taken_away: taken, kept} = json('..', 'database', 'research', 'results', 'names-withdrawn-20270101.json');
  const {changed} = json('..', 'database', 'research', 'results', 'places-settled-20270101.json');
  const redated = json('..', 'database', 'research', 'results', 'dates-settled-20270101.json'), template = redated.rows.filter(({was}) => was.from === -1300 && was.to === -1100);
  const [held, waiting] = ['not-rock-art', 'custodians'].map(name => json('..', 'database', 'research', 'tracing-holds', name + '.json').flatMap(entry => entry.ids).length);
  const [clear, unclear, copies] = ['discernible', 'not_discernible', 'duplicate'].map(key => review[key].filter(id => meta.items[id]).length);
  const register = json('atlas', 'register.json').rows.length;
  const [first] = THREE, old = drawing(first[0]);
  const dataset = {
    '@context': 'https://schema.org', '@type': 'Dataset', name: 'Petroglyf', description: `${number(index.total)} drawings of rock carvings and rock paintings, and ${number(register)} rock art places in the Nordic countries.`,
    url: SITE, creator: {'@type': 'Person', name: MAKER}, version: version.commit, isAccessibleForFree: true,
    distribution: [['petroglyf.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'], ['petroglyf-drawings.csv', 'text/csv'], ['petroglyf-nordic-places.geojson', 'application/geo+json']]
      .map(([file, encodingFormat]) => ({'@type': 'DataDownload', contentUrl: `${SITE}/data/${file}`, encodingFormat}))
  };
  return <main className="rd">
    <script type="application/ld+json" dangerouslySetInnerHTML={{__html: JSON.stringify(dataset).replace(/</g, '\\u003c')}}/>
    <Stand drawings={THREE} across={3} phone={3}/>
    <div className="rd-wrap">
      <h1>One carving, three drawings</h1>
      <p className="rd-lead">This figure with a raised axe is carved in the rock at Vitlycke in western Sweden. It was drawn for a book in 1848, for another book in 1911, and on plastic laid over the stone in 2015. All three drawings are in this library, and no two of them agree.</p>
      <p className="rd-lead">Petroglyf is a free library of {number(index.total)} drawings like these, from {countries.length} countries and territories, with a map of the places. It is made by {MAKER}. Every drawing is somebody’s reading of a rock. This page says how the drawings got here and how far to trust them.</p>
      <ul className="rd-jump">{SECTIONS.map(([id, words]) => <li key={id}><a href={'#' + id}>{words}</a></li>)}</ul>

      <Part id="made" title="How were the drawings made?">
        <p>We traced nothing from the rock itself. A computer program cut almost every outline out of a picture that somebody else had made.</p>
        <figure className="rd-cut">
          <div><img src={plate.src} width={plate.width} height={plate.height} alt="A figure on a printed page, with a dot in the middle of its round body."/>
          <svg viewBox={`-30 -27 ${plate.width} ${plate.height}`} role="img" aria-label="The outline of the same figure, without the dot."><path d={old.d} fillRule={old.rule}/></svg></div>
          <figcaption>Left, the figure on the page of 1848. Right, what the program kept. The dot in the body is gone.</figcaption>
        </figure>
        <p>The program keeps the dark ink and the holes in it. It drops small specks. It can join figures that touch and split figures that are broken. It keeps no depth, no colour, no order of lines and hardly ever a real size. And it repeats whatever the first person saw, left out or got wrong.</p>
        <Counts rows={[
          [drawingsWhere('kind', 'book'), 'from books, articles and theses'],
          [drawingsWhere('kind', 'archive'), 'from picture archives on the internet, most of them Swedish and Norwegian'],
          [drawingsWhere('kind', 'survey'), 'from survey reports on Bohuslän in Sweden'],
          [drawingsWhere('kind', 'model'), 'from a map of Aspeberget in Sweden, made from 3D scans'],
          [drawingsWhere('kind', 'catalogue'), 'from a Portuguese catalogue']
        ].filter(([n]) => n)}/>
        <p>In December 2026 an AI model looked at {number(clear + unclear + copies)} of the drawings. It could tell what {number(clear)} of them show. In {number(unclear)} it saw nothing it could recognise, and {number(copies)} were near-copies of others. All of them are still here, and the rest have not been looked at in this way. No check by a rock art specialist is recorded.</p>
      </Part>

      <Part id="names" title="Can I trust the names?">
        <p>Use them to search. Do not take them as identifications.</p>
        <Row drawings={[['manp3-t065-04', 'building'], ['manp3-t044-10', 'dog'], ['manp3-t100-05', 'lion'], ['manp3-t030-06', 'horse'], ['manp3-t061-10', 'axe'], ['manp3-t066-09', 'flower']]}/>
        <p>Until 1 January 2027 these six stood here as goats. They are from Hodar on the upper Indus in Pakistan. When we checked the goats from there against the book they were drawn from, 225 of 584 turned out to be something else. Most other collections have not been checked like this.</p>
        <p>Many other names were never given to the figure itself. A program had guessed them from the outline, or they belonged to a whole page or picture. We took {number(taken.total)} of them away: every kind that was wrong at least as often as right in our samples, and those that nobody had vouched for.</p>
        <p>{number(named)} drawings still have a name, and for {number(vague)} of them it only says that they are a scene or a piece of something. An AI model judged {kept.looked_at} of these twice, picked at random. Both times it found the name right for {kept.both_say_it_fits} and wrong for {kept.both_say_it_does_not}. A drawing without a name can still be found by its place and its source, or by <Stone>drawing something like it</Stone>.</p>
      </Part>

      <Part id="dates" title="How old are they?">
        <p>A date here belongs to a tradition, a region or a site. It is hardly ever a date for the single figure. The years come from books about the rock art, and they rest on clues such as how high the rock lies above the old shore, or dated things with the same pictures on them. <Link href="/for/teachers/#age" prefetch={false}>How that works for ships</Link></p>
        <Ages rows={dated}/>
        <p>{number(dated.length)} drawings have a date, and they share {ranges} ranges. {number(rows.length - dated.length)} have none. The source itself dates the single figure for only {number(each)} of them, at Naquane in Italy and Aspeberget in Sweden.</p>
        <p>On 1 January 2027 we tried the ranges against books and registers, and changed them for {number(redated.drawings)} drawings. Before that, {number(template.reduce((n, row) => n + row.drawings, 0))} drawings from Norway and Sweden said 1300 to 1100 BCE. That was our own guess. Nearly all of them now say 1700 to 200 BCE, the whole time people carved like this in southern Scandinavia.</p>
      </Part>

      <Part id="places" title="Where exactly are they?">
        <p>A drawing’s point stands for a site, a parish or a whole region. It is not the spot where you will find the carving.</p>
        <p>Counted to about a kilometre, {number(placed.length)} drawings share {number(points.size)} points. One point in Armenia carries {number(Math.max(...points.values()))} of them. {number(rows.length - placed.length)} drawings have no point.</p>
        <p>The {number(register)} Nordic places on the map come from public registers and archives, and nearly all of those points should be right within 25 metres.</p>
      </Part>

      <Part id="numbers" title="What do the numbers count?">
        <Counts rows={[
          [index.total, 'drawings. One carving can have several.', '/vectors/'],
          [countries.length, 'countries and territories with at least one drawing.', '#missing'],
          [register, 'places with rock art in Sweden, Norway, Finland and Denmark, with or without a drawing here.', '/']
        ]}/>
        <p>None of them is a number of carvings. Nobody knows how many there are.</p>
      </Part>

      <Part id="missing" title="What is missing?">
        <p>More than is here. There is nothing yet from {list(WANTED.filter(code => !counted[code]).map(countryName))}, which all have well known rock art, and next to nothing from {list(THIN.map(code => `${countryName(code)} (${counted[code] || 0})`))}. So the counts below say where we have found drawings. They do not say where people carved the most.</p>
        <p className="rd-countries">{countries.map(([code, n], i) => <span key={code}><Link href={'/vectors/?country=' + code} prefetch={false}>{countryName(code)}</Link> {number(n)}{i < countries.length - 1 && ', '}</span>)}</p>
        <p>{number(homeless('NO/SE'))} more are from Norway or Sweden, and we do not know which. For {number(homeless(''))} we do not know the country.</p>
      </Part>

      <Part id="use" title="What may I do with them?">
        <p>Anything, as far as we are concerned. We ask for no payment and no credit. What we share is our own outlines. The pictures they were traced from belong to the archives and books named on the drawings.</p>
        <p>Where whoever made the picture died more than 70 years ago, as with the books of 1848 and 1911 above, most countries let anyone use the picture too.</p>
      </Part>

      <Part id="refer" title="How do I refer to it?">
        <Refer/>
        <p>For a single figure, refer to the book or archive it was drawn from as well. Open the drawing to see which.</p>
      </Part>

      <Part id="wrong" title="Something is wrong, or should not be shown">
        <p><Report subject="About Petroglyf">Tell us</Report>. You can also do it from the drawing itself. We compare it with the source and correct it, and every change stays visible in <a href={REPO + '/commits/main'}>the list of changes</a>.</p>
        <p>On 1 January 2027 we read the books that show many places again, page by page. {number(changed.in_another_country)} drawings stood in the wrong country, and another {number(changed.moved_more_than_10_km)} lay more than 10 kilometres from the place their book names. They are {record('moved', 'results/places-settled-20270101.json')}, each with the page it was read on. Others were no rock art at all: drawings on hide and paper, tattoos, printed words, pieces of maps, cracks and damage in the rock. With those found before, {number(held)} are {record('taken out', 'tracing-holds/not-rock-art.json')}. More are left, so open the source before you use a drawing.</p>
        <p>If a drawing or a place should not be open to everyone, say so. We hide it while we look into it. {number(waiting)} drawings from Australia, Arizona and New Mexico are <Link href="/for/communities/#hidden" prefetch={false}>hidden already</Link>, until the people whose places they are from have answered.</p>
      </Part>
      <Ways here="about" className="rd-ways"/>
    </div>
  </main>;
}
