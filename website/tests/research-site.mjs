import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,readdirSync,existsSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {englishPlace, englishRegion, englishCaption, formatDateRange, isValidDate} from '../app/vectors/english-labels.mjs';
import {imageLayouts, layoutMarkup} from '../app/vectors/image-layout.mjs';

const policyPatternPage=/\b(?:creative\s+commons|cc\s*by(?:\s*-?[a-z0-9.]+)*|cc0|contributor\s*:|licen[cs]e[ds]?|attribution)\b/i;
const read = path => JSON.parse(readFileSync(path,'utf8'));
const html=readFileSync('out/research/index.html','utf8');
for (const path of ['', 'view/', 'forms-frame/', 'catalogue/', 'vectors/', 'research/', 'reconstructions/', 'levin/', 'levin/report/']) {
  const page=readFileSync('out/'+path+'index.html','utf8');
  assert(page.includes('name="color-scheme" content="light dark"'), 'Missing device colour scheme on /'+path);
  for (const scheme of ['dark', 'light']) {
    assert(page.includes('media="(prefers-color-scheme: '+scheme+')"'), 'Missing browser theme on /'+path);
  }
}
for (const path of ['structural-atlas','human-morphospace','human-pathways','form-grammar','morphology','topology-test']) {
  assert(readFileSync('out/'+path+'.html','utf8').includes('color-scheme:light dark'),path);
}
const number=n=>n.toLocaleString('en-US');
const vectorIndex=read('public/vector-data/index.json');
const coverage=JSON.parse(gunzipSync(readFileSync('public/vector-data/metadata.json.gz')).toString('utf8'));
const counts={drawings:vectorIndex.total,places:read('atlas/register.json').rows.length,
  countries:new Set(Object.values(coverage.items).map(row=>coverage.countries[row[0]]).filter(code=>/^[A-Z]{2}$/.test(code))).size};
