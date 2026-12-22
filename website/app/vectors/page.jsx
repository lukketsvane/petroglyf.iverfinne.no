import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Vectors from './vectors-client';
import '../catalogue/catalogue.css';
import './vectors.css';

export const metadata = {title: 'Petroglyf | Download vectors'};

export default function Page() {
  const index = JSON.parse(readFileSync(join(process.cwd(), 'public', 'vector-data', 'index.json'), 'utf8'));
  if (index.total !== index.records.length || index.total !== index.chunks.reduce((sum, chunk) => sum + chunk.count, 0)) {
    throw new Error('Invalid vector index');
  }
  const {total, archive, archive_count, groups} = index;
  return <main className="catalogue"><div className="catalogue-content vector-content">
    <Vectors summary={{total, archive, archive_count, groups}}/>
  </div></main>;
}
