'use client';

import { useId, useState } from 'react';
import './arklesar.css';

const scene = [0, 0, 880, 690];
const upperShip = [150, 138, 724, 288];
const plates = '/levin/figurar/engelstrup-';

export default function Arklesar() {
  const id = useId();
  const [position, setPosition] = useState(50);
  const [detail, setDetail] = useState(false);
  const [x, y, width, height] = detail ? upperShip : scene;
  const boundary = x + position * width / 100;
  const clip = 'ark-clip-' + id.replace(/[^A-Za-z0-9_-]/g, '');
  return <figure className="lv-figure lv-arklesar">
    <div className="lv-ark-toolbar">
      <span>Engelstrup, 2002</span>
      <label><input type="checkbox" checked={detail} onChange={event => setDetail(event.target.checked)}/> Forstørr det øvste skipet</label>
    </div>
    <svg viewBox={[x,y,width,height].join(' ')} role="img" aria-label={detail ? 'Det øvste skipet på to ark frå Engelstrup' : 'Heile motivgruppa på to ark frå Engelstrup'}>
      <defs><clipPath id={clip}><rect x={x} y={y} width={boundary-x} height={height}/></clipPath></defs>
      <image href={plates+'frottasje.webp'} width="880" height="690"/>
      <image href={plates+'grafikk.webp'} width="880" height="690" clipPath={'url(#'+clip+')'}/>
      {position > 0 && position < 100 && <g aria-hidden="true" stroke="#000" strokeWidth="3">
        <line x1={boundary} x2={boundary} y1={y} y2={y+height}/>
        <line x1={boundary} x2={boundary} y1={y} y2={y+height} stroke="#fff" strokeWidth="1"/>
      </g>}
    </svg>
    <label className="lv-ark-range">
      <span>Grafikk til venstre</span><span>Frottasje til høgre</span>
      <input type="range" min="0" max="100" step="1" value={position}
        onChange={event => setPosition(Number(event.target.value))}
        aria-label="Flytt skiljet mellom arka" aria-valuetext={position+' prosent grafikk, '+(100-position)+' prosent frottasje'}/>
    </label>
    <figcaption>Flytt skiljet og følg den same kjølen frå ark til ark. Tre merke utanfor båten avgjer korleis arka ligg. Hovudet til venstre for ringen er halde av som kontroll.</figcaption>
    <details className="lv-round-details"><summary>Om arkbileta</summary>
      <p>Gerhard Milstreu og Tanums Hällristningsmuseum Underslös, 2002. Me har gjort arka grå, dreia og skalert frottasjen og skore ut same del av motivgruppa frå begge. Nettbiletet av frottasjen har 32 gråtonar. Målingane byggjer på originalarka. <a href="https://shfa.dh.gu.se/image/135079">Grafikk i SHFA</a> · <a href="https://shfa.dh.gu.se/image/134602">Frottasje i SHFA</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>
    </details>
  </figure>;
}
