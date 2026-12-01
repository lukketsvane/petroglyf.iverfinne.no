# Nordic reconstruction work ledger

## Operating rules

Use English. Read the current scene specifications and data policy before changing geometry. Work in bounded batches, preserve source hashes and coordinates, and keep candidate extraction separate from visually reviewed motifs and publication-ready records. Check the current Git state and other agents' work before editing; never force-push or overwrite their changes. Do not use paid services without separate authorization.

The recurring continuation task uses this ledger and the live local manifests as checkpoints. Each completed batch records sources, actual geometry changes, verification, unresolved issues, and the next actionable batch.

## 2026-12-01 / NR-001: source recovery and extraction

- Website inventory: 93 images downloaded, 359 site entries, 316 distinct linked URLs.
- Nordic catalogue snapshot: 7,003 unique sources, 3,936 existing source compositions in Norway, Sweden, Denmark and Finland.
- Restored 677 previously indexed SHFA drawings with byte-identical SHA-256 verification.
- Created 45 website candidate compositions and 655 archival candidate compositions (18 Norwegian, 637 Swedish).
- Extracted 201,644 connected vector fragments across these candidates. These are not verified archaeological motifs.
- 54 archival drawings need manual foreground/polarity/texture review.
- Alta and Holtaas pilots: 19 candidate motif groups, five spatial groupings, and a four-part exact pixel partition of the central Alta boat.
- Structural QA: 700 compositions checked, zero structural errors.
- Initial ordinary polygon raster sample: some weak overlaps; minimum 0.35316. Latest sample minimum 0.44981. Pixel-exact fallback passed all six initial sampled masks. Mask fidelity does not establish fidelity to ancient rock art.
- Public atlas admission: none of these new candidates yet.
- Local artefacts: data/helleristninger-com/, data/nordic-scene-candidates/, and scripts described in NORDIC_SCENE_RECONSTRUCTION.md.

## Next actionable batches

1. Validate the latest raster QA sample and ensure exact-mask fallback is available where ordinary polygon approximation loses fine detail.
2. Prioritize complete source panels with large numbers of archived motifs, overlapping figures, missing source originals, or the previous extraction cap. Use data/scene-review-queue.csv and the candidate inventory.
3. Review the Alta and Holtaas pilots against the actual source evidence. Separate labels, scale marks, modern colouring, composite motifs and uncertain geometry; record evidence for every grouping.
4. Continue source recovery and actual motif/scene reconstruction for Norway and Sweden, then Denmark, Finland and other Nordic regions. Record missing sources and distinguish known coverage from an exhaustive census.
5. Integrate only verified, appropriately attributed geometry into the existing scene schema and workbench; update tests, the ledger, and publication status.

The linked ChatGPT project conversation was not readable through the connected browser. The current repository and confirmed user instructions are the operative sources until that specification is available through an authorized channel.

## 2026-12-01 / NR-002: visual source review and Kalnes reconstruction

- Inspected five checksum-matched Norwegian sources at the legacy extraction cap: shfa_134020 (Ausevik), unimus:UM:13120481 (Vingen), wikimedia_122019441 (Leirfall), shfa_134051 (Kalnes), and shfa_134062 (Evenhus).
- Vingen source is a montage of separate mounted tracings, not a continuous panel. Do not infer spatial relationships from its montage layout.
- Kalnes shfa_134051: 11 independently editable candidate elements and 44 manually authored strokes in native 1377 x 770 pixel coordinates. Separate SVGs and composition SVG rendered successfully; thresholded union differs by only two pixels from the combined rendering.
- A source-contrast-guided alternative reconstructs all 11 candidate silhouettes. All 11 individual SVGs and the composite reproduce their respective extracted masks exactly (IoU 1.0). The minimum overlap with the manually estimated mask is 0.38682; the refinement includes some incidental texture, and neither version is an authenticated groove boundary. Both versions retained locally; no production promotion.
- Source attribution: Dietrich Evers / Tanums Hällristningsmuseum Underslös, via SHFA / University of Gothenburg; CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); https://shfa.dh.gu.se/image/134051. Source SHA-256 d64cb06f1d2ac9fb5bb8fca4da19ae1f354ae4f69508219a2765870bbff71071.
- Re-ran the latest six-plate pixel-exact QA sample; all six passed at mask IoU 1.0.
- Local outputs: data/nordic-scene-candidates/NR-002/; scripts/trace_kalnes_scene.py and scripts/refine_kalnes_scene.py reproduce the candidate geometry.
- Next: Leirfall III C numbered panel, beginning with manual identification of source annotations versus motif marks. Ausevik and Evenhus rubbings require source-guided tracing rather than naive global thresholding. Kalnes requires additional boundary refinement and comparison with primary documentation before publication.

## 2026-12-01 / NR-003: Leirfall III C, middle and lower panel

