import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Link from 'next/link';
import {drawing, index, meta, number} from '../../library';
import {pageMeta} from '../../share.mjs';
import {MAKER} from '../../site.mjs';
import {Glyph, inspect, Part, Stand} from '../reading';
import {Near, Stone, Town} from '../walkers/go';
import '../walkers/walkers.css';
import Ways from '../ways';
import Print from './print';
import {ASK, HEADS, inWords, NOTES, PDF, placeOf, sheet, TELL, yearsOf} from './sheet';
import './teachers.css';

export const metadata = pageMeta('Petroglyf for teachers', 'Five carved ships, how anybody knows their age, a task of ten minutes and a sheet to print for the class.', 'teachers');

const SHIPS = ['hr_d3f780c96535_000', 'hr_520958d1049b_001', 'hr_44a48ab5f309_001', 'aspeberget-moyano-920e2de250', 'hr_55309e897dfb_001'];
// Two of them have an empty margin in their own box.
const BOX = {hr_44a48ab5f309_001: '52 52 468 229', hr_55309e897dfb_001: '112 112 960 445'};
const HALDEN = [59.1229, 11.3875], HOV = 'hr_64544b6d55df_000'; // the town, and a drawing from a place beside it that has its picture on the map

const km = ([a, b], [c, d]) => 6371 * Math.PI / 180 * Math.hypot(c - a, (d - b) * Math.cos((a + c) * Math.PI / 360));
// The Swedish archive writes place, parish and island with nothing but spaces between them.
const shipPlace = id => placeOf(id).includes(',') ? placeOf(id) : placeOf(id).replaceAll(' ', ', ');

// Two pages of A4. The same elements stand small on the page and go to the printer.
const Sheet = () => <div className="te-sheet">
  <section className="te-side" aria-label="Page one, for the pupils"><div>
    <p className="te-ask">{ASK.map(([lang, words]) => <span key={lang} lang={lang}>{words} </span>)}</p>
    <ol className="te-twelve">{sheet.map((row, i) => <li key={row.id}><Link href={inspect(row.id)} prefetch={false} aria-label={'Drawing ' + (i + 1)}>
      <b>{i + 1}</b><Glyph {...row}/><i/><i/>
    </Link></li>)}</ol>
  </div></section>
  <section className="te-side" aria-label="Page two, for the teacher"><div>
    <p className="te-ask">{TELL}</p>
    <table>
      <thead><tr><td colSpan={2}/>{HEADS.map(words => <th key={words} scope="col">{words}</th>)}</tr></thead>
      <tbody>{sheet.map((row, i) => <tr key={row.id}>
        <th scope="row">{i + 1}</th><td><Glyph {...row}/></td><td>{row.name}</td><td>{row.where}</td><td>{row.when}</td>
      </tr>)}</tbody>
    </table>
    <p className="te-foot">{NOTES[0]}<br/>{NOTES[1]}</p>
  </div></section>
</div>;

