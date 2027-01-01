import geometry from '../../../database/research/results/levin-kalnes.json';
import study from '../../../database/research/results/levin-panel-memory.json';
import RevisionResults from './revision-results';

const f = study.crew_forecast;
const pairs = study.overlaps;
const revisions = study.revisions;
const num = (v, places=1) => v.toFixed(places).replace('-', '−');
const signed = (v, places) => (v > 0 ? '+' : '') + num(v, places);
const repo = 'https://github.com/lukketsvane/petroglyf.iverfinne.no/blob/main/database/research/';

function RailFigure() {
  const x = value => 120 + (value + 10) * 14;
  return <figure className="lv-figure">
    <svg viewBox="0 0 510 157" role="img" aria-labelledby="rail-chart-title rail-chart-desc">
      <title id="rail-chart-title">How closely each figure at Kalnes fits the gunwale</title>
      <desc id="rail-chart-desc">Each dot represents one crew figure in one drawing. Positive values mean the gunwale lies closer. The median changes sign between drawings.</desc>
      {[-10,-5,0,5,10,15].map(v => <g key={v}>
        <line x1={x(v)} x2={x(v)} y1="14" y2="112" className={v === 0 ? 'lv-zero' : 'lv-guide'}/>
        <text x={x(v)} y="138" textAnchor="middle">{signed(v,0)}</text>
      </g>)}
      {geometry.traces.map((t,i) => <g key={t.id}>
        <text x="0" y={45+i*53}>{i ? 'B' : 'A'}</text>
        <line x1={x(-10)} x2={x(15)} y1={40+i*53} y2={40+i*53} className="lv-guide"/>
        {t.primary.points.map(p => <circle key={p.figure} cx={x(p.chordError-p.railError)} cy={40+i*53+(p.figure-3)*3.5} r="4.5" className="lv-mark"><title>{'Figure '+p.figure+' · '+signed(p.chordError-p.railError,2)+' px'}</title></circle>)}
      </g>)}
    </svg>
    <figcaption><strong>Five figures, two drawings of the same boat.</strong> Each dot shows the difference in vertical distance, in pixels. On the left, the straight line lies closer to the foot. On the right, the gunwale lies closer.</figcaption>
  </figure>;
}

function ForecastFigure() {
  const x = v => 160 + (v + .03) * 4200;
  const rows = [['Per panel',f.gain,f.panel_interval],['Per boat',f.boat_gain,f.boat_interval]];
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 158" role="img" aria-labelledby="forecast-title forecast-desc">
      <title id="forecast-title">How much did local history help?</title>
      <desc id="forecast-desc">{rows.map(([name,g,ci]) => name+' '+signed(g,4)+', interval '+signed(ci[0],4)+' to '+signed(ci[1],4)).join('. ')}</desc>
      {[-.02,0,.02,.04].map(v => <g key={v}><line x1={x(v)} x2={x(v)} y1="12" y2="114" className={v===0?'lv-zero':'lv-guide'}/><text x={x(v)} y="140" textAnchor="middle">{signed(v,2)}</text></g>)}
      {rows.map(([name,g,ci],i) => <g key={name}>
        <text x="0" y={46+i*49}>{name}</text>
        <line x1={x(ci[0])} x2={x(ci[1])} y1={40+i*49} y2={40+i*49} className="lv-range"/>
        <circle cx={x(g)} cy={40+i*49} r="6" className="lv-mark"/>
      </g>)}
    </svg>
    <figcaption><strong>Gain in Brier score.</strong> To the right of zero, predictions improve when we include older boats on the panel. The lines show 95% intervals from resampling whole panels.</figcaption>
  </figure>;
}

function OverlapFigure() {
  const result=pairs.panel_degree, bars=Object.entries(result.histogram);
  const lo=Number(bars[0][0]), hi=Number(bars.at(-1)[0]), step=420/(hi-lo+1);
  const x=k=>46+(k-lo+.5)*step, max=Math.max(...Object.values(result.histogram));
  return <figure className="lv-figure">
    <svg viewBox="0 0 520 186" role="img" aria-labelledby="overlap-title overlap-desc">
      <title id="overlap-title">Human figures over boats after shuffling</title>
      <desc id="overlap-desc">We observed 13 overlaps. The middle 95% of shuffles yielded 8 to 16.</desc>
      {bars.map(([key,count]) => <rect key={key} x={x(+key)-step*.39} y={140-count/max*90} width={step*.78} height={count/max*90} fill={+key===result.observed?'var(--accent)':'var(--rule)'}/>)}
      <text x={x(result.observed)} y="24" textAnchor="middle">Observed · {result.observed}</text>
      <line x1={x(result.observed)} x2={x(result.observed)} y1="31" y2="46" className="lv-zero"/>
      {bars.filter(([key])=>+key%2===0).map(([key])=><text key={key} x={x(+key)} y="165" textAnchor="middle">{key}</text>)}
    </svg>
    <figcaption><strong>9,999 shuffles on the same panels.</strong> Bar height shows how often each overlap count occurred in the control. The light bar marks the observed count.</figcaption>
  </figure>;
}

