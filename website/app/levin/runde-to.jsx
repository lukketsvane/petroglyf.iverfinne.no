import pilot from '../../../database/research/results/levin-engelstrup.json';
import Arklesar from './arklesar';

const figures = {
  29: ['29-same-teikning-to-gonger.png', 937, 'The same drawing twice', 'We found 335 pairs of sheets showing the same drawing and removed 280 of 3,849 sheets. The results for shape space, means and economy held.'],
  30: ['30-binding-utan-registrator.png', 1050, 'What keeps ships parallel?', 'At matched aspect ratios, parallelism was 0.64 for two ships and 0.54 for a ship paired with another elongated mark. The rock and the viewing position remain possible explanations.'],
  31: ['31-rekkjevidd-paa-flata.png', 867, 'How far does alignment extend?', 'For ships in tracings, the slope was −0.018 per doubling of distance. The interval from −0.057 to 0.017 allows for either a decrease or an increase.'],
  32: ['32-retninga-er-fri.png', 1050, 'Which way does the heavier end point?', 'Of 1,648 ships, 50.4% have the heavier end on the right. On the same sheet, 51.1% of pairs point the same way. Shuffling gave 49.9%.'],
  33: ['33-kjegla-til-skipsforma.png', 900, 'The ship form’s light cone after two rounds', 'Ships keep their proportions as they grow. Neighbours on the same surface show only a slight resemblance. We have yet to measure how far a correction to the form can reach.'],
};

export function ReportFigure({number}) {
  const [file, height, title, caption] = figures[number];
  const url = '/levin/figurar/' + file;
  return <figure className="lv-figure lv-original">
    <a href={url} aria-label={'Open Figure ' + number + ' at full size, ' + title}>
      <img src={url} width="1200" height={height} loading={number === 33 ? 'eager' : 'lazy'} alt={title}/>
    </a>
    <figcaption><strong>Figure {number}.</strong> {caption}</figcaption>
  </figure>;
}

export function ReportNotes() {
  return <aside className="lv-round" aria-label="Report and figures">
    <p><a href="/levin/petroglyphs-as-minds.pdf">Read the manuscript dated 2 December 2026 (PDF, 11 pages)</a></p>
    <p>The manuscript interprets stable proportions as a sign of regulation. Whether the form recovers after a disturbance remains an untested prediction. The manuscript states that the same author recorded both sets of analysis criteria on the day of analysis. The PDF describes the results files and registrations without including them.</p>
    <details className="lv-round-details"><summary>Figure 33 and the controls from round 2</summary>
      <ReportFigure number={33}/>
      <p>In the first round we shuffled figures between sheets. This control picked up how the sheets were oriented. Rubbings and 3D records also yielded up to 24 patches of surface texture per sheet. For the control using well-defined figures, we allowed at most four pieces and required the largest to contain at least 85% of the ink.</p>
      <div className="lv-plates">{[29, 30, 31, 32].map(n => <ReportFigure key={n} number={n}/>)}</div>
    </details>
    <a href="/levin/report/">Read the report on both rounds</a>
  </aside>;
}

const number = value => value.toFixed(2);
const points = rows => rows.map(([x,y]) => x + ',' + y).join(' ');

