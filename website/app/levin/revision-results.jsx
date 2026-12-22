import data from '../../../database/research/results/levin-revision-geometry.json';

const fmt = (v, digits=1) => v.toFixed(digits).replace('-', '−');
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
      <title id="end-title">Additions at the ends of the boat</title>
      <desc id="end-desc">Difference in percentage points between recorded additions and two models with the same area as the later boat. {panels.map(p=>p+' with uniform widening '+signed(drawing.widened.panels[p]*100)+', with scaling '+signed(drawing.scaled.panels[p]*100)).join('. ')}.</desc>
      {[0,.2,.4,.6].map(t=><g key={t}><line x1={x(t)} x2={x(t)} y1="35" y2="188" className={t===0?'lv-zero':'lv-guide'}/><text x={x(t)} y="212" textAnchor="middle">{t===0?'0':'+'+Math.round(t*100)}</text></g>)}
      {panels.map((p,i)=>{
        const y=57+i*37, a=x(drawing.widened.panels[p]), b=x(drawing.scaled.panels[p]);
        return <g key={p}><text x="4" y={y+5}>{p}</text><line x1={a} x2={b} y1={y} y2={y} className="lv-guide"/>
          <circle cx={a} cy={y} r="6" className="lv-mark"/><circle cx={b} cy={y} r="5" className="lv-hollow"/></g>;
      })}
      <circle cx="12" cy="13" r="5" className="lv-mark"/><text x="23" y="18">Wider stroke</text>
      <circle cx="178" cy="13" r="5" className="lv-hollow"/><text x="189" y="18">Larger boat</text>
      <text x="318" y="238" textAnchor="middle">Difference in percentage points</text>
    </svg>
    <figcaption><strong>Two ways a boat can grow.</strong> To the right of zero, more of the recorded addition lies at the ends than the model predicts. Both models match the final area of the later version.</figcaption>
  </figure>;
}

function ContactChart() {
  const x=v=>126+v*365;
  const groups=[['Complete',complete],['Partial',contacts.filter(c=>c.depiction!=='Complete')]];
  let row=0;
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 244" role="img" aria-labelledby="cross-title cross-desc">
      <title id="cross-title">Where does the boat cross the body?</title>
      <desc id="cross-desc">Each line spans the highest and lowest crossing points along the recorded orientation of the human figure. Four partial figures and no complete figures reach into the bottom fifth.</desc>
      <rect x={x(.8)} y="34" width={x(1)-x(.8)} height="175" className="lv-band"/>
      {[0,.5,.8,1].map(t=><line key={t} x1={x(t)} x2={x(t)} y1="34" y2="209" className={t===.8?'lv-zero':'lv-guide'}/>)}
      <text x={x(.9)} y="24" textAnchor="middle">Bottom ⅕</text>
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
      <text x={x(0)} y="233" textAnchor="middle">Top</text><text x={x(.5)} y="233" textAnchor="middle">Middle</text><text x={x(1)} y="233" textAnchor="middle">Base</text>
    </svg>
    <figcaption><strong>One line per human–boat pair.</strong> Each line spans the highest and lowest points where the figures overlap. On a partial figure, the lower edge might be at the waist.</figcaption>
  </figure>;
}

export default function RevisionResults() {
  return <>
    <section id="omarbeiding" className="lv-study"><div className="lv-copy">
      <h3>Where did the new cuts go?</h3>
      <p>We overlaid {data.unique_versions} outlines from different phases at Aspeberget using their original map coordinates. In {signs} of {data.pairs.length} cases of reworking, the ends received a larger share of the addition than their share of the old outline.</p>
      <p>On all four panels, additions clustered more at the ends than they would if someone had simply widened the stroke. Enlarging the whole boat proportionally came closer, especially at Tanum 18:1 and 28:1.</p>
      <details><summary>How we compared outlines</summary>
        <p>We defined the ends as the outer fifth at each end of the older boat’s long axis. We measured new area beyond a two-millimetre buffer around the old one. Giving equal weight to each sequence of revisions within a panel, then to each panel, the difference from the share of outline length was {pct(data.primary.mean_difference)} percentage points. With end zones of 15% to 25% and tolerances of 0 to 5 mm, the difference ranged from {pct(Math.min(...sensitivity))} to {pct(Math.max(...sensitivity))} percentage points.</p>
        <p>For the drawing controls we used the full addition in both the data and the models. We widened the old stroke equally in all directions or scaled the entire boat about its centre of area. On average, the share of the addition at the ends exceeded these models’ predictions by {pct(drawing.widened.mean_difference)} and {pct(drawing.scaled.mean_difference)} percentage points respectively.</p>
        <p>Each later outline retained at least {fmt(data.minimum_retained*100,2)}% of the old area. The figures refer to archaeological reconstructions. How easily a modified stem can be dated may also affect which boats were recorded as reworked.</p>
      </details>
    </div><EndChart/></section>
    <section id="fotspor" className="lv-study"><div className="lv-copy">
      <h3>Did the feet touch the boat?</h3>
      <p>We examined all {contacts.length} crossings where a human figure was recorded over an older boat. In {candidates.length}, the bottom fifth of the human figure meets the middle of the boat. All four human figures are incomplete.</p>
      <p>None of the {complete.length} pairs with a complete human figure met this criterion. These crossings cannot tell us whether later feet followed a kink in an earlier gunwale.</p>
      <details><summary>What counted as a match</summary>
        <p>We used the orientation of the human figure in the field register. At least 1 mm² of its bottom fifth had to overlap the middle 60% of the older boat. Contact could be with a crew stroke or a keel.</p>
        <p>Varying the lower band from 15% to 25% of the figure and rotating the orientation up to 10° either way gave three or four candidates. All were partial figures. The sample covers only documented overlaps. Feet that stop just above the boat fall outside this test.</p>
      </details>
    </div><ContactChart/></section>
  </>;
}
