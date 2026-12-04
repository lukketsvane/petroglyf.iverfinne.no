import engelstrup from '../../../database/research/results/levin-engelstrup.json';
import './kopiprove.css';

const variants = [
  { id: 'up', amplitude: 0.04, label: 'Opp 4 %' },
  { id: 'unchanged', amplitude: 0, label: 'Uendra' },
  { id: 'down', amplitude: -0.04, label: 'Ned 4 %' },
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
    <h2 id="kopiprove-tittel">Bøy kjølen</h2>
    <p>Her kan du prøve inngrepet på den avlesne kjølen frå Engelstrup. Bøyen er størst midt mellom endane. Endane ligg fast.</p>
    <figure className="lv-figure">
      <fieldset>
        <legend>Vel startform</legend>
        {variants.map(({id, label}) => <label key={id}>
          <input type="radio" name="lv-kjol" value={id} defaultChecked={id === 'up'}/>{label}
        </label>)}
      </fieldset>
      <svg viewBox="0 0 600 135" role="img" aria-labelledby="kjol-tittel kjol-tekst">
        <title id="kjol-tittel">Tre moglege startformer for kjeda</title>
        <desc id="kjol-tekst">Stipla line syner den opphavlege kjølen. Heil line syner den valde startforma. Det grå feltet dekkjer dei midtre 40 prosentane av lengda.</desc>
        <rect width="600" height="135" fill="#000"/>
        <rect x="188" y="27" width="224" height="101" fill="#191919"/>
        <text x="300" y="19" fill="#ccc" textAnchor="middle" fontSize="16">Midtre 40 %</text>
        {variants.map(({id, amplitude}) => <polyline key={id} className={'lv-bend lv-bend-' + id}
          points={diagramPoints(amplitude)} fill="none" stroke="white" strokeWidth="3" strokeLinejoin="round"/>)}
        <polyline points={diagramPoints(0)} fill="none" stroke="#888" strokeWidth="1.5" strokeDasharray="6 4"/>
      </svg>
      <figcaption>Stipla line viser kjølen slik me las han av. Heil line viser den valde startforma. Bøyen opp eller ned er på det meste 4 % av avstanden mellom kjølendane.</figcaption>
    </figure>
    <p>I den planlagde prøva får kvar kopist sjå berre teikninga frå førre ledd. Finn kjølen lettare att krumminga si når strekane kring han framleis dannar eit skip? <a href="/levin/kopiprove.md">Les forsøksplanen</a>.</p>
  </section>;
}
