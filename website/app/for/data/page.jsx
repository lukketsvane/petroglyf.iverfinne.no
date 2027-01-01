import {execFile} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {promisify} from 'node:util';
import Link from 'next/link';
import columns from '../../data-columns.json';
import {countries, countryName, drawing, find, index, meta, number, version} from '../../library';
import {pageMeta} from '../../share.mjs';
import {REPO} from '../../site.mjs';
import Copy from '../copy';
import {Glyph, inspect, Part, Refer} from '../reading';
import Ways from '../ways';
import './data.css';

// ships.svg is what the lines in ships.py drew. They take twenty ships from a list, and this is the mark of that list (see facts.py).
// When it changes, serve the new files on this computer, run the lines with that address where they read, and keep the new picture.
const LIST = '939685ea4d6a', SHOWN = 'aspeberget-moyano-8ca40a36b0';
const folder = join(process.cwd(), 'app', 'for', 'data'), file = name => readFileSync(join(folder, name), 'utf8').trimEnd();
const result = name => JSON.parse(readFileSync(join(process.cwd(), '..', 'database', 'research', 'results', name), 'utf8'));
const code = file('ships.py'), LINES = {11: 'eleven', 12: 'twelve', 13: 'thirteen'}[code.split('\n').filter(line => line).length];

export const metadata = pageMeta('Petroglyf for people who work with data', `Draw twenty carved ships with ${LINES} lines of Python from a table of ${number(index.total)} drawings, and see what to watch out for before you count anything.`, 'data');

const ROW = ['place', 'country', 'name', 'name_basis', 'date_from', 'date_to', 'date_basis', 'latitude', 'longitude'];
const Code = ({children}) => <div className="da-code"><Copy><code>{children}</code></Copy></div>;
const size = bytes => bytes < 1e6 ? Math.ceil(bytes / 1e3) + ' KB' : Math.round(bytes / 1e6) + ' MB';

// What the columns hold, with the value of one drawing.
const Columns = ({of, example}) => <dl className="da-columns">{of.map(({name, meaning, empty}) => <div key={name}>
  <dt>{name}</dt>
  <dd>{meaning} {empty.startsWith('Never empty.') ? empty.slice(13) : 'Empty means that ' + empty[0].toLowerCase() + empty.slice(1)}{example?.[name] && <code>{example[name]}</code>}</dd>
</div>)}</dl>;

