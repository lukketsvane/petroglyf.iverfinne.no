import Link from 'next/link';
import kalnes from '../../public/reconstruction-data/6-19.json';
import Findings from './findings';
import { Engelstrup, ReportFigure, ReportNotes } from './runde-to';
import { Skipskant, Registratorpar } from './prover';
import Kopiprove from './kopiprove';
import './levin.css';

export const metadata = {
  title: 'Helleristingar som sinn | Petroglyf',
  description: 'Kan ei skipsform styre det neste hogget? Me samanliknar to avteikningar av same skip og spør kva som skjer når ein bøygd kjøl vert kopiert.',
};
export const viewport = { themeColor: '#000000' };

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
          <p className="lv-lead">Kvar legg ristaren det neste hogget om ei sprekk kjem i vegen for kjølen? Streken kan ta ein omveg og skipet likevel få dei same proporsjonane. Med Michael Levin prøver me skipsforma som agent. Kvar risting er ein kropp forma har fått.</p>
        </div>
        <ReportFigure number={33}/>
      </header>
      <section className="lv-method" id="resultat" aria-labelledby="metode">
        <h2 id="metode">Korleis kan me sjå ei retting?</h2>
        <p>Først legg me to ark med same skip oppå kvarandre. Merke utanfor båten viser korleis arka skal liggje. Då kan me måle kor mykje kjølen flyttar seg på papiret medan ristinga på berget er den same.</p>
        <p>Så vil me bøye kjølen i ein kopi og la menneske og KI teikne skipet vidare, éin kopi om gongen. Held knekken seg gjennom kopiane, eller nærmar kjølen seg forma han hadde før? Me gjer det same med ein uendra kjøl for å sjå kor mykje streken driv av seg sjølv.</p>
        <p>Forma som kopiane eventuelt vender attende til, kallar me eit <strong>setpunkt</strong>. Skal det forklare helleristingane, må det spå forma på nye skip betre enn drift, berg og reiskap eller måten skipa vart teikna av på. Kor langt ei slik retting rekk i rom og tid, er det me meiner med ei <strong>kognitiv lyskjegle</strong>.</p>
        <p><a href="https://doi.org/10.1007/s13752-025-00524-5">Mind Everywhere, del to</a> · <a href="https://doi.org/10.3390/philosophies11050161">Ingressing Minds</a></p>
        <details className="lv-round-details"><summary>Sjå forma, setpunktet og dei tre rivalane</summary>
          <figure className="lv-figure lv-method-plate"><a href="/levin/helleristingar-som-sinn.pdf#page=2"><img src="/levin/figurar/22-forma-er-agenten.png" width="2880" height="2104" alt="Tre lesemåtar av ristinga, ei mogleg løkke for retting og rivalane drift, avgrensing og registrering." loading="lazy"/></a>
            <figcaption>Figur 1 i manuskriptet, figur 22 i prosjektet. Pilene viser korleis ei retting kan gå føre seg dersom forma har eit setpunkt.</figcaption>
          </figure>
        </details>
      </section>
      <Skipskant/>
      <Engelstrup/>
      <Registratorpar/>
      <Kopiprove/>
      <ReportNotes/>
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
