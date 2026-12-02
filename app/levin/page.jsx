import Link from 'next/link';
import kalnes from '../../public/reconstruction-data/6-19.json';
import Findings from './findings';
import { Engelstrup, ReportFigure, ReportNotes } from './runde-to';
import { Skipskant, Registratorpar } from './prover';
import Kopiprove from './kopiprove';
import './levin.css';

export const metadata = {
  title: 'Helleristingar som sinn | Petroglyf',
  description: 'Kjem ein bøygd kjøl attende når skipet blir kopiert? Ei planlagd prøve av skipsforma som agent, med utgangspunkt i Michael Levins kognitive lyskjegle.',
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
          <p className="lv-lead">Hos Michael Levin viser den kognitive lyskjegla kor langt måla til ein agent rekk i rom og tid. Me spør om skipsforma sjølv kan styre neste kopi. Vil ein bøygd kjøl finne att krumminga si?</p>
        </div>
        <figure className="lv-figure lv-protocol-figure">
          <img src="/levin/figurar/fotavtrykk-og-retting.svg" width="420" height="172" alt="Fotavtrykket er målt frå midtpunktet til skipsspora. Rekkjevidda til ei retting står open."/>
          <figcaption>90 % av dei 6 306 skipsspora ligg innanfor 341 km frå midtpunktet. Kor langt ei retting rekk mellom hender, stader eller tider, står ope.</figcaption>
        </figure>
      </header>
      <section className="lv-method" id="resultat" aria-labelledby="metode">
        <h2 id="metode">Kjem kjølen attende?</h2>
        <div className="lv-protocol">
          <div>
            <p>Me bøyer kjølen opp eller ned og lèt éin variant vere uendra. Menneske og KI kopierer i kvar sine kjeder. Kvar kopist ser berre førre kopi.</p>
            <p><strong>Spådom.</strong> Dersom skipsforma gir kopistane eit setpunkt, bør begge bøyane nærme seg den opphavlege lina meir i eit heilt skip enn når strekane kring kjølen er stokka. Den uendra kjølen bør halde seg stabil.</p>
            <p><a href="#kopiprove">Prøv bøyen på Engelstrup-kjølen</a> · <a href="/levin/kopiprove.md">Forsøksplan</a></p>
          </div>
          <figure className="lv-figure lv-protocol-figure">
            <img src="/levin/figurar/tre-startformer.svg" width="420" height="225" alt="Den avlesne Engelstrup-kjølen, bøygd opp, uendra og bøygd ned. For kvar startform står tredje kopi open."/>
            <figcaption>Tre startformer med dei same endepunkta. Prøva er planlagd. Ingen kopikjeder er samla inn.</figcaption>
          </figure>
        </div>
        <details className="lv-round-details"><summary>Kva kan elles forklare forma?</summary>
          <p>Den uendra kjølen viser vanleg kopidrift. Kontrollen med stokka strekar viser kor mykje reiskap og kopist glattar ut. To lesarar måler kjølen kvar for seg. På berget kan både underlaget og registratoren ha forma spora me ser.</p>
          <p><a href="https://doi.org/10.3389/fnsys.2022.768201">Levin om lyskjegla, figur 4D</a> · <a href="https://doi.org/10.1007/s13752-025-00524-5">Mind Everywhere, del to</a> · <a href="https://doi.org/10.3390/philosophies11050161">Ingressing Minds</a></p>
          <figure className="lv-figure lv-method-plate"><a href="/levin/helleristingar-som-sinn.pdf#page=2"><img src="/levin/figurar/22-forma-er-agenten.png" width="2880" height="2104" alt="Tre lesemåtar av ristinga, ei mogleg løkke for retting og rivalane drift, avgrensing og registrering." loading="lazy"/></a>
            <figcaption>Figur 1 i manuskriptet, figur 22 i prosjektet. Pilene viser korleis ei retting kan gå føre seg dersom forma har eit setpunkt.</figcaption>
          </figure>
          <ReportFigure number={33}/>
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
