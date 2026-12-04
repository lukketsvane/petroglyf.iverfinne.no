# Ei armlengd og tre hundre år: seven tests for public preregistration

Author: Iver Raknes Finne. Written 3 December 2026, before any of the analyses below has been run. Data: the Petroglyf atlas (lukketsvane/petroglyf.iverfinne.no) and Moyano Di Carlo, *Masters of Water and Stone* (Zenodo, doi 10.5281/zenodo.22644490). Seed 20261203. Earlier, locally timestamped plans and all results are in `database/research/helleristingar-som-sinn/` (`preregistrering-3.json` to `-12.json`).

Known before writing: all results reported in the manuscript of 3 December 2026, including the 0.5 m similarity step for Bohuslän ships (descriptive), humans at Aspeberget (R8), cupmark size (T21), ship length (T28) and crew rhythm (T42); the slope frame at Aspeberget (P2); the wheel-type clustering (R9, T12, undecided); the 22 hunter boats marked by an AI assistant (R7); the 112 archive-labelled Stone Age boats oriented blindly with the round-2 up/down templates (61 % of 105 in the nine cells, 51 to 70 %; computed after the fact, no criterion written before); and the three wagons at Aspeberget, whose wheels are drawn as crossed rings (Tanum 12:1) and ringed hubs (Tanum 120:1).

## 1. Blind audit of the hunter boats

Question: do two rock-art archaeologists, blind to the result, accept the boats the AI assistant marked, and does the corner result (R7) hold on the boats they accept?

Material: `validering-fangstbatar.csv` and its contact sheet: the 338 elongated tracings dated before 1800 BC that remain in the atlas, in random order, with no marks. Two raters with published work on Scandinavian rock art each score every candidate as boat, not boat or uncertain, independently, without seeing the AI marks, the form numbers or each other's scores.

Measures: Cohen's kappa between the raters; kappa between each rater and the AI marks (boat versus not boat; uncertain counted as not boat); the share in the nine cells of the boats both raters accept, with the same rotation rule and form numbers as R7.

Verdicts, fixed now:
- marking confirmed: kappa between each rater and the AI at least 0.6;
- corner confirmed: at least 70 % of the jointly accepted boats in the nine cells, and at least 15 percentage points above the animals more than 300 km away in round 5 (23.1 %), with at least 15 accepted boats;
- corner rejected: at most 50 %;
- otherwise undecided.

## 2. The step and the frame outside Bohuslän

Question: do the 0.5 m similarity step and the slope frame hold outside Bohuslän, so that they are not features of one landscape?

Material: ship-like tracings in the atlas more than 50 km from Aspeberget (round 5, groups B and C, after noise removal), each with its sheet and its position on the sheet. No metric scale exists for these sheets, so the sheet stands in for the panel and the nearest neighbour on the same sheet stands in for the short distance. The crew rhythm in centimetres cannot be measured here and is not tested.

Measures:
- step: R = mean dissimilarity (three form numbers, robust scale as in round 6) between each figure and its nearest ship-like neighbour on the same sheet, divided by the mean dissimilarity of pairs from sites at least 50 km apart. Intervals: 95 % by resampling whole sites, 1,999 times. Null: forms shuffled among figures, 1,999 times.
- frame: mean cos(2Δθ) between the long axes of figures on the same sheet, minus the same with angles shuffled between sheets.

Verdicts:
- step: present if R < 0.90, upper interval bound < 1.00 and p < 0.05; absent if the whole interval lies within 0.90 to 1.10; otherwise undecided;
- frame: present if the difference is above 0 with the lower interval bound above 0; otherwise absent.

Run separately for Norway as a robustness check, with the same verdicts.

## 3. Dialect in the wheels at site level

Question: is the wheel-type clustering (R9, T12) transmission between sites, or an artefact of a few sites with many wheels?

Material: the 267 round wheels of R9; sites with at least two wheels.

Measure: Mantel correlation between the Bray-Curtis dissimilarity of site type compositions (1, 4, 8, other rooms) and log geographic distance. Null: site locations permuted, 9,999 times.

Verdicts:
- dialect: r > 0 with one-sided p < 0.05;
- no dialect: p > 0.5;
- otherwise undecided.

Run for all wheels and for Sweden alone.

## 4. The step across recorders

Question: does the 0.5 m step survive when the two figures of a pair come from tracings made by different recorders?

Material: panels in Bohuslän that exist both in Moyano Di Carlo's map outlines and as at least one independent tracing in the atlas by another recorder or campaign. Ships are matched between sources by position after aligning each tracing to the map on at least three shared figures; unmatched ships are left out.

Measure: R(<0.5 m) as in the manuscript, computed twice on the same pairs: once with both ships from one source, once with ship A from one source and ship B from the other. Intervals by resampling whole panels, 1,999 times.

Verdicts:
- recorder ruled out: cross-source R below 0.90 with upper bound below 1.00, and within 0.05 of the same-source R;
- recorder confirmed: the cross-source interval contains 1.00 while the same-source upper bound lies below 0.90;
- otherwise undecided.

## 5. Crew count from the neighbour's rhythm

Question: does the ship grammar predict crew counts better when R3 uses the rhythm of the nearest ship within 0.5 m instead of the global 5.1 cm (the follow-up to T44)?

Material and split: as T44 (BohuslanShips with crew counts, fields split in two halves with the same seed).

Measure: predicted crew = length / rhythm, where rhythm is the median rhythm of ships within 0.5 m on the same field (from the fitting half), else 5.1 cm. Error and rank correlation as T44, both ways.

Verdict: passed if error is at least 30 % below the null model and the rank correlation at least 0.6, both ways; failed if the error reduction is below 15 % both ways; otherwise undecided.

## 6. Same and different phase within an arm's length, paired within panels

Question: is the step a session (same phase) rather than a place (any phase), once panel baselines are removed (the follow-up to T10)?

Material: Aspeberget panels with at least one same-phase and one cross-phase ship pair within 0.5 m.

Measure: per panel, mean dissimilarity of cross-phase pairs minus mean of same-phase pairs within 0.5 m (three form numbers, robust scale); the mean over panels, with intervals from resampling panels, 1,999 times.

Verdicts: session if the lower bound is above 0; place if the interval lies within ±0.05 of the background dissimilarity; otherwise undecided.

## 7. The shape of the step in a second landscape

Question: does the session model, and not neighbour copying or a shared template, reproduce the whole distance curve in a landscape not used so far?

Material: a second mapped landscape with figure positions in metres and phases (to be obtained; not in the repository). Models, priors and fitting as T45.

Verdict, decided jointly over all four distance classes: the session model passes if all four observed classes lie inside its 95 % simulation band while neighbour copying misses at least two; the reverse decides for copying; otherwise undecided.

## Planned but not yet specified

- 3D reading of the 21 reworked ships at Aspeberget (stroke overlap, depth and contact points along the line, after Dubinsky et al. 2023), to test the stroke sequence in the granite.
- 3D reading of panels at Aspeberget to test whether the 0.5 m step follows fissures, quartz veins and glacial striations rather than distance, and to look for faithful re-pecking (groove weathering and depth) on ships whose form did not change.
- A hammerstone experiment: modern carvers peck rows of ships into granite, to test whether a 1.6 cm stroke, a 5.1 cm rhythm and a 0.5 m session step follow from the body and the tool.
