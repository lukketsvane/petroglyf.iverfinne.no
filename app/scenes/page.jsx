import { Suspense } from 'react';
import manifest from '../../public/reconstruction-data/index.json';
import SceneExplorer from './scene-explorer';
import './scenes.css';

export const metadata = { title: 'Petroglyf | Scene Explorer' };

// Sources with a published (public) relief candidate, resolved at build time.
const relief = manifest.sources.filter(s => s.variants.some(v => v.public)).map(s => s.source_id);

export default function Page() {
  return <Suspense fallback={<main className="scene-shell"><div className="sx"/></main>}>
    <SceneExplorer relief={relief}/>
  </Suspense>;
}
