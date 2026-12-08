import Link from 'next/link';
import kalnes from '../../public/reconstruction-data/6-19.json';
import Findings from './findings';
import { Engelstrup, ReportNotes } from './runde-to';
import { Skipskant, YtreProve, Registratorpar } from './prover';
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
          <Link className="lv-back" href="/research/" prefetch={false}>← Forsking</Link>
          <h1>Helleristingar som sinn</h1>
          <p className="lv-lead">Kvar legg ristaren det neste hogget om ei sprekk kjem i vegen for kjølen? Streken kan ta ein omveg og skipet likevel få dei same proporsjonane. Med Michael Levin spør me om skipsforma kan halde på eit mål gjennom hendene som ristar henne.</p>
        </div>
        <figure className="lv-figure lv-engel-hero">
          <a href="#engelstrup" aria-label="Samanlikn dei to arka frå Engelstrup"><img src="/levin/figurar/engelstrup-grafikk.webp" alt="To skip med mannskapsstrekar. Under det største skroget står to menneskefigurar med ein ring mellom seg." width="880" height="690" fetchPriority="high"/></a>
          <figcaption><strong>Engelstrup, Sjælland.</strong> På den øvste båten kan me følgje same kjøl frå ei avteikning til eit avtrykk av berget.</figcaption>
        </figure>
      </header>
      <section className="lv-method" id="resultat" aria-labelledby="metode">
        <h2 id="metode">Korleis kan me sjå ei retting?</h2>
        <p>Fyrst skjuler me ein bit av eit skipsomriss. Kan forma på andre skip fortelje oss kvar den manglande streken ligg? Så legg me ulike ark av same risting oppå kvarandre for å sjå kor mykje av streken som kjem frå avteikninga.</p>
        <div className="lv-protocol">
          <div>
            <p>Den avgjerande prøva står att. Me vil bøye den same kjølen opp og ned og la ein tredje variant vere uendra. Menneske og KI får kvar sine kopikjeder. Kvar kopist ser berre førre teikning.</p>
            <p>Er den opphavlege krumminga eit <strong>setpunkt</strong>, bør begge bøyane nærme seg henne meir i eit heilt skip enn når strekane kring kjølen er stokka. Den uendra kjølen bør halde seg stabil.</p>
            <p><a href="#kopiprove">Prøv bøyen på Engelstrup-kjølen</a> · <a href="/levin/kopiprove.md">Forsøksplan</a></p>
          </div>
          <figure className="lv-figure lv-protocol-figure">
            <img src="/levin/figurar/tre-startformer.svg" width="420" height="225" alt="Tre utgåver av Engelstrup-kjølen med same endepunkt. Han er bøygd opp, uendra eller bøygd ned." loading="lazy"/>
            <figcaption>Tredje kopi står open i alle tre kjedene. Ingen kopiar er samla inn.</figcaption>
          </figure>
        </div>
        <p>Hos Levin viser ei <strong>kognitiv lyskjegle</strong> kor langt måla til ein agent rekk i rom og tid. På berg treng me både eit avvik og eit seinare svar før me kan setje kilometer eller år på ei retting. <a href="/levin/lyskjegle.md">Les om målet, beraren og rekkjevidda</a>.</p>
        <details className="lv-round-details"><summary>Sjå forma, setpunktet og dei tre rivalane</summary>
          <p>Den uendra kjølen viser kor mykje kopiane driv av seg sjølve. Stokka strekar rundt den same kjølen viser kor mykje kopisten glattar ut når skipsforma er broten opp. To lesarar måler kvar kopi kvar for seg. På berget kan både underlaget og registratoren ha forma streken me ser.</p>
          <figure className="lv-figure lv-protocol-figure">
            <img src="/levin/figurar/fotavtrykk-og-retting.svg" width="420" height="172" alt="Fotavtrykket er målt frå midtpunktet til skipsspora. Rekkjevidda til ei retting står open." loading="lazy"/>
            <figcaption>90 % av dei 6 306 skipsspora ligg innanfor 341 km frå midtpunktet. Kor langt ei retting rekk mellom hender, stader eller tider, står ope.</figcaption>
          </figure>
          <figure className="lv-figure lv-method-plate"><a href="/levin/helleristingar-som-sinn.pdf#page=2"><img src="/levin/figurar/22-forma-er-agenten.png" width="2880" height="2104" alt="Tre lesemåtar av ristinga, ei mogleg løkke for retting og rivalane drift, avgrensing og registrering." loading="lazy"/></a>
            <figcaption>Figur 1 i manuskriptet, figur 22 i prosjektet. Pilene viser korleis ei retting kan gå føre seg dersom forma har eit setpunkt.</figcaption>
          </figure>
          <p><a href="https://doi.org/10.3389/fnsys.2022.768201">Levin om lyskjegla, figur 4D</a> · <a href="https://doi.org/10.1007/s13752-025-00524-5">Mind Everywhere, del to</a> · <a href="https://doi.org/10.3390/philosophies11050161">Ingressing Minds</a></p>
        </details>
      </section>
      <Skipskant/>
      <YtreProve/>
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
