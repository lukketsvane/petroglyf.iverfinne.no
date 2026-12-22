import gap from '../../../database/research/results/levin-gap.json';
import records from '../../../database/research/results/levin-registratorpar.json';
import Kantlesar from './kantlesar';
import transfer from '../../../database/research/results/levin-transfer.json';
import specificity from '../../../database/research/results/levin-specificity.json';

const repo = 'https://github.com/lukketsvane/petroglyf.iverfinne.no/blob/main/database/research/';
const fmt = n => n.toFixed(2).replace('-', '−');

export function Skipskant() {
  const {panel_weighted_errors: error, gains, flow, n_panels: panels} = gap;
  return <section className="lv-round" id="skipskant" aria-labelledby="kant-title">
    <h2 id="kant-title">Can we draw the hidden edge of a ship?</h2>
    <p>We hid the middle section of {flow.included} ship outlines at Aspeberget. For each of the {panels} panels, the model learned the curve from the other {panels-1}. We then gave it the two endpoints of the missing section.</p>
    <Kantlesar/>
    <p>The curve beat the straight line on {gains.chord.positive_panels} of {panels} panels. With equal weight per panel, the error fell from {fmt(error.chord)}% to {fmt(error.template)}% of the ship’s span. Whether a carver would restore a damaged boat to this shape calls for a separate test.</p>
    <details className="lv-round-details"><summary>See the results for each of the twelve panels</summary>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/loynd-skipskant.svg"><img src="/levin/figurar/loynd-skipskant.svg" width="720" height="780" alt="One ship outline held out for testing and the gain over a straight line on each of twelve panels." loading="lazy"/></a>
      <figcaption>With equal weight per panel, the error for the learned curve was <strong>{fmt(error.template)}%</strong> of the horizontal span. A straight line gave {fmt(error.chord)}% and a curve following the slopes at the endpoints gave {fmt(error.smooth)}%.</figcaption>
    </figure>
    </details>
    <details className="lv-round-details"><summary>Does the curve have to come from a ship?</summary>
      <p>We paired each training ship with a different motif on the same panel, matching width and elongation at the visible ends. This yielded 44 pairs on five training panels. Of the 44 control motifs, 35 were animals. For {specificity.supported_ships} ships we had enough pairs on other panels to test both templates.</p>
      <figure className="lv-figure lv-result-plate"><a href="/levin/figurar/kontrollmotiv.svg"><img loading="lazy" src="/levin/figurar/kontrollmotiv.svg" alt="The ship template and the straight line have almost identical errors. The template from other motifs has a larger error."/></a>
        <figcaption>With equal weight per test panel, the ship template gave an error of {fmt(specificity.panel_weighted_error_pct.ship)}%, a straight line {fmt(specificity.panel_weighted_error_pct.chord)}% and the template from other motifs {fmt(specificity.panel_weighted_error_pct.nonship)}%. The large difference reflects how poorly the control motifs fit. The gain over a straight line was only {fmt(specificity.panel_weighted_error_pct.chord-specificity.panel_weighted_error_pct.ship)} percentage points.</figcaption>
      </figure>
      <p><a href={repo+'levin_specificity_plan.json'}>Analysis plan</a> · <a href={repo+'levin_specificity.py'}>Calculations</a> · <a href={repo+'results/levin-specificity.json'}>Pairs and results</a></p>
    </details>
    <details className="lv-round-details"><summary>Sample, controls and replication</summary>
      <p>Of {flow.ships} ship outlines, we excluded {flow.partial_or_other_depiction} that lacked a record of completeness and {flow.known_or_possible_update} with known or possible reworking. We defined the edge as the outermost part of the outline facing the recorded viewing position. We knew the orientation and span of the full outline in advance.</p>
      <p>We measured vertical error at 19 hidden cross-sections and calculated the root mean square error for each ship. We gave each panel equal weight. Five panels contain just one ship each. All three models used the same endpoints. The local curve also used the slopes just outside the gap. We wrote the analysis plan locally before scoring, using an archive we already knew.</p>
      <p><a href={repo+'levin_gap_plan.json'}>Analysis plan</a> · <a href={repo+'levin_gap.py'}>Calculations</a> · <a href={repo+'results/levin-gap.json'}>Results by ship</a> · <a href="https://doi.org/10.5281/zenodo.22644490">Map data</a></p>
    </details>
  </section>;
}

