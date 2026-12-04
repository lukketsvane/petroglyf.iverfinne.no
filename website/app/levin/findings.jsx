import geometry from '../../../database/research/results/levin-kalnes.json';
import study from '../../../database/research/results/levin-panel-memory.json';
import RevisionResults from './revision-results';

const f = study.crew_forecast;
const pairs = study.overlaps;
const revisions = study.revisions;
const num = (v, places=1) => v.toFixed(places).replace('-', '−').replace('.', ',');
const signed = (v, places) => (v > 0 ? '+' : '') + num(v, places);
const repo = 'https://github.com/lukketsvane/petroglyf.iverfinne.no/blob/main/database/research/';

function RailFigure() {
  const x = value => 120 + (value + 10) * 14;
  return <figure className="lv-figure">
    <svg viewBox="0 0 510 157" role="img" aria-labelledby="rail-chart-title rail-chart-desc">
      <title id="rail-chart-title">Treff på Kalnes, figur for figur</title>
      <desc id="rail-chart-desc">Ein prikk per mannskapsfigur og avteikning. Positiv verdi tyder at relinga ligg nærast. Medianen skiftar forteikn mellom avteikningane.</desc>
      {[-10,-5,0,5,10,15].map(v => <g key={v}>
        <line x1={x(v)} x2={x(v)} y1="14" y2="112" className={v === 0 ? 'lv-zero' : 'lv-guide'}/>
        <text x={x(v)} y="138" textAnchor="middle">{signed(v,0)}</text>
      </g>)}
      {geometry.traces.map((t,i) => <g key={t.id}>
        <text x="0" y={45+i*53}>{i ? 'B' : 'A'}</text>
        <line x1={x(-10)} x2={x(15)} y1={40+i*53} y2={40+i*53} className="lv-guide"/>
        {t.primary.points.map(p => <circle key={p.figure} cx={x(p.chordError-p.railError)} cy={40+i*53+(p.figure-3)*3.5} r="4.5" className="lv-mark"><title>{'Figur '+p.figure+' · '+signed(p.chordError-p.railError,2)+' px'}</title></circle>)}
      </g>)}
    </svg>
    <figcaption><strong>Fem figurar, to avteikningar av same båt.</strong> Kvar prikk er skilnaden i loddrett avstand, i biletpunkt. Til venstre ligg den rette lina nærast foten. Til høgre ligg relinga nærast.</figcaption>
  </figure>;
}

function ForecastFigure() {
  const x = v => 160 + (v + .03) * 4200;
  const rows = [['Kvart felt',f.gain,f.panel_interval],['Kvar båt',f.boat_gain,f.boat_interval]];
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 158" role="img" aria-labelledby="forecast-title forecast-desc">
      <title id="forecast-title">Kor mykje hjelpte den lokale historia?</title>
      <desc id="forecast-desc">{rows.map(([name,g,ci]) => name+' '+signed(g,4)+', intervall '+signed(ci[0],4)+' til '+signed(ci[1],4)).join('. ')}</desc>
      {[-.02,0,.02,.04].map(v => <g key={v}><line x1={x(v)} x2={x(v)} y1="12" y2="114" className={v===0?'lv-zero':'lv-guide'}/><text x={x(v)} y="140" textAnchor="middle">{signed(v,2)}</text></g>)}
      {rows.map(([name,g,ci],i) => <g key={name}>
        <text x="0" y={46+i*49}>{name}</text>
        <line x1={x(ci[0])} x2={x(ci[1])} y1={40+i*49} y2={40+i*49} className="lv-range"/>
        <circle cx={x(g)} cy={40+i*49} r="6" className="lv-mark"/>
      </g>)}
    </svg>
    <figcaption><strong>Gevinst i Brier-skår.</strong> Til høgre for null blir føreseiinga betre når eldre båtar på feltet tel med. Strekane viser 95 % intervall ved omtrekking av heile felt.</figcaption>
  </figure>;
}

