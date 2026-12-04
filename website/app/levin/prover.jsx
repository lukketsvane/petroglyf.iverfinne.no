import gap from '../../../database/research/results/levin-gap.json';
import records from '../../../database/research/results/levin-registratorpar.json';
import Kantlesar from './kantlesar';
import transfer from '../../../database/research/results/levin-transfer.json';
import specificity from '../../../database/research/results/levin-specificity.json';

const repo = 'https://github.com/lukketsvane/petroglyf.iverfinne.no/blob/main/database/research/';
const fmt = n => n.toFixed(2).replace('.', ',').replace('-', '−');

export function Skipskant() {
  const {panel_weighted_errors: error, gains, flow, n_panels: panels} = gap;
  return <section className="lv-round" id="skipskant" aria-labelledby="kant-title">
    <h2 id="kant-title">Kan me teikne den løynde skipskanten?</h2>
    <p>Me skjulte midtpartiet av {flow.included} skipsomriss på Aspeberget. For kvart av dei {panels} felta fekk modellen lære bogen frå dei andre {panels-1}. Så fekk han sjå kvar det manglande stykket byrja og slutta.</p>
    <Kantlesar/>
    <p>Bogen slo den rette lina på {gains.chord.positive_panels} av {panels} felt. Med kvart felt vekta likt fall feilen frå {fmt(error.chord)} % til {fmt(error.template)} % av skipsspennet. Om ein ristar ville ha retta ein skadd båt mot denne forma, krev ei eiga prøve.</p>
    <details className="lv-round-details"><summary>Sjå resultatet for kvart av dei tolv felta</summary>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/loynd-skipskant.svg"><img src="/levin/figurar/loynd-skipskant.svg" width="720" height="780" alt="Eit utelate skipsomriss og gevinsten over ei rett line på kvart av dei tolv felta." loading="lazy"/></a>
      <figcaption>Med lik vekt på kvart felt var feilen <strong>{fmt(error.template)} %</strong> av det vassrette spennet med den lærte bogen. Ei rett line gav {fmt(error.chord)} % og ei kurve som følgde hellinga ved endane gav {fmt(error.smooth)} %.</figcaption>
    </figure>
    </details>
    <details className="lv-round-details"><summary>Må bogen kome frå eit skip?</summary>
      <p>Me para kvart treningsskip med eit anna motiv frå same felt, med liknande breidd og langstrekt form ved dei synlege endane. Det gav 44 par på fem treningsfelt. Av dei 44 kontrollmotiva var 35 dyr. For {specificity.supported_ships} skip hadde me nok slike par på andre felt til å prøve begge malane.</p>
      <figure className="lv-figure lv-result-plate"><a href="/levin/figurar/kontrollmotiv.svg"><img loading="lazy" src="/levin/figurar/kontrollmotiv.svg" alt="Malen frå skip og den rette lina har nesten same feil. Malen frå andre motiv har større feil."/></a>
        <figcaption>Med lik vekt per prøvefelt gav skipsmalen {fmt(specificity.panel_weighted_error_pct.ship)} % feil, ei rett line {fmt(specificity.panel_weighted_error_pct.chord)} % og malen frå andre motiv {fmt(specificity.panel_weighted_error_pct.nonship)} %. Det store utslaget kjem av at kontrollmotiva passar dårleg. Fordelen over ei rett line er berre {fmt(specificity.panel_weighted_error_pct.chord-specificity.panel_weighted_error_pct.ship)} prosentpoeng.</figcaption>
      </figure>
      <p><a href={repo+'levin_specificity_plan.json'}>Analyseplan</a> · <a href={repo+'levin_specificity.py'}>Utrekning</a> · <a href={repo+'results/levin-specificity.json'}>Par og resultat</a></p>
    </details>
    <details className="lv-round-details"><summary>Utval, kontrollar og etterprøving</summary>
      <p>Av {flow.ships} skipsomriss tok me ut {flow.partial_or_other_depiction} som ikkje var registrerte som fullstendige og {flow.known_or_possible_update} med kjend eller mogleg omarbeiding. Kanten er den ytste delen av omrisset mot den katalogførte sjåaren. Retninga og spennet til heile omrisset var kjende på førehand.</p>
      <p>Me målte høgdefeilen i 19 skjulte snitt, tok kvadratrota av den gjennomsnittlege kvadratfeilen per skip og gav kvart felt lik vekt. Fem felt har berre eitt skip kvar. Dei tre modellane fekk same grensepunkt. Kurvekontrollen fekk òg hellinga like utanfor dei. Analyseplanen vart skriven lokalt før skåringa på eit arkiv me kjende frå før.</p>
      <p><a href={repo+'levin_gap_plan.json'}>Analyseplan</a> · <a href={repo+'levin_gap.py'}>Utrekning</a> · <a href={repo+'results/levin-gap.json'}>Resultat per skip</a> · <a href="https://doi.org/10.5281/zenodo.22644490">Kartdata</a></p>
    </details>
  </section>;
}

