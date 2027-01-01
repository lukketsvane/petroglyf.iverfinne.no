import {Fragment} from 'react';
import Link from 'next/link';
import {countries, countryName, find, index, meta, number} from '../../library';
import {pageMeta} from '../../share.mjs';
import {CONTACT, MAKER, REPO} from '../../site.mjs';
import {Part} from '../reading';
import Ways from '../ways';
import './communities.css';

export const metadata = pageMeta('Petroglyf for the communities the carvings belong to', 'What is here from your country, how to have it taken down, and what cannot be undone.', 'communities');

// The parts of Australia, each with words that its regions have in the library, and its places: a search that finds every drawing
// from there and no other, and the work they were cut from.
const AUSTRALIA = [
  ['Pilbara, Western Australia', /Pilbara/, [['Murujuga', 'Lorblanchet 2018'], ['Port Hedland', 'McCarthy 1962'], ['Depuch Island', 'McCarthy 1961, Mallery 1893'],
    ['Roebourne', 'Wright 1964'], ['Gallery Hill, Woodstock-Abydos', 'Mountford 1965']]],
  ['The rest of Western Australia', /Western Australia/, [['Kybra', 'Gunn and others 2011'], ['Boom Boom Spring, Waldburg Range', 'McCaskill 1968'], ['Worrora Country', 'Love 1930']]],
  ['Northern Territory', /Northern Territory/, [['Nawarla Gabarnmang', 'Gunn 2016'], ['Yingalarri', 'David and others 1990'], ['Mirarr Gunwarddebim', 'David and others 2017'],
    ['Sleisbeck', 'Mountford 1958'], ['Willeroo and Mountain Creek', 'Mountford and Brandl 1968'], ['Kakadu', 'A source we cannot trace']]],
  ['New South Wales', /New South Wales/, [['Mutawintji', 'McCarthy and Macintosh 1962'], ['Port Jackson and Broken Bay', 'Campbell 1899'],
    ['Sydney', 'McCarthy 1956 and 1959, McDonald 2008, Etheridge 1904, Mallery 1893'], ['Mathews Proc', 'Mathews 1897', 'Place not noted'], ['Conjola', 'McCarthy 1959']]],
  ['South Australia', /South Australia/, [['Mount Lofty and Flinders Ranges', 'Mountford 1957 to 1960'], ['Pitcairn Station', 'Edwards 1964'], ['Nackara Springs', 'Edwards 1965'],
    ['Musgrave and Mann Ranges', 'Mountford 1955'], ['Malkia and Owieandana', 'Hale and Tindale 1925'], ['Upper Wepowie Creek', 'Burrows 1967']]],
  ['Queensland', /Queensland/, [['Princess Charlotte Bay', 'Hale and Tindale 1934'], ['Stanley Island', 'Hale and Tindale 1934']]],
  ['Elsewhere in Australia', /^/, []]
];

// The form on GitHub can be read by everyone, so it asks for the drawing or the place and for nothing else.
const ASK = '?' + new URLSearchParams({[CONTACT ? 'subject' : 'title']: 'Please hide', body: 'Drawing or place: \n\nYou need not say why.' + (CONTACT ? '' : ' Everyone can read what is written here.')}).toString().replaceAll('+', '%20');

export default async function Page() {
  const {count: total, ids} = await find({country: 'AU'});
  const partOf = id => AUSTRALIA.find(([, words]) => words.test(meta.regions[meta.items[id][1]]));
  const parts = await Promise.all(AUSTRALIA.map(async part => {
    const [name, , places] = part, count = ids.filter(id => partOf(id) === part).length;
    const rows = (await Promise.all(places.map(async ([q, work, name = q]) => ({name, work, ...await find({q, country: 'AU'})})))).filter(row => row.count).sort((a, b) => b.count - a.count);
    return {name, count, rows, more: count - rows.reduce((sum, row) => sum + row.count, 0)};
  }));
  const others = countries.filter(([code]) => code !== 'AU').map(([code, n]) => [countryName(code), code, n]).sort(([a], [b]) => a.localeCompare(b, 'en'));
  const people = await find({q: 'Murujuga', class: 'anthropomorph'}), nameless = await find({q: 'Murujuga', scope: 'nameless'});
  return <main className="rd">
    <div className="rd-stone co-stone"/>
    <div className="rd-wrap">
      <h1>We have not asked you</h1>
      <p className="rd-lead">Petroglyf has {number(index.total)} drawings of rock carvings and paintings. {MAKER} made it from books and archives, and asked none of the people whose places these are. You can <a href="#hide">have a drawing or a whole place hidden</a>, but <a href="#stays">copies already saved</a> will not come back.</p>

      <Part id="here" title="What is here from our country?">
        <p>{number(total)} drawings from Australia, and the rest from <a href="#others">{others.length} other countries and territories</a>.</p>
        <p>The links open pictures. Some may be for certain people only, and we do not know which. The Australian Museum warns Aboriginal and Torres Strait Islander readers that the works behind our drawings from <a href="https://journals.australian.museum/lorblanchet-2018-tech-rep-aust-mus-online-27-59161/">Murujuga</a> and <a href="https://journals.australian.museum/mccarthy-and-macintosh-1962-rec-aust-mus-2513-249298/">Mutawintji</a> “may relate to religious beliefs, death, burial practices or initiation ceremonies and rites”.</p>
        <table className="co-places">
          <caption><h3><Link href="/vectors/?country=AU" prefetch={false}>Australia</Link></h3></caption>
          <thead><tr><th scope="col">Place</th><th scope="col">Drawings</th><th scope="col">Drawn from</th></tr></thead>
          {parts.filter(({count}) => count).map(({name, count, rows, more}) => <tbody key={name}>
            <tr><th scope="rowgroup">{name}</th><td>{number(count)}</td><td/></tr>
            {rows.map(({name, count, href, work}) => <tr key={name}><th scope="row"><Link href={href} prefetch={false}>{name}</Link></th><td>{number(count)}</td><td>{work}</td></tr>)}
            {more > 0 && <tr><th scope="row">Other places</th><td>{number(more)}</td><td/></tr>}
          </tbody>)}
        </table>
        <h3 id="others">Other countries and territories</h3>
        <p className="rd-countries">{others.map(([name, code, n], i) => <Fragment key={code}>{i > 0 && ', '}<Link href={'/vectors/?country=' + code} prefetch={false}>{name}</Link>{'\u00a0' + number(n)}</Fragment>)}</p>
        <form className="co-find" action="/vectors/"><label htmlFor="co-place">Name of a place</label><input id="co-place" name="q" type="search" required autoComplete="off" enterKeyHint="search"/><button>Show the drawings</button></form>
        <p>Most names are from the books, so look under the country too.</p>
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
        <p>We have set no limits, not even on selling. We ask people to check the terms of the book or archive. Only our page <Link href="/for/designers/" prefetch={false}>for designers</Link> says that some peoples want to be asked first.</p>
        {people.count > 0 && <p>The <a href="https://murujuga.org.au/rock-art-tours-and-cultural-training/">Murujuga Aboriginal Corporation</a> asks visitors not to “photograph or share images of rock art depicting faces or humanoid figures”. We show {number(people.count)} from Murujuga named “person”, and some of the {number(nameless.count)} without a name may show people.</p>}
      </Part>
      <Ways here="communities" className="rd-ways"/>
    </div>
  </main>;
}