function OverlapFigure() {
  const result=pairs.panel_degree, bars=Object.entries(result.histogram);
  const lo=Number(bars[0][0]), hi=Number(bars.at(-1)[0]), step=420/(hi-lo+1);
  const x=k=>46+(k-lo+.5)*step, max=Math.max(...Object.values(result.histogram));
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 186" role="img" aria-labelledby="overlap-title overlap-desc">
      <title id="overlap-title">Menneske over båt ved omstokking</title>
      <desc id="overlap-desc">13 observerte overhoggingar. Dei midtre 95 prosentane av omstokkingane gav 8 til 16.</desc>
      {bars.map(([key,count]) => <rect key={key} x={x(+key)-step*.39} y={140-count/max*90} width={step*.78} height={count/max*90} fill={+key===result.observed?'var(--accent)':'var(--rule)'}/>)}
      <text x={x(result.observed)} y="24" textAnchor="middle">Observert · {result.observed}</text>
      <line x1={x(result.observed)} x2={x(result.observed)} y1="31" y2="46" className="lv-zero"/>
      {bars.filter(([key])=>+key%2===0).map(([key])=><text key={key} x={x(+key)} y="165" textAnchor="middle">{key}</text>)}
    </svg>
    <figcaption><strong>9 999 omstokkingar på dei same felta.</strong> Høgda viser kor ofte kvart tal på overhoggingar oppstod i kontrollen. Den lyse søyla viser talet i materialet.</figcaption>
  </figure>;
}

function HorizonFigure() {
  const h=f.horizons;
  return <figure className="lv-figure">
    <table className="lv-matrix"><caption>Gevinst frå eldre båtar</caption>
      <thead><tr><th scope="col">Kvar?</th><th scope="col">Éin fase før</th><th scope="col">To fasar før</th></tr></thead>
      <tbody>{[['same','Same felt'],['near','Nabofelt ≤ 2 km']].map(([key,label])=><tr key={key}><th scope="row">{label}</th>
        {h.cells.filter(c=>c.place===key).map(c=><td key={c.lag}>{signed(c.gain,3)}<small>{num(c.interval[0],3)} til {num(c.interval[1],3)}</small></td>)}
      </tr>)}</tbody>
    </table>
    <figcaption><strong>Same {h.ships} båtar på {h.panels} felt i alle fire rutene.</strong> Småtala er 95 % intervall ved omtrekking av felt. Fasane gir relativ rekkjefølgje og kan ha ulik lengd.</figcaption>
  </figure>;
}

