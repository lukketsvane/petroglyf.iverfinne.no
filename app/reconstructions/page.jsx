import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {Suspense} from 'react';
import ReconstructionExplorer from './reconstruction-explorer';
import manifest from '../../public/reconstruction-data/index.json';
import './reconstructions.css';

export const metadata = {title:'Petroglyf | Reconstructions'};

// source_id -> scene id, resolved at build time so the client receives only the few links it needs.
function scenesBySource() {
  const ids = new Set(manifest.sources.map(s=>s.source_id));
  const {scenes} = JSON.parse(readFileSync(join(process.cwd(),'atlas','scenes.json'),'utf8'));
  const links = {};
  for (const s of scenes) if (ids.has(s.source_id) && !(s.source_id in links)) links[s.source_id] = s.id;
  return links;
}

// Only published geometry is shown: sources and variants without it stay in Figma.
const published = {...manifest, sources: manifest.sources.map(s=>({...s, variants: s.variants.filter(v=>v.public)})).filter(s=>s.variants.length)};

export default function Page() {
  return <Suspense fallback={<main className="rx" aria-busy="true"/>}>
    <ReconstructionExplorer manifest={published} scenes={scenesBySource()}/>
  </Suspense>;
}