for(const [key,value] of Object.entries(counts)){
  assert(value>0,key);
  assert(html.includes('data-count="'+key+'">'+number(value)+'</strong>'),'stale count: '+key);
}
const catalogue=read('atlas/figures.json'),excluded=read('atlas/excluded-figures.json'),review=read('atlas/review-figures.json');
const familyCounts=[0,0,0,0,0];
// The map calls a drawing what the library calls it, and nothing when the library has no name for it.
const named=id=>Boolean(coverage.items[id])&&coverage.families[coverage.items[id][3]]!=='scene_or_unclassified';
for(const r of read('out/figures.json').rows)assert(!r[6]||named(r[17]),'the map names a drawing that has no name in the library: '+r[17]);
for(const r of catalogue.rows){
  if(Object.hasOwn(excluded,r[17])||r[14]<-9000||r[13]>0)continue;
  if(Object.hasOwn(review,r[17]))familyCounts[0]++;
  else if(catalogue.motif_classes[r[7]]!=='non_motif_artifact')familyCounts[named(r[17])?r[6]:0]++;
}
for(const [i,key] of ['fragment','human','boat','animal','symbol'].entries()){
  const link=html.split('href="/view/?motif='+key+'"')[1]?.split('</a>')[0];
  assert(link?.includes('<small>'+number(familyCounts[i])+'</small>'),'motif link or count: '+key);
}
assert(html.replaceAll('<!-- -->','').includes('data-count="figures">'+number(familyCounts.reduce((sum,n)=>sum+n,0))+' figures'),'stale figure total');
const persistence=read('../database/research/results/form-persistence-20261202.json').summaries.overall;
const structural=read('../database/research/results/structural-atlas-20261202.json').overall;
const human=read('../database/research/results/human-morphospace-20261202.json');
const simV4=read('../database/research/results/vector-similarity-v4/summary.json');
assert(html.includes('data-study="persistence">'+Math.round(persistence.record_rates[0]*100)+'% of '+number(persistence.records)));
assert(html.includes('data-study="structure">'+number(structural.stable)+' of '+number(structural.records)));
assert(html.includes('data-study="human">'+number(human.displayed)));
assert(html.includes('data-study="similarity-matches">'+number(simV4.top1_cross_group_count)));
assert(html.includes('data-study="similarity-walks">'+number(simV4.total_vectors)));
for(const file of ['form-persistence.png','structural-atlas.png','structural-atlas.html','human-morphospace-glyphs.png','human-morphospace.html','form-grammar.html','human-pathways.html','topology-test.html','morphology.html','figures.json','register.json','scenes.json','vector-similarity-matches.png','vector-similarity-walks.png','vector-similarity-matches.gif']){
  assert(html.includes('/'+file+'"'),'missing research link: '+file);
  assert(existsSync('out/'+file),'missing exported asset: '+file);
}
assert(html.includes('database/docs/DATA_MODEL.md')&&html.includes('database/docs/DATABASE_WORKFLOW.md'),'broken repo docs links');
assert(!html.includes('/blob/main/docs/'),'legacy docs path still present');
for(const file of ['data/petroglyf.xlsx','data/petroglyf-drawings.csv','data/petroglyf-nordic-places.geojson','data/petroglyf-drawing-places.geojson','vector-data/tracings.zip']){
  assert(html.includes('href="/'+file+'"')&&existsSync('out/'+file),'missing file to open: '+file);
}
assert(html.includes('href="/about/"')&&html.includes('href="/for/data/"'),'missing links to about and data pages');
assert(!html.includes('registry_records.parquet'),'the old registry snapshot is still linked');
for(const route of ['','view/','reconstructions/','catalogue/','vectors/','research/','levin/']){
  const picture=readFileSync('out/'+route+'index.html','utf8').match(/property="og:image" content="[^"]*(\/share\/[a-z]+\.jpg)"/);
  assert(picture&&existsSync('out'+picture[1]),'missing share picture on /'+route);
}
assert(existsSync('out/vectors/index.html'),'missing exported vectors page');
const vectorsHtml=readFileSync('out/vectors/index.html','utf8');
assert(vectorsHtml.includes('<span class="vector-count">'+number(vectorIndex.total)+' drawings</span>'),'missing formatted vector total on /vectors/');
assert(vectorsHtml.includes('<details class="vector-archives"'),'missing collapsible supplement archive list');
assert(vectorsHtml.includes('href="/vector-data/tracings.zip"'), 'missing complete gallery download');
assert(vectorsHtml.includes('href="/vector-data/placements.csv"'), 'missing image positions');
const positions = readFileSync('out/vector-data/placements.csv', 'ascii');
const placementIndex = imageLayouts(positions, new Map(vectorIndex.records.map(row => [row[0], row])));
assert.equal(placementIndex.size, positions.trim().split('\n').length - 1);
const ships = placementIndex.get('nordin-1911-155-1-231-673');
assert.equal(ships.viewBox, '231 673 1001 717');
assert.equal(ships.items.length, 2);
const together = layoutMarkup(ships, id => id, id => `<svg viewBox="0 0 1 1"><title>${id}</title></svg>`);
assert(together.includes('id="nordin-1911-155-1-231-673" x="231" y="673" width="959" height="309"'));
assert(together.includes('id="nordin-1911-155-1-247-1143" x="247" y="1143" width="985" height="247"'));
const svgArchive = readFileSync('out/vector-data/tracings.zip');
assert.equal(svgArchive.readUInt32LE(0), 0x04034b50);
assert.equal(readFileSync('out/vector-data/tracings.zip.sha256','ascii').trim(),
  createHash('sha256').update(svgArchive).digest('hex')+'  tracings.zip');
for(const path of ['index.html','view/index.html','reconstructions/index.html','vectors/index.html','research/index.html']){
  const pageHtml=readFileSync('out/'+path,'utf8');
  assert(pageHtml.includes('href="/research/"'),'missing research navigation: '+path);
  assert(pageHtml.includes('href="/vectors/"'),'missing vectors navigation: '+path);
}