export function YtreProve() {
  const {primary, calibration, five_km: distant} = transfer;
  const same = transfer.same_geometry_diagnostic;
  return <section className="lv-round" id="andre-felt" aria-labelledby="ytre-tittel">
    <h2 id="ytre-tittel">Held bogen utanfor Aspeberget?</h2>
    <p>Her mangla ei opplysning som den fyrste prøva bygde på. Kartet over resten av Bohuslän seier ikkje kva side av skipet sjåaren stod på. Me prøvde å finne sida ved å velje den jamnaste av dei to synlege kantane.</p>
    <p>På {calibration.flow.included} kjende skip fann regelen den registrerte retninga innanfor 45° berre {calibration.correct} gonger. Dermed kunne me ikkje gjenta prøva av den sjåarvende kanten utanfor Aspeberget.</p>
    <p>Me kunne likevel prøve ein annan påstand. På <strong>{primary.ships} skip frå {primary.panels} andre felt</strong> fekk me {fmt(primary.rms.template)} % feil då me brukte Aspeberget-bogen på den geometrisk valde kanten. Ei rett line gav {fmt(primary.rms.chord)} %. Bogen vann på {primary.positive_panels.chord} av {primary.panels} felt.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/andre-felt.svg"><img width="720" height="560" src="/levin/figurar/andre-felt.svg" alt="Feil på 94 felt utanfor Aspeberget. Den opphavlege bogen slo ei rett line på 41 felt. Bogen frå geometrisk valde treningskantar vann på 12." loading="lazy"/></a>
      <figcaption>I ein etterkontroll valde me kant på same geometriske vis både ved trening og prøving. Då gav bogen frå {same.train_flow.included} skip på {Object.keys(same.train_panel_counts).length} treningsfelt {fmt(same.primary.rms.template)} % feil. Han kom nærare enn lina på {same.primary.positive_panels.chord} av {primary.panels} felt.</figcaption>
    </figure>
    <details className="lv-round-details"><summary>Utval og kontroll av retninga</summary>
      <p>Me heldt dei 95 kjende Aspeberget-skipa utanfor den regionale prøva. Av 746 oppføringar vart dessutan 40 med merknader, 74 nær treningsområdet og 280 med for lågt forhold mellom lengd og breidd tekne ut. Bogen frå dei tolv opphavlege felta var fastlagd før skåringa.</p>
      <p>Me hadde kravd minst 40 skip med kjend retning og minst 75 % rette svar med lik vekt per felt. Me fekk {calibration.flow.included} skip og {Math.round(100*calibration.by_panel_accuracy)} %. Avgrensa til meir enn fem kilometer frå treningsskipa gav bogen {fmt(distant.rms.template)} % feil mot {fmt(distant.rms.chord)} % for lina. Avstanden gjeld stadene i arkivet. Han måler ikkje kor langt ei retting kunne nå.</p>
      <p><a href={repo+'levin_transfer_plan.json'}>Analyseplan</a> · <a href={repo+'levin_transfer.py'}>Utrekning</a> · <a href={repo+'results/levin-transfer.json'}>Retningar og feil per skip</a> · <a href="/levin/maalingar.json">Last ned alle målingane</a></p>
    </details>
  </section>;
}

export function Registratorpar() {
  const [tossene, tanum] = records.sites;
  return <section className="lv-round" id="registratorpar" aria-labelledby="reg-title">
    <h2 id="reg-title">To lag teikna av dei same skipa</h2>
    <p>På Tossene 114:1 fann me att eit skipspar på to ark. Ein ring ved stamnen, ein figur over båten og tre groper kjenneteiknar den same gruppa. Når me legg den eine kjølen vassrett på kvart ark, kan me samanlikne hellinga til den andre.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/registratorpar.svg"><img src="/levin/figurar/registratorpar.svg" alt="Kjølprofilar frå fire ark. På Tossene endrar hellinga forteikn mellom arka. På Tanum er ho nær den same." loading="lazy"/></a>
      <figcaption><strong>Tossene 114:1.</strong> Vinkelen gjekk frå {fmt(tossene.sheets[0].signed_angle_deg)}° i 1969 til +{fmt(tossene.sheets[1].signed_angle_deg)}° i 2002. På <strong>Tanum 450:1</strong> var skilnaden berre {fmt(tanum.change_deg)}° mellom 1971 og 2016.</figcaption>
    </figure>
    <p>Ei stipla skiljeline mellom skipa på det eldste Tossene-arket gjer plasseringa på papiret til ei mogleg forklaring. Å dreie heile arket kan ikkje forklare skilnaden. To medvite valde felt viser kor ulikt utslaget kan vere. Dei gjev oss enno ikkje eit mål på kor vanleg det er.</p>
    <details className="lv-round-details"><summary>Korleis me kontrollerte vinkelen</summary>
      <p>Me las kjølkanten i originalbileta og endra terskelen for blekk, tetting av små hol og lengda på stykket som vart målt. Vinkelen på Tossene skifta forteikn i alle 27 oppsetta. Registrator, år og arkunderlag skiftar saman. Me veit heller ikkje om det seinare laget såg det fyrste arket.</p>
      <p><a href={repo+'results/levin-registratorpar.json'}>Ark, koordinatar og vinkelmål</a> · <a href={repo+'levin_registratorpar.py'}>Utrekning</a></p>
    </details>
  </section>;
}
