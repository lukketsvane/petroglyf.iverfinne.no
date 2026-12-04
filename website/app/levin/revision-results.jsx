import data from '../../../database/research/results/levin-revision-geometry.json';

const fmt = (v, digits=1) => v.toFixed(digits).replace('.', ',').replace('-', '−');
const signed = v => (v > 0 ? '+' : '') + fmt(v);
const pct = v => fmt(v*100);
const contacts = data.human_boat_contacts;
const bandHit = (bands, i) => bands[i]?.central_basal_mm2 >= 1;
const candidates = contacts.filter(c => bandHit(c.bands,1));
const complete = contacts.filter(c => c.depiction === 'Complete');
const panels = Object.keys(data.primary.panels);
const drawing = data.drawing_controls;
const sensitivity = data.sensitivity.map(s=>s.mean_difference);
const signs = data.pairs.filter(p=>p.settings.some(s=>s.mm === 2 && s.cutoff === .20 && s.difference > 0)).length;

function EndChart() {
  const x = value => 142 + (value+.10)*430;
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 246" role="img" aria-labelledby="end-title end-desc">
      <title id="end-title">Tillegg ved endane av båten</title>
      <desc id="end-desc">Skilnad i prosentpoeng mellom registrerte tillegg og to modellar med same areal som den seinare båten. {panels.map(p=>p+' ved jamn utviding '+signed(drawing.widened.panels[p]*100)+', ved skalering '+signed(drawing.scaled.panels[p]*100)).join('. ')}.</desc>
      {[0,.2,.4,.6].map(t=><g key={t}><line x1={x(t)} x2={x(t)} y1="35" y2="188" className={t===0?'lv-zero':'lv-guide'}/><text x={x(t)} y="212" textAnchor="middle">{t===0?'0':'+'+Math.round(t*100)}</text></g>)}
      {panels.map((p,i)=>{
        const y=57+i*37, a=x(drawing.widened.panels[p]), b=x(drawing.scaled.panels[p]);
        return <g key={p}><text x="4" y={y+5}>{p}</text><line x1={a} x2={b} y1={y} y2={y} className="lv-guide"/>
          <circle cx={a} cy={y} r="6" className="lv-mark"/><circle cx={b} cy={y} r="5" className="lv-hollow"/></g>;
      })}
      <circle cx="12" cy="13" r="5" className="lv-mark"/><text x="23" y="18">Breiare strek</text>
      <circle cx="178" cy="13" r="5" className="lv-hollow"/><text x="189" y="18">Større båt</text>
      <text x="318" y="238" textAnchor="middle">Skilnad i prosentpoeng</text>
    </svg>
    <figcaption><strong>To måtar ein båt kan bli større på.</strong> Til høgre for null ligg meir av det registrerte tillegget ved endane enn modellen føreseier. Begge modellane får same sluttareal som den seinare versjonen.</figcaption>
  </figure>;
}

function ContactChart() {
  const x=v=>126+v*365;
  const groups=[['Heile',complete],['Delvise',contacts.filter(c=>c.depiction!=='Complete')]];
  let row=0;
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 244" role="img" aria-labelledby="cross-title cross-desc">
      <title id="cross-title">Kvar på kroppen kryssar båten?</title>
      <desc id="cross-desc">Kvar strek går frå øvste til nedste kryssingspunkt, målt langs den registrerte orienteringa til menneskefiguren. Fire delvise figurar og ingen heile når inn i den nedste femdelen.</desc>
      <rect x={x(.8)} y="34" width={x(1)-x(.8)} height="175" className="lv-band"/>
      {[0,.5,.8,1].map(t=><line key={t} x1={x(t)} x2={x(t)} y1="34" y2="209" className={t===.8?'lv-zero':'lv-guide'}/>)}
      <text x={x(.9)} y="24" textAnchor="middle">Nedste ⅕</text>
      {groups.map(([label,records],i)=>{
        const y0=44+row*12+i*11;
        return <g key={label}><text x="4" y={y0+10}>{label} ({records.length})</text>
          {[...records].sort((a,b)=>a.deepest-b.deepest).map(c=>{
            const y=44+(row++)*12+i*11;
            return <g key={c.human+c.boat}>
              <line x1={x(c.shallowest)} x2={x(c.deepest)} y1={y} y2={y} className="lv-range"/>
              <circle cx={x(c.deepest)} cy={y} r="2.7" className="lv-dot"/>
            </g>;
          })}
        </g>;
      })}
      <text x={x(0)} y="233" textAnchor="middle">Øvst</text><text x={x(.5)} y="233" textAnchor="middle">Midt på</text><text x={x(1)} y="233" textAnchor="middle">Nedst</text>
    </svg>
    <figcaption><strong>Éin strek per par med menneske og båt.</strong> Streken viser spennet frå høgaste til lågaste punkt der figurane overlappar. På ein ufullstendig figur kan underkanten til dømes vere ved livet.</figcaption>
  </figure>;
}

