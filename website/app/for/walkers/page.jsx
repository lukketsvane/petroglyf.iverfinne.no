import Link from 'next/link';
import {drawing, find, number} from '../../library';
import {pageMeta} from '../../share.mjs';
import Copy from '../copy';
import {Part, Stand} from '../reading';
import Ways from '../ways';
import {Near, Stone, Town} from './go';
import './walkers.css';

export const metadata = pageMeta('Petroglyf for people who have found a carving', 'Find out what the shape is called, see which places are near you, and learn whom to tell about a new find.', 'walkers');

// What a walker in Scandinavia or Britain may meet: one clear drawing, the name, the filter that finds the others, and room
// around those that would shout louder than the rest.
const SHAPES = [
  ['sdb-tan1-116-1-1724-623', 'Cup mark', {class: 'cup_mark'}, 2.2],
  ['hr_8d510152854c_003', 'Ship', {class: 'bronze_age_ship'}],
  ['hr_68a8103474fd_001', 'Wheel cross', {class: 'sun_wheel'}],
  ['hr_8e69e5cdd2b4_000', 'Person', {class: 'anthropomorph'}],
  ['hr_fc2cc08f9136_001', 'Footprints', {class: 'footprint'}],
  ['aspeberget-moyano-04155aeb44', 'Deer', {class: 'deer'}],
  ['shfa-116169-c472', 'Horse', {class: 'horse'}],
  ['dand-1885-453-1-1328-1841', 'Spiral', {class: 'geometric_spiral'}, 1.25],
  ['simpson-1867-302-2-626-603', 'Cup and ring', {class: 'ring', country: 'GB'}, 1.25]
];
const roomy = (box, by) => { const [x, y, w, h] = box.split(' ').map(Number); return [x - w * (by - 1) / 2, y - h * (by - 1) / 2, w * by, h * by].join(' '); };

// Where known places can be looked up, and who takes word of a new one. Each page was opened and read on 1 January 2027.
// &shy; lets a long word break where it should on the narrowest phones.
const OFFICES = [
  ['Norway', <a href="https://www.kulturminnesok.no/kart/">Kulturminne&shy;søk</a>, <>The county (fylkes&shy;kommunen), for example <a href="https://ofk.no/tjenester/kulturminner/arkeologi/funn-og-metallsok/">Østfold</a>. For Sámi sites, the <a href="https://sametinget.no/kulturminne-og-bygningsvern/har-du-funnet-noe-gammelt/funn-av-kulturminner/">Sámi Parliament</a> (Same&shy;tinget)</>],
  ['Sweden', <a href="https://app.raa.se/open/fornsok/">Fornsök</a>, <>The <a href="https://www.lansstyrelsen.se/">county board</a> (läns&shy;styrelsen). Tanum is in <a href="https://www.lansstyrelsen.se/vastra-gotaland/samhalle/kulturmiljo/fornlamningar-och-fornfynd.html">Västra Götaland</a></>],
  ['Denmark', <a href="https://slks.dk/omraader/kulturarv/databaserne/fund-og-fortidsminder/">Fund og Fortids&shy;minder</a>, <>The archaeological museum for the area, for example <a href="https://bornholmsmuseum.dk/da/museet/fund-og-byggeplaner/">Bornholms Museum</a></>],
  ['Finland', <a href="https://www.kyppi.fi/palveluikkuna/mjreki/read/asp/r_default.aspx">kyppi.fi</a>, <a href="https://www.museovirasto.fi/en/cultural-environment/archaeological-cultural-heritage/reporting-a-discovery">Finnish Heritage Agency</a>],
  ['Scotland', <a href="https://rockart.scot/scotlands-rocks-art-map/">Scotland’s Rock Art</a>, <a href="https://rockart.scot/record/finding-rock-art/">Historic Environment Scotland</a>],
  ['England', <a href="https://www.algao.org.uk/localgov/hersmr">The council’s Historic Environment Record</a>, <a href="https://www.algao.org.uk/algao-uk/orgs">The council’s archaeologist</a>],
  ['Wales', <a href="https://archwilio.org.uk/">Archwilio</a>, <a href="https://heneb.org.uk/historic-environment-records-her/">Heneb</a>],
  ['Ireland', <a href="https://www.archaeology.ie/advice-and-support/locate-a-monument-or-wreck/historic-environment-viewer/">Historic Environment Viewer</a>, <a href="https://www.archaeology.ie/advice-and-support/locate-a-monument-or-wreck/report-a-new-discovery/">National Monuments Service</a>]
];

const WORDS = [
  ['nb', 'Norsk', `Hei,

Jeg tror jeg har funnet en helleristning som ikke er registrert. Kan dere si meg om den er kjent?

Sted: [kommune, nærmeste gård og veien dit]
Posisjon: [breddegrad, lengdegrad]
Det jeg så: [for eksempel et skip, omtrent 40 cm langt]
Dato: [dato]

Bilder er vedlagt. Jeg har latt berget være som det var, og holder stedet for meg selv til dere svarer.

Hilsen
[navn og telefon]`],
  ['sv', 'Svenska', `Hej,

Jag tror att jag har hittat en hällristning som inte är registrerad. Kan ni säga om den är känd?

Plats: [kommun, närmaste gård och vägen dit]
Position: [latitud, longitud]
Det jag såg: [till exempel ett skepp, ungefär 40 cm långt]
Datum: [datum]

Bilder bifogas. Jag har lämnat hällen som den var och håller platsen för mig själv tills ni svarar.

Hälsningar
[namn och telefon]`],
  ['en', 'English', `Hello,

I think I have found an unrecorded rock carving. Can you tell me whether it is already known?

Place: [council, nearest farm and the way there]
Position: [latitude, longitude]
What I saw: [for example a cup with two rings, about 30 cm across]
Date: [date]

Pictures are attached. I left the rock as it was, and will keep the place to myself until you answer.

Kind regards,
[name and phone number]`]
];

