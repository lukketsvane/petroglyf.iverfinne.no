import pilot from '../../../database/research/results/levin-engelstrup.json';
import Arklesar from './arklesar';

const figures = {
  29: ['29-same-teikning-to-gonger.png', 937, 'Same teikning to gonger', '335 arkpar viser same teikning. Me tok ut 280 av 3 849 ark. Rom, middel og økonomi heldt.'],
  30: ['30-binding-utan-registrator.png', 1050, 'Kva held skipa parallelle?', 'Parallellitet ved lik lengd i høve til breidd: 0,64 for to skip og 0,54 for eit skip og eit anna avlangt merke. Berg og ståstad er framleis moglege forklaringar.'],
  31: ['31-rekkjevidd-paa-flata.png', 867, 'Kor langt rekk innrettinga?', 'For skip i kalkering er stigningstalet −0,018 per dobling av avstanden. Intervallet frå −0,057 til 0,017 rommar både fall og auke.'],
  32: ['32-retninga-er-fri.png', 1050, 'Kva veg vender den tunge enden?', 'Av 1 648 skip har 50,4 % tung ende til høgre. På same ark vender 51,1 % av para likt. Omstokking gav 49,9 %.'],
  33: ['33-kjegla-til-skipsforma.png', 900, 'Kjegla til skipsforma etter to rundar', 'Proporsjonen held seg når skipet veks. Naboar på same flate liknar berre svakt. Me har enno ikkje målt kor langt ei retting av forma rekk.'],
};

export function ReportFigure({number}) {
  const [file, height, title, caption] = figures[number];
  const url = '/levin/figurar/' + file;
  return <figure className="lv-figure lv-original">
    <a href={url} aria-label={'Opne figur ' + number + ' i full storleik: ' + title}>
      <img src={url} width="1200" height={height} loading={number === 33 ? 'eager' : 'lazy'} alt={title}/>
    </a>
    <figcaption><strong>Figur {number}.</strong> {caption}</figcaption>
  </figure>;
}

export function ReportNotes() {
  return <aside className="lv-round" aria-label="Rapport og figurar">
    <p><a href="/levin/helleristingar-som-sinn.pdf">Les manuskriptet frå 2. desember 2026 (PDF, 11 sider)</a></p>
    <p>Manuskriptet tolkar den stabile proporsjonen som eit teikn på regulering. Ei faktisk retting etter ei forstyrring er framleis ei uprøvd føreseiing. Dei to registreringane av analysekrava vart ifølgje manuskriptet skrivne av same forfattar på analysedagen. Resultatfilene og registreringane er omtalte, men følgjer ikkje med PDF-en.</p>
    <details className="lv-round-details"><summary>Figur 33 og kontrollane frå runde 2</summary>
      <ReportFigure number={33}/>
      <p>I fyrste runde vart figurane stokka mellom ark. Den kontrollen fanga opp korleis arket låg. Frottasje og 3D gav dessutan opptil 24 teksturflak per ark. I kontrollen med reine figurar kravde me høgst fire bitar og minst 85 % av blekket i den største.</p>
      <div className="lv-plates">{[29, 30, 31, 32].map(n => <ReportFigure key={n} number={n}/>)}</div>
    </details>
    <a href="/levin/RAPPORT.md">Les rapporten frå begge rundane</a>
  </aside>;
}

const number = value => value.toFixed(2).replace('.', ',');
const points = rows => rows.map(([x,y]) => x + ',' + y).join(' ');

