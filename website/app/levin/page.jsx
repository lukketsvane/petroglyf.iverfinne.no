import Link from 'next/link';
import kalnes from '../../public/reconstruction-data/6-19.json';
import Findings from './findings';
import { Engelstrup, ReportNotes } from './runde-to';
import { Skipskant, YtreProve, Registratorpar } from './prover';
import Kopiprove from './kopiprove';
import './levin.css';

export const metadata = {
  title: 'Petroglyphs as minds | Petroglyf',
  description: 'Can the shape of a ship guide the next cut? We compare two records of the same ship and ask what happens when someone copies a bent keel.',
};
export const viewport = { themeColor: '#000000' };

const hull = 'new-boat-hull';
const crew = kalnes.elements.filter(e => /^new-occupant-\d+$/.test(e.id));
function Trace({element}) {
  return <path d={element.svg.match(/\sd="([^"]+)"/)[1]} fillRule="evenodd"/>;
}

export default function Page() {
  return <main className="lv-page" lang="en">
    <article className="lv-sheet">
      <header className="lv-hero">
        <div>
          <Link className="lv-back" href="/research/" prefetch={false}>← Research</Link>
          <h1>Petroglyphs as minds</h1>
          <p className="lv-lead">A crack in the rock cuts across the line of a keel. Where does the carver make the next cut? The line could take a detour and the ship could still keep its proportions. Drawing on Michael Levin’s work, we ask whether the form of a ship can pursue a goal through the hands that carve it.</p>
        </div>
        <figure className="lv-figure lv-engel-hero">
          <a href="#engelstrup" aria-label="Compare the two records from Engelstrup"><img src="/levin/figurar/engelstrup-grafikk.webp" alt="Two ships with strokes marking their crews. Two human figures stand below the larger hull with a ring between them." width="880" height="690" fetchPriority="high"/></a>
          <figcaption><strong>Engelstrup, Sjælland.</strong> Follow the keel of the upper ship from a drawing to a rubbing of the rock.</figcaption>
        </figure>
      </header>
      <section className="lv-method" id="resultat" aria-labelledby="metode">
        <h2 id="metode">How could we spot a correction?</h2>
        <p>First we hide part of a ship’s outline. Can the shapes of other ships tell us where the missing line runs? Then we overlay two records of the same carving to see how much of the line’s shape depends on the person who drew it.</p>
        <div className="lv-protocol">
          <div>
            <p>The decisive test still lies ahead. We plan to bend the same keel upwards in one drawing and downwards in another, leaving a third unchanged. People and AI systems will make separate chains of copies. Each copyist will see only the previous drawing.</p>
            <p>If the original curvature acts as a <strong>set point</strong>, both bends should move closer to it when the surrounding strokes form a complete ship than when we shuffle them. The unchanged keel should remain stable.</p>
            <p><a href="#kopiprove">Try bending the Engelstrup keel</a> · <a href="/levin/experiment-plan/">Experiment plan</a></p>
          </div>
          <figure className="lv-figure lv-protocol-figure">
            <img src="/levin/figurar/tre-startformer.svg" width="420" height="225" alt="Three versions of the Engelstrup keel share the same endpoints. One bends up, one stays unchanged and one bends down." loading="lazy"/>
            <figcaption>The question marks show where the third copy in each chain will go. We have yet to collect any copies.</figcaption>
          </figure>
        </div>
        <p>Levin’s <strong>cognitive light cone</strong> describes how far an agent’s goals extend through space and time. Before we can measure the reach of a correction in kilometres or years, we need to see both a deviation in the rock and a later response. <a href="/levin/light-cone/">Read about the goal, its bearer and its reach</a>.</p>
        <details className="lv-round-details"><summary>Explore the set point and three competing explanations</summary>
          <p>The unchanged keel shows how much copies drift on their own. Shuffling the surrounding strokes shows how much a copyist smooths the same keel when the ship is hard to recognise. Two readers will measure each copy independently. On the rock, both the surface and the person recording the carving may have shaped the line we see.</p>
          <figure className="lv-figure lv-protocol-figure">
            <img src="/levin/figurar/fotavtrykk-og-retting.svg" width="420" height="172" alt="The footprint is measured from the centre of the distribution of ship traces. The reach of a correction remains unknown." loading="lazy"/>
            <figcaption>90% of the 6,306 ship traces lie within 341 km of their centre. How far a correction can travel across hands, places or time remains an open question.</figcaption>
          </figure>
          <figure className="lv-figure lv-method-plate"><a href="/levin/petroglyphs-as-minds.pdf#page=2"><img src="/levin/figurar/22-forma-er-agenten.png" width="2880" height="2104" alt="Three ways to interpret a carving, a possible feedback loop and three alternatives involving drift, physical constraints and the recording process." loading="lazy"/></a>
            <figcaption>Figure 1 in the manuscript and Figure 22 in the project. The arrows show how a correction might work if the form has a set point.</figcaption>
          </figure>
          <p><a href="https://doi.org/10.3389/fnsys.2022.768201">Levin on the light cone, Figure 4D</a> · <a href="https://doi.org/10.1007/s13752-025-00524-5">Mind Everywhere, part two</a> · <a href="https://doi.org/10.3390/philosophies11050161">Ingressing Minds</a></p>
        </details>
      </section>
      <Skipskant/>
      <YtreProve/>
      <Engelstrup/>
      <Registratorpar/>
      <Kopiprove/>
      <ReportNotes/>
      <header className="lv-supplement"><h2>Related studies</h2>
        <p>At Kalnes and in Bohuslän we studied the order of cuts, overlapping carvings and the placement of crews. These measurements come from separate studies.</p>
      </header>
      <section className="lv-study" aria-labelledby="lv-boat-title">
        <div className="lv-copy">
          <h2 id="lv-boat-title">Where would you put the crew?</h2>
          <p>In <i>Ingressing Minds</i>, Levin asks how the same pattern can take different physical forms. Our hypothesis is that the crew’s feet follow the gunwale, the upper edge of the hull, even where it bends.</p>
          <p><strong>How to test it.</strong> On other panels where we know the hull came first, we measure the distance from the feet to the gunwale. If the feet lie just as close to a straight line joining its ends, the hypothesis loses support.</p>
        </div>
        <figure className="lv-figure lv-boat">
          <input className="lv-toggle" type="checkbox" id="lv-crew" aria-controls="lv-boat-diagram"/>
          <label htmlFor="lv-crew"><span className="lv-switch" aria-hidden="true"/>Show the crew</label>
          <svg id="lv-boat-diagram" viewBox="95 87 1300 560" role="img" aria-labelledby="boat-title boat-desc">
            <title id="boat-title">The boat at Kalnes 1</title>
            <desc id="boat-desc">Detail of the drawing. The switch reveals five crew figures in their recorded positions along the hull.</desc>
            <g className="lv-hull"><Trace element={kalnes.elements.find(e => e.id === hull)}/></g>
            <g className="lv-crew">{crew.map(e => <Trace key={e.id} element={e}/>)}</g>
          </svg>
          <figcaption><strong>Kalnes 1, Østfold.</strong> Hull and crew from the same drawing. The order of carving is uncertain.</figcaption>
        </figure>
      </section>
      <Findings/>
    </article>
  </main>;
}
