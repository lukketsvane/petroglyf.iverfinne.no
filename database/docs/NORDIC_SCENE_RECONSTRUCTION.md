# Nordic scene reconstruction

## Objective

Reconstruct each documented Nordic rock-art panel and its constituent motifs as separate, source-linked vector objects. Preserve full source-frame coordinates, partial boundaries, overlaps, independent motif membership, and the distinction between source evidence and interpretation. Do not assume that figures sharing one source frame were carved together.

## Local research outputs

- `data/helleristninger-com/`: source snapshot, URL inventory, cached source images, candidate compositions, individual fragment SVGs, and the Alta and Holtaas pilot groupings.
- `data/nordic-scene-candidates/`: deduplicated country-level source inventory, recovered archival source report, candidate compositions, fragment-level geometry, and validation results.
- `data/nordic-scene-candidates/shfa-unarchived-drawings.json`: remaining eligible drawing records from the local SHFA catalogue snapshot.

The source catalogue is a coverage denominator for this local archive, not a census of Nordic rock art. A downloaded drawing can contain multiple panels; a panel can appear in multiple sources. The website inventory includes illustrations, comparative plates, photos, maps and annotations. Do not count these as archaeological scenes.

## Reproduction

Run from the repository root using a Python environment with Beautiful Soup, OpenCV, NumPy, Pillow and CairoSVG installed.

~~~powershell
python scripts/ingest_helleristninger.py --download
python scripts/trace_helleristninger_candidates.py
python scripts/interpret_helleristninger_pilots.py
python scripts/trace_nordic_scenes.py
python scripts/recover_nordic_drawings.py --limit 1000
python scripts/trace_nordic_scenes.py --limit 1000
python scripts/inventory_shfa_drawings.py
python scripts/check_nordic_scene_candidates.py
python scripts/verify_pixel_exact_scenes.py
~~~

The ingestion scripts retain source checksums and URLs. Archive recovery accepts only byte-identical, previously recorded CC BY 4.0 SHFA files. Source snapshots and generated assets remain local; the new candidates are not automatically admitted to the public atlas.

## Quality and interpretation

A connected ink region is a candidate fragment, not necessarily a motif. Different motifs can touch; one motif can consist of many disconnected marks. Captions, numbering, source highlighting, page borders, modern paint, and photo texture need separate treatment. Source colour is not evidence of a carving date or archaeological authorship. The two pilots include manually selected candidate groupings and a four-part pixel partition of the central Alta boat. Contact boundaries are provisional.

Structural verification checks SVG paths, IDs, source frame dimensions and bounding boxes. Render comparisons measure overlap with the extracted binary mask, not the original rock surface. Pixel-exact SVGs reproduce that mask using independently addressable pixel-run paths, but do not improve the underlying archaeological interpretation. Low raster overlap, unclear source evidence, missing source bytes, high foreground occupancy, and unresolved licensing are blockers to public inclusion.

Before publication, manually remove non-motif annotation, reconcile disconnected and overlapping motifs, compare to primary documentation, validate complete panels and their spatial relationships, and record rights and attribution. Use the existing scene schema in `docs/SCENES.md` for reviewed observations rather than promoting raw candidate fragments directly.

## Consolidated development snapshot

The historical ingestion, tracing and candidate-review scripts are retained for reproducibility. Use the shared source claims and publication protocol in PROJECT_COORDINATION.md before running any source-changing operation. These tools are not an alternative production pipeline. Do not rerun historical scripts against existing output directories.

Bro 9:1 and Bro 10:1 retain their original source-reviewed local draft manifests and reproduction scripts (Bro 9:1 has only trailing blank lines normalized) under research/scene_reconstruction/. They contain 13 and 12 provisional regions respectively, not accepted milestone entries. Their local SVG checksums match the handoffs. The raw source images, working SVGs and overlays remain local until verified Figma synchronization and submission. The reproduction scripts preserve their original CYGNUS paths and are not automatically invoked.

The native-mask comparison tools are retained with a shared-root lookup for the benchmark. The six synthetic regression checks passed; run the full benchmark only with the referenced local source evidence available. Archival licence metadata is not a licence assigned to the project drawings.