- Source: wikimedia_122019441, Sverre Marstrander, Leirfall III C tracing (1967), recorded public domain, https://commons.wikimedia.org/wiki/File:Leirfall_III_C_kalkering_1967.jpg. SHA-256 a6d66848ef42f996e79d95839197aea364325d50c3cb3e9801c5dc8c7b238133 matched the archived file.
- Native source frame: 2073 x 2414 pixels. Selected regions manually against five source crops, using explicit exclusion regions for printed label marks. Extracted source ink with a grayscale threshold of 165; exported pixel-exact vector silhouettes in source coordinates, with independently editable elements and source labels in metadata.
- Produced 125 candidate elements: 104 labelled entries and 21 unlabelled marks or mark groups. Visible labels 174–277 are represented except 267, which was not located in the inspected regions; the plate appears to repeat 269, so its two objects have distinct IDs. Source-numbered groups need not correspond to a single carving.
- Corrected visible number-edge contamination in overlay review and reduced duplicate selected pixels from 1,505 to 883. Recorded 28 unresolved source contacts (largest 122 pixels, 256/263). No chronological or semantic relations inferred from proximity. Some boundaries, unlabelled marks, and small residual annotation fragments may remain uncertain.
- Validation: all 125 individually cropped SVGs and the full-size partial composition rendered with IoU 1.0 against their respective selected masks; source checksum matched; unique element IDs and source-label accounting checked; Python compilation passed. This verifies rendering of selected ink, not archaeological interpretation.
- Reproduction: python scripts/trace_leirfall_scene.py. Local outputs: data/nordic-scene-candidates/NR-003/a6d66848ef42f996e79d95839197aea364325d50c3cb3e9801c5dc8c7b238133/ (partial-composition.svg, scene.json, per-element SVGs and local overlays). No raw source files or unreviewed atlas changes committed.
- Next: continue Leirfall III C with the upper and central regions, source numbers 1–173, then combine the candidate batches in native coordinates and review omitted and touching marks. Do not claim a complete panel until these are resolved.


## 2026-12-01 / NR-004: Figma round-trip and contribution review

- Synced Leirfall III C (125 partial-panel candidates) and Kalnes 1 (11 provisional candidates) into the shared Figma tracing review page. The 136 independently editable vector layers retain their stable names and native source coordinates. Both locked archival reference compositions retain 24 paths each. The source boards retain attribution, URL, checksum, native dimensions, uncertainty and contributor status.
- Figma review boards: Leirfall `6:2` (candidate `6:8`, 2073 × 2414); Kalnes `6:13` (candidate `6:19`, 1377 × 770). File: https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2
- Figma candidate exports passed unique-ID, native-viewBox and repository submission validation. Rendering each Figma export against its compact local candidate yielded IoU 1.0 and zero differing mask pixels for both panels. These checks establish transfer fidelity, not archaeological authenticity. Neither candidate is approved or published.
- Leirfall export SHA-256 `c5b6a13d0567a6211a096c0b14f443dc6bd784344caf3e706974ffafcd372bfb`, submission `3ca077b90da147d1a0dd9a20`; Kalnes export SHA-256 `901ffc3a2d77191ffb5ac0cce863993510a062435138ea5b0493dff7e15e9016`, submission `39ace31b78cdef3da748a9fa`. Local artifacts: `data/figma-review/NR-004/` and `data/figma-review/submissions/`.
- Next: use the existing Leirfall candidate frame to review upper and central source labels 1–173, preserving existing contributor edits. Keep the 28 unresolved contacts and the missing 267 explicit. Advance to Ausevik and Evenhus source-guided reconstructions when ready. Always inspect current Figma edits and Git status before proceeding.


## 2026-12-01 / NR-001 Figma pilot synchronization

- Uploaded the unchanged local Alta and Holtaas pilot composition SVGs and SHA-256-matched source JPGs to the shared Figma review page. Placed them in separate source-specific review boards without modifying prior boards or contributors' layers.
- Alta: [review board](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=8-2), candidate 7:196, locked source 7:792, 934 x 1042 px, 87 named editable groups and 93 vector layers.
- Holtaas: [review board](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=8-11), candidate 7:377, locked source 7:793, 1870 x 1512 px, 204 named editable groups and 210 vector layers.
- Verification after placement: every original SVG group ID present exactly once, zero missing or additional groups, each group contains editable vectors, native frame sizes match the source images, and source image frames are locked. Inspected rendered Figma board screenshots. This is structural and visual import verification, not a pixel-exact round-trip or archaeological approval.
- Both boards are candidates. Holtaas retains source annotations and unresolved fragments; Alta retains uncertain contact boundaries. Rights for public release of the website-source images have not been verified. No production atlas geometry was changed.
- Continue from the latest shared Figma review contributions; do not replace these boards with stale local files. The remaining bulk extraction inventory is not a verified reconstruction backlog.


## 2026-12-01 / NR-001 Alta alternate partition synchronization

- Added the four previously reconstructed boat parts to the existing Alta source board, without replacing its 87-group main candidate or locked source reference. Source composition ID e060c149b2ea129d; source SHA-256 e060c149b2ea129d5434d17d48b9b8f30c7140914caa807468544a06318f3cd5.
- Alternate panel 9:19; [editable native frame 9:22](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=9-22), 934 x 1042 px. Four individually editable paths: bow-and-archer, raised-object, standing-anthropomorph, boat-hull-and-unassigned-contact-regions.
- Exported the Figma frame with IDs and compared each path and the combined mask at native resolution against the local SVGs. All four and the union: IoU 1.0, zero differing pixels. Export SHA-256: a612b474678adb11319c2d7da189607a05e40e192e6b56460fe8c3803327b3c7. Local QA: data/figma-review/sync-pilots/alta-boat-parts-qa.json.
- Candidate only: exact transfer of the proposed partition, not archaeological validation. Keep the alternate separate from the parent composition; do not count both as distinct finds. No production geometry changed.


## 2026-12-01 / NR-002 and NR-003 source comparison synchronization

