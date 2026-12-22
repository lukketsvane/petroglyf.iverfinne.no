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
      <label><input type="checkbox" checked={detail} onChange={event => setDetail(event.target.checked)}/> Zoom in on the upper ship</label>
    </div>
    <svg viewBox={[x,y,width,height].join(' ')} role="img" aria-label={detail ? 'The upper ship in two records from Engelstrup' : 'The full group of motifs in two records from Engelstrup'}>
      <defs><clipPath id={clip}><rect x={x} y={y} width={boundary-x} height={height}/></clipPath></defs>
      <image href={plates+'frottasje.webp'} width="880" height="690"/>
      <image href={plates+'grafikk.webp'} width="880" height="690" clipPath={'url(#'+clip+')'}/>
      {position > 0 && position < 100 && <g aria-hidden="true" stroke="#000" strokeWidth="3">
        <line x1={boundary} x2={boundary} y1={y} y2={y+height}/>
        <line x1={boundary} x2={boundary} y1={y} y2={y+height} stroke="#fff" strokeWidth="1"/>
      </g>}
    </svg>
    <label className="lv-ark-range">
      <span>Drawing on the left</span><span>Rubbing on the right</span>
      <input type="range" min="0" max="100" step="1" value={position}
        onChange={event => setPosition(Number(event.target.value))}
        aria-label="Move the divider between the two records" aria-valuetext={position+'% drawing, '+(100-position)+'% rubbing'}/>
    </label>
    <figcaption>Move the divider to follow the same keel from one sheet to the other. Three landmarks outside the boat determine the alignment. We kept the head to the left of the ring as a check.</figcaption>
    <details className="lv-round-details"><summary>About the images</summary>
      <p>We converted both sheets to greyscale, rotated and scaled the rubbing, then cropped both images to the same area. The online rubbing uses 32 shades of grey. We took measurements from the original sheets. <a href="https://shfa.dh.gu.se/image/135079">Drawing in SHFA</a> · <a href="https://shfa.dh.gu.se/image/134602">Rubbing in SHFA</a></p>
    </details>
  </figure>;
}