export function YtreProve() {
  const {primary, calibration, five_km: distant} = transfer;
  const same = transfer.same_geometry_diagnostic;
  return <section className="lv-round" id="andre-felt" aria-labelledby="ytre-tittel">
    <h2 id="ytre-tittel">Does the curve work beyond Aspeberget?</h2>
    <p>The map of the rest of Bohuslän lacks a key piece of information from the first test. It does not say which side of the ship the viewer stood on. We tried to infer this by choosing the smoother of the two visible edges.</p>
    <p>On {calibration.flow.included} ships with a known viewing direction, the rule came within 45° of that direction only {calibration.correct} times. That meant we could not repeat the test of the viewer-facing edge outside Aspeberget.</p>
    <p>We could still test a different claim. For <strong>{primary.ships} ships from {primary.panels} other panels</strong> the error was {fmt(primary.rms.template)}% when we applied the Aspeberget curve to the edge chosen by geometry. A straight line gave {fmt(primary.rms.chord)}%. The curve won on {primary.positive_panels.chord} of {primary.panels} panels.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/andre-felt.svg"><img width="720" height="560" src="/levin/figurar/andre-felt.svg" alt="Errors on 94 panels beyond Aspeberget. The original curve beat a straight line on 41 panels. The curve learned from edges chosen by geometry won on 12." loading="lazy"/></a>
      <figcaption>In a follow-up check, we used the same geometric rule to choose edges for training and testing. The curve learned from {same.train_flow.included} ships on {Object.keys(same.train_panel_counts).length} training panels gave an error of {fmt(same.primary.rms.template)}%. It came closer than the straight line on {same.primary.positive_panels.chord} of {primary.panels} panels.</figcaption>
    </figure>
    <details className="lv-round-details"><summary>Sample and direction checks</summary>
      <p>We excluded the 95 known Aspeberget ships from the regional test. Of 746 records, we also excluded 40 with annotations, 74 near the training area and 280 with too low a length-to-width ratio. We fixed the curve from the twelve original panels before scoring.</p>
      <p>We required at least 40 ships with known directions and at least 75% correct with equal weight per panel. We had {calibration.flow.included} ships and reached {Math.round(100*calibration.by_panel_accuracy)}%. More than five kilometres from the training ships, the curve gave an error of {fmt(distant.rms.template)}%, compared with {fmt(distant.rms.chord)}% for the line. This distance separates sites in the archive. The reach of a correction is still unknown.</p>
      <p><a href={repo+'levin_transfer_plan.json'}>Analysis plan</a> · <a href={repo+'levin_transfer.py'}>Calculations</a> · <a href={repo+'results/levin-transfer.json'}>Directions and errors by ship</a> · <a href="/levin/maalingar.json">Download all measurements</a></p>
    </details>
  </section>;
}

export function Registratorpar() {
  const [tossene, tanum] = records.sites;
  return <section className="lv-round" id="registratorpar" aria-labelledby="reg-title">
    <h2 id="reg-title">Two teams traced the same ships</h2>
    <p>At Tossene 114:1 we identified the same pair of ships on two sheets. A ring by the stem, a figure above the boat and three cup marks identify the group. Setting one keel horizontal on each sheet lets us compare the slope of the other.</p>
    <figure className="lv-figure lv-result-plate">
      <a href="/levin/figurar/registratorpar.svg"><img src="/levin/figurar/registratorpar.svg" alt="Keel profiles from four sheets. At Tossene the slope changes sign between sheets. At Tanum it stays almost the same." loading="lazy"/></a>
      <figcaption><strong>Tossene 114:1.</strong> The angle changed from {fmt(tossene.sheets[0].signed_angle_deg)}° in 1969 to +{fmt(tossene.sheets[1].signed_angle_deg)}° in 2002. At <strong>Tanum 450:1</strong> the difference was only {fmt(tanum.change_deg)}° between 1971 and 2016.</figcaption>
    </figure>
    <p>A dashed dividing line between the ships on the older Tossene sheet suggests that their placement on paper could explain the difference. Rotating the entire sheet cannot account for it. We chose these two panels deliberately to show how widely the results can vary. They tell us little about how often this happens.</p>
    <details className="lv-round-details"><summary>How we checked the angle</summary>
      <p>We traced the keel edge in the original images and varied the ink threshold, the filling of small gaps and the length of the measured section. The angle at Tossene changed sign in all 27 configurations. The recorder, year and sheet material all changed together. We also do not know whether the second team saw the first sheet.</p>
      <p><a href={repo+'results/levin-registratorpar.json'}>Sheets, coordinates and angles</a> · <a href={repo+'levin_registratorpar.py'}>Calculations</a></p>
    </details>
  </section>;
}