for (const route of ['', 'view/', 'forms-frame/', 'reconstructions/', 'catalogue/', 'vectors/', 'research/', 'levin/', 'glyf/']) {
  const page = readFileSync('out/' + route + 'index.html', 'utf8');
  assert(page.includes('<html lang="en">'), 'Expected English HTML for /' + route);
}
const article = readFileSync('out/levin/index.html','utf8');
assert(article.includes('Petroglyphs as minds') && !article.includes('Helleristingar som sinn'));
assert(html.includes('href="/levin/"') && html.includes('href="/levin/petroglyphs-as-minds.pdf"'));
assert(existsSync('out/levin/petroglyphs-as-minds.pdf'));
for (const note of ['experiment-plan', 'light-cone', 'report']) {
  const page = readFileSync('out/levin/' + note + '/index.html', 'utf8');
  assert(article.includes('href="/levin/' + note + '/"'));
  assert(page.includes('<html lang="en">') && page.includes('<article><h1>'));
  assert(page.includes('href="/levin/' + note + '.md"') && existsSync('out/levin/' + note + '.md'));
  if (note !== 'light-cone') assert(page.includes('<table>'), 'Expected a native data table in ' + note);
  if (note === 'report') {
    const figures = [...page.matchAll(/<img src="(\/levin\/figurar\/[^"]+\.png)"/g)];
    assert.equal(figures.length, 5);
    for (const [,src] of figures) assert(existsSync('out' + src));
  }
}
assert(html.includes('href="/catalogue/?kind=uk"') && html.includes('href="/vectors/?country=GB"'));
for (const id of ['allen-1883-388-2-1524-605','wood-martin-1887-332-2-1113-2232','nordin-1911-155-1-231-673']) {
  assert(html.includes('href="/vectors/?inspect='+id+'&amp;layout=1"') && placementIndex.has(id));
}
assert(!vectorsHtml.includes(vectorIndex.records.at(-1)[0]), 'The vector gallery must fetch the index separately');
assert.equal(englishPlace('Aspeberget Tanum baksidan'), 'Aspeberget Tanum (reverse side)');
assert.equal(englishRegion('Västra Götalands län (Bohuslän)'), 'Västra Götaland County (Bohuslän)');
assert.equal(englishCaption('Foto etter kalkering.'), 'Photograph of a tracing.');
assert.equal(formatDateRange(-35000,-10000), '35,000 BCE–10,000 BCE');
assert.equal(formatDateRange(-9000,-500), '9,000 BCE–500 BCE');
assert.equal(formatDateRange(-10000,1788), '10,000 BCE–1788 CE');
assert.equal(formatDateRange(0,1500), 'BCE/CE boundary to 1500 CE');
assert.equal(formatDateRange(1501,1800), '1501 CE–1800 CE');
assert.equal(formatDateRange(null,null), '');
assert.equal(formatDateRange(-9999,1200), 'Up to 1200 CE');
assert.equal(isValidDate(-99999),false);

