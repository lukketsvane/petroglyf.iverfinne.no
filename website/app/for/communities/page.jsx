import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {Fragment} from 'react';
import Link from 'next/link';
import {countries, countryName, find, index, meta, number} from '../../library';
import {pageMeta} from '../../share.mjs';
import {CONTACT, MAKER, REPO} from '../../site.mjs';
import {Part} from '../reading';
import Ways from '../ways';
import {AUSTRALIA, STATES} from './places';
import './communities.css';

export const metadata = pageMeta('Petroglyf for the communities the carvings belong to', 'What is here from your country, how to have it taken down, and what cannot be undone.', 'communities');

// The form on GitHub can be read by everyone, so it asks for the drawing or the place and for nothing else.
const ASK = '?' + new URLSearchParams({[CONTACT ? 'subject' : 'title']: 'Please hide', body: 'Drawing or place: \n\nYou need not say why.' + (CONTACT ? '' : ' Everyone can read what is written here.')}).toString().replaceAll('+', '%20');

// The drawings that wait for an answer, each group under the place it is from.
const waiting = JSON.parse(readFileSync(join(process.cwd(), '..', 'database', 'research', 'tracing-holds', 'custodians.json'), 'utf8'));
const hidden = place => waiting.filter(({reason}) => reason.startsWith(place)).reduce((sum, {ids}) => sum + ids.length, 0);

// How many drawings each part of a country has, and each place in it.
async function partsOf(country, list) {
  const {ids} = await find({country}), partOf = id => list.find(([, words]) => words.test(meta.regions[meta.items[id][1]])), counted = new Set();
  return Promise.all(list.map(async part => {
    const [name, , places] = part, count = ids.filter(id => partOf(id) === part).length;
    const rows = (await Promise.all(places.map(async ([q, work, name = q]) => ({name, work, ...await find({q, country})})))).filter(row => row.count).sort((a, b) => b.count - a.count);
    for (const row of rows) for (const id of row.ids) {
      if (partOf(id) !== part || counted.has(id)) throw Error(`The page for communities counts ${id} under ${row.name}, where it is not from, or twice`);
      counted.add(id);
    }
    return {name, count, rows, more: count - rows.reduce((sum, row) => sum + row.count, 0)};
  }));
}

const Places = ({code, parts}) => <>
  <h3><Link href={'/vectors/?country=' + code} prefetch={false}>{countryName(code)}</Link></h3>
  {parts.filter(({count}) => count).map(({name, count, rows, more}) => <details key={name} className="co-part">
    <summary>{name} <span>{number(count)}</span></summary>
    <table>
      <thead><tr><th scope="col">Place</th><th scope="col">Drawings</th><th scope="col">Drawn from</th></tr></thead>
      <tbody>
        {rows.map(({name, count, href, work}) => <tr key={name}><th scope="row"><Link href={href} prefetch={false}>{name}</Link></th><td>{number(count)}</td><td>{work}</td></tr>)}
        {more > 0 && <tr><th scope="row">Other places</th><td>{number(more)}</td><td/></tr>}
      </tbody>
    </table>
  </details>)}
</>;