export default async function Page() {
  const shapes = await Promise.all(SHAPES.map(async ([id, name, filter, room]) => {
    const {count, ids, href} = await find(filter);
    if (!ids.includes(id)) throw Error(`The page for walkers teaches a name that the library has taken away: ${name}, ${id}`);
    const many = <span className="wa-many">{number(count)} {filter.country && 'UK '}drawings</span>;
    return [id, <span className="wa-name">{name}</span>, {href, more: many, box: room && roomy(drawing(id).box, room)}];
  }));
  return <main className="rd">
    <Stand drawings={shapes} across={9} phone={3} tall="clamp(78px,10vw,140px)"/>
    <div className="rd-wrap">
      <h1>What did you see?</h1>
      <p className="rd-lead">Press the shape most like it to see others, and where they come from.</p>

      <Part id="none" title="None of these?">
        <p>Draw it as you remember it. The drawings most like yours appear under it, and the map shows where they come from.</p>
        <Stone className="wa-go">Draw it on our stone</Stone>
        <p>Only outlines are compared, so some will be something else, and many have no name.</p>
        <p>Was it a long curved line with many short upright strokes? That is probably <Link href="/vectors/?class=bronze_age_ship" prefetch={false}>a ship</Link> if you were in Scandinavia, and the strokes are read as its crew. But look twice: <a href="https://www.rockart.scot/record/finding-rock-art/">ice, frost and ploughs</a> make lines and hollows too.</p>
      </Part>

      <Part id="near" title="What is near me?">
        <p>The map lists the closest places, and says how far they are and which way. Your position stays on your phone.</p>
        <Near>Show the places near me</Near>
        <p>Planning a trip? <Town>Type the name of a town</Town>, for example Halden or Tanumshede.</p>
        <p>It has places from the registers of Sweden, Norway, Finland and Denmark, and none in Britain or Ireland. There, use <a href="#offices">the registers below</a>.</p>
        <p>The map does not say which places have a path or a sign. In Tanum, Sweden, four have both, and parking: <a href="https://www.vitlyckemuseum.se/tanums-varldsarv/">Vitlycke, Aspeberget, Litsleby and Fossum</a>.</p>
      </Part>

      <Part id="old" title="How old is it, and what does it mean?">
        <p>In Bohuslän, where Tanum is, people carved <a href="https://www.vitlyckemuseum.se/kunskap--fakta/vad-sager-hallritsningarna/hur-gamla-ar-hallristningarna/">between 1700 and 200 BCE</a>. British cups and rings are <a href="https://rockart.scot/about-rock-art/about-rock-art-dating-rock-art/">thought to be older</a>, roughly 4000 to 1800 BCE.</p>
        <p>Nobody knows for certain what it meant. The wheel cross is usually read as <a href="https://lex.dk/helleristninger">the sun</a>, and the ship as <a href="https://www.vitlyckemuseum.se/kunskap--fakta/vad-sager-hallritsningarna/ar-baten-en-bat/">a voyage</a> of the living, the dead or the sun.</p>
      </Part>

      <Part id="dont" title="What must I not do?">
        <p>Do not change it. No scraping, water, chalk, rubbing or fire, and no walking on the carved rock. Scotland’s <a href="https://rockart.scot/media/sites/9/2025/05/Rock_Art_Code.pdf">Rock Art Code</a> says why. The law in <a href="https://lovdata.no/dokument/NL/lov/1978-06-09-50">Norway</a> and <a href="https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/kulturmiljolag-1988950_sfs-1988-950/">Sweden</a> protects old carvings, also those nobody has registered.</p>
      </Part>

      <Part id="new" title="Have I found a new one?">
        <p>Perhaps. In northern Bohuslän <a href="https://www.raa.se/evenemang/upplev-kulturarvet/varldsarv-i-sverige/alla-varldsarv-i-sverige/hallristningsomradet-tanum/">new ones are found all the time</a>.</p>
        <ol className="wa-steps">
          <li><strong>Leave it as it is,</strong> moss, lichen and turf too.</li>
          <li><strong>Take pictures when the sun is low,</strong> or after dark with a lamp held from the side. Put something beside it to show the size, and take one picture of the whole rock.</li>
          <li><strong>Note the position.</strong> An iPhone shows it in the Compass app, and Google Maps when you hold a finger on the spot.</li>
          <li><strong>Look it up</strong> on our map and in the register below. A place missing on our map may be well known.</li>
          <li><strong>Write to the office</strong> beside it.</li>
          <li><strong>Keep the place to yourself</strong> until they have answered.</li>
        </ol>
        <table id="offices" className="wa-offices">
          <thead><tr><th scope="col">Country</th><th scope="col">Register</th><th scope="col">Office</th></tr></thead>
          <tbody>{OFFICES.map(([country, register, office]) => <tr key={country}><th scope="row">{country}</th><td>{register}</td><td>{office}</td></tr>)}</tbody>
        </table>
      </Part>

      <Part id="words" title="What do I write?">
        <p>Choose a language, copy the words, fill in the brackets and add your pictures. Ireland has a form of its own.</p>
        {WORDS.map(([lang, name, words]) => <details key={lang} className="wa-words"><summary lang={lang}>{name}</summary><Copy><span lang={lang}>{words}</span></Copy></details>)}
      </Part>

      <Ways here="walkers" className="rd-ways"/>
    </div>
  </main>;
}