- SHA-256 verified both original archival JPGs against the source catalogue and uploaded them unchanged to the existing review boards. Preserved existing candidates, archived reference vectors, and concurrent contributions.
- Leirfall III C: board 6:2, locked original plate 9:152 (2073 x 2414 px), existing candidate 6:8 retains 125 editable vectors. https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=6-2
- Kalnes 1: board 6:13, locked original rubbing 9:129 (1377 x 770 px), existing candidate 6:19 retains 11 editable vectors. Imported the earlier manual centerline alternative into 9:153, preserving all 11 named motif groups and 44 editable vector paths. https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=6-13
- Verified native dimensions, group IDs, vector counts, locks, and existing candidate counts after placement. Inspected the rendered Kalnes comparison board. Manual estimated widths and incomplete source coverage remain provisional; this is a structural synchronization, not new archaeological approval or a new round-trip raster check.
- No production geometry changed. Next: source-based refinement and the remaining Leirfall upper-panel regions. Do not overwrite the other agents' new Alta and Tanum contributions.


## 2026-12-01 / NR-005: Leirfall III C upper and middle panel extension

- Extended the existing Figma candidate 6:8 (board 6:2) with 89 independently editable vectors: 84 numbered source entries (2–65, 90–103, 105–110) and five unnumbered candidate marks. Total: 214 elements; all 125 previous vectors retained unchanged. Source reference and original plate remain untouched. https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=6-8
- Source `wikimedia_122019441`, SHA-256 `a6d66848ef42f996e79d95839197aea364325d50c3cb3e9801c5dc8c7b238133`; native 2073 x 2414 px. Visually selected source masks and inspected overlays; corrected visible printed-number contamination. Forty-two new unresolved selection-contact pairs (2,219 recorded overlap pixels) remain provisional, in addition to 28 previously recorded contacts; zero mask intersection between the previous and new batches. No archaeological relationship or approval inferred.
- Reproduction: `python scripts/trace_leirfall_upper.py`; all 89 individual mask renders and composition render passed, and script compiles. Candidate SVG SHA-256 `21deef4462f70f1a3bcd82f6807c18dba4b00126351cfe4715620839a1ad4a03`.
- Figma export verified against the union of previous and new candidate masks: IoU 1.0, zero different pixels, 214 unique IDs; attributes of all 125 previous exported paths identical. Figma export SHA-256 `40cf723e274fbf86880d644806589e7428b9d11da2b88f4f2c35707858461187`; validated candidate submission `10d39dde912b742f6217efd5`. Local batch: `data/nordic-scene-candidates/NR-005/`.
- Next: review labels 66–89 and 111–173; investigate 1, 104 and 267, then resolve selection contacts and review residual marks. Preserve all Figma contributor edits. No public atlas geometry promoted; full panel coverage and archaeological authenticity remain unverified.


## 2026-12-01 / NR-AUSEVIK-001: partial groove reconstruction

- Recovered and inspected the catalogue-matched Ausevik rubbing, shfa_134020, Dietrich Evers / RockCare/THu via SHFA / University of Gothenburg, CC BY 4.0. Source https://shfa.dh.gu.se/image/134020, SHA-256 8ed60a3ee0d7fdb5aa438617a10c6d81837a2d4194862777fe743f4bfbd99928, native frame 2500 x 2141 px.
- Selected 10 upper and middle groove groups using visually guided stroke corridors and source-local pale contrast. Independently editable vectors preserve the selected binary masks exactly. They are provisional geometric groups, not 10 confirmed archaeological motifs. The lower and left regions are incomplete, and 4,868 overlapping selected pixels remain unresolved.
- Figma board 13:14, locked original source 13:2, editable candidate 13:3: https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=13-14
- All ten local individual SVG renders and the combined mask passed exact raster comparison. The Figma-exported composition also matched the local selected mask: 348,328 foreground pixels, zero differing pixels, IoU 1.0, native viewBox 0 0 2500 2141. Export SHA-256 72d575ea131e4365a28018cfe8b161d7e4472c1317b6a63d1bf13ee8e734a66c. Visually inspected the source overlay and Figma comparison screenshot.
- Reproduction: scripts/trace_ausevik_scene.py. Local evidence and exports: data/nordic-scene-candidates/NR-AUSEVIK-001/. The transfer is verified, not the archaeological interpretation or a complete groove tracing. No production atlas geometry changed.
- Continue the remaining lower and left regions from the current Figma candidate, preserving contributor changes. Another agent was actively extending Leirfall, so this batch used a distinct source.


## 2026-12-01 / VALLA-23-1-A: source-based Swedish reconstruction

- Source: SHFA shfa_110668, Valla Tossene / Tossene 23:1, surface A, Sweden; https://shfa.dh.gu.se/image/110668. Recorded attribution: Sven-Gunnar Brostr?m and Kenneth Ihrestam / Stiftelsen f?r dokumentation av Bohusl?ns h?llristningar, via SHFA / University of Gothenburg; CC BY 4.0. Archived original SHA-256: 8e9665770efa2d29951f91938155dd01948db0b7f118725161e91669f7afece8.
- Visually inspected the original 8170 x 5813 px plate and numbered dark-region overlay. Selected neutral dark ink at grayscale <130 and channel spread <60. Excluded 62 modern header/scale/direction/credit ink components in two inspected source windows; left 22 small components below 55 source pixels unreviewed. Red lines are preserved in the source plate, not silently interpreted as motifs.
- Generated 102 independently editable candidate regions in native source coordinates, with contour holes retained and separate per-region SVGs. Minimum selected-mask IoU 0.985031; area-weighted region IoU 0.990240. The thresholds validate the selected ink, not the archaeological identity. Touching boats, round marks, wheel-like contacts, faint marks and edge marks require interpretation; this is not a complete-panel claim.
- Figma: [review board 14:2](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=14-2); locked original plate 14:7 and [editable composition 14:12](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=14-12). Preserved every existing contributor board. Verified 102 unique vector IDs and native frame dimensions; visually inspected source/candidate comparison.
- Exported the current Figma candidate and verified all 102 individual rendered masks and the full 8170 x 5813 frame against the local candidate: IoU 1.0, zero differing pixels. Figma export SHA-256 440c1d2b70aa3ba857e2b34e70d28867c4030c611f530a3dd3d2cdee283e52ca. Candidate submission 114479c8fc6604e53269e8ed passed repository validation. Local outputs: data/nordic-scene-candidates/VALLA-23-1-A/8e9665770efa2d29951f91938155dd01948db0b7f118725161e91669f7afece8/ and data/figma-review/submissions/. Reproduction: python scripts/trace_valla_tossene.py.
- Next: review uncertain marks, component relationships and the red source lines on the Valla board. Other agents continue their own assigned sources; avoid duplicating their current work. No production geometry changed.