export default function RevisionResults() {
  return <>
    <section id="omarbeiding" className="lv-study"><div className="lv-copy">
      <h3>Kvar kom dei nye hogga?</h3>
      <p>Me la {data.unique_versions} faseomriss frå Aspeberget oppå kvarandre i dei opphavlege kartkoordinatane. I {signs} av {data.pairs.length} omarbeidingar fekk båtendane ein større del av tillegget enn deira del av den gamle konturen.</p>
      <p>På alle fire felt var tillegga meir samla ved endane enn om nokon berre hadde gjort streken breiare. Ein proporsjonalt større båt kom nærare, særleg på Tanum 18:1 og 28:1.</p>
      <details><summary>Korleis me samanlikna omrissa</summary>
        <p>Endane er den ytre femdelen på kvar side langs lengdeaksen til den eldre båten. Me målte ny flate utanfor ein tomillimeters sone kring den gamle. Med lik vekt per omarbeidingskjede innanfor kvart felt og lik vekt per felt var skilnaden mot konturlengda {pct(data.primary.mean_difference)} prosentpoeng. Med endesoner på 15 til 25 % og toleranse på 0 til 5 mm var skilnaden {pct(Math.min(...sensitivity))} til {pct(Math.max(...sensitivity))} prosentpoeng.</p>
        <p>I figurkontrollen brukte me heile tillegget i både data og modellar. Me utvida den gamle streken like langt i alle retningar eller skalerte heile båten om flatesentrum. I snitt låg {pct(drawing.widened.mean_difference)} og {pct(drawing.scaled.mean_difference)} prosentpoeng meir av tillegget ved endane enn i dei to modellane.</p>
        <p>Minst {fmt(data.minimum_retained*100,2)} % av den gamle flata finst att i kvart seinare omriss. Tala gjeld arkeologiske rekonstruksjonar. Kor lett det er å tidfeste ein endra stamn, kan òg påverke kva båtar som vart registrerte som omarbeidde.</p>
      </details>
    </div><EndChart/></section>
    <section id="fotspor" className="lv-study"><div className="lv-copy">
      <h3>Var det føtene som trefte båten?</h3>
      <p>Me følgde alle {contacts.length} kryssingane der eit menneske er registrert over ein eldre båt. I {candidates.length} møtest den nedste femdelen av menneskefiguren og midtpartiet av båten. Alle fire menneskefigurane er ufullstendige.</p>
      <p>Ingen av dei {complete.length} para med ein heil menneskefigur gav eit slikt treff. Me kan difor ikkje bruke desse kryssingane til å avgjere om seinare føter følgde ein knekk i ei eldre reling.</p>
      <details><summary>Kva me rekna som eit treff</summary>
        <p>Me brukte retninga på menneskefiguren i feltregisteret. Minst 1 mm² av den nedste femdelen måtte overlappe dei midtre 60 % av den eldre båten. Eit treff kan vere på ein mannskapsstrek eller ein kjøl.</p>
        <p>Med den nedste 15 til 25 % av figuren og retninga vridd inntil 10° kvar veg fann me tre eller fire kandidatar. Alle var delvise. Utvalet omfattar berre dokumenterte overhoggingar. Føter som stansar like over båten fell utanfor denne prøva.</p>
      </details>
    </div><ContactChart/></section>
  </>;
}
