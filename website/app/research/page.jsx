import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import Link from 'next/link';
import SimilarityPairs from './similarity-pairs';
import {englishPlace} from '../vectors/english-labels.mjs';
import {imageLayouts} from '../vectors/image-layout.mjs';
import './research.css';

export const metadata = {title:'Petroglyf | Research',description:'Explore the geometry, composition and evidence of documented rock art.'};

const read = (...path) => JSON.parse(readFileSync(join(process.cwd(),...path),'utf8'));
const readGz = (...path) => JSON.parse(gunzipSync(readFileSync(join(process.cwd(),...path))).toString('utf8'));
const number = n => n.toLocaleString('en-US');
const percent = n => Math.round(n*100)+'%';
const github = 'https://github.com/lukketsvane/petroglyf.iverfinne.no';
const evidence = name => github+'/blob/main/database/research/results/'+name+'-20261202.json';
const regionNames = new Intl.DisplayNames(['en'], {type: 'region'});
const FAMILY_MAP = {
  animal: 'animal',
  human: 'human',
  vessel: 'vessel',
  ship: 'vessel',
  boat: 'vessel',
  symbol: 'symbol',
  scene_or_unclassified: 'scene_or_unclassified',
  unclassified: 'scene_or_unclassified'
};
const FAMILY_LABELS = {
  animal: 'Animal',
  human: 'Human',
  vessel: 'Boat',
  symbol: 'Symbol',
  scene_or_unclassified: 'Unclassified'
};
const lookupDict = (list, idx) => Number.isInteger(idx) && idx >= 0 && Array.isArray(list) ? (list[idx] || '') : '';
const formatCountry = code => {
  if (!code || code === 'NON_NORDIC' || !/^[A-Z]{2}$/.test(code)) return '';
  try {
    return regionNames.of(code) || code;
  } catch {
    return '';
  }
};
const formatToken = value => {
  const clean = String(value || '').replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim();
  return clean ? clean[0].toUpperCase() + clean.slice(1) : '';
};
const normalizeFillRule = rule => rule === 'nonzero' ? 'nonzero' : 'evenodd';