export function Engelstrup() {
  const limits = pilot.rms_pct_by_omitted_landmark;
  const primary = pilot.chord_control.fits.find(row => row.omitted_landmark === pilot.check_landmark);
  return <section className="lv-round lv-pilot" id="engelstrup" aria-labelledby="pilot-title">
    <h2 id="pilot-title">One boat in two media</h2>
    <p>An automated search found no reliable matches in 522 pairs of sheets. On the original sheets from Engelstrup, two round marks above the hull and a ring below it helped us identify the upper boat.</p>
    <Arklesar/>
    <details className="lv-round-details"><summary>See the three landmarks and the two keel traces</summary>
    <figure className="lv-figure lv-overlay">
      <svg viewBox="0 0 690 405" role="img" aria-labelledby="overlay-title overlay-desc">
        <title id="overlay-title">Two readings of the Engelstrup hull</title>
        <desc id="overlay-desc">Above, three landmarks around the hull and a fourth held in reserve. Below, a solid line for the drawing and a dashed grey line for the rubbing show the two centrelines superimposed. Vertical lines mark the middle half where we measured the discrepancy.</desc>
        <rect width="690" height="405" fill="var(--paper)"/>
        <g fontFamily="system-ui, sans-serif" fontSize="16" fill="var(--ink)">
          <text x="20" y="30">Landmarks around the upper boat</text>
          <g transform="translate(-20 16) scale(.33)">
            <polyline points={points(pilot.graphic)} fill="none" stroke="var(--ink)" strokeWidth="6"/>
            {pilot.landmarks.map(([name, [x,y]], i) => <circle key={name} cx={x} cy={y} r="13" fill={i === pilot.check_landmark ? 'var(--paper)' : 'var(--guide)'} stroke={i === pilot.check_landmark ? 'var(--ink)' : 'var(--guide)'} strokeWidth="4"/>)}
          </g>
          <circle cx="331" cy="89" r="4.5" fill="var(--guide)"/><text x="345" y="95">Three landmarks aligned the sheets</text>
          <circle cx="331" cy="123" r="4.5" fill="none" stroke="var(--ink)"/><text x="345" y="129">One landmark kept as a check</text>
          <path d="M20 211H670" stroke="var(--rule)"/>
          <path d="M20 237h27" stroke="var(--ink)" strokeWidth="3"/><text x="55" y="242">Drawing</text>
          <path d="M151 237h27" stroke="var(--guide)" strokeDasharray="6 3" strokeWidth="3"/><text x="185" y="242">Rubbing</text>
          <g transform="translate(-230 -48)">
            {[413,739].map(x => <path key={x} d={`M${x} 356v79`} stroke="var(--guide)" strokeDasharray="2 4"/>)}
            <polyline points={points(pilot.graphic)} fill="none" stroke="var(--ink)" strokeWidth="3" strokeLinejoin="round"/>
            <polyline points={points(pilot.aligned)} fill="none" stroke="var(--guide)" strokeWidth="3" strokeDasharray="7 3" strokeLinejoin="round"/>
          </g>
          <text x="346" y="395" textAnchor="middle">Measured over the middle half</text>
        </g>
      </svg>
      <figcaption><strong>Engelstrup, Sjælland.</strong> We traced the hull’s centreline separately on each sheet. The difference across the middle section was {number(pilot.hull_rms_pct)}% of the horizontal span between the ends of the keel. We excluded the boat itself when aligning the sheets.</figcaption>
    </figure>
    </details>
    <p>We aligned the sheets using three landmarks outside the boat. Across the middle half of the keel, the two centrelines differed by {number(pilot.hull_rms_pct)}% of the horizontal span between the ends of the keel.</p>
    <p>A fourth landmark, the head of the figure to the left of the ring, was off by {number(pilot.check_landmark_error_pct)}% after alignment. The same person recorded both sheets in 2002. This pair shows how one hull appears in two media. We need more records to estimate variation between observers.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/engelstrup-rett-line.svg"><img src="/levin/figurar/engelstrup-rett-line.svg" width="720" height="300" loading="lazy" alt="The advantage of following the keel ranges from −0.11 to +0.27 percentage points depending on which landmark we hold out."/></a>
      <figcaption>A straight line joining the same two boundary points in the rubbing gave a hull discrepancy of {number(primary.chord_rms_pct)}%, compared with {number(primary.trace_rms_pct)}% for the traced keel. The straight line came closer for one of the four choices of control landmark. This leaves more uncertainty about the fine curvature than about the position of the hull.</figcaption>
    </figure>
    <details className="lv-round-details"><summary>How we measured the discrepancy</summary>
      <p>One reader selected the pair by visual inspection and traced both sheets. Three landmarks outside the boat determined the translation, rotation and a single scale factor. We measured vertical differences at 101 equally spaced cross-sections through the middle of the hull. We report the root mean square difference as a percentage of the horizontal keel span in the drawing.</p>
      <p>When we held out each of the four landmarks in turn, the hull discrepancy ranged from {number(Math.min(...limits))} to {number(Math.max(...limits))}%. We made this exploratory measurement on one pair of sheets after round 2.</p>
      <p>We added the straight-line comparison after seeing how closely the two hulls matched. The 101 cross-sections all come from one boat. All four alignments use the same sheets.</p>
      <a href="/levin/maalingar.json">Download the Engelstrup coordinates and calculations (JSON)</a>
    </details>
  </section>;
}