## 2026-12-01 / NR-006: Leirfall III C remaining central regions

- Extended existing Figma candidate `6:8` (board `6:2`) by 89 independently editable vectors, including 86 numbered entries and three unnumbered marks. Total 303 candidate vectors; all 214 previous exported paths retained with identical attributes. https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=6-8
- Source `wikimedia_122019441`, SHA-256 `a6d66848ef42f996e79d95839197aea364325d50c3cb3e9801c5dc8c7b238133`, native 2073 x 2414 px. Inspected source crops and overlays; removed visible printed-label contamination and corrected incomplete oval selections. Candidate numbering accounts for 273 distinct printed numbers out of the range 1–277; 1, 77, 104 and 267 not located or independently resolved. Repeated 269 retains separate IDs. The 303 vectors are candidates, not a count of authenticated carvings.
- Recorded 37 new internal selection contacts (1,746 duplicate mask pixels), plus one cross-batch contact (8 overlapping pixels), alongside the earlier 70 contact records. Residual marks and boundaries remain provisional; no inferred archaeological relations.
- Reproduction: `python scripts/trace_leirfall_central.py`; all 89 individual renders and composition mask checks passed, Python compilation passed. Candidate SVG SHA-256 `529c60d29c52411cfdcf8bbec02852b2e94f4e2b5e74578892010a3cbffc2b5b`.
- Current Figma export: 303 unique IDs, identical attributes for all 214 old paths, union mask IoU 1.0, zero different pixels. Export SHA-256 `114555067774945d77ff4b04147c994404b94b11df7e2c5f146c83ef25b7fca9`; validated submission `622c268ae740ea72d25c56ba`. Local work and QA: `data/nordic-scene-candidates/NR-006/`. Full panel remains pending source-contact and residual-mark review; no production geometry promoted.
- Next: compare residual source ink and review the missing numbers and unresolved contacts. Check other agents' latest Ausevik contributions (commit `d40b640`) before selecting the next source; proceed to Evenhus or another unclaimed panel without duplicating work.


## 2026-12-01 / Figma candidate app handoff

- Inventoried 23 live source review boards and configured SVG export with named IDs on 41 nonempty candidate/review frames and 1,277 vector/group layers. Native devStatus writes were rejected by the Figma connector; the recorded export configuration is the handoff state.
- Added a separate public /reconstructions/ view with a 23-source manifest and seven candidate variants containing 486 independently exportable groups from six sources with eligible recorded reuse terms. Remaining 34 review frames are indexed without public geometry, including unverified rights or unresolved ink. No raw source images are published; candidate status remains explicit.
- Exported the latest available Figma snapshot, including the 303-layer Leirfall candidate, native-size Valla and all 46 Fossum vector groups (including tiny fragments omitted by the standard Figma renderer).
- Local static build and browser checks passed for all seven exported SVG hashes, native dimensions, unique element IDs, element isolation, restricted-source behavior and mobile width. The public snapshot does not replace archived geometry or constitute archaeological approval.
- Reproduction: scripts/export_figma_reconstructions.py; tests/reconstruction-view.mjs; docs/FIGMA_REVIEW.md. Refresh the inventory and current Figma exports before the next deployment.


## 2026-12-01 / NR-EVENHUS-001: source-guided groove reconstruction

- Source: SHFA `shfa_134062`, Evenhus / Askeladden 63778, Norway; Dietrich Evers / Tanums Hällristningsmuseum Underslös via SHFA / University of Gothenburg, CC BY 4.0. https://shfa.dh.gu.se/image/134062. Original SHA-256 `fc1ddada445763d475b0e74339599ceabfad77785563b47f7d8fca37299bba59`, native 2750 × 2047 px; checksum verified.
- Reconstructed 11 provisional groove groups from visually guided source-pale selections, including the broad outline, internal loop, descending and branching marks. Inspected the source overlay and refined the lower selection corridor. There are 21 unresolved pairwise contacts and 74,127 duplicate selection pixels; the groups are not authenticated separate carvings. Faint source areas and incidental texture remain uncertain.
- [Figma review board 17:2](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=17-2): locked original 17:8, [editable candidate 17:9](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=17-9), and locked legacy reference 17:10 (24 archival vector regions). Preserved other contributors' boards and native coordinates. Inspected the rendered source/candidate/reference comparison.
- All 11 individual SVGs and the combined source-selected mask rendered exactly. Current Figma export retained 11 unique IDs and all 632,391 foreground mask pixels: individual and combined mask IoU 1.0, zero differing pixels. Export SHA-256 `fab6fe60cf989a1ebfb3e84a1f1df47838d79dc6e71f196eafbfd49fb8ba665a`. Candidate submission `83f1c05356fb9c4b57d90304` passed repository validation. Reproduction: `python scripts/trace_evenhus_scene.py`; local output `data/nordic-scene-candidates/NR-EVENHUS-001/`.
- The transfer is verified, not archaeological authenticity or panel completeness. No public snapshot or production atlas geometry changed in this batch. Next: inspect remaining source marks and uncertain contacts, then select the next unclaimed large panel in the live Figma review queue; coordinate with other agents and preserve their contributions.


