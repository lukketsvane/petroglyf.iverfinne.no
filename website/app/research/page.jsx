import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {gunzipSync} from 'node:zlib';
import Link from 'next/link';
import {drawing,mapFigures} from '../library';
import {TECHNIQUES} from '../vectors/english-labels.mjs';
import {imageLayouts} from '../vectors/image-layout.mjs';
import {pageMeta} from '../share.mjs';
import {MAKER} from '../site.mjs';
import './research.css';

export const metadata = pageMeta('Petroglyf | Research','The files behind Petroglyf, and what we have measured in the drawings, with how far to trust it.','research');

const read = (...path) => JSON.parse(readFileSync(join(process.cwd(),...path),'utf8'));
const readGz = (...path) => JSON.parse(gunzipSync(readFileSync(join(process.cwd(),...path))).toString('utf8'));
const number = n => n.toLocaleString('en-US');
const percent = n => Math.round(n*100)+'%';
const github = 'https://github.com/lukketsvane/petroglyf.iverfinne.no';
const evidence = name => github+'/blob/main/database/research/results/'+name+'-20261202.json';
const regionNames = new Intl.DisplayNames(['en'], {type: 'region'});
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

// Pairs picked by eye among the closest outlines from two countries. What they show is read off the drawings themselves.
const ALIKE = [
  ['Two boats','whitesea-rav1938-pl08-006','aspeberget-moyano-e4f9235561'],
  ['Two hands','manp1-t010-02','norway-onsoy2000-p091-01'],
  ['Two birds','baikal-okladnikov1974-p137-05','geghama-martirosyan1981-w6-p149-09'],
  ['A ship and a goat','holmberg1848-p065-14','manp10-t017-04'],
  ['A hand and a boat with its crew','manp5-t009-09','kola-kan12-p176-003'],
  ['A tree and a stupa','kalbak-tash-kubarev-p224-01','manp7-t059-05']
];