export default function Page() {
  const years = SHIPS.map(yearsOf), span = [Math.min(...years.map(([from]) => from)), Math.max(...years.map(([, to]) => to))];
  const [oldest, youngest] = span.map(year => number(Math.round((new Date().getUTCFullYear() - year) / 100) * 100));
  const {rows} = JSON.parse(readFileSync(join(process.cwd(), 'atlas', 'register.json'), 'utf8')); // each begins with its latitude and longitude
  const near = rows.filter(row => km(HALDEN, row) <= 10).length, hov = Math.round(km(HALDEN, meta.items[HOV].slice(9, 11)));
  return <main className="rd">
    <div className="te-ships"><Stand drawings={SHIPS.map(id => [id, shipPlace(id), {more: drawing(id).country, box: BOX[id]}])} across={5} phone={2} tall="clamp(76px,7.2vw,104px)"/></div>
    <div className="rd-wrap">
      <p className="rd-under te-under">Press a ship, then “Save as picture”, to show it in class.</p>
      <h1>Start the lesson with a ship</h1>
      <p className="rd-lead">People in {new Intl.ListFormat('en-GB').format(new Set(SHIPS.map(id => drawing(id).country)))} carved these five into rock between {inWords(span).replace(' to ', ' and ')}. They left no writing, so your class can argue about what the ships meant. Petroglyf, made by {MAKER}, is a free library of {number(index.total)} drawings of rock carvings and paintings.</p>
      <ul className="rd-jump te-jump"><li><a href="#class">Ten minutes in class</a></li><li><a href="#print">A sheet to print</a></li></ul>

      <Part id="age" title="How old are they, and how does anybody know?">
        <p>Between {youngest} and {oldest} years. There are two clues.</p>
        <h3>The land has risen</h3>
        <p>Heavy ice pressed the land down in the Ice Age. Since it melted, the land has risen. Around Tanum in Sweden the sea stood <a href="https://www.ucl.ac.uk/social-historical-sciences/sites/social_historical_sciences/files/The__Stranger_King__and_Rock_art.pdf">about 17 metres higher</a> than today when the Bronze Age began. Nobody carves under water, so the lowest carvings there cannot be much older than that. More from <a href="https://www.vitlyckemuseum.se/kunskap--fakta/vad-sager-hallritsningarna/hur-gamla-ar-hallristningarna/" hrefLang="sv">Vitlycke Museum</a> (Swedish) and <a href="https://www.altamuseum.no/en/the-rock-art-of-alta/dating">Alta Museum</a> (English).</p>
        <div className="rd-stone te-rise" role="img" aria-label="A carved ship just above the edge of the old sea. The sea of today is 17 metres lower."><Glyph {...drawing(SHIPS[3])}/><p>The sea about 1700 BCE</p><p>The sea today, 17 metres lower</p></div>
        <h3>Bronze swords have similar ships</h3>
        <p>Ships were cut into swords and razors too, and their shape changed with time. A sword from Rørby in Denmark, <a href="https://en.natmus.dk/historical-knowledge/denmark/prehistoric-period-until-1050-ad/the-bronze-age/the-roerby-swords/ship-images-in-the-bronze-age/">about 1600 BCE</a>, has one with 31 lines for the crew. Carved ships of that shape are about as old, within a few hundred years.</p>
        <p>“1700 BCE to 200 BCE” on a drawing is the whole time people carved like this in southern Scandinavia. It is not the age of that ship. <Link href="/about/#dates" prefetch={false}>More on dates</Link></p>
      </Part>

      <Part id="meaning" title="What did the ships mean?">
        <p><a href="https://historiska.se/en/explore-history/history-hub/picture-stones-and-rock-carvings-swedens-earliest-language/">Nobody knows</a>. Three ideas, from <a href="https://www.vitlyckemuseum.se/kunskap--fakta/vad-sager-hallritsningarna/ar-baten-en-bat/" hrefLang="sv">Vitlycke Museum</a> (Swedish) and the <a href="https://www.norgeshistorie.no/bronsealder/0314-bondens-bilder.html" hrefLang="nb">University of Oslo</a> (Norwegian):</p>
        <ul>
          <li>They took the dead to the land of the dead.</li>
          <li>They carried the sun through the night.</li>
          <li>They were real ships that went far to fetch bronze.</li>
        </ul>
      </Part>

      <Part id="near" title="Is there one near us?">
        <p>Ask the map. It knows the towns and the registered places of the Nordic countries.</p>
        <Near>Show places near me</Near>
        <p>Or <Town>type the name of your town</Town>, and it lists the closest places.</p>
        <p>Around Halden in Norway it has {near} places within 10&nbsp;kilometres. Many have only cup marks, small round hollows, but <Link href={'/?figure=' + HOV} prefetch={false}>{placeOf(HOV).split(',')[0]}</Link>, {hov}&nbsp;kilometres away, has ships and animals.</p>
        <p>The map does not say which places you can visit. On <a href="https://www.visitfredrikstadhvaler.com/en/articles/The-Ancient-Trail">The Ancient Trail</a> near Sarpsborg, a path leads to 22 ships at Hornnes. Most carvings there are covered in winter.</p>
        <p>Do not step on, wet, chalk or scratch a carving. <Link href="/for/walkers/#dont" prefetch={false}>What the law says</Link></p>
      </Part>

      <Part id="class" title="What can we do in ten minutes?">
        <p>Draw on our stone, and the map shows where the closest drawings come from.</p>
        <ol className="wa-steps">
          <li>Draw a ship like these. The answers usually come from Sweden and Norway.</li>
          <li>Press “Clear” and draw a deer. Now they come from many countries.</li>
          <li>Ask the class why.</li>
        </ol>
        <Stone className="wa-go">Draw on the stone</Stone>
      </Part>

      <Part id="print" title="What can I print?">
        <p>Twelve drawings without names, and a page for you with the names.</p>
        <Print>Print the sheet</Print>
        <p>No printer here? <a href={'/for/teachers/' + PDF} download>Save the sheet as a PDF</a>.</p>
        <Sheet/>
      </Part>

      <Part id="use" title="May I print these?">
        <p>As far as we are concerned, yes. We ask for no payment and no credit. What we share is outlines, not the pictures they were cut from. Those belong to the archives and books named on the drawings.</p>
        <p>Press a drawing on the sheet to see its source.</p>
      </Part>
      <Ways here="teachers" className="rd-ways"/>
    </div>
  </main>;
}
