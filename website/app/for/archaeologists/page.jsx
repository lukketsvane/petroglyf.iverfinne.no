import Link from 'next/link';
import {closest, countries, countryName, drawing, find, index, meta, number, panel, pointOf} from '../../library';
import {pageMeta} from '../../share.mjs';
import {inspect, Part, Refer, Report, Row} from '../reading';
import {Stone} from '../walkers/go';
import Ways from '../ways';

export const metadata = pageMeta('Petroglyf for archaeologists', `Find parallels among drawings of rock art from ${countries.length} countries and territories, and see how far to trust each one.`, 'archaeologists');

const FIRST = 'namforsen-laxon-c1-p013-01', WARRIOR = 'naquane-naq1-g394';
const SEARCHES = [
  ['ships Tanum', 'A name and a place.'],
  ['Hirsch Naquane', 'German, Swedish and Norwegian words work too.'],
  ['L1968:7678', 'A number in the Swedish register, here Vitlycke.'],
  ['chariot Kalbak-Tash', 'A site in the Russian Altai.']
];

export default async function Page() {
  const {viewBox, items} = panel(FIRST), [, , width, height] = viewBox.split(' ');
  const searches = await Promise.all(SEARCHES.map(async ([q, what]) => ({q, what, ...await find({q})})));
  const rows = Object.values(meta.items), dated = rows.filter(row => row[7] != null), placed = rows.filter(row => row[9] != null);
  const ranges = new Set(dated.map(row => row[7] + ' ' + row[8])).size, points = new Set(placed.map(pointOf)).size;
  return <main className="rd">
    <div className="rd-stone" tabIndex={0} role="region" aria-label="A panel at Nämforsen">
      <Link className="rd-panel" href={inspect(FIRST) + '&layout=1'} prefetch={false}>
        <svg viewBox={viewBox} style={{aspectRatio: width + '/' + height}} role="img" aria-label="Elk, people and fish">
          {items.map(({id, box, d, rule, ...place}) => <svg key={id} viewBox={box} {...place}><path d={d} fillRule={rule}/></svg>)}
        </svg>
      </Link>
    </div>
    <div className="rd-wrap">
      <p className="rd-under">Elk, people and fish at Nämforsen in northern Sweden. {items.length} drawings from one page of a survey of 2011, each in its own place. <Link href={inspect(FIRST) + '&layout=1'} prefetch={false}>Open the whole picture</Link></p>
      <h1>A place to look for parallels</h1>
      <p className="rd-lead">Petroglyf holds {number(index.total)} outlines of carved and painted figures from {countries.length} countries and territories. Search them by name or place, or draw the shape you have in front of you. Use it to find figures worth looking up. Then go back to the source, which is named on each drawing.</p>

      <Part id="trust" title="Can I trust the drawings?">
        <p>Trust them to lead you to a source. A computer program cut almost every one out of a published plate, an archive tracing or a rubbing. It shows what the first recorder drew, without depth, colour or the order of lines. If our place name and the caption in the book disagree, trust the caption. No check by a rock art specialist is recorded.</p>
        <ul>
          <li>Names are there for searching. They are not identifications. <Link href="/about/#names" prefetch={false}>Who gave them</Link></li>
          <li>Dates belong to a tradition, a region or a site, hardly ever to the single figure. {number(dated.length)} drawings share {ranges} ranges. <Link href="/about/#dates" prefetch={false}>How wide they are</Link></li>
          <li>Points on the map stand for a site, a parish or a region. Counted to about a kilometre, {number(placed.length)} drawings share {number(points)} points. <Link href="/about/#places" prefetch={false}>What a point means</Link></li>
          <li>The size on the rock is known for very few drawings.</li>
        </ul>
      </Part>

      <Part id="find" title="How do I find what I need?">
        <h3>Write a name, a place or a register number</h3>
        <ul className="rd-tries">{searches.map(({q, what, count, href}) => <li key={q}><Link href={href} prefetch={false}>{q}</Link><span>{number(count)} drawings</span><small>{what}</small></li>)}</ul>
        <h3>Draw it</h3>
        <p><Stone>Draw the shape on the front page</Stone>, and the map shows where the closest figures are. On the page with <Link href="/vectors/" prefetch={false}>all the drawings</Link> you can also compare with an SVG file of your own.</p>
        <h3>Start from a drawing you know</h3>
        <p>Open it and ask for similar drawings. Here is a warrior from Naquane in northern Italy, and the five drawings closest to it in the whole library.</p>
        <Row drawings={[WARRIOR, ...closest(WARRIOR, 5)].map(id => { const {place, country} = drawing(id); return [id, place, country]; })}/>
        <p>Three are from the same rock and one is from Sweden. The last one is a long-horned goat from Armenia, drawn standing on end. The program compares outlines. It knows nothing about age, size or meaning, so a likeness is a reason to look closer and no more.</p>
      </Part>

      <Part id="take" title="Can I take it with me?">
        <ul>
          <li><a href="/data/petroglyf.xlsx" download>Excel workbook</a> or <a href="/data/petroglyf-drawings.csv" download>CSV table</a>: one line for each drawing, with its source, name, date range and point.</li>
          <li>Layers for QGIS: <a href="/data/petroglyf-nordic-places.geojson" download>the Nordic places</a> and <a href="/data/petroglyf-drawing-places.geojson" download>the points that carry drawings</a>.</li>
          <li><a href="/vector-data/tracings.zip" download>All the drawings</a>, one SVG file for each.</li>
        </ul>
        <p><Link href="/for/data/#columns" prefetch={false}>What the columns mean</Link></p>
      </Part>

      <Part id="refer" title="How do I refer to it?">
        <Refer/>
        <p>For a single figure, refer to the book or archive it was drawn from. Open the drawing to see it.</p>
      </Part>

      <Part id="good" title="What is it good for?">
        <h3>Use it to</h3>
        <ul>
          <li>find figures with a shape like yours, also in places you would not have looked</li>
          <li>see how one kind of figure was drawn in many regions</li>
          <li>find the plate, page or archive picture behind a figure</li>
          <li>try out methods that compare shapes</li>
        </ul>
        <h3>Leave it when you want to</h3>
        <ul>
          <li>count carvings, or say how common a motif is</li>
          <li>date a figure by its likeness to another</li>
          <li>measure a figure, a groove or an overlap</li>
        </ul>
      </Part>

      <Part id="wrong" title="Something is wrong or missing">
        <p>Much is. {countryName(countries[0][0])} alone has {Math.round(countries[0][1] / index.total * 100)} in 100 of the drawings, and large regions have none. <Link href="/about/#missing" prefetch={false}>See what is missing</Link></p>
        <p>If you know a better name, a better date or a tracing that should be here, <Report subject="From an archaeologist">tell us</Report>.</p>
      </Part>
      <Ways here="archaeologists" className="rd-ways"/>
    </div>
  </main>;
}
