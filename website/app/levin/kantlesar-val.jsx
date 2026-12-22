'use client';

import { useState } from 'react';
import './kantlesar.css';

const pct = value => value.toFixed(2) + '%';
const xPixel = x => 48 + (x - 0.20) / 0.60 * 520;
const yPixel = y => 35 + (y + 8) * 11;
const path = (xs, ys) => xs.map((x, i) => xPixel(x) + ',' + yPixel(ys[i])).join(' ');

export default function KantlesarVal({examples, initial, x}) {
  const [panel, setPanel] = useState(initial);
  const [show, setShow] = useState(false);
  const ship = examples.find(example => example.panel === panel);
  const y = ship.y;
  const mid = x.slice(1, -1);
  const chord = mid.map(xi => y[1] + (y.at(-2) - y[1]) * (xi - 0.25) / 0.50);
  const learned = chord.map((yi, i) => yi + (ship.bow[i - 1] ?? 0));
  const fullTitle = 'Ship outline from ' + panel;
  return <div className="lv-kantlesar" id="kantlesar">
    <h3>Try a panel</h3>
    <p>Choose a panel and compare the two lines in the grey band. Both predictions use the endpoints of the gap. The curve comes from ships on the other eleven panels.</p>
    <div className="lv-kantval">
      <label>Panel <select value={panel} onChange={event => { setPanel(event.target.value); setShow(false); }}>
        {examples.map(example => <option key={example.panel} value={example.panel}>{example.panel} ({example.n} {example.n === 1 ? 'ship' : 'ships'})</option>)}
      </select></label>
      <label><input type="checkbox" checked={show} onChange={event => setShow(event.target.checked)}/> Show the measured edge</label>
    </div>
    <figure className="lv-figure">
      <div className="lv-kantnøkkel"><span className="lv-lærd">Curve from other panels</span><span className="lv-korde">Straight line</span><span className="lv-målt">Measured edge</span></div>
      <svg viewBox="0 0 600 245" role="img" aria-labelledby="lv-kant-t lv-kant-d">
        <title id="lv-kant-t">{fullTitle}</title>
        <desc id="lv-kant-d">Two predictions span the gap from 25% to 75% of the ship’s length. At the midpoint, the dashed curve predicts an offset of {pct(learned[10])} and the dotted straight line predicts {pct(chord[10])}. {show ? 'The measured offset at the midpoint is ' + pct(y[11]) + '.' : 'The recorded edge is visible only outside the gap.'}</desc>
        <text x="48" y="19">Edge offset (% of span)</text>
        <rect x={xPixel(.25)} width={xPixel(.75)-xPixel(.25)} y="28" height="166" fill="var(--band)"/>
        {[-8, -4, 0, 4].map(tick => <g key={tick}>
          <line x1="45" x2="570" y1={yPixel(tick)} y2={yPixel(tick)} stroke="var(--rule)" strokeWidth=".8"/>
          <text x="38" y={yPixel(tick)+5} textAnchor="end">{String(tick).replace('-', '−')}</text>
        </g>)}
        {[.20,.25,.5,.75,.80].map(tick => <text key={tick} x={xPixel(tick)} y="210" textAnchor="middle">{Math.round(100*tick)}</text>)}
        <text x="308" y="235" textAnchor="middle">Position along the ship (% of span)</text>
        <g fill="none" strokeLinejoin="round">
          <polyline points={path(mid, chord)} stroke="var(--guide)" strokeWidth="2.5" strokeDasharray="1 5" strokeLinecap="round"/>
          <polyline points={path(mid, learned)} stroke="var(--ink)" strokeWidth="2.5" strokeDasharray="10 5"/>
          <polyline points={path(x.slice(0, 2), y.slice(0, 2))} stroke="var(--ink)" strokeWidth="2.5"/>
          <polyline points={path(x.slice(-2), y.slice(-2))} stroke="var(--ink)" strokeWidth="2.5"/>
          {show && <polyline points={path(mid, y.slice(1, -1))} stroke="var(--ink)" strokeWidth="1.6"/>}
        </g>
        {x.map((xi, i) => (i < 2 || i >= x.length - 2 || show) &&
          <circle key={xi} cx={xPixel(xi)} cy={yPixel(y[i])} r="3" fill="var(--ink)" stroke="var(--paper)" strokeWidth=".7"/>)}
      </svg>
      <figcaption>For each panel we show the ship closest to the median difference in error between the predictions. Positive offsets point downwards, towards the recorded viewing position. The vertical scale is exaggerated.</figcaption>
    </figure>
    <div aria-live="polite">
      {show && <div className="lv-kantsvar">
        <img src={'/levin/figurar/omriss/' + ship.id + '.svg'} alt={'Full recorded ship outline from ' + panel + ', with the measured edge facing down.'}/>
        <p><strong>{panel}.</strong> For this ship, the error was {pct(ship.templateError)} with the curve from other panels and {pct(ship.chordError)} with a straight line. We measured error at 19 cross-sections as a percentage of the ship’s full span.</p>
      </div>}
    </div>
  </div>;
}