## 2026-12-01 / TANUM-65-1: source-based Swedish panel reconstruction

- Source: SHFA `shfa_110450`, Tegneby Skatteklåvan / Tanum 65:1, Sweden, RockCare / SHFA via University of Gothenburg, CC BY 4.0. https://shfa.dh.gu.se/image/110450. Source SHA-256 `b6a8b964c77aba9668c1fdb913358a3dc042b793559269aea4c68f895a302934` verified; native 3307 x 3937 px.
- Selected neutral dark ink with gray <145 and channel spread <60; visually inspected source overlay. Excluded 18 modern title/scale/direction components in two source-confirmed windows, and retained 51 components smaller than 20 source pixels for review. Red documentation lines remain in the locked source reference. Created 165 independently editable connected-region candidates, not 165 authenticated carvings. Minimum selected-mask IoU 0.985083; area-weighted IoU 0.990482. Motif contacts, faint marks and small regions require further interpretation.
- Figma: [review board 19:263](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=19-263), locked original 19:13, [editable candidate 19:14](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=19-14), locked 24-region legacy reference 19:180. All 165 stable IDs and native positions preserved; source and candidate comparison retained.
- Figma SVG round-trip: 165 unique IDs, native viewBox unchanged, combined mask IoU 1.0 and zero differing pixels. Export SHA-256 `6c8c7c18e7f362969a28a5bc75e3dbbb1869a8bded9eb6bf8f426900d89ec53f`; candidate submission `4f0fc20ab5ea43ceb19fd544` passed repository validation. Reproduction: `python scripts/trace_tanum_65_1.py`; outputs `data/nordic-scene-candidates/TANUM-65-1/`.
- No archaeological approval or production promotion claimed. Next: review unresolved red-line boundaries and small marks and select the next unclaimed large panel; the separate Borg work is already in progress, so avoid duplicating it.


## 2026-12-01 / BORG-PLATE-7-2: source-guided Swedish reconstruction

- Source: SHFA shfa_115523, Borg, Norrk?ping, Sweden; https://shfa.dh.gu.se/image/115523. Recorded attribution: Sven-Gunnar Brostr?m and Kenneth Ihrestam / SHFA, via University of Gothenburg; CC BY 4.0. Original SHA-256 2bdce3134995c471d316310137c907463ea5de39ac9ae755d57ca704ff8c8f39, native 2445 x 3543 px. The printed plate says Borg RA? 7:2, but the catalogue labels it Borg 7:1. Identity is unresolved; preserve both identifiers and withhold geographic assignment.
- Inspected the checksum-matched full plate, numbered dark-component overlay and magnified source details. Selected 58 components in 57 candidate regions, retaining the two separated segments of the visually continuous upper boat as one group without inventing a bridge. Excluded survey axes, border, printed annotations, scale, and selected dotted damage-outline marks from the candidate; the damage contact on boat region 89, other touching marks, small omitted components and edge marks remain unresolved. Source-plate arrangement is not proof of one physical panel.
- Geometry: native coordinates, separate named element SVGs, holes preserved; minimum selected-mask IoU 0.994521, area-weighted region IoU 0.999626. This establishes fidelity to selected ink, not authenticated motif identity or completeness.
- [Figma review board 19:2](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=19-2), locked source 19:7, [editable candidate 19:205](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=19-205). Original dimensions retained, all 57 unique paths independently editable. Existing contributors' boards preserved.
- Current Figma export was validated against every individual local region and the full source frame: IoU 1.0, zero differing pixels. Export SHA-256 32974d7df6e69fa1f6c89b7c3ce9471550670c0945cfc205df0d386ba5c54ca2; candidate submission 31380776a0e2d9bd223236d4 passed repository validation. Reproduction: python scripts/trace_borg_plate.py. Local outputs: data/nordic-scene-candidates/BORG-PLATE-7-2/2bdce3134995c471d316310137c907463ea5de39ac9ae755d57ca704ff8c8f39/ and data/figma-review/submissions/.
- Next: reconcile the Borg 7:1/7:2 identity using authoritative source records and review unresolved contact boundaries. Keep this geometry in the Figma review queue; no public atlas geometry or geographic record was changed.


## 2026-12-01 / Figma candidate app handoff: Evenhus, Borg, Tanum 65:1

- Refreshed the live Figma inventory and configured 256 additional SVG export settings. The snapshot contains 26 source boards and 47 nonempty export-configured frames.
- Published three additional candidate compositions: Evenhus (11 groups), Borg (57), and Tanum 65:1 (165). Current Figma SVG downloads retained all 233 groups and native dimensions. Borg remains a source-plate candidate with conflicting catalogue/plate identity; no geographic assignment is made.
- Public preview now contains 10 candidate variants and 719 independently exportable groups; 37 review frames remain indexed without public geometry. The new Ausevik website-source variants remain withheld pending reuse-rights review.
- Local production build and reconstruction browser tests passed. No raw plates or archaeological approval were added.