export default async function Page() {
  const [australia, states] = await Promise.all([partsOf('AU', AUSTRALIA), partsOf('US', STATES)]), all = Object.fromEntries(countries);
  const others = countries.filter(([code]) => code !== 'AU' && code !== 'US').map(([code, n]) => [countryName(code), code, n]).sort(([a], [b]) => a.localeCompare(b, 'en'));
  return <main className="rd">
    <div className="rd-stone co-stone"/>
    <div className="rd-wrap">
      <h1>We have not asked you</h1>
      <p className="rd-lead">Petroglyf has {number(index.total)} drawings of rock carvings and paintings. {MAKER} made it from books and archives, and asked none of the people whose places these are. You can <a href="#hide">have a drawing or a whole place hidden</a>, but <a href="#stays">copies already saved</a> will not come back.</p>

      <Part id="here" title="What is here from our country?">
        <p>{number(all.AU)} drawings from Australia, {number(all.US)} from the United States, and the rest from <a href="#others">{others.length} other countries and territories</a>.</p>
        <p>The links open pictures. Some may be for certain people only, and we do not know which. The Australian Museum warns Aboriginal and Torres Strait Islander readers that the works behind our drawings from <a href="https://journals.australian.museum/lorblanchet-2018-tech-rep-aust-mus-online-27-59161/">Murujuga</a> and <a href="https://journals.australian.museum/mccarthy-and-macintosh-1962-rec-aust-mus-2513-249298/">Mutawintji</a> “may relate to religious beliefs, death, burial practices or initiation ceremonies and rites”.</p>
        <p>Of the drawings from the United States, {number((await find({q: 'Tutuveni'})).count)} are from Tutuveni in Arizona, where Hopi clans carved their signs.</p>
        <p>Open a part of the country to see its places.</p>
        <Places code="AU" parts={australia}/>
        <Places code="US" parts={states}/>
        <h3 id="others">Other countries and territories</h3>
        <p className="rd-countries">{others.map(([name, code, n], i) => <Fragment key={code}>{i > 0 && ', '}<Link href={'/vectors/?country=' + code} prefetch={false}>{name}</Link>{'\u00a0' + number(n)}</Fragment>)}</p>
        <form className="co-find" action="/vectors/"><label htmlFor="co-place">Name of a place</label><input id="co-place" name="q" type="search" required autoComplete="off" enterKeyHint="search"/><button>Show the drawings</button></form>
        <p>Most names are from the books, so look under the country too.</p>
      </Part>

      <Part id="hidden" title="What have we hidden already?">
        <p>{number(hidden(''))} drawings, until the people whose places they are from have answered. We have not asked them yet.</p>
        <ul>
          <li>{number(hidden('Murujuga'))} from Murujuga: every one that shows a person, or may show one. The <a href="https://murujuga.org.au/rock-art-tours-and-cultural-training/">Murujuga Aboriginal Corporation</a> asks visitors not to “photograph or share images of rock art depicting faces or humanoid figures”.</li>
          <li>{number(hidden('Port Hedland'))} from Port Hedland, from the pages where the book shows sacred boards.</li>
          <li>{number(hidden('Worrorra'))} from Worrorra Country, all from a Wanjina rock.</li>
          <li>{number(hidden('Tutuveni'))} from Tutuveni in Arizona, which show masks or the face of the sun.</li>
          <li>{number(hidden('Navajo'))} from the Navajo Reservoir in New Mexico: holy people, masks and headdresses, and other figures like them.</li>
        </ul>
        <p>We chose them from the books and the pictures, so there may be more.</p>
      </Part>

      <Part id="hide" title="Can we have something taken down?">
        <p>Yes: a drawing, a place, its point on the map, or the words beside a drawing. You need not say why, and we hide it while we look into it. Who decides in the end, and when, is not settled.</p>
        <p>{CONTACT ? <>Write to <a href={`mailto:${CONTACT}${ASK}`}>{CONTACT}</a> and name the drawing or the place.</>
          : <>Today the only way to ask is <a href={`${REPO}/issues/new${ASK}`}>a public form on GitHub</a>, which needs an account. That is no fair route. Everyone can read it, so name only the drawing or the place.</>} “Tell us” beside a drawing fills in its name.</p>
      </Part>

      <Part id="stays" title="What cannot be undone?">
        <p>Copies already saved. Anyone can take thousands of drawings in one file, and we do not know who has.</p>
        <p>Hidden drawings stay in older versions of <a href={REPO}>our files on GitHub</a>, and in <a href={index.archive.split('/resolve/')[0]}>an earlier copy</a> on the website Hugging Face, mostly Nordic, with some from Depuch Island and the Americas. Both are ours, so ask about them too.</p>
      </Part>

      <Part id="exact" title="How exact are the places on the map?">
        <p>In the Nordic countries, near enough to find the rock. Elsewhere a point stands for a whole site, island or region, and is rounded to about a kilometre.</p>
        <p>The button “Near me” on the map leads only to places in the Nordic registers.</p>
      </Part>

      <Part id="use" title="What may others do with them?">
        <p>We have set no limits, not even on selling. We ask people to check the terms of the book or archive. Our page <Link href="/for/designers/" prefetch={false}>for designers</Link> says that some peoples want to be asked first, and the library says beside drawings from Australia that we have not asked.</p>
      </Part>
      <Ways here="communities" className="rd-ways"/>
    </div>
  </main>;
}