export default function Page() {
  const catalogue=mapFigures();
  const excluded=read('atlas','excluded-figures.json'),review=read('atlas','review-figures.json');
  const pages=new Map();
  const families=[
    {key:'fragment',name:'No name',examples:['hr_40686f7c403d_019','hr_3f1bc44697e1_004','hr_42dfdadb0ae5_022']},
    {key:'human',name:'Human',examples:['hr_67329436c8ba_004','hr_2c6450b9a0b7_010','hr_3b44b4cc636d_006']},
    {key:'boat',name:'Boat',examples:['hr_7fa929c70d71_002','hr_638be77509e4_008','hr_bb50840c896b_002']},
    {key:'animal',name:'Animal',examples:['hr_2fd460cead1e_000','hr_9ac438d8f484_002','hr_bf11409de730_000']},
    {key:'symbol',name:'Symbol',examples:['hr_1bda13c35ecd_001','hr_82f3249bedb0_009','hr_3b78c1dc9c56_000']}
  ].map(f=>({...f,count:0,samples:[]}));
  const junk=catalogue.motif_classes.indexOf('non_motif_artifact');
  const shown=[];
  catalogue.rows.forEach((row,i)=>{
    const id=row[17],reviewed=Object.hasOwn(review,id);
    if(Object.hasOwn(excluded,id)||(!reviewed&&row[7]===junk)||row[14]<-9000||row[13]>0)return;
    const family=families[reviewed?0:row[6]];
    family.count++;
    shown.push(id);
    if(family.examples.includes(id)){
      const page=Math.floor(i/1000);
      if(!pages.has(page))pages.set(page,read('atlas','thumbs-'+page+'.json'));
      const d=pages.get(page)[i%1000];if(d)family.samples.push(d);
    }
  });
  const register=read('atlas','register.json').rows.length;
  const vectorIndex=read('public','vector-data','index.json');
  const vectorMeta=readGz('public','vector-data','metadata.json.gz');
  const similarityV4=read('..','database','research','results','vector-similarity-v4','summary.json');
  const persistence=read('..','database','research','results','form-persistence-20261202.json').summaries.overall;
  const structural=read('..','database','research','results','structural-atlas-20261202.json').overall;
  const human=read('..','database','research','results','human-morphospace-20261202.json');

  const recordById=new Map();
  for(const rec of vectorIndex.records||[])recordById.set(rec[0],rec);
  const outside=shown.filter(id=>!recordById.has(id)).length;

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
  const toSvgTuple=raw=>[Array.isArray(raw[0])?raw[0].join(' '):String(raw[0]),String(raw[1]),normalizeFillRule(raw[2])];
  const placements=imageLayouts(readFileSync(join(process.cwd(),'public','vector-data','placements.csv'),'ascii'),recordById);
  const examples=[
    ['allen-1883-388-2-1524-605','Calderstones','Liverpool, England','A spiral and two sets of concentric rings'],
    ['wood-martin-1887-332-2-1113-2232','Ryfad, Stone 2','County Fermanagh, Northern Ireland','Six cup and ring drawings spread across the illustration'],
    ['nordin-1911-155-1-231-673','Hägvide','Gotland, Sweden','Two ships with their keels facing each other']
  ];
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
    .map(([key,count])=>({key,name:TECHNIQUES[key]||formatToken(key),count}));
  const unspecifiedTechniques=Math.max(0,vectorIndex.total-documentedTechniques);
  // Each number is the one the visitor meets after the click, with a plain line on what it counts.
  const metrics=[
    ['drawings',vectorIndex.total,'drawings','/vectors/','Outlines in the library, of carvings and paintings.'],
    ['countries',countryCounts.size,'countries and territories','#coverage','Each has at least one drawing. Some have only a few.'],
    ['places',register,'places in the Nordic countries','/','From the registers and archives of Sweden, Norway, Finland and Denmark. All of them are on the map.']
  ];
  // The files made when the site is built. Column names are explained on the page for people who work with data.
  const files=[
    ['/data/petroglyf.xlsx','Excel workbook','To sort and filter in a spreadsheet.'],
    ['/data/petroglyf-drawings.csv','Drawings as a table (CSV)','One line for each drawing: where it is from, its name and its date, as far as we know.'],
    ['/data/petroglyf-nordic-places.geojson','Nordic places for a map (GeoJSON)','The register entries as points, for QGIS and other map programs.'],
    ['/data/petroglyf-drawing-places.geojson','Places of the drawings for a map (GeoJSON)','Points that many drawings share. A point is a site or a region, never one carving.'],
    ['/vector-data/tracings.zip','All the drawings (ZIP)','One SVG file for each drawing.']
  ];
  const studies=[
    {name:'Persistence of enclosed space',image:'/form-persistence.png',href:'/form-persistence.png',result:'form-persistence',finding:percent(persistence.record_rates[0])+' of '+number(persistence.records)+' Nordic figures that were checked have a closed hole inside the shape, and '+percent(persistence.record_rates[2])+' still have one after every line is thickened on each side by a fiftieth of the figure’s length.',key:'persistence'},
    {name:'Structural atlas',image:'/structural-atlas.png',href:'/structural-atlas.html',result:'structural-atlas',finding:number(structural.stable)+' of '+number(structural.records)+' shapes stay the same kind (loop, fork, branching and so on) when the picture is made smaller or the line a little thicker.',key:'structure'},
    {name:'Human morphospace',image:'/human-morphospace-glyphs.png',href:'/human-morphospace.html',result:'human-morphospace',finding:number(human.displayed)+' figures that look like people, set side by side by how solid they are, how alike their two halves are and how many holes they have.',key:'human'}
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
          <p className="pr-byline">Written by {MAKER}, 2 December 2026. It has not been reviewed by others.</p>
          <div className="pr-actions">
            <Link href="/levin/" prefetch={false}>Explore the study <span aria-hidden="true">→</span></Link>
            <a href="/levin/petroglyphs-as-minds.pdf">Read the PDF · 11 pages</a>
          </div>
        </div>
        <img src="/levin/figurar/engelstrup-grafikk.webp" alt="Two ships, crew marks and human figures at Engelstrup, Denmark."/>
      </section>
      <div className="pr-heading pr-atlas"><h2>What is here</h2></div>
      <div className="pr-counts">
        {metrics.map(([key,value,label,href,what])=><Link key={key} href={href} prefetch={false}><strong data-count={key}>{number(value)}</strong><span>{label}</span><small>{what}</small></Link>)}
      </div>
      <p className="pr-note">A drawing is not the same as a carving: one carving can have several drawings. <Link href="/about/" prefetch={false}>How the drawings were made and how far to trust them</Link></p>
      <section className="pr-section" aria-labelledby="motifs">
        <div className="pr-heading"><h2 id="motifs">Browse by motif</h2><span data-count="figures">{number(families.reduce((sum,f)=>sum+f.count,0))} figures from Nordic pictures</span></div>
        <p className="pr-note">These are the figures of the page Forms. {number(outside)} of them are not among the drawings of the library.</p>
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
        <div className="pr-heading"><h2 id="findings">Findings</h2><span>Measured on 2 December 2026</span></div>
        <div className="pr-studies">
          {studies.map(s=><article key={s.key}>
            <a className="pr-image" href={s.href} aria-label={s.name}><img src={s.image} alt="" loading="lazy" decoding="async"/></a>
            <h3><a href={s.href}>{s.name}</a></h3>
            <p data-study={s.key}>{s.finding}</p>
            <a className="pr-evidence" href={evidence(s.result)}>Method &amp; evidence ↗</a>
          </article>)}
        </div>
        <p className="pr-note">These measurements describe the drawings. They say nothing about the age, meaning or authenticity of the carvings.</p>
      </section>
      <section className="pr-section" aria-labelledby="similarity">
        <div className="pr-heading"><h2 id="similarity">Drawings that look alike</h2><span>Six of the closest pairs from different countries</span></div>
        <p>A program has compared the outlines of all <span data-study="similarity-walks">{number(similarityV4.total_vectors)}</span> drawings, and nothing else about them. Sometimes the closest outline is the same thing, carved far away. Sometimes it is something else entirely.</p>
        <div className="pr-pairs">
          {ALIKE.map(([what,...ids])=><figure key={what} className="pr-pair">
            <figcaption>{what}</figcaption>
            {ids.map(drawing).map(({id,box,d,rule,place,country})=><Link key={id} href={'/vectors/?inspect='+id} prefetch={false}>
              <svg viewBox={box} aria-hidden="true"><path d={d} fillRule={rule} fill="currentColor"/></svg>
              <span>{place}, {country}</span>
            </Link>)}
          </figure>)}
        </div>
        <p>So a close match is a place to start looking. It does not tell us whether two carvers ever met. The closest match of <span data-study="similarity-matches">{number(similarityV4.top1_cross_group_count)}</span> drawings is in another collection, which can be another part of the same book.</p>
        <div className="pr-downloads">
          <Link href="/vectors/" prefetch={false}>Open a drawing and see the ones closest to it</Link>
          <a href={github+'/blob/main/database/research/results/vector-similarity-v4/cross_corpus_matches.json'}>The {number(similarityV4.cross_corpus_matches_count)} closest pairs as a data file</a>
        </div>
      </section>
      <section className="pr-section" aria-labelledby="coverage">
        <div className="pr-heading"><h2 id="coverage">Where the drawings come from</h2><span>{number(countryCounts.size)} countries and territories</span></div>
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
            <h3>How the sources say they were made</h3>
            <p>Most of these words are for a whole collection. They were not checked for the single figure.</p>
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
                <span className="pr-cov-row"><span>The source does not say</span><span>{number(unspecifiedTechniques)} <small>({((unspecifiedTechniques/vectorIndex.total)*100).toFixed(1)}%)</small></span></span>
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
        <p>Files you can open. <Link href="/for/data/#columns" prefetch={false}>What the columns mean</Link> and <Link href="/about/" prefetch={false}>how the drawings were made</Link>.</p>
        <div className="pr-links">
          {files.map(([href,name,what])=><a key={href} href={href} download><strong>{name}</strong><span>{what}</span></a>)}
        </div>
        <h3 className="pr-sub">For programmers</h3>
        <div className="pr-links">
          <a href={github+'/blob/main/database/docs/DATA_MODEL.md'}><strong>Data model</strong><span>How sources and doubt are written down</span></a>
          <a href={github+'/blob/main/database/docs/DATABASE_WORKFLOW.md'}><strong>Workflow</strong><span>Tracing, integration and review</span></a>
          <a href="https://huggingface.co/datasets/lukketsvane/petroglyf"><strong>Hugging Face</strong><span>Drawings, catalogue and places</span></a>
          <a href={github}><strong>Repository</strong><span>Code, methods and research results</span></a>
          <a href="https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2"><strong>Figma</strong><span>Editable reconstructions and review workspace</span></a>
          <a href={github+'/tree/main/database/research/results'}><strong>Research results</strong><span>The numbers behind the findings</span></a>
        </div>
        <div className="pr-downloads" aria-label="Raw web data">
          <a href="/catalogue-data/catalogue.csv" download>Catalogue CSV</a><a href="/figures.json">Figures JSON</a><a href="/register.json">Atlas register JSON</a><a href="/scenes.json">Compositions JSON</a>
        </div>
      </section>
    </div>
  </main>;
}
