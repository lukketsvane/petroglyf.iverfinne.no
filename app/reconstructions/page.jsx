import ReconstructionExplorer from './reconstruction-explorer';
import manifest from '../../public/reconstruction-data/index.json';
import '../scenes/scenes.css';
import './reconstructions.css';

export const metadata = {title:'Petroglyf | Reconstructions'};

export default function Page() {
  return <ReconstructionExplorer manifest={manifest}/>;
}
