import gap from '../../research/results/levin-gap.json';
import records from '../../research/results/levin-registratorpar.json';

const repo = 'https://github.com/lukketsvane/petroglyf.iverfinne.no/blob/main/research/';
const fmt = n => n.toFixed(2).replace('.', ',').replace('-', '−');

export function Skipskant() {
  const {panel_weighted_errors: error, gains, flow, n_panels: panels} = gap;
  return <section className="lv-round" id="skipskant" aria-labelledby="kant-title">
    <h2 id="kant-title">Kan me teikne den løynde skipskanten?</h2>
    <p>Me skjulte midtpartiet av {flow.included} skipsomriss på Aspeberget. For kvart av dei {panels} felta fekk modellen lære bogen frå dei andre {panels-1}. Så fekk han sjå kvar det manglande stykket byrja og slutta.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/loynd-skipskant.svg"><img src="/levin/figurar/loynd-skipskant.svg" alt="Eit halde-utanfor skipsomriss og gevinsten over ei rett line på kvart av dei tolv felta." loading="lazy"/></a>
      <figcaption>Med lik vekt på kvart felt var feilen <strong>{fmt(error.template)} %</strong> av det vassrette spennet med den lærte bogen. Ei rett line gav {fmt(error.chord)} % og ei kurve som følgde hellinga ved endane gav {fmt(error.smooth)} %.</figcaption>
    </figure>
    <p>Bogen slo den rette lina på {gains.chord.positive_panels} av {panels} felt. Me kan altså hente att noko av omrisset frå andre skip i det same kartverket. Om ein ristar ville ha retta ein skadd båt mot denne forma, krev ei eiga prøve.</p>
    <details className="lv-round-details"><summary>Utval, kontrollar og etterprøving</summary>
      <p>Av {flow.ships} skipsomriss tok me ut {flow.partial_or_other_depiction} som ikkje var registrerte som fullstendige og {flow.known_or_possible_update} med kjend eller mogleg omarbeiding. Kanten er den ytste delen av omrisset mot den katalogførte sjåaren. Retninga og spennet til heile omrisset var kjende på førehand.</p>
      <p>Me målte høgdefeilen i 19 skjulte snitt, tok kvadratrota av den gjennomsnittlege kvadratfeilen per skip og gav kvart felt lik vekt. Fem felt har berre eitt skip kvar. Dei tre modellane fekk same grensepunkt. Kurvekontrollen fekk òg hellinga like utanfor dei. Analyseplanen vart skriven lokalt før skåringa på eit arkiv me kjende frå før.</p>
      <p><a href={repo+'levin_gap_plan.json'}>Analyseplan</a> · <a href={repo+'levin_gap.py'}>Utrekning</a> · <a href={repo+'results/levin-gap.json'}>Resultat per skip</a> · <a href="https://doi.org/10.5281/zenodo.22644490">Kartdata</a></p>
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
