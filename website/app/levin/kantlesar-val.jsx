'use client';

import { useState } from 'react';
import './kantlesar.css';

const pct = value => value.toFixed(2).replace('.', ',') + ' %';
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
  const fullTitle = 'Kanten av skipet frå ' + panel;
  return <div className="lv-kantlesar" id="kantlesar">
    <h3>Prøv eit felt</h3>
    <p>Vel eit felt og samanlikn dei to linene i det grå feltet. Begge får sjå kvar gapet byrjar og sluttar. Bogen er lært frå dei elleve andre felta.</p>
    <div className="lv-kantval">
      <label>Felt <select value={panel} onChange={event => { setPanel(event.target.value); setShow(false); }}>
        {examples.map(example => <option key={example.panel} value={example.panel}>{example.panel} ({example.n} skip)</option>)}
      </select></label>
      <label><input type="checkbox" checked={show} onChange={event => setShow(event.target.checked)}/> Vis den målte kanten</label>
    </div>
    <figure className="lv-figure">
      <div className="lv-kantnøkkel"><span className="lv-lærd">Boge frå andre felt</span><span className="lv-korde">Rett line</span><span className="lv-målt">Målt kant</span></div>
      <svg viewBox="0 0 600 245" role="img" aria-labelledby="lv-kant-t lv-kant-d">
        <title id="lv-kant-t">{fullTitle}</title>
        <desc id="lv-kant-d">Mellom 25 og 75 prosent av skipsspennet ligg to føreseiingar. Midt i gapet spår den stipla bogen eit utslag på {pct(learned[10])} og den prikkete rette lina {pct(chord[10])}. {show ? 'Det målte utslaget midt i gapet er ' + pct(y[11]) + '.' : 'Den registrerte kanten er berre synleg utanfor gapet.'}</desc>
        <text x="48" y="19">Kantutslag (% av spennet)</text>
        <rect x={xPixel(.25)} width={xPixel(.75)-xPixel(.25)} y="28" height="166" fill="#202020"/>
        {[-8, -4, 0, 4].map(tick => <g key={tick}>
          <line x1="45" x2="570" y1={yPixel(tick)} y2={yPixel(tick)} stroke="#484848" strokeWidth=".8"/>
          <text x="38" y={yPixel(tick)+5} textAnchor="end">{String(tick).replace('-', '−')}</text>
        </g>)}
        {[.20,.25,.5,.75,.80].map(tick => <text key={tick} x={xPixel(tick)} y="210" textAnchor="middle">{Math.round(100*tick)}</text>)}
        <text x="308" y="235" textAnchor="middle">Plass langs skipet (% av spennet)</text>
        <g fill="none" strokeLinejoin="round">
          <polyline points={path(mid, chord)} stroke="#b8b8b8" strokeWidth="2.5" strokeDasharray="1 5" strokeLinecap="round"/>
          <polyline points={path(mid, learned)} stroke="#eee" strokeWidth="2.5" strokeDasharray="10 5"/>
          <polyline points={path(x.slice(0, 2), y.slice(0, 2))} stroke="white" strokeWidth="2.5"/>
          <polyline points={path(x.slice(-2), y.slice(-2))} stroke="white" strokeWidth="2.5"/>
          {show && <polyline points={path(mid, y.slice(1, -1))} stroke="white" strokeWidth="1.6"/>}
        </g>
        {x.map((xi, i) => (i < 2 || i >= x.length - 2 || show) &&
          <circle key={xi} cx={xPixel(xi)} cy={yPixel(y[i])} r="3" fill="white" stroke="#111" strokeWidth=".7"/>)}
      </svg>
      <figcaption>I kvart felt viser me skipet nærast medianen for skilnaden i feil mellom dei to føreseiingane. Positivt utslag går nedover mot den registrerte sjåaren. Den loddrette aksen er forstørra.</figcaption>
    </figure>
    <div aria-live="polite">
      {show && <div className="lv-kantsvar">
        <img src={'/levin/figurar/omriss/' + ship.id + '.svg'} alt={'Heile det registrerte skipsomrisset frå ' + panel + ', med den målte sida ned.'}/>
        <p><strong>{panel}.</strong> På dette skipet var feilen {pct(ship.templateError)} med bogen frå andre felt og {pct(ship.chordError)} med rett line. Me målte feilen i 19 snitt og rekna han i prosent av heile skipsspennet.</p>
      </div>}
    </div>
  </div>;
}
