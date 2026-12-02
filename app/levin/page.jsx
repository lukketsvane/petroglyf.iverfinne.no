import Link from 'next/link';
import kalnes from '../../public/reconstruction-data/6-19.json';
import Findings from './findings';
import { Engelstrup, ReportFigure, RoundTwo } from './runde-to';
import './levin.css';

export const metadata = {
  title: 'Helleristingar som sinn | Petroglyf',
  description: 'Kor langt held ei skipsform på særdraga sine? Sju prøver av forma som agent og to avlesingar av same skrog på Engelstrup.',
};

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
          <h1>Helleristingar som sinn</h1>
          <p className="lv-lead">Kor mykje kan eit skip endre seg og likevel finne att forma si? Me prøver forma som agent. Ristinga er kroppen hennar. Ristaren, reiskapen og berget gjev henne materiale. Arkivet viser oss spora.</p>
          <nav className="lv-local" aria-label="På denne sida">
            <a className="lv-results-link" href="#resultat">Sju prøver</a>
            <a href="#engelstrup">Same båt i to medium</a>
          </nav>
        </div>
        <ReportFigure number={33}/>
      </header>
      <section className="lv-method" aria-labelledby="veddemal">
        <h2 id="veddemal">Kva ville telje som eit sinn?</h2>
        <p>Eit <strong>setpunkt</strong> er forma eit spor vender attende til. Avstanden frå denne forma kallar me stress. Med Michael Levin spør me om ei forstyrra form kan bli retta, slik ein termostat rettar eit temperaturavvik.</p>
        <p>Me prøver setpunktet på ristingar som er haldne utanfor modellen. Om drift (R1), avgrensingar i berg og reiskap (R2) eller måten figuren vart registrert på (R3) spår like godt, fell grunnlaget for å kalle forma eit sinn.</p>
        <p><a href="https://doi.org/10.1007/s13752-025-00524-5">Mind Everywhere, del to</a> · <a href="https://doi.org/10.3390/philosophies11050161">Ingressing Minds</a></p>
      </section>
      <RoundTwo/>
      <Engelstrup/>
      <header className="lv-supplement"><h2>Andre undersøkingar</h2>
        <p>På Kalnes og i Bohuslän undersøkte me hoggfølgje, overhogging og plassering av mannskap. Desse målingane høyrer til eigne studiar.</p>
      </header>
      <section className="lv-study" aria-labelledby="lv-boat-title">
        <div className="lv-copy">
          <h2 id="lv-boat-title">Kvar ville du sett mannskapet?</h2>
          <p>I <i>Ingressing Minds</i> spør Levin korleis same mønster kan ta ulik fysisk form. Vår hypotese er at føtene følgjer relinga, også der skroget bøyer av.</p>
          <p><strong>Slik prøver me det.</strong> På andre felt der me veit at skroget kom først, måler me avstanden frå føtene til relinga. Ligg føtene like nær ei rett line mellom endane av relinga, blir hypotesen svakare.</p>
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
