import engelstrup from '../../../database/research/results/levin-engelstrup.json';
import './kopiprove.css';

const variants = [
  { id: 'up', amplitude: 0.04, label: 'Up 4%' },
  { id: 'unchanged', amplitude: 0, label: 'Unchanged' },
  { id: 'down', amplitude: -0.04, label: 'Down 4%' },
];

function alignKeel(points) {
  const [x0, y0] = points[0];
  const [x1, y1] = points.at(-1);
  const dx = x1 - x0, dy = y1 - y0, lengthSquared = dx * dx + dy * dy;
  return points.map(([x, y]) => [
    ((x - x0) * dx + (y - y0) * dy) / lengthSquared,
    ((x - x0) * dy - (y - y0) * dx) / lengthSquared,
  ]);
}

const keel = alignKeel(engelstrup.graphic);
const sections = Array.from({ length: 41 }, (_, index) => 0.30 + index / 100);
const positions = [...new Set([...keel.map(([x]) => x), ...sections])].sort((a, b) => a - b);

function profile(amplitude) {
  return positions.map(x => {
    const index = Math.max(1, keel.findIndex(([next]) => next >= x));
    const [x0, y0] = keel[index - 1], [x1, y1] = keel[index];
    const y = y0 + (x - x0) / (x1 - x0) * (y1 - y0);
    const weight = x > 0.30 && x < 0.70 ? Math.sin(Math.PI * (x - 0.30) / 0.40) ** 2 : 0;
    return [x, y + amplitude * weight];
  });
}

function diagramPoints(amplitude) {
  return profile(amplitude).map(([x, y]) => `${(20 + 560 * x).toFixed(3)},${(50 - 560 * y).toFixed(3)}`).join(' ');
}

export default function Kopiprove() {
  return <section id="kopiprove" className="lv-round lv-kopiprove" aria-labelledby="kopiprove-tittel">
    <h2 id="kopiprove-tittel">Bend the keel</h2>
    <p>Try changing the shape of the keel we traced at Engelstrup. The bend is greatest at the midpoint. Both ends stay fixed.</p>
    <figure className="lv-figure">
      <fieldset>
        <legend>Choose a starting shape</legend>
        {variants.map(({id, label}) => <label key={id}>
          <input type="radio" name="lv-kjol" value={id} defaultChecked={id === 'up'}/>{label}
        </label>)}
      </fieldset>
      <svg viewBox="0 0 600 135" role="img" aria-labelledby="kjol-tittel kjol-tekst">
        <title id="kjol-tittel">Three possible starting shapes for the copying chain</title>
        <desc id="kjol-tekst">The dashed line shows the original keel and the solid line shows the selected starting shape. The grey band marks the middle 40% of the span.</desc>
        <rect width="600" height="135" fill="var(--paper)"/>
        <rect x="188" y="27" width="224" height="101" fill="var(--band)"/>
        <text x="300" y="19" fill="var(--secondary)" textAnchor="middle" fontSize="16">Middle 40%</text>
        {variants.map(({id, amplitude}) => <polyline key={id} className={'lv-bend lv-bend-' + id}
          points={diagramPoints(amplitude)} fill="none" stroke="var(--ink)" strokeWidth="3" strokeLinejoin="round"/>)}
        <polyline points={diagramPoints(0)} fill="none" stroke="var(--guide)" strokeWidth="1.5" strokeDasharray="6 4"/>
      </svg>
      <figcaption>The dashed line shows the keel as we traced it. The solid line shows the starting shape you chose. The largest shift up or down is 4% of the distance between the ends of the keel.</figcaption>
    </figure>
    <p>In the planned test, each copyist sees only the previous drawing. Does the keel return more readily to its original curvature when the strokes around it still form a ship? <a href="/levin/experiment-plan/">Read the experiment plan</a>.</p>
  </section>;
}