## 2026-12-01 / TANUM-66-1: source-selected draft, pending Figma sync

- Source: SHFA shfa_113940, Tegneby Skatteklovan / Tanum 66:1, Sweden; https://shfa.dh.gu.se/image/113940. Recorded attribution: Torsten Hogberg / THu/RockCare via SHFA / University of Gothenburg; CC BY 4.0. Verified source SHA-256 e0fd6739bcb91e38890a66c462ae8e6c0cf475f0e89ee73e8138686aa3eb9476; native 2554 x 2863 px.
- Inspected original and blue selection overlay. Selected neutral dark ink (gray <145, channel spread <60), retaining 814 separate connected-region candidates with native positions and holes; five regions smaller than 20 source pixels remain unreviewed. No modern printed labels or scale were evident in the inspected plate. Assembled source-sheet seams interrupt boats and other regions; recorded 130 possible cross-seam pairs using approximate seam positions and overlapping bounding-box y intervals, not motif identifications or confirmed contacts. No gap bridging. Faint marks, contacts and edge fragments remain uncertain.
- All individual region mask comparisons and the composition-versus-union-of-rendered-regions check passed. Minimum selected-mask IoU 0.9850107; area-weighted IoU 0.9926274. Composition SHA-256 22427f8ea244f1a39c659bc8ff72c4039ff7903e19a7ce29263d3d45c11570e7. Reproduction: python scripts/trace_tanum_66_1.py; local draft data/nordic-scene-candidates/TANUM-66-1/e0fd6739bcb91e38890a66c462ae8e6c0cf475f0e89ee73e8138686aa3eb9476/ (814 separate SVGs, composition, overlay, scene manifest and 11 Figma import chunks).
- Figma review page 3:2 was readable; no existing shfa_113940 board or unresolved comments were returned. Installed Figma editing skill lookup failed and the skill listing was empty. No Figma geometry or review status was changed; no Figma board ID, export hash, or validated submission yet exists for this draft. The manifest is explicitly pending_figma_sync; no public geometry promotion.
- Next: retry the Figma skill, recheck page 3:2 and concurrent contributions, synchronize the complete candidate and immutable source reference, verify round-trip masks and submit through research.figma_review. Then review unclaimed Norwegian Vingen / Hjemmeluft source records, including source terms and archival overlap. Do not duplicate the separate Ausevik or Borg work.


## 2026-12-01 / TANUM-66-1: Figma synchronization and app handoff

- Synchronized the checksum-verified original plate and 814 source-selected regions to [Figma review board 22:822](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=22-822). Locked source 22:2; [native candidate 22:3](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=22-3), 2554 x 2863 px, with SVG export configured on all 814 independent vector layers and the composition.
- Current Figma export retains all 814 original region IDs, zero missing or extra IDs, and exactly matches the local selected composition mask (822,553 foreground pixels, IoU 1.0, zero differing pixels). Export SHA-256 ccb45f9edaa14ad593e2f27bab1afdeae4e37b55842047a2a22c9cfcb1e1fc73. Local QA: data/nordic-scene-candidates/TANUM-66-1/e0fd6739bcb91e38890a66c462ae8e6c0cf475f0e89ee73e8138686aa3eb9476/figma-roundtrip.json.
- Refreshed the public reconstruction preview using current Figma geometry and recorded CC BY 4.0 attribution. The snapshot contains 27 source boards, 50 configured nonempty review frames, 11 publicly exportable candidate compositions and 1,533 editable groups. Configured the additional Bogge review frames without modifying their geometry; they remain withheld from public geometry export pending reuse-rights review. The local production build and browser checks passed.
- Candidate only. The assembled source-sheet seams and 130 possible cross-seam pairs remain unresolved. The 814 connected regions do not establish a motif count or archaeological approval. No raw source plate or geographic attribution was added to the public atlas.


## 2026-12-01 / BORG-PLATE-7-2: historical identity review and human-spear partition

