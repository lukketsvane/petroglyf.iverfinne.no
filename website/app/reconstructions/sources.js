import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import manifest from '../../public/reconstruction-data/index.json';

const read = (...path) => JSON.parse(readFileSync(join(process.cwd(),...path),'utf8'));

export function reconstructionSources() {
  const {scenes}=read('atlas','scenes.json');
  const unmapped=read('public','scene-data','unmapped','index.json');
  const bySource=new Map();
  for(const scene of scenes)if(!bySource.has(scene.source_id))bySource.set(scene.source_id,scene.id);
  const indexed=new Set(manifest.sources.map(s=>s.source_id));
  const sources=manifest.sources.map(s=>({...s,scene:bySource.get(s.source_id),variants:s.variants.filter(v=>v.public)})).filter(s=>s.variants.length);
  const additions=[];
  for(const s of [...scenes,...unmapped]){
    if(s.kind!=='candidate_composition'||indexed.has(s.source_id))continue;
    const hash=s.id.slice('candidate:'.length);
    const record=read('..','database','research','ingestions',hash+'.json');
    if(record.source_id!==s.source_id||record.source_sha256!==hash)throw Error('Catalogue source mismatch: '+s.id);
    additions.push({source_id:s.source_id,site:s.site,source_url:s.source_url,figma_url:record.figma_url,scene:s.members?s.id:undefined,notes:[],variants:[{
      id:s.id,name:'Catalogue tracing',kind:s.kind,public:true,width:s.width,height:s.height,
      geometry_url:s.geometry_url,geometry_sha256:s.geometry_sha256,element_count:s.figure_ids.length
    }]});
    indexed.add(s.source_id);
  }
  return sources.concat(additions.sort((a,b)=>a.site.localeCompare(b.site,'en')||a.source_id.localeCompare(b.source_id)));
}
