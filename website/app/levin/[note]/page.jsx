import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { marked } from 'marked';
import '../levin.css';
import './note.css';
import { pageMeta } from '../../share.mjs';

const notes = {
  'report': 'Report on both rounds',
  'experiment-plan': 'Copying experiment',
  'light-cone': 'The cognitive light cone'
};

export const dynamicParams = false;

export function generateStaticParams() {
  return Object.keys(notes).map(note => ({ note }));
}

export async function generateMetadata({ params }) {
  const { note } = await params;
  return pageMeta(notes[note] + ' | Petroglyf', notes[note] + ', a note to the study Petroglyphs as minds.', 'research');
}

export default async function Note({ params }) {
  const { note } = await params;
  if (!Object.hasOwn(notes, note)) notFound();

  const source = readFileSync(join(process.cwd(), 'public', 'levin', note + '.md'), 'utf8');
  const base = new URL('https://petroglyf.iverfinne.no/levin/');
  const html = marked.parse(source, {
    walkTokens(token) {
      if (token.type === 'html') throw new Error('Unexpected raw HTML in ' + note);
      if (token.type !== 'image' && token.type !== 'link') return;
      const url = new URL(token.href, base);
      if (url.protocol !== 'https:') throw new Error('Invalid study link in ' + note);
      if (url.origin === base.origin) {
        token.href = url.pathname.replace(/\.md$/, '/') + url.search + url.hash;
      }
    }
  });

  return <main className="lv-page">
    <div className="lv-note">
      <header>
        <Link className="lv-back" href="/levin/" prefetch={false}>← Interactive study</Link>
        <a href={'/levin/' + note + '.md'} download>Save Markdown</a>
      </header>
      <article dangerouslySetInnerHTML={{ __html: html }} />
      <nav aria-label="Related reading">
        {Object.entries(notes).filter(([key]) => key !== note).map(([key, title]) =>
          <Link key={key} href={'/levin/' + key + '/'} prefetch={false}>{title} →</Link>
        )}
        <a href="/levin/petroglyphs-as-minds.pdf">Read the manuscript · PDF, 11 pages</a>
      </nav>
    </div>
  </main>;
}
