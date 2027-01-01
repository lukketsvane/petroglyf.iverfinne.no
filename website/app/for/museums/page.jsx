import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Link from 'next/link';
import {drawing, find, index, meta, number} from '../../library';
import {pageMeta} from '../../share.mjs';
import {CONTACT, MAKER} from '../../site.mjs';
import Copy from '../copy';
import {Glyph, inspect, Part, Report, Stand} from '../reading';
import Ways from '../ways';
import './museums.css';

export const metadata = pageMeta('Petroglyf for museums and heritage offices', 'Find the drawings from your own place, print them on a sign, and open the rock art places of the Nordic countries in QGIS.', 'museums');

// Whole animals, each from its own part of Vingen and from a picture that anybody can open in the archive.
// The boxes have one form, with the feet on the lower edge, so that all stand on one line.
const ANIMALS = [['hr_ed5d8bca233c_000', '-8 0 886 682'], ['hr_6e8606c3d25a_000', '0 -521 2335 1796'], ['hr_f899c0e52d26_000', '0 -107 1099 845'],
  ['hr_1839942f136b_000', '0 -7 1368 1052'], ['hr_2b0750ea9a67_001', '38 -41 798 614'], ['hr_bfb6152af703_000', '-84 0 2490 1916']];
// Places with a museum, a path or guided tours, by a word that finds them and nothing else.
const PLACES = ['Tanum', 'Nämforsen', 'Kalbak-Tash', 'Vingen', 'Alta', 'Mont Bego', 'Naquane', 'Ausevik', 'Himmelstalund', 'Achnabreck'];
// Two heads from Vingen, as if both animals were printed equally tall.
const HEADS = [['hr_88be5f5f55da_000', '562 -22 515 515', 'Good enough for a wall'], ['unimus-um-13120547-c73', '58.6 -1.2 30.7 30.7', 'Only good when small']];

const register = JSON.parse(readFileSync(join(process.cwd(), 'atlas', 'register.json'), 'utf8'));
const places = register.rows.map(row => Object.fromEntries(register.fields.map((field, i) => [field, row[i]])));

// The file of Nordic places as dots, with no map under them. Places that would fall on the same dot are drawn once.
function Dots() {
  const shown = [['Norway', 'NO', 20, 112], ['Sweden', 'SE', 168, 312], ['Finland', 'FI', 214, 264], ['Denmark', 'DK', 46, 384]]
    .map(([name, code, x, y]) => ({name, code, x, y, rows: places.filter(({country}) => country === code)}));
  return <svg viewBox="-4 0 290 408" role="img" aria-label={shown.map(({name, rows}) => `${name} ${number(rows.length)} places`).join(', ')}>
    {shown.map(({name, code, x, y, rows}) => <g key={code} className={code}>
      <path d={[...new Set(rows.map(({lon, lat}) => `M${Math.round((lon - 4) * 10)} ${Math.round((71.2 - lat) * 22)}h0`))].join('')}/>
      <text x={x} y={y}>{name}<tspan x={x} dy="1.3em">{number(rows.length)}</tspan></text>
    </g>)}
  </svg>;
}