function HorizonFigure() {
  const h=f.horizons;
  return <figure className="lv-figure">
    <table className="lv-matrix"><caption>Gain from older boats</caption>
      <thead><tr><th scope="col">Where?</th><th scope="col">One phase earlier</th><th scope="col">Two phases earlier</th></tr></thead>
      <tbody>{[['same','Same panel'],['near','Nearby ≤ 2 km']].map(([key,label])=><tr key={key}><th scope="row">{label}</th>
        {h.cells.filter(c=>c.place===key).map(c=><td key={c.lag}>{signed(c.gain,3)}<small>{num(c.interval[0],3)} to {num(c.interval[1],3)}</small></td>)}
      </tr>)}</tbody>
    </table>
    <figcaption><strong>The same {h.ships} boats on {h.panels} panels in all four cells.</strong> The smaller numbers show 95% intervals from resampling panels. Phases give a relative order and can differ in duration.</figcaption>
  </figure>;
}

export default function Findings() {
  return <div className="lv-findings" id="feltmaalingar">
    <header><h2>Carving sequence and reworking</h2>
      <p className="lv-lead">A cut can show that someone came back. Did the earlier cut guide the next one?</p></header>
    <RevisionResults/>
    <section className="lv-study"><div className="lv-copy">
      <h3>Measuring proximity at Kalnes</h3>
      <p>In drawing A, the straight line comes closer by a median of {num(-geometry.traces[0].primary.pairedGain,2)} pixels. In B, the gunwale has an advantage of {num(geometry.traces[1].primary.pairedGain,2)}. Both differences are less than one pixel, much narrower than the strokes themselves.</p>
      <details><summary>How we measured</summary><p>We took the lowest part of each figure as its foot and measured the vertical distance to the centre of the gunwale and to a straight line through two points between the stems. We calculated the difference for each figure before taking the median.</p><p>Three windows, three thresholds for a visible stroke, three depths for the foot and two choices of edge gave 54 configurations per drawing. All gave the same sign within each drawing. Both drawings share a source.</p></details>
    </div><RailFigure/></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>Does the crew follow a local pattern?</h3>
      <p>Of {f.ships} boats in Bohuslän, we could test {f.observations} from {f.tested_panels} panels with older boats. We used hull type and phase on other panels to predict whether each boat had a crew. Then we told the model how common crews had been on the test panel in earlier phases.</p>
      <p>Local history made predictions slightly worse with equal weight per panel and slightly better with equal weight per boat. Both intervals cross zero.</p>
      <details><summary>Controls and uncertainty</summary><p>We excluded the entire test panel from the regional model. Only boats from earlier phases on the test panel could adjust the prediction. With equal weight per panel, the regional model had a mean squared error of {num(f.reference,4)} and the model with local history had an error of {num(f.memory,4)}.</p><p>The gain per panel was {signed(f.gain,4)}. With equal weight per boat, the gain was {signed(f.boat_gain,4)}. The gain per panel kept the same sign when we left out the entire parish and when we varied the weight of local history. We held the predictions fixed during resampling. The intervals do not account for dating errors or dependence between nearby panels.</p></details>
    </div><ForecastFigure/></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>How far does a trace reach?</h3>
      <p>We tested two distances and two time lags, using only boats that allowed comparisons in all four cells. None of the four averages improved on the regional model alone.</p>
      <details><summary>Space and time in the model</summary><p>We measured the distance between panels in metres. The regional model used only panels outside the local two-kilometre radius. Each neighbouring panel counted equally within each phase. All four models adjusted the prediction by half the local deviation.</p><p>This exploratory test asks how far information about crews extends. The ability to maintain a goal requires a separate test.</p></details>
    </div><HorizonFigure/></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>When a carver added more</h3>
      <p>On four panels at Aspeberget, we linked {revisions.links.length} instances of reworking to earlier versions of boats. {revisions.later_phase} cross a phase boundary. The longest sequence follows one boat on {revisions.longest.panel} through three versions.</p>
      <p>In all {revisions.larger} pairs, the reconstructed area increased after reworking. The median increase was {num(revisions.median_area_gain*100)}%. The increase may reflect how later additions were drawn. It tells us little about the carvers’ intentions.</p>
      <details><summary>What counts as reworking?</summary><p>Of {revisions.ship_records} boat records, we included those marked as reworked that also identified the previous version on the same panel. The {revisions.links.length} links form {revisions.chains} chains. We excluded uncertain cases. Dates refer to phases in the reconstruction.</p></details>
    </div><figure className="lv-figure">
      <table className="lv-matrix"><caption>{revisions.longest.panel} · one boat across three phases</caption>
        <thead><tr><th scope="col">Phase</th><th scope="col">Years BCE</th><th scope="col">Carved area</th></tr></thead>
        <tbody>{revisions.longest.stages.map(s=><tr key={s.id}><th scope="row">{s.phase}</th><td>{s.older_bce} to {s.younger_bce}</td><td>{num(s.area,3)} m²</td></tr>)}</tbody>
      </table><figcaption><strong>Areas as listed in the source table.</strong> We measured the horizontal outlines separately. The phases give the order of events and broad date ranges.</figcaption>
    </figure></section>
    <section className="lv-study"><div className="lv-copy">
      <h3>Who carved over the boat?</h3>
      <p>At Aspeberget, {pairs.records} recorded overlaps have a known order. In {pairs.upper_human}, a human figure lies on top. {pairs.panel_degree.observed} of these cross a boat. The control predicted {num(pairs.panel_degree.expected,1)}.</p>
      <p>These crossings tell us which trace lies above another. A human figure crossing a boat could also belong to a different scene.</p>
      <details><summary>What the shuffle preserves</summary><p>Each overlying figure kept all its crossings. We shuffled only the motif labels, within each panel and among figures with the same number of crossings. The middle 95% of shuffles yielded {pairs.panel_degree.null_interval.join(' to ')} cases of human figures over boats. Holding the phase fixed as well gave an interval of {pairs.panel_degree_phase.null_interval.join(' to ')}.</p><p>The 13 crossings involve {pairs.human_ship_objects} distinct human figures on {pairs.human_ship_panels} panels. The sample includes only traces that already intersect.</p></details>
    </div><OverlapFigure/></section>
    <section className="lv-followup">
      <h3>What would count as goal-directed action?</h3>
      <p>At Tanum 18:1, carvers may have reworked earlier crew strokes into new figures. At Kalleby, Tanum 247:1, photogrammetry shows that figures overlap. Both sites offer a chance to study how carvers responded to existing marks.</p>
      <details><summary>From memory to a goal</summary>
        <p>For Levin and Resnik, one hallmark of goal-directed action is the ability to reach the same goal by different means. In rock art, one possible goal is to keep a body and a boat together even when an older mark gets in the way. A correction around such an obstacle tells us more than repetition alone.</p>
        <p>Malafouris asks how a mark can itself change what the hand does next. An earlier gunwale could give the next carver a line to follow. Whether the ship maintains a set point through such actions remains open.</p>
        <p><a href="https://doi.org/10.1007/s13752-025-00524-5">Goal-directed action</a> · <a href="https://doi.org/10.1007/s10816-020-09504-4">Making marks</a></p>
      </details>
      <details><summary>A test that could weaken the hypothesis</summary>
        <p>Before taking measurements on new panels, two readers will independently assess the order of cuts in surface models. They will flag doubtful cases as uncertain. One reader will trace the gunwale with the crew hidden. Another will locate the feet with the gunwale hidden.</p>
        <p>The key prediction concerns an unexpected kink. If later feet follow that exact bend, the earlier gunwale should predict their positions better than either a straight line or a typical boat of the same phase. The advantage must hold on new panels and exceed the difference between readings. Otherwise a shared boat tradition or a single act of drawing could produce the same pattern.</p>
        <p><a href="https://www.jstor.org/stable/jj.49551374">Tanum 18:1, Figure 4.3</a> · <a href="https://tidsskrift.dk/dja/article/view/131913">Kalleby, Figures 6–7</a></p>
      </details>
      <details><summary>Data and replication</summary>
        <p>The boat table contains {f.ships} distinct IDs from {f.panels} panels. We read phase, hull type and crew from the versioned table. The overlaps come from a separate table in the same release. These analyses are exploratory.</p>
        <p><a href="/levin/maalingar.json">All measurements (JSON)</a> · <a href="https://doi.org/10.5281/zenodo.22644490">Dataset v1.0.0</a> · <a href={repo+'levin_revision_geometry.py'}>Reworking and footprints</a> · <a href={repo+'levin_panel_memory.py'}>Panel analysis</a> · <a href={repo+'levin-kalnes.mjs'}>Kalnes measurements</a></p>
      </details>
    </section>
  </div>;
}
