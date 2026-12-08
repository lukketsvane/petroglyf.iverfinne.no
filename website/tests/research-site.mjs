import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';

const read = path => JSON.parse(readFileSync(path,'utf8'));
const html=readFileSync('out/research/index.html','utf8');
const number=n=>n.toLocaleString('en-US');
const vectorIndex=read('public/vector-data/index.json');
const counts={forms:read('atlas/figures.json').rows.length,register:read('atlas/register.json').rows.length,scenes:read('atlas/scenes.json').scenes.length,vectors:vectorIndex.total};
for(const [key,value] of Object.entries(counts)){
  assert(value>0,key);
  assert(html.includes('data-count="'+key+'">'+number(value)+'</strong>'),'stale count: '+key);
}
const catalogue=read('atlas/figures.json'),excluded=read('atlas/excluded-figures.json'),review=read('atlas/review-figures.json');
const familyCounts=[0,0,0,0,0];
for(const r of catalogue.rows){
  if(Object.hasOwn(excluded,r[17])||r[14]<-9000||r[13]>0)continue;
  if(Object.hasOwn(review,r[17]))familyCounts[0]++;
  else if(catalogue.motif_classes[r[7]]!=='non_motif_artifact')familyCounts[r[6]]++;
}
for(const [i,key] of ['fragment','human','boat','animal','symbol'].entries()){
  const link=html.split('href="/view/?motif='+key+'"')[1]?.split('</a>')[0];
  assert(link?.includes('<small>'+number(familyCounts[i])+'</small>'),'motif link or count: '+key);
}
const persistence=read('../database/research/results/form-persistence-20261202.json').summaries.overall;
const structural=read('../database/research/results/structural-atlas-20261202.json').overall;
const human=read('../database/research/results/human-morphospace-20261202.json');
const simV4=read('../database/research/results/vector-similarity-v4/summary.json');
assert(html.includes('data-study="persistence">'+Math.round(persistence.record_rates[0]*100)+'% of '+number(persistence.records)));
assert(html.includes('data-study="structure">'+number(structural.stable)+' of '+number(structural.records)));
assert(html.includes('data-study="human">'+number(human.displayed)));
assert(html.includes('data-study="similarity-matches">'+number(simV4.top1_cross_group_count)));
assert(html.includes('data-study="similarity-walks">'+simV4.embedding_dim));
for(const file of ['form-persistence.png','structural-atlas.png','structural-atlas.html','human-morphospace-glyphs.png','human-morphospace.html','form-grammar.html','human-pathways.html','topology-test.html','morphology.html','figures.json','register.json','scenes.json','vector-similarity-matches.png','vector-similarity-walks.png','vector-similarity-matches.gif']){
  assert(html.includes('/'+file+'"'),'missing research link: '+file);
  assert(existsSync('out/'+file),'missing exported asset: '+file);
}
assert(html.includes('database/docs/DATA_MODEL.md')&&html.includes('database/docs/DATABASE_WORKFLOW.md'),'broken repo docs links');
assert(!html.includes('/blob/main/docs/'),'legacy docs path still present');
assert(existsSync('out/vectors/index.html'),'missing exported vectors page');
const vectorsHtml=readFileSync('out/vectors/index.html','utf8');
assert(vectorsHtml.includes(number(vectorIndex.total)+' published vectors'),'missing formatted vector total on /vectors/');
assert(vectorsHtml.includes('<details class="vector-archives"'),'missing collapsible supplement archive list');
for(const path of ['index.html','view/index.html','reconstructions/index.html','vectors/index.html','research/index.html']){
  const pageHtml=readFileSync('out/'+path,'utf8');
  assert(pageHtml.includes('href="/research/"'),'missing research navigation: '+path);
  assert(pageHtml.includes('href="/vectors/"'),'missing vectors navigation: '+path);
}
console.log('PASS: research navigation, build-time counts, findings, vector similarity and linked assets');
