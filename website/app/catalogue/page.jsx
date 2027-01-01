import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Catalogue from './catalogue-client';
import './catalogue.css';
import {pageMeta} from '../share.mjs';

export const metadata = pageMeta('Petroglyf | Catalogue', 'Lines from registers and surveys of rock art, in words and without pictures.', 'map');

export default function Page() {
  const manifest = JSON.parse(readFileSync(join(process.cwd(), 'public', 'catalogue-data', 'manifest.json'), 'utf8'));
  if (manifest.schema !== 1 || manifest.total !== manifest.kinds.reduce((total, category) => total + category.count, 0)) {
    throw new Error('Invalid catalogue manifest');
  }
  const surveys = [
    {kind: 'uk', label: 'UK sites and panels', file: 'britain.json'},
    {kind: 'ireland', label: 'Irish motifs and groups', file: 'ireland.json'},
    {kind: 'bohuslan', label: 'Bohuslän counts', file: 'bohuslan.json'},
    {kind: 'sweden', label: 'Sweden · features, surfaces and counts', file: 'sweden.json'}
  ].map(view => {
    const records = JSON.parse(readFileSync(join(process.cwd(), 'public', 'catalogue-data', view.file), 'utf8'));
    return {...view, count: records.length};
  });
  return <main className="catalogue">
    <div className="catalogue-content">
      <Catalogue manifest={manifest} surveys={surveys}/>
    </div>
  </main>;
}
