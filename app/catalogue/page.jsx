import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Catalogue from './catalogue-client';
import './catalogue.css';

export const metadata = {title: 'Petroglyf | Catalogue'};

export default function Page() {
  const manifest = JSON.parse(readFileSync(join(process.cwd(), 'public', 'catalogue-data', 'manifest.json'), 'utf8'));
  if (manifest.schema !== 1 || manifest.total !== manifest.kinds.reduce((total, category) => total + category.count, 0)) {
    throw new Error('Invalid catalogue manifest');
  }
  return <main className="catalogue">
    <div className="catalogue-content">
      <h1>Catalogue</h1>
      <Catalogue manifest={manifest}/>
    </div>
  </main>;
}
