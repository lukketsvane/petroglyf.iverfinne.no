import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Link from 'next/link';
import './research.css';

export const metadata = {title:'Petroglyf | Research',description:'Explore the geometry, composition and evidence of documented rock art.'};

const read = (...path) => JSON.parse(readFileSync(join(process.cwd(),...path),'utf8'));
const number = n => n.toLocaleString('en-US');
const percent = n => Math.round(n*100)+'%';
const github = 'https://github.com/lukketsvane/petroglyf.iverfinne.no';
const evidence = name => github+'/blob/main/database/research/results/'+name+'-20261202.json';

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
  const similarityV4=read('..','database','research','results','vector-similarity-v4','summary.json');
  const persistence=read('..','database','research','results','form-persistence-20261202.json').summaries.overall;
  const structural=read('..','database','research','results','structural-atlas-20261202.json').overall;
  const human=read('..','database','research','results','human-morphospace-20261202.json');
  const metrics=[
    ['forms',figures,'figure records','/view/'],
    ['register',register,'register entries','/'],
    ['scenes',scenes,'mapped compositions','/'],
    ['vectors',vectorIndex.total,'downloadable SVGs','/vectors/']
  ];
  const studies=[
    {name:'Persistence of enclosed space',image:'/form-persistence.png',href:'/form-persistence.png',result:'form-persistence',finding:percent(persistence.record_rates[0])+' of '+number(persistence.records)+' screened records contain enclosed space; '+percent(persistence.record_rates[2])+' retain it under 4% virtual dilation.',key:'persistence'},
    {name:'Structural atlas',image:'/structural-atlas.png',href:'/structural-atlas.html',result:'structural-atlas',finding:number(structural.stable)+' of '+number(structural.records)+' screened forms retain their structural category across the tested perturbations.',key:'structure'},
    {name:'Human morphospace',image:'/human-morphospace-glyphs.png',href:'/human-morphospace.html',result:'human-morphospace',finding:number(human.displayed)+' screened human-like forms compared by silhouette fill, adjusted reflection overlap and enclosures.',key:'human'}
  ];
  return <main className="pg-research">
    <div className="pr-wrap">
      <header className="pr-intro">
        <h1>Petroglyf</h1>
        <p>A research atlas of rock-art forms, their archaeological contexts and the structures they share.</p>
        <span className="pr-note">Beginning in the Nordic countries.</span>
      </header>
      <div className="pr-counts" aria-label="Current web catalogue">
        {metrics.map(([key,value,label,href])=><Link key={key} href={href} prefetch={false}><strong data-count={key}>{number(value)}</strong><span>{label}</span></Link>)}
      </div>
      <p className="pr-note">Counts describe published web records, not unique or authenticated carvings. Compositions may be partial.</p>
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
        <div className="pr-heading"><h2 id="similarity">Vector similarity &amp; corpus walks</h2><span>{number(similarityV4.total_vectors)}-vector study snapshot · {similarityV4.group_count} collections · {similarityV4.countries_represented} countries</span></div>
        <div className="pr-studies pr-studies-two">
          <article>
            <a className="pr-image pr-image-light" href="/vector-similarity-matches.png" aria-label="Cross-corpus morphological matches"><img src="/vector-similarity-matches.png" alt="" loading="lazy" decoding="async"/></a>
            <h3><a href="/vector-similarity-matches.png">Cross-corpus morphological matches</a></h3>
            <p data-study="similarity-matches">{number(similarityV4.top1_cross_group_count)} vectors match a nearest neighbor in another collection; {number(similarityV4.cross_corpus_matches_count)} top ranked cross-corpus pairs across {similarityV4.countries_represented} countries.</p>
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
      </section>
      <section className="pr-section" aria-labelledby="explore">
        <div className="pr-heading"><h2 id="explore">Explore the research</h2></div>
        <div className="pr-links">
          <Link href="/levin/" lang="nn" prefetch={false}><strong>Helleristingar som sinn</strong><span>Sju prøver av skipsforma og to avlesingar av same båt</span></Link>
          <a href="/form-grammar.html"><strong>Form grammar</strong><span>Recurring geometric structures</span></a>
          <a href="/human-pathways.html"><strong>Human pathways</strong><span>Formal relationships among human-like figures</span></a>
          <a href="/topology-test.html"><strong>Topology</strong><span>Connectivity and enclosed regions</span></a>
          <a href="/morphology.html"><strong>Morphology</strong><span>Selected silhouettes and formal groupings</span></a>
        </div>
      </section>
      <section className="pr-section" aria-labelledby="data">
        <div className="pr-heading"><h2 id="data">Data &amp; method</h2></div>
        <p>Source documentation → editable traces → review and validation → catalogue → atlas and research outputs.</p>
        <div className="pr-links">
          <a href={github+'/blob/main/database/docs/DATA_MODEL.md'}><strong>Data model</strong><span>Records, provenance and uncertainty</span></a>
          <a href={github+'/blob/main/database/docs/DATABASE_WORKFLOW.md'}><strong>Workflow</strong><span>Tracing, integration and review</span></a>
          <a href="https://huggingface.co/datasets/lukketsvane/petroglyf"><strong>Dataset</strong><span>Hugging Face</span></a>
          <a href={github}><strong>Repository</strong><span>Code, methods and research results</span></a>
          <a href="https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2"><strong>Figma</strong><span>Editable reconstructions and review workspace</span></a>
          <a href={github+'/tree/main/database/research/results'}><strong>Research results</strong><span>Versioned machine-readable evidence</span></a>
        </div>
        <div className="pr-downloads" aria-label="Published web data">
          <Link href="/vectors/" prefetch={false}>Browse {number(vectorIndex.total)} vectors and download SVGs</Link>
          <a href="/figures.json">Figures JSON</a><a href="/register.json">Atlas register JSON</a><a href="/scenes.json">Compositions JSON</a>
          <a href="https://huggingface.co/datasets/lukketsvane/petroglyf/resolve/main/registry_records.parquet">Full public registry Parquet</a>
        </div>
      </section>
    </div>
  </main>;
}
