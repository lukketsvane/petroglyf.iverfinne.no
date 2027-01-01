import Link from 'next/link';
import {drawing, number, version} from '../library';
import {CONTACT, MAKER, REPO, reportUrl, SITE} from '../site.mjs';
import Copy from './copy';
import './reading.css';

// What the pages for reading are made of: About, and one page for each kind of reader.
export const inspect = id => '/vectors/?inspect=' + id;
export const Glyph = ({box, d, rule}) => <svg viewBox={box} aria-hidden="true"><path d={d} fillRule={rule}/></svg>;

export const Part = ({id, title, children}) => <section className="rd-part" aria-labelledby={id}>
  <h2 id={id}>{title}</h2>
  <div>{children}</div>
</section>;

// Drawings that stand on the stone at the top of a page, each with a link to the drawing or to what is given:
// [id, words below it, {second line, href, box}]. So many across on a computer, so many on a phone.
export const Stand = ({drawings, across, phone, tall = 'clamp(180px,24vw,290px)'}) => <div className="rd-stone">
  <ul className="rd-stand" style={{'--across': across, '--phone': phone, '--tall': tall}}>
    {drawings.map(([id, words, {more, href, box} = {}]) => <li key={id}><Link href={href ?? inspect(id)} prefetch={false}>
      <Glyph {...drawing(id)} {...box && {box}}/>{words}{more && <small>{more}</small>}
    </Link></li>)}
  </ul>
</div>;

// A row of drawings, each with a link to the drawing itself: [id, words below it, second line].
export const Row = ({drawings}) => <ul className="rd-row">
  {drawings.map(([id, name, more]) => <li key={id}><Link href={inspect(id)} prefetch={false}>
    <Glyph {...drawing(id)}/><span>{name}</span>{more && <small>{more}</small>}
  </Link></li>)}
</ul>;

// Numbers with what they count, and a link to the page where the visitor meets the same number.
export const Counts = ({rows}) => <dl className="rd-counts">
  {rows.map(([n, what, href]) => <div key={what}>
    <dt>{href ? <Link href={href} prefetch={false}>{number(n)}</Link> : number(n)}</dt><dd>{what}</dd>
  </div>)}
</dl>;

// How to refer to the library as it was on the day this page was made.
export const Refer = () => <>
  <Copy>{`${MAKER} (${version.day.slice(-4)}). Petroglyf, a library of rock art drawings. Version of ${version.day} (${version.commit.slice(0, 9)}). ${SITE}`}</Copy>
  <p>The library changes. The letters and numbers in brackets name <a href={`${REPO}/tree/${version.commit}`}>this version</a>, which is kept, so others can find exactly what you used.</p>
</>;

export const Report = ({subject, children}) => <><a href={reportUrl(subject)}>{children}</a>{!CONTACT && ' (a public form on GitHub, which asks for an account there)'}</>;
