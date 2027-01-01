import Link from 'next/link';
import {drawing, find, index, number} from '../../library';
import {pageMeta} from '../../share.mjs';
import Copy from '../copy';
import {Glyph, inspect, Part, Stand} from '../reading';
import {Stone} from '../walkers/go';
import Ways from '../ways';
import {facts, TEN, ZIP, zip} from './ten';
import './designers.css';

export const metadata = pageMeta('Petroglyf for designers', 'Ten deer from ten countries as SVG files in one click, and what to know before you print or sell them.', 'designers');

const LEAPING = 'kalbak-tash-kubarev-w2-p304-01', CLIENT = 'naquane-naq1-d4';
// What to write, and three drawings that it finds.
const SEARCHES = [
  ['reindeer Russia', ['whitesea-rav1938-pl05-006', 'whitesea-rav1938-pl16-004', 'whitesea-rav1938-pl16-006']],
  ['ship Tanum', ['hr_44e67e004bbe_000', 'hr_864fce8d754e_008', 'hr_094410a3dcd7_005']],
  ['Steinbock Pakistan', ['manp6-t008-03', 'manp10-t024-07', 'manp10-t074-03'], 'German words work too'],
  ['rider', ['manp3-t106-09', 'manp9-t009-04', 'holmberg1848-p067-69']]
];

// The corners of an outline made of straight lines only.
function corners(d) {
  let x = 0, y = 0;
  return [...d.matchAll(/([MLHV])([^A-Z]+)/g)].map(([, command, numbers]) => {
    const [a, b] = numbers.split(' ').map(Number);
    if (command === 'V') y = a; else x = a;
    if (b !== undefined) y = b;
    return [x, y];
  });
}

export default async function Page() {
  const searches = await Promise.all(SEARCHES.map(async ([q, shown, note]) => ({q, shown, note, ...await find({q})})));
  const nameless = await find({scope: 'nameless'});
  const leaping = drawing(LEAPING), points = corners(leaping.d);
  const {name, place, country, when, source, address} = facts(CLIENT);
  return <main className="rd">
    <div className="de-herd">
      <Stand drawings={TEN.map(id => [id, <><span className="de-unseen">Deer from </span>{drawing(id).country}</>])} across={5} phone={5} tall="clamp(104px,min(11.5vw,17vh),165px)"/>
    </div>
    <div className="rd-wrap">
      <h1>{'Ten\u00a0deer, ten\u00a0countries, one\u00a0click'}</h1>
      <p className="rd-lead">Petroglyf is a free library of {number(index.total)} drawings of rock carvings and paintings. Press a deer to see where it is from, or take all ten as SVG files.</p>
      <p className="de-take"><a href={'/for/designers/' + ZIP} download>Take these ten</a> <small>One ZIP file, {Math.ceil(zip().size / 1000)} KB, with a table of the sources</small></p>

      <Part id="sell" title="May I sell a poster with them?">
        <p>As far as we are concerned, yes. We ask for no payment and no credit. What we share is our own outlines. The pictures they were traced from belong to the archives and books named on the drawings.</p>
        <p>Some figures belong to living peoples. At Murujuga in Australia they ask that faces and human figures are <a href="https://murujuga.org.au/rock-art-tours-and-cultural-training/">not photographed or shared</a>. We have not asked anyone. The <a href="https://www.theicod.org/resources/international-indigenous-design-charter">International Indigenous Design Charter</a> sets out ten points for design work that shows Indigenous cultures. See <Link href="/for/communities/" prefetch={false}>the places in Australia</Link>.</p>
      </Part>

      <Part id="file" title="What is in a file?">
        <p>One black shape, no strokes, no background. It opens in Illustrator, Figma and Inkscape.</p>
        <figure className="de-file">
          <div>
            <Glyph {...leaping}/>
            <svg viewBox="198 -14 177.6 148" aria-hidden="true"><path d={leaping.d}/><path d={points.map(([x, y]) => `M${x} ${y}h0`).join('')}/></svg>
          </div>
          <figcaption>The deer from {leaping.country}, whole and up close: {points.length} points, straight lines, no curves. The outline follows the ink on a printed page, so the edge is rough at poster size.</figcaption>
        </figure>
      </Part>

      <Part id="own" title="How do I find my own?">
        <p>Search <Link href="/vectors/" prefetch={false}>the library</Link> for a thing, a place or both.</p>
        <ul className="rd-tries de-tries">{searches.map(({q, note, count, href, ids, shown}) => <li key={q}>
          <Link href={href} prefetch={false}>{q}</Link><span>{number(count)} drawings</span>{note && <small>{note}</small>}
          <Link className="de-found" href={href} prefetch={false} tabIndex={-1} aria-hidden="true">{shown.filter(id => ids.includes(id)).map(id => <Glyph key={id} {...drawing(id)}/>)}</Link>
        </li>)}</ul>
        <p>“Save these {number(searches[0].count)} drawings” gives one ZIP file. Or tick only the ones you like.</p>
        <p>{2 * nameless.count > index.total ? 'Most' : 'Many'} drawings have no name yet, {TEN.filter(id => nameless.ids.includes(id)).length} of these 10 among them, so look for the shape too. <Stone>Draw it on the front page</Stone>, or open a drawing you like and choose “Other countries” under “Most alike”.</p>
      </Part>

      <Part id="client" title="What do I tell my client?">
        <p>Where, when, and what it was drawn from:</p>
        <div className="de-client">
          <Link href={inspect(CLIENT)} prefetch={false} aria-label={name + ', ' + place}><Glyph {...drawing(CLIENT)}/></Link>
          <Copy>{`${name[0].toUpperCase() + name.slice(1)} from ${place}, ${country}, ${when}. Drawn from ${source}. ${address}`}</Copy>
        </div>
        <p>Open any drawing: “Copy reference” gives the place and the source, and the years stand under “When”. Most dates are for a whole site or region, so give both years.</p>
      </Part>
      <Ways here="designers" className="rd-ways"/>
    </div>
  </main>;
}
