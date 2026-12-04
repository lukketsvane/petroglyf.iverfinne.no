# Nordic scene reconstruction: branch handoff

This branch reconstructs large rock-art source plates and their constituent motifs, using English for all new descriptions. It is independent of the source-ingestion and catalogue work on the shared main checkout.

## Completed batch

The first helleristninger.com snapshot has 93 embedded image records and 359 linked index entries. All embedded images have been visually triaged. Batch 002 contains 17 candidate source compositions (15 Norwegian, two Swedish), 118 visually selected candidate motif groups and 5,538 unresolved connected ink components. An unresolved component is not a count of carvings. Twelve proposed motif regions could not be isolated without risking false segmentation.

Includes Holtås, Alta, Bogge I, Ausevik, Skogerveien, Nämforsen G:1, Kåfjord, Åmøya, Bardal, Leiknes, Tessem, Storsteinen, Ekeberg and Tanum 271:1 surface A. Some sites have multiple source observations. No cross-image identity, physical scale, dates or author attribution are inferred. The final Alta plate includes an inset and is recorded as publication layout rather than an asserted continuous rock panel.

## Reproduce on CYGNUS

Run from this branch worktree with the existing Python environment containing OpenCV, NumPy, Pillow and CairoSVG.

~~~powershell
$project = 'C:\Users\Iver\Documents\GitHub\petroglyf.iverfinne.no'
python research/scene_reconstruction/reconstruct.py build --source "$project/data/helleristninger-com" --output "$project/data/nordic-scenes/reproduced"
python research/scene_reconstruction/reconstruct.py check --output "$project/data/nordic-scenes/reproduced"
python research/scene_reconstruction/render_check.py --output "$project/data/nordic-scenes/reproduced" --report "$project/data/nordic-scenes/reproduced-render.json"
~~~

The recipe and index files are snapshot-pinned. Original images remain in the existing local ingestion archive. Generated SVGs, previews, JSON paths and the checksum manifest are in the ignored data/nordic-scenes/batch-002 directory in the primary checkout. The review-board.png file shows all generated compositions. Each scene contains scene.svg, candidate-motifs.svg, elements.json, scene.json and standalone candidate element SVGs.

## Scientific boundary

- Candidate masks derive from native raster pixels; no rotation, rescaling, speculative missing geometry or reconstruction of hidden strokes is performed.
- Source image SHA-256, URL, original pixel coordinates and explicitly selected regions are preserved. An element path is in scene coordinates with identity affine transform.
- Explicit annotation exclusions and crop bounds are reproducible. Unassigned ink remains separate and may contain labels, cracks, texture or noise. Candidate regions need specialist review too. Colour overlays are retained as separate ink layers where appropriate, not chronological evidence.
- The source website advances disputed artist and chronological hypotheses; those are not adopted.
- Structural validation checks path membership, pixel accounting, native coordinate bounds, file checksums and contour replay. Independent CairoSVG render agreement with the retained mask ranges from 96.16% to 99.90%. These are technical checks, not archaeological validation or source-completeness scores.

## Integration

Use batch-002-index.json and coverage.json for handoff. Match source SHA-256 against the catalogue's sources before adding new source/frame records. Preserve separate observations when identity is unresolved; do not duplicate existing scene geometry or infer archaeological scene membership from proximity. Candidate element records can be mapped into the existing scenes/elements/scene_members schema after deduplication, and unresolved strokes remain a review layer. Do not promote these candidates automatically into the public atlas or Hugging Face release.

## Figma synchronization

The shared [Figma tracing review workspace](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2) is the working authority for contributions and corrections. All 17 Batch 002 source compositions are synchronized, with 118 separately editable candidate vectors and 31 editable compound review-ink vectors preserving all 5,538 unresolved components. Alta and Holtaas reuse existing source boards; the earlier local reconstruction is a distinct revision, not a replacement. All imported contours passed native-frame geometric comparison. See [the synchronization manifest](figma-sync-002.json) for board, revision and composition node URLs, source SHA-256 and membership checks.

Read current Figma contributions and relevant comments before starting. Export the latest Figma candidate for a validated Git snapshot; never assume an older local SVG is current. No new reconstruction batch is complete without verified Figma synchronization. The transferred geometry remains a scientific candidate, not an approved archaeological scene. Raw imagery and unreviewed candidates have not been promoted into the public atlas.

## Remaining scope

17 photographed source records need suitable tracing evidence; eight additional source plates or composite records require review. The linked site index is not fully traversed, and the wider Nordic corpus is not yet covered. Continue scene-by-scene with source-confirmed panel boundaries, original geometry and explicit annotation exclusions. Prioritise the remaining dense compositions, then Sweden, Denmark and other Nordic sources. The raw connected-component count must never be presented as a motif count.