export default function Page() {
  const catalogue=read('atlas','figures.json');
  const figures=catalogue.rows.length;
  const excluded=read('atlas','excluded-figures.json'),review=read('atlas','review-figures.json');
  const pages=new Map();
  const families=[
    {key:'fragment',name:'Unclassified',examples:['hr_40686f7c403d_019','hr_3f1bc44697e1_004','hr_42dfdadb0ae5_022']},
    {key:'human',name:'Human',examples:['hr_67329436c8ba_004','hr_2c6450b9a0b7_010','hr_3b44b4cc636d_006']},
    {key:'boat',name:'Boat',examples:['hr_7fa929c70d71_002','hr_638be77509e4_008','hr_bb50840c896b_002']},
    {key:'animal',name:'Animal',examples:['hr_2fd460cead1e_000','hr_9ac438d8f484_002','hr_bf11409de730_000']},
    {key:'symbol',name:'Symbol',examples:['hr_1bda13c35ecd_001','hr_82f3249bedb0_009','hr_3b78c1dc9c56_000']}
  ].map(f=>({...f,count:0,samples:[]}));
  const junk=catalogue.motif_classes.indexOf('non_motif_artifact');
  catalogue.rows.forEach((row,i)=>{
    const id=row[17],reviewed=Object.hasOwn(review,id);
    if(Object.hasOwn(excluded,id)||(!reviewed&&row[7]===junk)||row[14]<-9000||row[13]>0)return;
    const family=families[reviewed?0:row[6]];
    family.count++;
    if(family.examples.includes(id)){
      const page=Math.floor(i/1000);
      if(!pages.has(page))pages.set(page,read('atlas','thumbs-'+page+'.json'));
      const d=pages.get(page)[i%1000];if(d)family.samples.push(d);
    }
  });
  const register=read('atlas','register.json').rows.length;
  const scenes=read('atlas','scenes.json').scenes.length;
  const vectorIndex=read('public','vector-data','index.json');
  const vectorMeta=readGz('public','vector-data','metadata.json.gz');
  const similarityV4=read('..','database','research','results','vector-similarity-v4','summary.json');
  const crossCorpusRaw=read('..','database','research','results','vector-similarity-v4','cross_corpus_matches.json');
  const persistence=read('..','database','research','results','form-persistence-20261202.json').summaries.overall;
  const structural=read('..','database','research','results','structural-atlas-20261202.json').overall;
  const human=read('..','database','research','results','human-morphospace-20261202.json');

  const recordById=new Map();
  for(const rec of vectorIndex.records||[])recordById.set(rec[0],rec);

  const resolveSide=(id,matchGroup,matchCat,matchCountry,matchSite)=>{
    const metaRow=vectorMeta.items?.[id];
    const rec=recordById.get(id);
    const metaCountry=lookupDict(vectorMeta.countries,metaRow?.[0]);
    const countryCode=(matchCountry&&matchCountry!=='NON_NORDIC'&&/^[A-Z]{2}$/.test(matchCountry))
      ? matchCountry
      : (metaCountry&&metaCountry!=='NON_NORDIC'&&/^[A-Z]{2}$/.test(metaCountry)?metaCountry:'');
    const familyRaw=lookupDict(vectorMeta.families,metaRow?.[3])||matchCat||'';
    const family=FAMILY_MAP[familyRaw]||'scene_or_unclassified';
    const rawClass=lookupDict(vectorMeta.classes,metaRow?.[4]);
    const motifClass=(!rawClass||rawClass==='unclassified_motif'||rawClass==='unclassified'||rawClass==='non_motif_artifact')
      ? ''
      : rawClass.replace(/[_-]+/g,' ');
    return {
      id,
      chunkIdx:rec?.[3],
      countryCode,
      country:formatCountry(countryCode),
      site:englishPlace(matchSite||lookupDict(vectorMeta.sites,metaRow?.[2])||''),
      family,
      familyLabel:FAMILY_LABELS[family]||'Unclassified',
      motifClass,
      group:matchGroup||rec?.[2]||''
    };
  };

  const matchRows=(Array.isArray(crossCorpusRaw)?crossCorpusRaw:(crossCorpusRaw?.matches||[]))
    .filter(m=>m?.id_a&&m?.id_b&&recordById.has(m.id_a)&&recordById.has(m.id_b))
    .slice()
    .sort((a,b)=>(a.rank??1e9)-(b.rank??1e9)||(b.combined_sim??0)-(a.combined_sim??0))
    .map((m,idx)=>{
      const a=resolveSide(m.id_a,m.group_a,m.category_a,m.country_a,m.site_a);
      const b=resolveSide(m.id_b,m.group_b,m.category_b,m.country_b,m.site_b);
      const crossCountry=Boolean(a.countryCode&&b.countryCode&&a.countryCode!==b.countryCode);
      return {
        rank:m.rank??(idx+1),
        sim:m.combined_sim??m.cosine_sim??0,
        cosine:typeof m.cosine_sim==='number'?m.cosine_sim:null,
        softIou:typeof m.soft_iou==='number'?m.soft_iou:null,
        chamfer:typeof m.chamfer_sim==='number'?m.chamfer_sim:null,
        crossCountry,
        families:a.family===b.family?[a.family]:[a.family,b.family],
        a,
        b
      };
    });

  const chunkCache=new Map();
  const svgOf=side=>{
    const cIdx=side.chunkIdx;
    if(!Number.isInteger(cIdx))return null;
    if(!chunkCache.has(cIdx)){
      const file=vectorIndex.chunks?.[cIdx]?.file;
      chunkCache.set(cIdx,file?readGz('public','vector-data',file):{});
    }
    return chunkCache.get(cIdx)[side.id]||null;
  };
  const cross2=(o,p,q)=>(p[0]-o[0])*(q[1]-o[1])-(p[1]-o[1])*(q[0]-o[0]);
  const solidity=d=>{
    const subs=String(d).split(/(?=M)/).map(s=>(s.match(/-?\d*\.?\d+/g)||[]).map(Number)).map(n=>{const pts=[];for(let i=0;i+1<n.length;i+=2)pts.push([n[i],n[i+1]]);return pts;}).filter(p=>p.length>=3);
    if(!subs.length)return 0;
    const area=pts=>Math.abs(pts.reduce((s,p,i)=>{const q=pts[(i+1)%pts.length];return s+p[0]*q[1]-q[0]*p[1];},0))/2;
    const all=subs.flat().sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    const hull=[];
    for(const p of all){while(hull.length>=2&&cross2(hull[hull.length-2],hull[hull.length-1],p)<=0)hull.pop();hull.push(p);}
    const lower=hull.length+1;
    for(let i=all.length-2;i>=0;i--){const p=all[i];while(hull.length>=lower&&cross2(hull[hull.length-2],hull[hull.length-1],p)<=0)hull.pop();hull.push(p);}
    hull.pop();
    const hullArea=area(hull);
    if(!hullArea)return 0;
    return Math.max(...subs.map(area))/hullArea;
  };
  const isBlob=side=>{const s=svgOf(side);return !s||solidity(s[1])>0.9;};
  const usable=matchRows.filter(p=>!(isBlob(p.a)&&isBlob(p.b)));
  const classified=p=>p.a.family!=='scene_or_unclassified'||p.b.family!=='scene_or_unclassified';
  const chosen=[];
  const picked=new Set();
  const addPair=pair=>{
    const key=pair.a.id+'--'+pair.b.id;
    if(picked.has(key)||chosen.length>=24)return false;
    picked.add(key);
    chosen.push(pair);
    return true;
  };
  const pairCountryCounts=new Map();
  for(const tier of [usable.filter(classified),usable.filter(p=>!classified(p))]){
    const cross=tier.filter(p=>p.crossCountry),same=tier.filter(p=>!p.crossCountry);
    for(const p of cross){
      if(chosen.length>=24)break;
      const ck=[p.a.countryCode,p.b.countryCode].sort().join('-');
      const seen=pairCountryCounts.get(ck)||0;
      if(seen<2&&addPair(p))pairCountryCounts.set(ck,seen+1);
    }
    for(const p of cross)addPair(p);
    for(const p of same)addPair(p);
  }
  chosen.sort((a,b)=>a.rank-b.rank);

  const toSvgTuple=raw=>[Array.isArray(raw[0])?raw[0].join(' '):String(raw[0]),String(raw[1]),normalizeFillRule(raw[2])];
  const placements=imageLayouts(readFileSync(join(process.cwd(),'public','vector-data','placements.csv'),'ascii'),recordById);
  const examples=[
    ['allen-1883-388-2-1524-605','Calderstones','Liverpool, England','A spiral and two sets of concentric rings'],
    ['wood-martin-1887-332-2-1113-2232','Ryfad, Stone 2','County Fermanagh, Northern Ireland','Six cup and ring drawings spread across the illustration'],
    ['nordin-1911-155-1-231-673','Hägvide','Gotland, Sweden','Two ships with their keels facing each other']
  ];
  const similarityPairs=chosen.map(pair=>{
    const svgA=chunkCache.get(pair.a.chunkIdx)?.[pair.a.id];
    const svgB=chunkCache.get(pair.b.chunkIdx)?.[pair.b.id];
    if(!svgA||!svgB)return null;
    return {
      rank:pair.rank,
      sim:pair.sim,
      cosine:pair.cosine,
      softIou:pair.softIou,
      chamfer:pair.chamfer,
      crossCountry:pair.crossCountry,
      families:pair.families,
      a:{id:pair.a.id,site:pair.a.site,country:pair.a.country,family:pair.a.family,familyLabel:pair.a.familyLabel,motifClass:pair.a.motifClass,group:pair.a.group,svg:toSvgTuple(svgA)},
      b:{id:pair.b.id,site:pair.b.site,country:pair.b.country,family:pair.b.family,familyLabel:pair.b.familyLabel,motifClass:pair.b.motifClass,group:pair.b.group,svg:toSvgTuple(svgB)}
    };
  }).filter(Boolean);

  const countryCounts=new Map();
  const techniqueCounts=new Map();
  let documentedTechniques=0;
  for(const row of Object.values(vectorMeta.items||{})){
    const cCode=lookupDict(vectorMeta.countries,row[0]);
    if(/^[A-Z]{2}$/.test(cCode))countryCounts.set(cCode,(countryCounts.get(cCode)||0)+1);
    const tech=lookupDict(vectorMeta.techniques,row[6]);
    if(tech){
      techniqueCounts.set(tech,(techniqueCounts.get(tech)||0)+1);
      documentedTechniques++;
    }
  }
  const topCountries=[...countryCounts.entries()]
    .sort((a,b)=>b[1]-a[1])
    .slice(0,10)
    .map(([code,count])=>({code,name:formatCountry(code)||code,count}));
  const topTechniques=[...techniqueCounts.entries()]
    .sort((a,b)=>b[1]-a[1])
    .map(([key,count])=>({key,name:formatToken(key),count}));
  const unspecifiedTechniques=Math.max(0,vectorIndex.total-documentedTechniques);
  const simHeadingLabel=similarityV4.total_vectors===vectorIndex.total
    ? number(similarityV4.total_vectors)+' published vectors'
    : number(similarityV4.total_vectors)+'-vector study snapshot';
  const metrics=[
    ['forms',figures,'figure records','/view/'],
    ['register',register,'Nordic register entries','/'],
    ['scenes',scenes,'mapped compositions','/'],
    ['vectors',vectorIndex.total,'downloadable SVGs','/vectors/']
  ];
  const studies=[
    {name:'Persistence of enclosed space',image:'/form-persistence.png',href:'/form-persistence.png',result:'form-persistence',finding:percent(persistence.record_rates[0])+' of '+number(persistence.records)+' screened records contain enclosed space. '+percent(persistence.record_rates[2])+' retain it under 4% virtual dilation.',key:'persistence'},
    {name:'Structural atlas',image:'/structural-atlas.png',href:'/structural-atlas.html',result:'structural-atlas',finding:number(structural.stable)+' of '+number(structural.records)+' screened forms retain their structural category across the tested perturbations.',key:'structure'},
    {name:'Human morphospace',image:'/human-morphospace-glyphs.png',href:'/human-morphospace.html',result:'human-morphospace',finding:number(human.displayed)+' screened human-like forms compared by silhouette fill, adjusted reflection overlap and enclosures.',key:'human'}
  ];
  return <main className="pg-research">
    <div className="pr-wrap">
      <header className="pr-intro">
        <h1>Rock art research</h1>
        <nav aria-label="Research sections">
          <a href="#motifs">Motifs</a><a href="#plates">Drawings</a>
          <a href="#findings">Findings</a><a href="#data">Data</a>
        </nav>
      </header>
      <section className="pr-feature" aria-labelledby="study-title">
        <div>
          <span className="pr-kicker">Interactive study</span>
          <h2 id="study-title"><Link href="/levin/" prefetch={false}>Petroglyphs as minds</Link></h2>
          <p>A crack crosses the keel of a ship. Where would you make the next cut? Compare two records of a Danish carving, then try changing the curve of its hull.</p>
          <div className="pr-actions">
            <Link href="/levin/" prefetch={false}>Explore the study <span aria-hidden="true">→</span></Link>
            <a href="/levin/petroglyphs-as-minds.pdf">Read the PDF · 11 pages</a>
          </div>
        </div>
        <img src="/levin/figurar/engelstrup-grafikk.webp" alt="Two ships, crew marks and human figures at Engelstrup, Denmark."/>
      </section>
      <div className="pr-heading pr-atlas"><h2>The atlas</h2><span>{countryCounts.size} countries and territories · {vectorIndex.groups.length} collections</span></div>
      <div className="pr-counts" aria-label="Current web catalogue">
        {metrics.map(([key,value,label,href])=><Link key={key} href={href} prefetch={false}><strong data-count={key}>{number(value)}</strong><span>{label}</span></Link>)}
      </div>
      <p className="pr-note">A single carving can appear in several records. Some drawings show only part of a composition.</p>
      <section className="pr-section" aria-labelledby="motifs">
        <div className="pr-heading"><h2 id="motifs">Browse by motif</h2><span>{number(families.reduce((sum,f)=>sum+f.count,0))} browsable form records</span></div>
        <div className="pr-families">
          {[3,1,2,4,0].map(i=>{
            const family=families[i];
            return <Link key={family.key} href={'/view/?motif='+family.key} prefetch={false}>
              <span className="pr-samples" aria-hidden="true">{family.samples.map((d,k)=><svg key={k} viewBox="0 0 100 100"><path d={d} fill="currentColor" fillRule="evenodd"/></svg>)}</span>
              <span className="pr-family-label">{family.name}<small>{number(family.count)}</small></span>
            </Link>;
          })}
        </div>
      </section>
      <section className="pr-section" aria-labelledby="plates">
        <div className="pr-heading"><h2 id="plates">Drawings in context</h2><span>Britain, Northern Ireland and Sweden</span></div>
        <p>Open an illustration to see where each drawing sits on the page. The spacing belongs to the illustration. A page can bring together carvings from different rocks.</p>
        <div className="pr-plates">
          {examples.map(([id,place,region,description])=>{
            const layout=placements.get(id);
            return <Link key={id} href={'/vectors/?inspect='+id+'&layout=1'} prefetch={false}>
              <svg viewBox={layout.viewBox} role="img" aria-label={description}>
                {layout.items.map(item=>{
                  const [viewBox,path,fillRule]=toSvgTuple(svgOf({chunkIdx:item.chunk,id:item.id}));
                  return <svg key={item.id} x={item.x} y={item.y} width={item.width} height={item.height} viewBox={viewBox}>
                    <path d={path} fillRule={fillRule} fill={item.id===id?'var(--pg-accent)':'currentColor'}/>
                  </svg>;
                })}
              </svg>
              <strong>{place} <span aria-hidden="true">→</span></strong>
              <small>{region} · {layout.items.length} drawings</small>
            </Link>;
          })}
        </div>
        <div className="pr-downloads">
          <Link href="/catalogue/?kind=uk" prefetch={false}>UK sites and panels</Link>
          <Link href="/vectors/?country=GB" prefetch={false}>UK drawings</Link>
          <Link href="/catalogue/?kind=uk&scope=linked" prefetch={false}>UK sites with drawings</Link>
          <Link href="/catalogue/?kind=sweden" prefetch={false}>Swedish sites</Link>
          <Link href="/catalogue/?kind=sweden&scope=measured" prefetch={false}>Swedish cup marks</Link>
          <Link href="/catalogue/?kind=ireland" prefetch={false}>Irish measurements</Link>
          <Link href="/catalogue/?kind=bohuslan" prefetch={false}>Bohuslän survey</Link>
        </div>
      </section>
      <section className="pr-section" aria-labelledby="findings">
        <div className="pr-heading"><h2 id="findings">Findings</h2><span>2 December 2026 · research snapshots</span></div>
        <div className="pr-studies">
          {studies.map(s=><article key={s.key}>
            <a className="pr-image" href={s.href} aria-label={s.name}><img src={s.image} alt="" loading="lazy" decoding="async"/></a>
            <h3><a href={s.href}>{s.name}</a></h3>
            <p data-study={s.key}>{s.finding}</p>
            <a className="pr-evidence" href={evidence(s.result)}>Method &amp; evidence ↗</a>
          </article>)}
        </div>
        <p className="pr-note">Measurements describe documented vector representations. They do not establish the age, meaning, authenticity or historical evolution of the carvings.</p>
      </section>
      <section className="pr-section" aria-labelledby="similarity">
        <div className="pr-heading"><h2 id="similarity">Vector similarity &amp; corpus walks</h2><span>{simHeadingLabel} · {similarityV4.group_count} collections · {similarityV4.countries_represented} countries and territories</span></div>
        <div className="pr-studies pr-studies-two">
          <article>
            <a className="pr-image pr-image-light" href="/vector-similarity-matches.png" aria-label="Cross-corpus morphological matches"><img src="/vector-similarity-matches.png" alt="" loading="lazy" decoding="async"/></a>
            <h3><a href="/vector-similarity-matches.png">Cross-corpus morphological matches</a></h3>
            <p data-study="similarity-matches">{number(similarityV4.top1_cross_group_count)} drawings have their closest match in another collection. Browse the {number(similarityV4.cross_corpus_matches_count)} highest-ranked pairs in the data file.</p>
            <div className="pr-downloads">
              <a className="pr-evidence" href="/vector-similarity-matches.gif">Animated GIF preview</a>
              <a className="pr-evidence" href={github+'/blob/main/database/research/results/vector-similarity-v4/cross_corpus_matches.json'}>Pairs JSON ↗</a>
            </div>
          </article>
          <article>
            <a className="pr-image pr-image-light" href="/vector-similarity-walks.png" aria-label="Nearest-neighbor corpus walks"><img src="/vector-similarity-walks.png" alt="" loading="lazy" decoding="async"/></a>
            <h3><a href="/vector-similarity-walks.png">Nearest-neighbor corpus walks</a></h3>
            <p data-study="similarity-walks">{similarityV4.embedding_dim}-D PCA silhouette embeddings ({percent(similarityV4.pca_explained_variance_ratio_sum)} variance explained) ordered via 2-opt walks (adjacent similarity {similarityV4.walks.entire_corpus.baseline_mean_adj_sim.toFixed(2)} → {similarityV4.walks.entire_corpus.optimized_mean_adj_sim.toFixed(2)}).</p>
            <div className="pr-downloads">
              <Link className="pr-evidence" href="/vectors/" prefetch={false}>Browse {number(vectorIndex.total)} vectors</Link>
              <a className="pr-evidence" href={github+'/blob/main/database/research/results/vector-similarity-v4/summary.json'}>Metrics JSON ↗</a>
            </div>
          </article>
        </div>
        <SimilarityPairs pairs={similarityPairs} />
      </section>
      <section className="pr-section" aria-labelledby="coverage">
        <div className="pr-heading"><h2 id="coverage">Global vector coverage</h2><span>{number(vectorIndex.total)} published vectors · {countryCounts.size} countries and territories</span></div>
        <div className="pr-coverage">
          <div className="pr-cov-panel">
            <h3>Most represented countries and territories</h3>
            <ul className="pr-cov-list">
              {topCountries.map(c=>{
                const share=vectorIndex.total?((c.count/vectorIndex.total)*100):0;
                return <li key={c.code}>
                  <Link href={'/vectors/?country='+encodeURIComponent(c.code)} prefetch={false} className="pr-cov-link">
                    <span className="pr-cov-row"><span>{c.name}</span><span>{number(c.count)} <small>({share<0.1?'<0.1':share.toFixed(1)}%)</small></span></span>
                    <span className="pr-cov-bar" aria-hidden="true"><span style={{width:Math.max(1.5,share)+'%'}}/></span>
                  </Link>
                </li>;
              })}
            </ul>
          </div>
          <div className="pr-cov-panel">
            <h3>Recording &amp; carving techniques</h3>
            <ul className="pr-cov-list">
              {topTechniques.map(t=>{
                const share=vectorIndex.total?((t.count/vectorIndex.total)*100):0;
                return <li key={t.key}>
                  <Link href={'/vectors/?tech='+encodeURIComponent(t.key)} prefetch={false} className="pr-cov-link">
                    <span className="pr-cov-row"><span>{t.name}</span><span>{number(t.count)} <small>({share<0.1?'<0.1':share.toFixed(1)}%)</small></span></span>
                    <span className="pr-cov-bar" aria-hidden="true"><span style={{width:Math.max(1.5,share)+'%'}}/></span>
                  </Link>
                </li>;
              })}
              {unspecifiedTechniques>0&&<li className="pr-cov-muted">
                <span className="pr-cov-row"><span>Unspecified in source</span><span>{number(unspecifiedTechniques)} <small>({((unspecifiedTechniques/vectorIndex.total)*100).toFixed(1)}%)</small></span></span>
                <span className="pr-cov-bar" aria-hidden="true"><span style={{width:Math.max(1.5,(unspecifiedTechniques/vectorIndex.total)*100)+'%'}}/></span>
              </li>}
            </ul>
          </div>
        </div>
      </section>
      <section className="pr-section" aria-labelledby="explore">
        <div className="pr-heading"><h2 id="explore">Explore the research</h2></div>
        <div className="pr-links">
          <a href="/form-grammar.html"><strong>Form grammar</strong><span>Recurring geometric structures</span></a>
          <a href="/human-pathways.html"><strong>Human pathways</strong><span>Formal relationships among human-like figures</span></a>
          <a href="/topology-test.html"><strong>Topology</strong><span>Connectivity and enclosed regions</span></a>
          <a href="/morphology.html"><strong>Morphology</strong><span>Selected silhouettes and formal groupings</span></a>
        </div>
      </section>
      <section className="pr-section" aria-labelledby="data">
        <div className="pr-heading"><h2 id="data">Data &amp; method</h2></div>
        <p>The catalogue records observations. The vector library contains editable drawings. Use the record IDs to trace each finding back to its evidence.</p>
        <div className="pr-links">
          <a href={github+'/blob/main/database/docs/DATA_MODEL.md'}><strong>Data model</strong><span>Records, provenance and uncertainty</span></a>
          <a href={github+'/blob/main/database/docs/DATABASE_WORKFLOW.md'}><strong>Workflow</strong><span>Tracing, integration and review</span></a>
          <a href="https://huggingface.co/datasets/lukketsvane/petroglyf"><strong>Hugging Face</strong><span>Earlier dataset snapshot</span></a>
          <a href={github}><strong>Repository</strong><span>Code, methods and research results</span></a>
          <a href="https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2"><strong>Figma</strong><span>Editable reconstructions and review workspace</span></a>
          <a href={github+'/tree/main/database/research/results'}><strong>Research results</strong><span>Versioned machine-readable evidence</span></a>
        </div>
        <div className="pr-downloads" aria-label="Published web data">
          <Link href="/vectors/" prefetch={false}>Browse {number(vectorIndex.total)} vectors and download SVGs</Link>
          <a href="/catalogue-data/catalogue.csv" download>Catalogue CSV</a><a href="/figures.json">Figures JSON</a><a href="/register.json">Atlas register JSON</a><a href="/scenes.json">Compositions JSON</a>
          <a href="https://huggingface.co/datasets/lukketsvane/petroglyf/resolve/main/registry_records.parquet">Earlier registry snapshot (Parquet)</a>
        </div>
      </section>
    </div>
  </main>;
}
