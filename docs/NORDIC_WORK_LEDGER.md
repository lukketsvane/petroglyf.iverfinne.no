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
