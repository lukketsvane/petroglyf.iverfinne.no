import pilot from '../../research/results/levin-engelstrup.json';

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

const tests = [
  ['Rom', 'Bestått', 'I formrommet er avstanden til femte nabo 0,876 av nullverdien når naboane må kome frå andre lokalitetar.'],
  ['Setpunkt på flata', 'Ikkje stadfest', 'Nærleik og formlikskap heng svakt saman. Frottasje og 3D gav ρ = 0,034 på 89 ark (p = 0,052). Kalkering gav 0,063.'],
  ['Middel', 'Bestått', 'Etter at duplikata var tekne ut, var stigningstalet 0,080 for proporsjon og 0,186 for strekbreidd.'],
  ['Reparasjon', 'Ope', 'Modellen finst. Me manglar kopikjeder der eit menneske eller ein KI får ei forstyrra form og kan rette henne.'],
  ['Økonomi', 'Bestått', 'På tilbakehaldne lokalitetar var fordelen i overlapp 0,212 mot same blekk stokka.'],
  ['Binding', 'Felles ramme', 'Skip ligg parallelt. Andre avlange merke følgjer mykje av same aksen. Me fann ingen sams retning for den tunge enden.'],
  ['Opphav', 'Ope', 'Ei prøve av uavhengig opphav krev samanliknbare spor utanfor Norden.'],
];

export function RoundTwo() {
  return <section className="lv-round" id="resultat" aria-labelledby="runde-to">
    <h2 id="runde-to">Sju prøver av skipsforma</h2>
    <p>Ein kognitiv lyskjegle når så langt i rom og tid som ei form kan få eit avvik retta. Me kjenner utbreiinga til skipet. Rekkjevidda til ei retting står open.</p>
    <table className="lv-tests">
      <thead><tr><th scope="col">Prøve</th><th scope="col">Stode etter runde 2</th></tr></thead>
      <tbody>{tests.map(([name, status, result], i) => <tr key={name}>
        <th scope="row">{i+1}. {name}</th><td><strong>{status}.</strong> {result}</td>
      </tr>)}</tbody>
    </table>
    <p>Fotavtrykket omfattar 17 einingar ved 100 km, 59 ved 10 km, 264 ved 1 km og 654 ved 0,1 km. Me held tid utanfor fordi 54,5 % av spora deler éin dateringsmal.</p>
    <details className="lv-round-details"><summary>Figur 29 til 32 og rettingane til fyrste runde</summary>
      <p>I fyrste runde vart figurane stokka mellom ark. Den kontrollen fanga opp korleis arket låg. Frottasje og 3D gav dessutan opptil 24 teksturflak per ark. I kontrollen med reine figurar kravde me høgst fire bitar og minst 85 % av blekket i den største.</p>
      <div className="lv-plates">{[29, 30, 31, 32].map(n => <ReportFigure key={n} number={n}/>)}</div>
    </details>
    <a href="/levin/RAPPORT.md">Les rapporten frå begge rundane</a>
  </section>;
}

const number = value => value.toFixed(2).replace('.', ',');
const points = rows => rows.map(([x,y]) => x + ',' + y).join(' ');

export function Engelstrup() {
  const limits = pilot.rms_pct_by_omitted_landmark;
  return <section className="lv-round lv-pilot" id="engelstrup" aria-labelledby="pilot-title">
    <h2 id="pilot-title">Same båt i to medium</h2>
    <p>Det automatiske søket fann ingen sikre treff i 522 arkpar. På originalarka frå Engelstrup kunne me kjenne att den øvste båten ved hjelp av to runde merke over skroget og ein ring under det.</p>
    <figure className="lv-figure lv-overlay">
      <svg viewBox="0 0 690 405" role="img" aria-labelledby="overlay-title overlay-desc">
        <title id="overlay-title">To avlesingar av skroget på Engelstrup</title>
        <desc id="overlay-desc">Øvst ser me tre merke kring skroget og eit fjerde merke som vart halde utanfor. Under ligg midtlinene oppå kvarandre. Kvit heil line viser grafikk. Turkis stipla line viser frottasje. Loddrette strekar avgrensar den midtre halvdelen der avviket er målt.</desc>
        <rect width="690" height="405" fill="#000"/>
        <g fontFamily="system-ui, sans-serif" fontSize="16" fill="#e8eee9">
          <text x="20" y="30">Merka kring den øvste båten</text>
          <g transform="translate(-20 16) scale(.33)">
            <polyline points={points(pilot.graphic)} fill="none" stroke="white" strokeWidth="6"/>
            {pilot.landmarks.map(([name, [x,y]], i) => <circle key={name} cx={x} cy={y} r="13" fill={i === pilot.check_landmark ? '#000' : '#65d9cf'} stroke={i === pilot.check_landmark ? 'white' : '#65d9cf'} strokeWidth="4"/>)}
          </g>
          <circle cx="331" cy="89" r="4.5" fill="#65d9cf"/><text x="345" y="95">Tre merke la arka på plass</text>
          <circle cx="331" cy="123" r="4.5" fill="none" stroke="white"/><text x="345" y="129">Eitt merke vart halde utanfor</text>
          <path d="M20 211H670" stroke="#4a514f"/>
          <path d="M20 237h27" stroke="white" strokeWidth="3"/><text x="55" y="242">Grafikk</text>
          <path d="M151 237h27" stroke="#65d9cf" strokeDasharray="6 3" strokeWidth="3"/><text x="185" y="242">Frottasje</text>
          <g transform="translate(-230 -48)">
            {[413,739].map(x => <path key={x} d={`M${x} 356v79`} stroke="#84918d" strokeDasharray="2 4"/>)}
            <polyline points={points(pilot.graphic)} fill="none" stroke="white" strokeWidth="3" strokeLinejoin="round"/>
            <polyline points={points(pilot.aligned)} fill="none" stroke="#65d9cf" strokeWidth="3" strokeDasharray="7 3" strokeLinejoin="round"/>
          </g>
          <text x="346" y="395" textAnchor="middle">Målt på midtre halvdel</text>
        </g>
      </svg>
      <figcaption><strong>Engelstrup, Sjælland.</strong> Me teikna midtlina i skroget på kvart ark for seg. Avviket på midtpartiet var {number(pilot.hull_rms_pct)} % av det vassrette spennet mellom kjølendane. Båten var halden utanfor tilpassinga.</figcaption>
    </figure>
    <p>Eit fjerde merke, hovudet på figuren til venstre for ringen, bomma med {number(pilot.check_landmark_error_pct)} % etter tilpassinga. Begge arka står på same registrator i 2002. Eitt slikt par kan vise korleis eitt skrog er attgjeve i to medium. Det kan enno ikkje gje oss variasjonen mellom registratorar.</p>
    <details className="lv-round-details"><summary>Slik målte me avviket</summary>
      <p>Éin lesar valde paret etter visuell kontroll og las begge arka. Tre merke utanfor båten gav flytting, dreiing og éin sams målestokk. Me målte den loddrette skilnaden ved 101 jamt fordelte snitt gjennom midtpartiet og tok kvadratrota av gjennomsnittet av dei kvadrerte skilnadene. Eininga er prosent av vassrett spenn mellom kjølendane i grafikken.</p>
      <p>Då me bytte på kva for eitt av dei fire merka me heldt utanfor, låg skrogavviket mellom {number(Math.min(...limits))} og {number(Math.max(...limits))} %. Dette er ei utforskande måling av eitt arkpar, gjord etter runde 2.</p>
      <a href="/levin/maalingar.json">Hent punkt og utrekning for Engelstrup (JSON)</a>
    </details>
  </section>;
}
