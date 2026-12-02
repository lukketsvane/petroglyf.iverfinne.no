import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';

const read = path => JSON.parse(readFileSync(path,'utf8'));
const html=readFileSync('out/research/index.html','utf8');
const number=n=>n.toLocaleString('en-US');
const counts={forms:read('atlas/figures.json').rows.length,register:read('atlas/register.json').rows.length,scenes:read('atlas/scenes.json').scenes.length};
for(const [key,value] of Object.entries(counts)){
  assert(value>0,key);
  assert(html.includes('data-count="'+key+'">'+number(value)+'</strong>'),'stale count: '+key);
}
const persistence=read('research/results/form-persistence-20261202.json').summaries.overall;
const structural=read('research/results/structural-atlas-20261202.json').overall;
const human=read('research/results/human-morphospace-20261202.json');
assert(html.includes('data-study="persistence">'+Math.round(persistence.record_rates[0]*100)+'% of '+number(persistence.records)));
assert(html.includes('data-study="structure">'+number(structural.stable)+' of '+number(structural.records)));
assert(html.includes('data-study="human">'+number(human.displayed)));
for(const file of ['form-persistence.png','structural-atlas.png','structural-atlas.html','human-morphospace-glyphs.png','human-morphospace.html','form-grammar.html','human-pathways.html','topology-test.html','morphology.html','figures.json','register.json','scenes.json']){
  assert(html.includes('/'+file+'"'),'missing research link: '+file);
  assert(existsSync('out/'+file),'missing exported asset: '+file);
}
for(const path of ['index.html','view/index.html','reconstructions/index.html','research/index.html']){
  assert(readFileSync('out/'+path,'utf8').includes('href="/research/"'),'missing research navigation: '+path);
}
console.log('PASS: research navigation, build-time counts, findings and linked assets');
