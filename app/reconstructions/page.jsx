import {Suspense} from 'react';
import ReconstructionExplorer from './reconstruction-explorer';
import {reconstructionSources} from './sources';
import './reconstructions.css';

export const metadata = {title:'Petroglyf | Reconstructions'};

export default function Page() {
  return <Suspense fallback={<main className="rx" aria-busy="true"/>}>
    <ReconstructionExplorer sources={reconstructionSources()}/>
  </Suspense>;
}