// Shell & page Links disable static-export RSC prefetching
for(const file of ['app/shell.jsx','app/research/page.jsx','app/levin/page.jsx','app/reconstructions/reconstruction-explorer.jsx','app/catalogue/catalogue-client.jsx','app/vectors/vectors-client.jsx']){
  const src=readFileSync(file,'utf8');
  const links=src.match(/<Link\b[^>]*>/g)||[];
  assert(links.length>0,'expected <Link> in '+file);
  for(const link of links)assert(link.includes('prefetch={false}'),'missing prefetch={false} in '+file+': '+link);
}
for(const file of ['app/research/page.jsx','app/catalogue/catalogue-client.jsx']){
  const src=readFileSync(file,'utf8');
  assert(!/<a\b[^>]*href=["']\/vectors\/["']/.test(src),'raw <a href="/vectors/"> remains in '+file);
}

// Look-alike pairs on /research/: both drawings of each pair open in the library
const pairs=html.match(/<figure class="pr-pair">[\s\S]*?<\/figure>/g)||[];
assert.equal(pairs.length,6,'look-alike pairs on /research/');
for(const pair of pairs)assert.equal(pair.match(/href="\/vectors\/\?inspect=[^"]+"[^>]*><svg /g)?.length,2,'a pair on /research/ lacks a drawing');
const researchText=html.replace(/<script[\s\S]*?<\/script>/g,'').replace(/<[^>]+>/g,' ');
assert(!policyPatternPage.test(researchText),'policy string on /research/: '+(researchText.match(policyPatternPage)||[])[0]);
assert(!/europeana/i.test(researchText),'Europeana string on /research/');
assert(!/europeana/i.test(vectorsHtml.replace(/<script[\s\S]*?<\/script>/g,'')),'Europeana string on /vectors/');

// Root layout metadata (description, Open Graph, Twitter)
const rootHtml=readFileSync('out/index.html','utf8');
for(const meta of ['name="description"','property="og:title"','property="og:description"','name="twitter:card"']){
  assert(rootHtml.includes(meta),'missing root metadata tag '+meta);
}

// Reconstructions public index policy cleanliness
const reconIndex=read('public/reconstruction-data/index.json');
const policyPattern=/\b(?:creative\s+commons|cc\s*by(?:\s*-?[a-z0-9.]+)*|cc0|contributor\s*:|licen[cs]e[ds]?|attribution|credits?)\b/i;
for(const src of reconIndex.sources){
  for(const note of src.notes||[]){
    assert(!policyPattern.test(note),'policy string in reconstruction notes ('+src.source_id+'): '+note);
  }
}

// glyf/ sceneAt helper present
const glyfHtml=readFileSync('out/glyf/index.html','utf8');
assert(/function\s+sceneAt\b/.test(glyfHtml),'missing sceneAt function in out/glyf/index.html');

// /research/ back links on all 6 static HTML studies
for(const file of ['form-grammar.html','human-morphospace.html','human-pathways.html','morphology.html','structural-atlas.html','topology-test.html']){
  const studyHtml=readFileSync('out/'+file,'utf8');
  assert(studyHtml.includes('href="/research/"'),'missing /research/ back link in '+file);
}
for(const file of ['human-morphospace.html','structural-atlas.html']){
  const studyHtml=readFileSync('out/'+file,'utf8');
  assert(studyHtml.includes('/?figure=')&&studyHtml.includes('/vectors/?q='),'missing cross-links in '+file);
}

// Built vectors bundle includes Copy SVG & #000000 fill, and static HTML matches vector index totals
const chunksDir='out/_next/static/chunks';
const chunkTexts=readdirSync(chunksDir).filter(f=>f.endsWith('.js')).map(f=>readFileSync(chunksDir+'/'+f,'utf8'));
assert(chunkTexts.some(s=>s.includes('Copy SVG')&&s.includes('#000000')),'missing Copy SVG or #000000 fill in built JS chunks');
assert(chunkTexts.some(s=>s.includes('Name, place, date and technique of each drawing')&&s.includes('metadata.json.gz')),'missing rich metadata download link in built JS chunks');
const supplements=vectorIndex.groups.filter(g=>g.archive);
const supplementTotal=supplements.reduce((sum,g)=>sum+g.count,0);
assert(vectorsHtml.includes('The parts added since then: '+number(supplementTotal)+' drawings in '+number(supplements.length)+' ZIP files'),'missing supplement total and archive count on /vectors/');
for(const g of supplements)assert(vectorsHtml.includes('href="'+g.archive.url+'"'),'missing supplement archive on /vectors/: '+g.key);

// Rich vector metadata bundle parity & policy cleanliness
assert(existsSync('public/vector-data/metadata.json.gz'),'missing public/vector-data/metadata.json.gz');
assert(existsSync('out/vector-data/metadata.json.gz'),'missing out/vector-data/metadata.json.gz');
const vectorMeta=JSON.parse(gunzipSync(readFileSync('public/vector-data/metadata.json.gz')).toString('utf8'));
assert.equal(vectorMeta.version,1,'unexpected metadata version');
assert.equal(vectorMeta.total,vectorIndex.total,'metadata total mismatch vs index.json');
assert.equal(Object.keys(vectorMeta.items).length,vectorIndex.total,'metadata items length mismatch vs index.json');
for(const dictKey of ['countries','regions','sites','families','classes','periods','techniques']){
  assert(Array.isArray(vectorMeta[dictKey]),'missing metadata dictionary: '+dictKey);
  for(const entry of vectorMeta[dictKey]){
    if(entry)assert(!policyPattern.test(entry),'policy string in vector metadata '+dictKey+': '+entry);
  }
}
for(const [id,row] of Object.entries(vectorMeta.items)){
  if(row[11])assert(!policyPattern.test(row[11]),'policy string in vector metadata locator ('+id+'): '+row[11]);
}
for(const id of Object.keys(review)){
  const row=vectorMeta.items[id];
  if(!row)continue;
  assert.equal(vectorMeta.families[row[3]],'scene_or_unclassified','review figure family mismatch in vectorMeta: '+id);
  assert.equal(vectorMeta.classes[row[4]],'unclassified_motif','review figure class mismatch in vectorMeta: '+id);
}

// Web similarity manifest alignment & policy cleanliness
assert(existsSync('public/vector-data/similarity/manifest.json'),'missing public/vector-data/similarity/manifest.json');
assert(existsSync('out/vector-data/similarity/manifest.json'),'missing out/vector-data/similarity/manifest.json');
const simManifestRaw=readFileSync('public/vector-data/similarity/manifest.json','utf8');
const simManifest=JSON.parse(simManifestRaw);
assert.equal(simManifest.version,1,'unexpected similarity manifest version');
assert.equal(simManifest.total,vectorIndex.total,'similarity manifest total mismatch vs index.json');
const expectedIdsSha=createHash('sha256').update(vectorIndex.records.map(r=>r[0]).join('\n')).digest('hex');
assert.equal(simManifest.ids_sha256,expectedIdsSha,'similarity manifest ids_sha256 mismatch vs index.json');
assert(existsSync('public/vector-data/similarity/'+simManifest.embeddings.file),'missing embeddings file');
assert(existsSync('public/vector-data/similarity/'+simManifest.pca_model.file),'missing pca_model file');
assert(existsSync('out/vector-data/similarity/'+simManifest.embeddings.file),'missing exported embeddings file');
assert(existsSync('out/vector-data/similarity/'+simManifest.pca_model.file),'missing exported pca_model file');
assert(!policyPattern.test(simManifestRaw)&&!/europeana/i.test(simManifestRaw),'policy string in similarity/manifest.json');
const pcaText=gunzipSync(readFileSync('public/vector-data/similarity/'+simManifest.pca_model.file)).toString('utf8');
assert(!policyPattern.test(pcaText)&&!/europeana/i.test(pcaText),'policy string in similarity pca model');
let shardRows=0;
for(const shard of simManifest.shards){
  const pubShard='public/vector-data/similarity/'+shard.file;
  const outShard='out/vector-data/similarity/'+shard.file;
  assert(existsSync(pubShard),'missing similarity shard '+shard.file);
  assert(existsSync(outShard),'missing exported similarity shard '+shard.file);
  const shardText=gunzipSync(readFileSync(pubShard)).toString('utf8');
  assert(!policyPattern.test(shardText)&&!/europeana/i.test(shardText),'policy string in similarity shard '+shard.file);
  shardRows+=shard.count;
}
assert.equal(shardRows,simManifest.total,'similarity shard row sum mismatch');

console.log('PASS: research navigation, build-time counts, findings, vector similarity and linked assets');