export function Engelstrup() {
  const limits = pilot.rms_pct_by_omitted_landmark;
  const primary = pilot.chord_control.fits.find(row => row.omitted_landmark === pilot.check_landmark);
  return <section className="lv-round lv-pilot" id="engelstrup" aria-labelledby="pilot-title">
    <h2 id="pilot-title">Same båt i to medium</h2>
    <p>Det automatiske søket fann ingen sikre treff i 522 arkpar. På originalarka frå Engelstrup kunne me kjenne att den øvste båten ved hjelp av to runde merke over skroget og ein ring under det.</p>
    <Arklesar/>
    <details className="lv-round-details"><summary>Sjå dei tre merka og dei to avlesne kjøllinene</summary>
    <figure className="lv-figure lv-overlay">
      <svg viewBox="0 0 690 405" role="img" aria-labelledby="overlay-title overlay-desc">
        <title id="overlay-title">To avlesingar av skroget på Engelstrup</title>
        <desc id="overlay-desc">Øvst ser me tre merke kring skroget og eit fjerde merke som vart halde utanfor. Under ligg midtlinene oppå kvarandre. Kvit heil line viser grafikk. Grå stipla line viser frottasje. Loddrette strekar avgrensar den midtre halvdelen der avviket er målt.</desc>
        <rect width="690" height="405" fill="#000"/>
        <g fontFamily="system-ui, sans-serif" fontSize="16" fill="#eee">
          <text x="20" y="30">Merka kring den øvste båten</text>
          <g transform="translate(-20 16) scale(.33)">
            <polyline points={points(pilot.graphic)} fill="none" stroke="white" strokeWidth="6"/>
            {pilot.landmarks.map(([name, [x,y]], i) => <circle key={name} cx={x} cy={y} r="13" fill={i === pilot.check_landmark ? '#000' : '#aaa'} stroke={i === pilot.check_landmark ? 'white' : '#aaa'} strokeWidth="4"/>)}
          </g>
          <circle cx="331" cy="89" r="4.5" fill="#aaa"/><text x="345" y="95">Tre merke la arka på plass</text>
          <circle cx="331" cy="123" r="4.5" fill="none" stroke="white"/><text x="345" y="129">Eitt merke vart halde utanfor</text>
          <path d="M20 211H670" stroke="#555"/>
          <path d="M20 237h27" stroke="white" strokeWidth="3"/><text x="55" y="242">Grafikk</text>
          <path d="M151 237h27" stroke="#aaa" strokeDasharray="6 3" strokeWidth="3"/><text x="185" y="242">Frottasje</text>
          <g transform="translate(-230 -48)">
            {[413,739].map(x => <path key={x} d={`M${x} 356v79`} stroke="#888" strokeDasharray="2 4"/>)}
            <polyline points={points(pilot.graphic)} fill="none" stroke="white" strokeWidth="3" strokeLinejoin="round"/>
            <polyline points={points(pilot.aligned)} fill="none" stroke="#aaa" strokeWidth="3" strokeDasharray="7 3" strokeLinejoin="round"/>
          </g>
          <text x="346" y="395" textAnchor="middle">Målt på midtre halvdel</text>
        </g>
      </svg>
      <figcaption><strong>Engelstrup, Sjælland.</strong> Me teikna midtlina i skroget på kvart ark for seg. Avviket på midtpartiet var {number(pilot.hull_rms_pct)} % av det vassrette spennet mellom kjølendane. Båten var halden utanfor tilpassinga.</figcaption>
    </figure>
    </details>
    <p>Me la arka på plass med tre merke utanfor båten. På midtre halvdel av kjølen var avviket mellom dei to midtlinene {number(pilot.hull_rms_pct)} % av det vassrette spennet mellom kjølendane.</p>
    <p>Eit fjerde merke, hovudet på figuren til venstre for ringen, bomma med {number(pilot.check_landmark_error_pct)} % etter tilpassinga. Begge arka står på same registrator i 2002. Eitt slikt par kan vise korleis eitt skrog er attgjeve i to medium. Det kan enno ikkje gje oss variasjonen mellom registratorar.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/engelstrup-rett-line.svg"><img src="/levin/figurar/engelstrup-rett-line.svg" width="720" height="300" loading="lazy" alt="Fordelen ved å følgje kjølen skiftar frå minus 0,11 til pluss 0,27 prosentpoeng når me byter kontrollmerke."/></a>
      <figcaption>Ei rett line mellom dei same to grensepunkta i frottasjen gav {number(primary.chord_rms_pct)} % skrogavvik mot {number(primary.trace_rms_pct)} % for den avteikna kjølen. Med eitt av dei fire vala av kontrollmerke kom den rette lina nærare. Den fine krumminga er difor meir uviss enn plasseringa av skroget.</figcaption>
    </figure>
    <details className="lv-round-details"><summary>Slik målte me avviket</summary>
      <p>Éin lesar valde paret etter visuell kontroll og las begge arka. Tre merke utanfor båten gav flytting, dreiing og éin sams målestokk. Me målte den loddrette skilnaden ved 101 jamt fordelte snitt gjennom midtpartiet og tok kvadratrota av gjennomsnittet av dei kvadrerte skilnadene. Eininga er prosent av vassrett spenn mellom kjølendane i grafikken.</p>
      <p>Då me bytte på kva for eitt av dei fire merka me heldt utanfor, låg skrogavviket mellom {number(Math.min(...limits))} og {number(Math.max(...limits))} %. Dette er ei utforskande måling av eitt arkpar, gjord etter runde 2.</p>
      <p>Samanlikninga med ei rett line vart lagd til etter at me såg kor nær dei to skroga låg. Dei 101 snitta er avlesingar av éin båt. Dei fire tilpassingane bruker dei same arka.</p>
      <a href="/levin/maalingar.json">Hent punkt og utrekning for Engelstrup (JSON)</a>
    </details>
  </section>;
}
