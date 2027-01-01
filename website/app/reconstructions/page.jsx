import {Suspense} from 'react';
import ReconstructionExplorer from './reconstruction-explorer';
import {reconstructionSources} from './sources';
import './reconstructions.css';
import {pageMeta} from '../share.mjs';

export const metadata = pageMeta('Petroglyf | Reconstructions','Nordic rock art pictures, each with a trial tracing that no archaeologist has approved.','drawings');

export default function Page() {
  return <Suspense fallback={<main className="rx" aria-busy="true"/>}>
    <ReconstructionExplorer sources={reconstructionSources()}/>
  </Suspense>;
}