export default function Findings() {
  return <div className="lv-findings" id="feltmaalingar">
    <header><h2>Hoggfølgje og omarbeiding</h2>
      <p className="lv-lead">Eit hogg kan vise at nokon kom attende. Om det eldre hogget styrte det neste, er eit anna spørsmål.</p></header>
    <RevisionResults/>
    <section className="lv-study"><div className="lv-copy">
      <h3>Nærleik på Kalnes</h3>
      <p>På avteikning A ligg den rette lina nærast med ein medianfordel på {num(-geometry.traces[0].primary.pairedGain,2)} biletpunkt. På B har relinga ein fordel på {num(geometry.traces[1].primary.pairedGain,2)}. Begge utslaga er mindre enn eitt biletpunkt, og strekane er mykje breiare.</p>
      <details><summary>Korleis me målte</summary><p>Me brukte det lågaste partiet av kvar figur som fotmerke og målte loddrett til midten av relinga og til ei rett line gjennom to punkt mellom stamnane. Me trekte frå avstandane for kvar figur før me tok medianen.</p><p>Tre vindauge, tre tersklar for synleg strek, tre djupner for fotmerket og to kantval gav 54 oppsett per avteikning. Alle gav same forteikn innanfor kvar avteikning. Dei to byggjer på same kjelde.</p></details>
    </div><RailFigure/></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>Følgjer mannskapet eit lokalt mønster?</h3>
      <p>Av {f.ships} båtar i Bohuslän kunne me prøve {f.observations} frå {f.tested_panels} felt med eldre båtar. Me føresåg om kvar båt hadde mannskap ut frå skrogtype og fase på andre felt. Så fekk modellen vite kva som var vanleg tidlegare på det aktuelle feltet.</p>
      <p>Lokal historie gjorde føreseiinga litt dårlegare når kvart felt talde likt, og litt betre når kvar båt talde likt. Begge intervalla kryssar null.</p>
      <details><summary>Kontroll og uvisse</summary><p>Me heldt heile prøvefeltet utanfor regionsmodellen. Berre båtar frå lågare fasar på prøvefeltet fekk justere føreseiinga. Med lik vekt per felt gav regionsmodellen {num(f.reference,4)} i gjennomsnittleg kvadratfeil og modellen med lokal historie {num(f.memory,4)}.</p><p>Feltgevinsten var {signed(f.gain,4)}. Med lik vekt per båt var han {signed(f.boat_gain,4)}. Feltgevinsten heldt same forteikn då me heldt heile soknet utanfor og då me varierte vekta på lokal historie. Ved omtrekking heldt me føreseiingane faste. Intervalla fangar ikkje opp feil i fasedateringa eller avhengnad mellom nabofelt.</p></details>
    </div><ForecastFigure/></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>Kor langt rekk eit spor?</h3>
      <p>Me prøvde to avstandar og to tidsdjupner. Berre båtar med samanlikningsgrunnlag i alle fire rutene fekk telje. Ingen av dei fire gjennomsnitta viste betre føreseiing enn regionsmodellen åleine.</p>
      <details><summary>Rom og tid i modellen</summary><p>Me målte avstand mellom felt i meter. Regionsmodellen såg berre felt utanfor den lokale krinsen på to kilometer. Kvar naboflate talde likt innanfor kvar fase. Alle fire modellane brukte halvparten av det lokale avviket som justering.</p><p>Dette er ei utforskande prøve av kor langt informasjon om mannskap rekk. Evna til å halde fast ved eit mål krev ei eiga prøve.</p></details>
    </div><HorizonFigure/></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>Då nokon hogg vidare</h3>
      <p>På fire felt på Aspeberget er {revisions.links.length} omarbeidingar kopla til ein tidlegare båtversjon. {revisions.later_phase} kryssar ei fasegrense. Den lengste kjeda gjeld éin båt på {revisions.longest.panel}, med tre versjonar.</p>
      <p>I alle {revisions.larger} para er den rekonstruerte flata større etter omarbeidinga. Medianauken er {num(revisions.median_area_gain*100)} %. Storleiken kan følgje av måten seinare tillegg er teikna inn på. Han seier lite om kva hoggarane ønskte å oppnå.</p>
      <details><summary>Kva tel som ei omarbeiding?</summary><p>Av {revisions.ship_records} båtpostar tok me med dei som var merkte med ei omarbeiding og ein ID for den førre versjonen på same felt. Dei {revisions.links.length} koplingane dannar {revisions.chains} kjeder. Usikre tilfelle er utelatne. Dateringane gjeld fasane i rekonstruksjonen.</p></details>
    </div><figure className="lv-figure">
      <table className="lv-matrix"><caption>{revisions.longest.panel} · éin båt gjennom tre fasar</caption>
        <thead><tr><th scope="col">Fase</th><th scope="col">År f.Kr.</th><th scope="col">Rista flate</th></tr></thead>
        <tbody>{revisions.longest.stages.map(s=><tr key={s.id}><th scope="row">{s.phase}</th><td>{s.older_bce} til {s.younger_bce}</td><td>{num(s.area,3)} m²</td></tr>)}</tbody>
      </table><figcaption><strong>Areal slik det står i kjeldetabellen.</strong> Dei horisontale omrissa er målte separat. Fasane ordnar hendingane og gir romslege tidsintervall.</figcaption>
    </figure></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>Kven hogg over båten?</h3>
      <p>På Aspeberget har {pairs.records} registrerte overhoggingar ei retning. I {pairs.upper_human} ligg ein menneskefigur øvst. {pairs.panel_degree.observed} av desse kryssar ein båt. Kontrollen venta {num(pairs.panel_degree.expected,1)}.</p>
      <p>Desse kryssingane fortel kva spor som ligg over eit anna. Ein menneskefigur som kryssar ein båt, kan òg høyre til ei anna scene.</p>
      <details><summary>Kva omstokkinga bevarer</summary><p>Me lét kvar overliggjande figur behalde alle kryssingane sine. Berre motivnamna vart stokka, innanfor same felt og mellom figurar med like mange kryssingar. Dei midtre 95 % gav {pairs.panel_degree.null_interval.join(' til ')} menneske-over-båt. Då me òg heldt fasen fast, vart intervallet {pairs.panel_degree_phase.null_interval.join(' til ')}.</p><p>Dei 13 kryssingane kjem frå {pairs.human_ship_objects} ulike menneskefigurar på {pairs.human_ship_panels} felt. Utvalet omfattar berre spor som alt kryssar kvarandre.</p></details>
    </div><OverlapFigure/></section>
    <section className="lv-followup">
      <h3>Kva ville telje som målretta handling?</h3>
      <p>På Tanum 18:1 kan eldre mannskapsstrekar ha blitt bygde om til nye figurar. På Kalleby, Tanum 247:1, viser fotogrammetri at figurar overlappar. Begge gir konkrete stader å undersøkje kva handa gjorde då eit spor alt var der.</p>
      <details><summary>Frå minne til mål</summary>
        <p>Hos Levin og Resnik er eit kjenneteikn på målretta handling at same mål kan nåast på fleire måtar. I bergkunsten kan eit mogleg mål vere å halde kropp og båt saman sjølv når eit eldre spor kjem i vegen. Ei korrigering rundt ei slik hindring seier meir enn rein gjentaking.</p>
        <p>Malafouris spør korleis eit merke sjølv kan endre kva handa gjer vidare. Her kan ei eldre reling gje den neste ristaren noko å følgje. Om skipet held på eit setpunkt gjennom slike handlingar, står ope.</p>
        <p><a href="https://doi.org/10.1007/s13752-025-00524-5">Målretta handling</a> · <a href="https://doi.org/10.1007/s10816-020-09504-4">Å setje merke</a></p>
      </details>
      <details><summary>Ei prøve som kan svekkje hypotesen</summary>
        <p>Før måling på nye felt skal to lesarar vurdere hoggfølgja uavhengig i overflatemodellar. Dei merkar tvilstilfelle som uvisse. Éin les av relinga med mannskapet skjult. Ein annan plasserer føtene med relinga skjult.</p>
        <p>Den avgjerande føreseiinga gjeld ein uventa knekk. Dersom seinare føter følgjer nett den lokale knekken, bør den eldre relinga slå både ei rett line og ein typisk båt frå same fase. Fordelen må halde på nye felt og overstige skilnaden mellom avlesingane. Ein felles båttradisjon eller éi samla teiknehandling kan elles gje det same mønsteret.</p>
        <p><a href="https://doi.org/10.2307/jj.49551374">Tanum 18:1, figur 4.3</a> · <a href="https://doi.org/10.7146/dja.v11i1.131913">Kalleby, figurar 6 til 7</a></p>
      </details>
      <details><summary>Data og etterprøving</summary>
        <p>Båttabellen omfattar {f.ships} ulike ID-ar frå {f.panels} felt. Me las fase, skrogtype og mannskap frå den versjonsfesta tabellen. Overhoggingane kjem frå ein eigen tabell i same utgjeving. Analysane er utforskande.</p>
        <p><a href="/levin/maalingar.json">Alle målingane (JSON)</a> · <a href="https://doi.org/10.5281/zenodo.22644490">Datasett v1.0.0</a> · <a href={repo+'levin_revision_geometry.py'}>Omarbeiding og fotspor</a> · <a href={repo+'levin_panel_memory.py'}>Feltanalyse</a> · <a href={repo+'levin-kalnes.mjs'}>Kalnes-måling</a></p>
      </details>
    </section>
  </div>;
}
