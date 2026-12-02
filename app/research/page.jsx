import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import Link from 'next/link';
import './research.css';

export const metadata = {title:'Petroglyf | Research',description:'Explore the geometry, composition and evidence of documented rock art.'};

const read = (...path) => JSON.parse(readFileSync(join(process.cwd(),...path),'utf8'));
const number = n => n.toLocaleString('en-US');
const percent = n => Math.round(n*100)+'%';
const github = 'https://github.com/lukketsvane/petroglyf.iverfinne.no';
const evidence = name => github+'/blob/main/research/results/'+name+'-20261202.json';

export default function Page() {
  const figures=read('atlas','figures.json').rows.length;
  const register=read('atlas','register.json').rows.length;
  const scenes=read('atlas','scenes.json').scenes.length;
  const persistence=read('research','results','form-persistence-20261202.json').summaries.overall;
  const structural=read('research','results','structural-atlas-20261202.json').overall;
  const human=read('research','results','human-morphospace-20261202.json');
  const metrics=[
    ['forms',figures,'figure records','/view/'],
    ['register',register,'register entries','/'],
    ['scenes',scenes,'indexed compositions','/reconstructions/']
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
        <p>Source documentation → editable traces → review and validation → catalogue → atlas and research outputs.</p>
        <div className="pr-links">
          <a href={github+'/blob/main/docs/DATA_MODEL.md'}><strong>Data model</strong><span>Records, provenance and uncertainty</span></a>
          <a href={github+'/blob/main/docs/DATABASE_WORKFLOW.md'}><strong>Workflow</strong><span>Tracing, integration and review</span></a>
          <a href="https://huggingface.co/datasets/lukketsvane/petroglyf"><strong>Dataset</strong><span>Hugging Face</span></a>
          <a href={github}><strong>Repository</strong><span>Code, methods and research results</span></a>
          <a href="https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2"><strong>Figma</strong><span>Editable reconstructions and review workspace</span></a>
          <a href={github+'/tree/main/research/results'}><strong>Research results</strong><span>Versioned machine-readable evidence</span></a>
        </div>
        <div className="pr-downloads" aria-label="Published web data">
          <a href="/figures.json">Figures JSON</a><a href="/register.json">Register JSON</a><a href="/scenes.json">Compositions JSON</a>
        </div>
      </section>
    </div>
  </main>;
}
