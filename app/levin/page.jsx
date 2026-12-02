import Link from 'next/link';
import kalnes from '../../public/reconstruction-data/6-19.json';
import Findings from './findings';
import './levin.css';

export const metadata = {
  title: 'Kan eit bergfelt hugse? | Petroglyf',
  description: 'Ei kognitiv lyskjegle og ein båt frå Kalnes viser korleis vi kan undersøkje minne i samspelet mellom menneske og berg.',
};

function LightCone() {
  return <svg className="lv-cone" viewBox="0 0 520 326" role="img" aria-labelledby="cone-title cone-desc">
    <title id="cone-title">Kognitiv lyskjegle</title>
    <desc id="cone-desc">Ei modellskisse med tid oppover og rom langs midtplanet. Eit tidlegare hogg kan bli hugsa i notida og få følgjer for eit seinare hogg. Den stipla halvdelen er ei føreseiing.</desc>
    <defs>
      <linearGradient id="cone-future" x1="0" x2="1" y1="0" y2=".5">
        <stop stopColor="#5cae9b" stopOpacity=".08"/><stop offset=".65" stopColor="#6bb6a4" stopOpacity=".35"/><stop offset="1" stopColor="#b3dbc8" stopOpacity=".1"/>
      </linearGradient>
      <linearGradient id="cone-past" x1="0" x2="1" y1="0" y2=".35">
        <stop stopColor="#426a64" stopOpacity=".42"/><stop offset=".65" stopColor="#68978e" stopOpacity=".26"/><stop offset="1" stopColor="#b1c5b8" stopOpacity=".12"/>
      </linearGradient>
    </defs>
    <g className="lv-grid" fill="none">
      {[72, 127, 184].map(r => <ellipse key={r} cx="220" cy="165" rx={r} ry={r * .245}/>)}
      <path d="M25 165H416m-7 -4 7 4-7 4M220 311V12m-4 7 4-7 4 7"/>
    </g>
    <path d="M91 165A129 32 0 0 0 349 165L220 296Z" fill="url(#cone-past)"/>
    <path d="M91 165L220 34 349 165A129 32 0 0 1 91 165Z" fill="url(#cone-future)"/>
    <g fill="none" className="lv-cone-lines">
      <path d="M91 165 220 296 349 165"/>
      <path strokeDasharray="4 4" d="M91 165 220 34 349 165"/>
      {[.27,.53,.78].map(f => <g key={f} opacity=".56">
        <ellipse cx="220" cy={34+131*f} rx={129*f} ry={32*f} strokeDasharray="3 4"/>
        <ellipse cx="220" cy={296-131*f} rx={129*f} ry={32*f}/>
      </g>)}
      <ellipse cx="220" cy="165" rx="129" ry="32"/>
    </g>
    <circle cx="220" cy="165" r="5" className="lv-dot"/>
    <g className="lv-diagram-text">
      <text x="231" y="35">Seinare</text>
      <text x="231" y="296">Tidlegare</text>
      <text x="231" y="157" className="lv-now">Her og no</text>
      <text x="427" y="171">Rom</text>
    </g>
  </svg>;
}

const hull = 'new-boat-hull';
const crew = kalnes.elements.filter(e => /^new-occupant-\d+$/.test(e.id));
function Trace({element}) {
  return <path d={element.svg.match(/\sd="([^"]+)"/)[1]} fillRule="evenodd"/>;
}

export default function Page() {
  return <main className="lv-page" lang="nn">
    <article className="lv-sheet">
      <header className="lv-hero">
        <div>
          <Link className="lv-back" href="/research/">← Forsking</Link>
          <h1>Kan eit bergfelt hugse?</h1>
          <p className="lv-lead">Kan eit eldre båtskrog vise neste hand kvar ho skal hogge? Vi undersøkjer om menneska og ristninga saman kan halde fast ved eit mål over tid.</p>
          <a className="lv-results-link" href="#resultat">Sjå målingane ↓</a>
        </div>
        <figure className="lv-figure">
          <LightCone/>
          <figcaption><strong>Kognitiv lyskjegle.</strong> Hos Michael Levin viser kjegla kor langt måla til eit system rekk i rom og tid. Her spør vi kor langt eitt hogg kan verke inn på det neste.</figcaption>
        </figure>
      </header>
      <section className="lv-study" aria-labelledby="lv-boat-title">
        <div className="lv-copy">
          <h2 id="lv-boat-title">Kvar ville du sett mannskapet?</h2>
          <p>I <i>Ingressing Minds</i> spør Levin korleis same mønster kan ta ulik fysisk form. Vår hypotese er at føtene følgjer relinga, også der skroget bøyer av.</p>
          <p><strong>Slik prøver vi det.</strong> På andre felt der vi veit at skroget kom først, måler vi avstanden frå føtene til relinga. Ligg føtene like nær ei rett line mellom endane av relinga, blir hypotesen svakare.</p>
        </div>
        <figure className="lv-figure lv-boat">
          <input className="lv-toggle" type="checkbox" id="lv-crew" aria-controls="lv-boat-diagram"/>
          <label htmlFor="lv-crew"><span className="lv-switch" aria-hidden="true"/>Vis mannskapet</label>
          <svg id="lv-boat-diagram" viewBox="95 87 1300 560" role="img" aria-labelledby="boat-title boat-desc">
            <title id="boat-title">Båten frå Kalnes 1</title>
            <desc id="boat-desc">Utsnitt frå avteikninga. Brytaren viser fem mannskapsfigurar på dei registrerte plassane sine langs skroget.</desc>
            <g className="lv-hull"><Trace element={kalnes.elements.find(e => e.id === hull)}/></g>
            <g className="lv-crew">{crew.map(e => <Trace key={e.id} element={e}/>)}</g>
          </svg>
          <figcaption><strong>Kalnes 1, Østfold.</strong> Skrog og mannskap frå same avteikning. Hoggfølgja er uviss.</figcaption>
        </figure>
      </section>
      <Findings/>
    </article>
  </main>;
}