let counted;  // making the files takes some seconds, so once is enough
export default async function Page() {
  counted ??= promisify(execFile)('python3', ['-B', join(folder, 'facts.py'), SHOWN]);
  const facts = JSON.parse((await counted).stdout), {rows, missing, example, sizes} = facts;
  const picture = file('ships.svg');
  const shown = [...picture.matchAll(/inspect=([\w-]+)/g)].map(([, id]) => drawing(id));
  if (facts.list !== LIST || shown.some(({d}) => !picture.includes(d))) throw Error('The lines in app/for/data/ships.py would not draw ships.svg any more: see LIST in page.jsx');
  const nameless = await find({scope: 'nameless'}), namibia = await find({country: 'NA'});
  const review = result('legibility-20261209.json'), {kept} = result('names-withdrawn-20270101.json');
  const [clear, unclear, copies] = ['discernible', 'not_discernible', 'duplicate'].map(key => review[key].filter(id => meta.items[id]).length);
  const [[most, many]] = countries, [[site, land]] = facts.sized, [[, , crowded], crowd] = facts.fullest;
  const again = [
    `git clone --filter=blob:none --no-checkout ${REPO}`,
    `cd ${REPO.split('/').at(-1)}`,
    `git checkout ${version.commit.slice(0, 9)} -- database/scripts/open_files.py ${facts.needed.map(name => 'website/' + name).join(' ')}`,
    'python3 database/scripts/open_files.py files'
  ].join('\n');
  return <main className="rd da-page">
    <div className="rd-stone da-ships" role="group" aria-label="Twenty carved ships, each a link" dangerouslySetInnerHTML={{__html: picture}}/>
    <div className="rd-wrap">
      <h1>Draw twenty ships in {LINES} lines</h1>
      <p className="rd-lead">These lines of Python drew the picture above. They read Petroglyf, a free library of {number(rows)} drawings of rock carvings and paintings, as one table.</p>
      <Code>{code}</Code>
      <p className="rd-under">These are {shown.length} of {facts.early} drawings of ships from {example.place.split(',')[0]} in {example.country}, dated between {-facts.oldest} and {-example.date_to} BCE. We chose the seed so that all are whole. Each is a link.</p>

      <Part id="columns" title="What do the columns mean?">
        <p>They say what a drawing shows, where it is from, how old it may be, and how we know.</p>
        <p>Each row is one drawing: an outline, nearly always <Link href="/about/#made" prefetch={false}>cut by a program</Link> from a picture. One carving can have several.</p>
        <div className="da-row">
          <Link href={inspect(SHOWN)} prefetch={false} aria-label={example.name + ', ' + example.place}><Glyph {...drawing(SHOWN)}/></Link>
          <dl>{ROW.map(name => <div key={name}><dt>{name}</dt><dd>{example[name]}</dd></div>)}</dl>
        </div>
        <details className="da-more"><summary>All {columns.drawings.length} columns, with the values of this ship</summary><Columns of={columns.drawings} example={example}/></details>
      </Part>

      <Part id="missing" title="What is missing?">
        <p>Nearly every size and most names.</p>
        <dl className="da-missing">{[['no size', missing.size], ['no name yet', missing.name, nameless.href], ['no position', missing.position], ['no date', missing.date]].map(([what, n, href]) => <div key={what}>
          <dt>{what}</dt><dd><i style={{'--share': n / rows}}/>{href ? <Link href={href} prefetch={false}>{number(n)}</Link> : number(n)}</dd>
        </div>)}</dl>
        <p>All the sizes are from {site} in {land}.</p>
      </Part>

      <Part id="traps" title="What should I watch out for?">
        <p>Rows are not independent: whole collections share a date, a point and a way of drawing.</p>
        <dl className="rd-counts">{[
          [<Link href={namibia.href} prefetch={false}>{number(namibia.count)}</Link>, `rows are from ${countryName('NA')}. Pandas reads its code, NA, as missing unless told not to.`],
          [facts.years, `pairs of years are all the dates there are. Only ${number(facts.dated)} drawings were dated one by one.`],
          [number(facts.points), `points are all the positions there are, rounded to about a kilometre. One in ${crowded} has ${number(crowd)} drawings.`],
          [number(unclear), <>of {number(clear + unclear + copies)} drawings, most of them Nordic, showed an AI model nothing it could recognise, and {number(copies)} were near-copies. <a href={`${REPO}/blob/${version.commit}/database/research/results/legibility-20261209.json`}>This list has their IDs</a>.</>],
          [kept.both_say_it_fits, `of ${kept.looked_at} names picked at random looked right to an AI model twice, and ${kept.both_say_it_does_not} wrong twice.`],
          [Math.round(many / rows * 100), `rows in 100 are from ${countryName(most)}. Counts by country show where we have looked.`],
          [Math.max(...shown.map(({box}) => box.split(' ')[2])), 'units is the width of every ship above, whatever its size on the rock.']
        ].map(([n, what], i) => <div key={i}><dt>{n}</dt><dd>{what}</dd></div>)}</dl>
      </Part>

      <Part id="again" title="Can I get the same file again?">
        <p>Yes, as long as our repository stands. <a href={REPO + '/commits/main'}>Every change is listed there</a>.</p>
        <Refer/>
        <details className="da-more"><summary>Make its table again, byte for byte</summary><Code>{again}</Code></details>
        <p>There is no DOI, and the files below are always the newest. Keep your copy, with SHA256SUMS.txt beside it.</p>
      </Part>

      <Part id="files" title="Which files are there?">
        <ul className="da-files">{[
          ['/data/petroglyf-drawings.csv', 'One row for each drawing', 'Opens in pandas and LibreOffice'],
          ['/data/petroglyf.xlsx', 'The same rows, the Nordic places, and what the columns mean', 'Opens in Excel and LibreOffice'],
          ['/data/petroglyf-drawing-places.geojson', `Where the drawings are from, as ${number(facts.points)} points`, 'Opens in QGIS and GeoPandas'],
          ['/data/petroglyf-nordic-places.geojson', 'Rock art places in Sweden, Norway, Finland and Denmark', 'Opens in QGIS and GeoPandas'],
          ['/data/SHA256SUMS.txt', 'The checksum of each of these files', 'For sha256sum -c'],
          ['/vector-data/tracings.zip', <>Every outline as an SVG file, named in the column <code>svg_file</code></>, 'Unpack it, and any browser opens them', `about ${Math.round(facts.outlines * 4 / 3 / 1e7) * 10} MB`]
        ].map(([href, what, opens, about]) => <li key={href}><a href={href} download>{href.split('/').at(-1)}</a> <small>{about ?? size(sizes[href.split('/').at(-1)])}</small><span>{what}</span> <small>{opens}</small></li>)}</ul>
        <p>A table you save from <Link href="/vectors/" prefetch={false}>the library</Link> is an Excel workbook with the same columns. Drawings from the picture archives have two more there, <code>picture_number</code> and <code>picture_link</code>.</p>
        <p>This site has little traffic to spend. Please take the ZIP once, or save only the drawings you need.</p>
        <details className="da-more"><summary>The {columns.places.length} columns of the Nordic places</summary><Columns of={columns.places}/></details>
      </Part>

      <Part id="use" title="What may I do with it?">
        <p>Anything, as far as we are concerned. We ask for no payment and no credit. What we share is outlines, not the pictures they were cut from. Those belong to the archives and books named on the drawings.</p>
      </Part>
      <Ways here="data" className="rd-ways"/>
    </div>
  </main>;
}