- Consulted the published documentation by the original survey authors, Sven-Gunnar Brostrom and Kenneth Ihrestam, H?llristningar i Borg del 3: Ra? nr 7 och 10 (https://www.academia.edu/64366699), covering documentation in 2013-2015. Their panel B, historically designated Borg 7:2, is described as containing 11 boats, 25 animals, one human, one spear, five indeterminate figures, ten fragments and four cup marks. The distinctive spear-bearing figure, boats and animal group corroborate the printed plate label. Retain the imported Borg 7:1 identifier and source hash; the current registry crosswalk and exact panel coordinates remain unverified. The report counts are not a one-to-one validation of the 57 candidate regions.
- Source-guided alternate partition of the existing new-borg-plate-spear-bearing-human composite: 5,787 pixels assigned to visible spear segments, 18,372 to the proposed human body and 519 to unresolved contact ink. Selected junction windows intentionally retain ambiguous ink as a separate region. The three masks are disjoint and their union equals all 24,678 rendered pixels of the parent, without invented geometry. Preserve the original composite; do not count both parent and partition as distinct archaeological finds.
- Added [alternate native frame 22:818](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=22-818) to the existing Borg board 19:2, with the report reference and explicit review status. Three individually editable vector paths retain native 2445 x 3543 source coordinates. Original candidate 19:205 retains all 57 existing named groups. Review colors identify visible spear, proposed body and unassigned junction ink.
- Verified the Figma export of each of the three parts and their union against the local candidate at native resolution: IoU 1.0 and zero differing pixels. Export SHA-256: 18ca8d615de398d9a2d9c9687bcae2a0a7ba22c362c5fd87c0420c8578749dfd. Reproduction: python scripts/partition_borg_spear.py. Local evidence and SVGs: data/nordic-scene-candidates/BORG-PLATE-7-2/2bdce3134995c471d316310137c907463ea5de39ac9ae755d57ca704ff8c8f39/spear-partition/. This is a provisional alternate partition, not archaeological approval. No production atlas coordinates or public reconstruction geometry changed in this batch.


## 2026-12-01 / Figma candidate app handoff: Vingen and Borg partition

- Inspected current Figma contributions and retained the already synchronized Tanum 66:1 candidate (814 groups). Configured five additional SVG export settings and refreshed the inventory: 28 boards, 55 nonempty candidate/review frames.
- Added Vingen, Universitetsmuseet i Bergen, source unimus:UM:13120481, 17 candidate source-label groups (19 printed numbers), native 2730 x 1967 px. Source photograph is a montage of mounted rubbings, not a continuous rock panel. The 398-400 boundary remains unresolved. Derived SVGs explicitly retain CC BY-SA 4.0 with source attribution and licence URL; no archival photograph is published.
- Added the three-part Borg human/spear alternate partition (Figma 22:818), separate from its existing 57-region composition. Preserved blue spear, black proposed body and orange unassigned junction ink. The parts are not three new archaeological finds, and no geographic assignment is made.
- Fresh Figma exports for both additions match every individual local mask and the combined mask with IoU 1.0 and zero differing pixels. The new snapshot includes 13 public candidate variants and 1,553 independently exportable groups; 42 review frames remain indexed without public geometry. Updated the variant label to distinguish alternate partitions from manual alternatives. Local production build and reconstruction browser tests passed.


## 2026-12-01 / VINGEN-UM-13120481: source-guided montage reconstruction and corrected Figma export

- Source unimus:UM:13120481, Vingen, Bremanger; Universitetsmuseet i Bergen, CC BY-SA 4.0. https://www.unimus.no/portal/#/photos/f68e949b-fb8d-4ab0-b474-3dd1678de352. Verified original SHA-256 `3f4619ed9136e01526cb968cb97a94891c3cee786a3c3a1d2a4f01b83d923711`; native 2730 x 1967 px. The archival photograph shows separately mounted numbered rubbings, not a continuous physical rock panel. Preserve sheet positions without inferring site-relative placement or chronological relationships.
- Inspected original and mask overlay. Reconstructed 17 source-label groups covering 19 printed numbers (398-400 remain one unresolved contact/attribution group). Excluded printed numbers, scales and confirmed paper-edge marks using source-inspected windows; selected neutral dark source ink (gray <105), minimum component area 22. Fine and faint marks, dots and source-edge boundaries remain provisional. All individual masks and composition checks passed; minimum selected-mask IoU 0.9852157418, area-weighted IoU 0.9953487423. Composition SHA-256 `ccadfc4d3623e04349492afa8f258ea558068f478bcc417beda316d49facc1b3`. Reproduction: python scripts/trace_vingen_um13120481.py. Local draft and evidence: data/nordic-scene-candidates/VINGEN-UM-13120481/3f4619ed9136e01526cb968cb97a94891c3cee786a3c3a1d2a4f01b83d923711/.
- [Figma review board 24:2](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=24-2), locked native archival original 24:3, [candidate 24:12](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=24-12). All 17 independent vector IDs and native dimensions retained; SVG export enabled. Inspected the board screenshot and corrected paper-edge ink in group 371 in-place (node 24:19, 132 pixels removed); remaining 16 Figma exported paths byte-identical by attributes to the first export. No outstanding board comments returned.
- Current corrected Figma SVG: SHA-256 `21ffdb8991e2f59d3c28c044b75b74c93b74244a8bda75c5ed1b53b18ab9aa2d`; individual and combined mask IoU 1.0, zero differing pixels, 342491 foreground pixels. Validated submission `30e8f1e7479404eefe4662b1` supersedes first submission `0aad4000ac078a8e0ea11d8f`. Local QA: figma-roundtrip.json; corrected source-frame export: figma-export-corrected.svg. Raster fidelity is not archaeological authentication.
- Separate app-handoff agent committed a public candidate preview in 5127c5e before the 371 correction. That snapshot is explicitly CC BY-SA candidate geometry, not a reviewed production atlas record; its Vingen geometry is now stale relative to Figma. Do not promote it as approved. Coordinate review of the corrected export and share-alike terms with the app-handoff agent; this batch does not modify that agent's public snapshot.
- Next actionable unclaimed source: unimus:UM:13120497, Vingen, source SHA-256 73128ae21fdbcbca00d3f69acbec78473fa9c847e16e25d9970eed11d8175e54, CC BY-SA 4.0, raw matched, 24 archived regions flagged for review. Inspect archival overlap and original sheet before tracing; withhold public promotion. Bergheim shfa_135287 is already claimed (Figma board 25:13 and active local script), so do not duplicate it. Other agent's branch has ongoing Ausevik and Bogge work.

## 2026-12-01 / BERGHEIM-135287: source-guided rubbing candidate

- Source: SHFA shfa_135287, Hjemmeluft Bergheim / Askeladden 68067-1, Norway; https://shfa.dh.gu.se/image/135287. Dietrich Evers / Tanums Hallristningsmuseum Underslos via SHFA / University of Gothenburg, recorded CC BY 4.0. Verified original SHA-256 1bc78b86b168f7042b4a0c92a95d7a850b0c5499b0f5756d3cf12a59c7ff72ee; native 3000 x 2227 px.
- Inspected both shfa_135287 and shfa_135288 actual rubbings; neither registration nor cross-source motif identity established. Selected ten provisional groove groups using manual outline guides intersected with smoothed pale source pixels. Four overlapping selection contacts retained; edge truncation, texture holes, faint marks and uncertain groove boundaries remain unresolved. No modern labels or scales apparent in the inspected rubbing. Candidate does not establish completeness or separate motif count.
- Local selected-mask minimum group IoU 0.9880592 and composition IoU 0.9918268. Combined antialiased render differed from the union of independently thresholded regions by 62 pixels (IoU 0.9999485); this discrepancy is recorded, not silently discarded. Reproduction: python scripts/trace_bergheim_135287.py. Local source-selected masks, individual SVGs, overlay, manifest and QA: data/nordic-scene-candidates/BERGHEIM-135287/1bc78b86b168f7042b4a0c92a95d7a850b0c5499b0f5756d3cf12a59c7ff72ee/.
- Figma [review board 25:13](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=25-13), locked original 25:18, [candidate 25:19](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=25-19). All ten named vector layers have individual SVG export enabled; native dimensions unchanged. No unresolved page comments at start. Visually reviewed the source/candidate board screenshot and the blue overlay.
- Current Figma SVG round-trip: 10 unique stable IDs, exact native viewBox, individual and combined mask IoU 1.0, zero differing pixels, 1,203,548 combined foreground pixels. Export SHA-256 91740929b64fa4281a4d7c290a7c5c4e618d064bc5044603499e61a5d84863c3; submission 4f45295137ceccc7207f98d6 passed research.figma_review in the existing repository virtual environment (global Python pyarrow/NumPy mismatch). No public promotion.
- Next actionable source: shfa_135288, Hjemmeluft Bergheim adjacent rubbing, only if no concurrent board or claim exists. Preserve separate source checksum and orientation, do not stitch or infer archaeological relationships. Vingen 13120481, Tanum 66:1 and Borg already handled by concurrent runs.\n

## 2026-12-01 / RISHED-ASKUM-67-1: source-guided reconstruction and public candidate

- Source: SHFA shfa_122445, Rished Askum / Askum 67:1, Sweden; https://shfa.dh.gu.se/image/122445. Attribution and recorded CC BY 4.0 retained in the manifest and SVG metadata. Original SHA-256: 00c6dd2c0be46acc4e82c54711ff3c6cacc402ca18579a0cb6b907b0069a95e5; native 6006 x 6743 px.
- Inspected the source, numbered component overlay and individual contact regions. Selected 134 source-ink components into 124 editable candidate regions, including six provisional composite groups. Survey border, labels, scale, direction arrow, thin boundary lines and most stippled damage withheld. The lower long boat retains a damage-outline contact. Unselected and uncertain marks remain documented; no gap bridging or completeness claim.
- Minimum individual selected-mask IoU 0.990343; full selected-mask IoU 0.996953. Composition equals the union of the separately rendered regions. Labels and composite assignments are provisional visual descriptions, not authenticated motif identities.
- Figma [source review board 25:2](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=25-2), locked source 25:7 and [native candidate 25:23](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=25-23). All 124 paths retain unique IDs, dimensions and positions. Round-trip verification: every individual path and full frame IoU 1.0, zero differing pixels. Figma export SHA-256 98a7508b31491ef51266220999d194cff54bac3add9d31c5dcd1f69c8966cc88. Validated submission afccbbe0eb530583186143a6. Reproduce with python scripts/trace_rished_askum.py; local outputs under data/nordic-scene-candidates/RISHED-ASKUM-67-1/00c6dd2c0be46acc4e82c54711ff3c6cacc402ca18579a0cb6b907b0069a95e5/.
- Added only the newly verified public candidate (25-23.svg and 25-23.json) through the existing Figma export pipeline, retaining attribution, original dimensions and candidate_not_approved status; no raw source plate or geographic coordinate changes. Local production build and reconstruction browser tests passed for 14 public variants and 1,677 independently exportable groups. Other public records retained without regenerating their geometry.


## 2026-12-01 / App handoff: Bergheim and corrected Vingen

- Preserved concurrent Rished, Askum 67:1 publication (124 groups). Refreshed the native Bergheim shfa_135287 export (10 groups) and replaced stale Vingen geometry with the corrected Figma export, retaining 17 groups and CC BY-SA 4.0.
- Independently computed SHA-256 of the live isolated native Figma exports and compared with the verified local exports: Rished 98a7508b31491ef51266220999d194cff54bac3add9d31c5dcd1f69c8966cc88; Bergheim 91740929b64fa4281a4d7c290a7c5c4e618d064bc5044603499e61a5d84863c3; corrected Vingen 21ffdb8991e2f59d3c28c044b75b74c93b74244a8bda75c5ed1b53b18ab9aa2d. All exact matches. Prior individual and composition round-trip checks remain applicable.
- Indexed 30 nonempty source review boards with 54 distinct review frames (53 SVG-configured); excluded five temporary transfer wrappers and one empty board under construction. Preserved ongoing N?mforsen candidate without claiming it export-configured. Exporter now requires configuration before publishing candidate geometry.
- Public preview: 15 variants, 1,687 independently exportable groups. 39 frames remain withheld. No previously public variant removed. Local build, asset hashes, native dimensions, element IDs and browser checks passed. These are candidate groups, not independently authenticated archaeological finds.