export default async function Page() {
  const found = (await Promise.all(PLACES.map(async q => ({q, ...await find({q})})))).sort((a, b) => b.count - a.count);
  const vingen = found.find(({q}) => q === 'Vingen'), nameless = await find({q: 'Vingen', scope: 'nameless'});
  const sized = Object.keys(meta.sizes_mm).map(drawing), where = [...new Set(sized.map(({place, country}) => `${place} in ${country}`))].join(' and ');
  return <main className="rd">
    <Stand drawings={ANIMALS.map(([id, box]) => [id, drawing(id).place.replace(/ \d.*/, ''), {box}])} across={6} phone={3} tall="auto"/>
    <div className="rd-wrap">
      <p className="rd-under">Six animals from six parts of Vingen in western Norway, which you may <a href="https://www.vestlandfylke.no/nyheitsarkiv/2024/har-vedteke-ny-forvaltingsplan-for-vingen-helleristningsomrade/">only visit with a guide</a>. We have <Link href={vingen.href} prefetch={false}>{number(vingen.count)} drawings from Vingen</Link>.</p>
      <h1>From the rock to the sign</h1>
      <p className="rd-lead">Find the drawings from your place, print one large, and put the Nordic sites on your own map. Petroglyf, made by {MAKER}, is a free library of {number(index.total)} drawings of rock carvings and paintings, nearly all cut by a computer program from pictures in books and archives.</p>

      <Part id="ours" title="What do you have from our place?">
        <p>Write its name, and you see what we have. If nothing comes up, try a shorter form, such as Ausevik for Ausevika.</p>
        <form className="mu-find" action="/vectors/">
          <label htmlFor="mu-place">Name of the site</label>
          <input id="mu-place" name="q" type="search" required autoComplete="off" enterKeyHint="search"/>
          <button>Show the drawings</button>
        </form>
        <p>Ten places, with the number of drawings:</p>
        <ul className="mu-places">{found.map(({q, count, href, ids}) => <li key={q}>
          <Link href={href} prefetch={false}><span>{q}</span> <small>{drawing(ids[0]).country}</small> <b>{number(count)}</b></Link>
        </li>)}</ul>
        <p>One carving can have several drawings, and many drawings are loose pieces of lines.</p>
      </Part>

      <Part id="print" title="Can we print one on a sign or a wall?">
        <p>As far as we are concerned, yes. We ask for no payment and no credit. The drawings were traced from books and archives, and some of those have their own terms, so check the source named on a drawing before you print or sell it.</p>
        <p>Press “Save as SVG” on a drawing. The file works in Illustrator, Inkscape and Word and prints sharp at any size. But drawings cut from small pictures go in steps.</p>
        <figure className="mu-heads">
          <div>{HEADS.map(([id, box, words]) => <Link key={id} href={inspect(id)} prefetch={false}><Glyph {...drawing(id)} box={box}/>{words}</Link>)}</div>
          <figcaption>Two heads from Vingen, as if both animals were printed equally tall.</figcaption>
        </figure>
        <p>A drawing has no colour or depth. We know the real size of only {number(sized.length)}, all from {where}, so look for a scale on the picture yours was cut from. All six animals at the top have one there. No check by a rock art specialist is recorded, so compare the drawing with the rock.</p>
      </Part>

      <Part id="layer" title="Can we have the places as a map layer?">
        <p>Yes, for Norway, Sweden, Finland and Denmark. <a href="/data/petroglyf-nordic-places.geojson" download>Download the places</a>, a GeoJSON file for QGIS. It has {number(places.length)} points, with names, regions, kinds of rock art and links to the sources.</p>
        <p>For Norway alone, paste this under Layer and Filter in QGIS:</p>
        <Copy>{`"country_code" = 'NO'`}</Copy>
        <figure className="mu-dots"><Dots/><figcaption>All the points, with no map under them. The filter keeps the red ones.</figcaption></figure>
        <p>Another file has <a href="/data/petroglyf-drawing-places.geojson" download>the points with drawings</a>, in all countries, rounded to about a kilometre.</p>
      </Part>

      <Part id="exact" title="How exact are the positions?">
        <p>In the Nordic countries, near enough to find the rock, and everyone can see them. The public registers and archives they come from show them already. Norway’s open data <a href="https://data.norge.no/en/datasets/6ed8400f-4504-31fa-a57d-77651bf51a4e">leaves out places that are kept from the public</a>.</p>
        <p>Elsewhere a point stands for a site, a parish or a region.</p>
      </Part>

      <Part id="tell" title="You know more than we do">
        <p>Then <Report subject="From a museum or heritage office">tell us</Report>. At Vingen alone, <Link href={nameless.href} prefetch={false}>{number(nameless.count)} drawings</Link> have no name yet.</p>
        <p>If a place or a picture should not be open to everyone, we hide it while we look into it.{!CONTACT && ' Everyone can read what you write, so name the drawing or the place and nothing more.'}</p>
      </Part>
      <Ways here="museums" className="rd-ways"/>
    </div>
  </main>;
}
