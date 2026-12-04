# Figma tracing and composition review

[Figma research workspace](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2)

New uploads and review instructions live on **01 | Tracing review**. Pages **02–05** hold source boards from the Swedish Rock Art Archives, University Museums (Unimus), Alta Rock Art and Wikimedia. Boards are grouped by collection or locality. **06 | Reconstructions & reference plates** holds scene studies, comparisons and plate sets. **90 | Legacy glyph library** holds the historical glyph sheets and components. Open an existing board by its catalogue link or source ID. When a source has multiple reviewed revisions, use the recorded board ID.

Figma is the authoritative shared workspace for working geometry, tracing, scene assembly, corrections and contributions. Primary archival documentation remains the archaeological evidence; the catalogue and Git history preserve stable IDs, provenance, validated integration snapshots and acceptance decisions. A Figma edit is a proposed revision, not a published or archaeologically verified tracing.

Every reconstruction batch must begin by inspecting the current Figma review page and relevant unresolved comments, reuse its source-specific board where one exists, and preserve concurrent contributor edits. Save independently editable motif geometry and full native-frame compositions in Figma before marking the batch complete. Export from the latest Figma candidate, not a stale local draft. Record board and candidate node URLs, source checksum, reviewer, review status and unresolved issues in the work ledger. If Figma access fails, retain local drafts as pending Figma sync and do not publish them.

## Prepare a batch

Run these commands from the repository root on a machine with the local research snapshot:

~~~powershell
.\.venv\Scripts\python.exe -m research.catalog check
.\.venv\Scripts\python.exe -m research.figma_review pack --limit 12 --output data/figma-review/batch-001
~~~

Use repeatable `--source-id` options to select named sources, or use `--offset` and `--limit` to work through the prioritised frame queue. All catalogue source frames are eligible for packing, including frames outside the public atlas. Each frame directory contains:

- `archive.svg`: all archived vector paths in the original source coordinate frame, including rejected annotations for comparison.
- `candidate.svg`: editable starting geometry, excluding known non-motifs.
- `elements/`: separately exportable archived crop paths.
- `manifest.json`: source link, source checksum, native dimensions, element IDs, positions, archival decisions and QA metadata.

## Edit in Figma

1. Use **01 | Tracing review** (page ID `3:2`). Open the existing source board when one exists, including boards filed on archive pages. Create one board for a new source.
2. Import the two SVGs into Figma at their native dimensions. Keep the archival reference locked. Check the actual source image via the manifest link or the recovered local source; do not judge the tracing from its silhouette alone.
3. Edit the candidate, not the archival reference. Keep the full native source frame and independent editable paths. Preserve existing figure IDs; assign each new region a unique `new-...` ID. Separate scene composition, motif interpretation, and mechanical contour cleanup.
4. Exclude a modern scale bar, text, logo, grid or other annotation only when the source confirms it. Uncertain marks remain explicitly uncertain. Do not rotate, thicken, smooth away evidence, close gaps by invention, or equate connected components with archaeological motifs.
5. Outline strokes and remove decorative layers, text, raster images, masks and effects. Export only the native candidate frame as SVG, with **Include "id" attribute** enabled. Keep the original viewBox. The review board, notes and reference frame must not be exported.

### Import traced sources with existing placements

For an automated batch, use `database/scripts/batch_run.py prepare <batch.json>`. Request one `upload_assets` URL per pending plate with `currentPageId` set to `3:2`, then run `database/scripts/batch_run.py upload <batch.json> <marker>` through the same session. Run `database/scripts/batch_run.py boards <batch.json> [section-node-id]`, then run the generated `<name>-run/boards.js` through `use_figma`. New boards default to the intake section `247:4` on page `3:2`, with the page itself used in older copies that lack the section. An explicit destination ID must refer to a native section directly on intake or a recognized source page (SHFA `156:2`, Unimus `172:2`, Alta `184:2`, Wikimedia `186:2`, or reconstructions `153:2`). Where expansion would overlap another section, the import leaves the uploads in place and reports the conflict. Retry using the intake section or a destination with more room.

For separate candidate and original uploads, request both URLs on page `3:2` and use `database/scripts/figma_upload.py`. Retry with fresh URLs for missing uploads and JSON `null` for completed uploads. Generate the board script using `database/scripts/figma_board_code.py <out.js> <source-folder>`, optionally with `--section-id ID`. For one existing board, `--board-id ID` reads that board without another upload and verifies the board belongs to the source.

The generated scripts use explicit upload IDs, including placements in a section directly on page `3:2` and placements left on legacy batch pages. They reuse an unambiguous source board in place. If several revisions exist, use an explicit board ID to verify the intended revision without editing it. The script checks the board’s source plate SHA-256 when recorded and reports an export mismatch for review. Each successful import preserves the original and candidate node IDs. Read `batchRows` or `results` before proceeding. An edited candidate can be reused with a false `matchesLocalCandidate` result. Review and export the current Figma candidate before using it as evidence.

## Submit a candidate

~~~powershell
.\.venv\Scripts\python.exe -m research.figma_review submit --pack data/figma-review/batch-001/<frame-sha256> --svg path/to/export.svg --reviewer "Your name" --reason "Source-based explanation of the change" --figma-url "https://www.figma.com/design/..."
~~~

Submission checks the catalogue fingerprint, source identity and native frame, rejects unsafe SVG content and excluded archival annotations, checks stable/unique path IDs, records additions and omissions, and saves the unmodified submitted SVG plus a revision manifest under `data/figma-review/submissions/`. It never replaces the archive or the published geometry.

A reviewer must compare the proposed geometry against the actual source, decide whether regions represent independent motifs or parts of a composition, assess completeness and uncertainty, and approve a separately reviewed integration into the catalogue. Geometry import/export validation does not establish archaeological accuracy.

Catalogue ingestion is its own recorded step: `research.ingest add` with the source's evidence record, described in [Database workflow](DATABASE_WORKFLOW.md). It records the candidate at candidate status, upgrades nothing and is not the approved integration above. A validated submission that has not been ingested is not a catalogue record. Give every new region an ID that contains the source ID, and keep candidate frames unclipped: a clipped frame exports a clip path that submission rejects.

## First review cases

- Tossene 46:2: `shfa_127397`, source-confirmed modern scale/direction annotation excluded; the remaining three archived paths are retained, not certified as correct.
- Fossum Tanum 255:1: `shfa_108976`, modern museum logo and grid fragments excluded; an uncertain small fragment remains flagged. The Figma candidate re-extracts selected dark regions from the archived plate. Its 46 connected-region paths are not 46 authenticated motifs and it does not claim a complete reconstruction.

The first candidate snapshot is available in `research/review-candidates/fossum-tanum-255-1/`. Raw source images remain in the local research archive. The legacy glyph library remains accessible on page 90; it is not an approval record.


## Public candidate handoff

The /reconstructions/ view is a versioned preview of the shared Figma review workspace, distinct from the scientific atlas. It lists every board in the recorded snapshot, with source IDs, attribution, Figma links and explicit candidate status. Only candidate geometry with eligible recorded reuse terms is included; unresolved ink and sources without verified reuse terms are indexed without public SVG files. No original photographs or raw plates are published.

For each new batch, inspect existing Figma contributions, set SVG export with layer IDs on each native candidate frame and independent element, and capture the current board/frame inventory in data/figma-review/app-handoff/inventory.json (the local handoff manifest). Retrieve the current Figma candidate SVGs into that directory as NODE-ID.svg, where colons become hyphens. Use isolated native-size SVG export for large frames; preserve native relative transforms and all original vector paths if the standard renderer omits small layers. The current handoff includes a native Valla export and direct Fossum vector data as validated exceptions. Do not replace a newer Figma contribution with a stale export. The connector currently does not implement setting native Ready for dev status; SVG-configured is the recorded handoff state, not an archaeological approval.

Run from the repository root:

~~~powershell
python database/scripts/export_figma_reconstructions.py
Push-Location website
npm run build
node tests/reconstruction-view.mjs
Pop-Location
~~~

The exporter also accepts `--handoff <directory>` and `--output <directory>` for a local preview using the normal release claim. Handoff rows identify boards and native candidates by their Figma node IDs. The exporter checks those identities and the reviewed SVG bytes before updating output files. Moving a board to another page or section preserves its public asset path.

The export script checks native dimensions, candidate layer counts, distinct IDs, recorded reuse terms and SVG structure; it outputs the public index and downloadable geometry in public/reconstruction-data/. Review the generated manifest and geometry, commit only the intended snapshot, and push main. After deployment, set RECONSTRUCTION_URL to https://petroglyf.iverfinne.no/ and rerun the browser test to verify the actual public assets. Preserve source attribution and candidate status in composition and independent-element SVG exports. A successful handoff does not establish archaeological completeness or authority.


## Interpretive relief viewer

The reconstruction explorer uses a source-mask-constrained, ray-intersected height field. Local groove width controls a rounded recess profile; disconnected marks stay disconnected. Stone displacement, photographic albedo, surface normals, light elevation, oblique viewing, cavity shadows and adjustable depth are display-only. The image-space surface filtering reduces aliasing of fine carvings without modifying the native vectors. At zoom 2 and above, a bounded viewport tile is regenerated from the original SVG, with native-coordinate placement and overlap blending into the overview field. Recess depth is constrained by local width; high-frequency material grain is introduced only at close viewing scales. The relief is not a photogrammetric or metrically measured model of an archaeological site. Use Tracing to inspect and export the unchanged source-frame vectors.

The generic stone material is [Rock 01](https://polyhaven.com/a/rock_01) by Rob Tuytel, distributed by Poly Haven under [CC0](https://polyhaven.com/license). The color image is derived from the 2K diffuse map; the packed surface image combines normal X/Y and low-pass displacement from the 2K normal and displacement maps. Both are generic appearance assets, not archaeological source images.

Derived asset SHA-256:

- rock-01-color.webp: ef6db0f6d2a6d301513a91ad91482889c5782a15356a874663f42a33b21b5cb4
- rock-01-surface.webp: 146258612cc85bbec2b3959f3429d43262fc24d2a6cecf4cb7c382ee979a26ec

The browser verification checks rounded depth profiles, independent gaps, zero groove depth outside the mask, lighting azimuth/elevation, tilt/depth/zoom changes, tracing mode, independent SVG export, source geometry checksums, and responsive layout. [Verified Ausevik preview](reconstruction-relief-preview.jpg) and [verified close-up](reconstruction-relief-detail.jpg). The close-up browser test measured 2.41 times the overview sampling density and verified that Fit restores the overview.


### Native export revalidation and large-panel readability

Before transferring a previously validated candidate, fetch its current Figma export and compare the ordered stable element IDs, geometry commands and attributes against the source-checksum-matched validated native export. The asset renderer can wrap the candidate in a background rectangle and limit large SVGs to 4096 px. Isolate the candidate group; do not publish the background. Where the live export is uniformly downscaled, compare all corresponding numeric path coordinates within the export rounding tolerance, and retain the original-size validated export rather than rescaling rounded coordinates. Withhold any changed or unverified geometry for review.

At distant viewing scales, reduced stone-grain detail and source-mask-constrained occlusion improve visibility of fine grooves without thickening the source paths. Close-up detail and exact tracing exports remain separate from this interpretive shading. Camera rotation is independent of light azimuth; screen-to-source projection is shared by fit, pan, detail window and cursor-anchored zoom. Two touch pointers support midpoint-anchored pinch zoom. Mirrored material sampling with corrected normal signs reduces visible texture-wrap seams. [Verified rotated view](reconstruction-relief-rotation.jpg). The mobile regression exercises the viewer pointer handlers with synthetic touch pointer events; physical iOS touch performance is not certified. [Bro desktop](reconstruction-bro-overview.jpg) and [mobile](reconstruction-bro-mobile.jpg); [Lilleborge](reconstruction-lilleborge.jpg).


### Native detail tile continuity

The groove field uses exact Euclidean distance to uncarved pixels and bounded local radius. Detail tiles include a radius-dependent halo before computing the groove field and discard it before texture upload. This prevents an interior crop boundary from acting as a fictitious groove edge. The regression compares padded tile pixels byte for byte with the matching full field; 1,260 artificial boundary depth errors are eliminated in the synthetic plate. Exact source tracing and SVG export remain unchanged. [Detail](reconstruction-tile-detail.jpg) and [mobile overview](reconstruction-tile-mobile.jpg).

A source-checked full candidate may still contain explicitly unresolved ink. Keep such a frame internal until a separate reviewed publication candidate exists. Figma export settings and a valid submission do not by themselves authorize exposing every provisional region.


### Explicit publication gate

Export configuration and source reuse terms are necessary but not sufficient for publication. A new or changed candidate requires a frame-level `publication_review` record in the local handoff inventory: `source_sha256` (canonical archive hash), `native_sha256` (SHA-256 of the exact reviewed native input to the exporter), and `evidence` (repository-relative existing source review/round-trip evidence file). Populate this only after source inspection, current Figma export comparison, source-specific review of excluded regions and attribution, and independent geometry validation. Existing public variants may be regenerated unchanged against the committed manifest. The exporter validates all candidates before writing; changed or omitted previously published candidates fail closed until explicitly reconciled. An explicit `publication_hold` reason overrides export configuration and review evidence. This gate does not itself certify archaeological identity or reuse permission.

Leirfall III D: the full 124-group frame (59:8) remains an internal working candidate because excluded and unresolved groups are present. A 63-group source-supported subset has been prepared locally without changing native coordinates or paths; it requires a distinct editable Figma candidate, source claim, actual export settings and fresh native round-trip verification before promotion. The public index may link to the source board and describe the hold, but must not expose the full SVG or the unverified draft.


### Viewer payload integrity

The release manifest records SHA-256 for both the native composition SVG and its exact editable geometry JSON payload. The browser checks the JSON bytes before parsing or drawing any paths and rejects an inconsistent cached or changed payload, including changes that leave element counts unchanged. This is a transport integrity check, not source approval; the native geometry and attribution remain unchanged.


### Detail at original source edges

High-zoom field blending now fades to the coarse overview only at internal detail-tile boundaries. Edges coincident with the actual native source rectangle retain the high-resolution field instead of imposing an artificial coarse border. Regression tests cover full-frame tiles, interior tiles and clipped corners. Native SVGs and source coordinates are unaffected. [Verified desktop close-up](reconstruction-native-edge-detail.jpg) and [mobile overview](reconstruction-native-edge-mobile.jpg).


### Relief context recovery

The viewer now restores the existing model, tile and camera parameters after WebGL context restoration; tracing remains available while the surface recovers. The browser test forces a real context loss and compares the recovered canvas byte-for-byte with its pre-loss view. This does not modify native SVG geometry. [Desktop](reconstruction-context-restored-desktop.jpg) and [mobile](reconstruction-context-restored-mobile.jpg) checks.


### Bak Vehammaren 2:10d handoff

The configured native SVG for candidate 78:2 matches the stored submission byte for byte. A forced SVG-format export introduced presentation rectangles; retain only the verified configured native input. The one joined observation is a candidate, not archaeological approval. Manifest serialization uses explicit UTF-8 LF bytes so Windows checkout/export does not alter line endings. [Desktop](reconstruction-bak-vehammaren-desktop.jpg) and [mobile](reconstruction-bak-vehammaren-mobile.jpg) local browser checks.


Bak Vehammaren production closeout: manifest and all 54 asset hashes verified, full production browser suite passed. A live metadata-only vector-name audit is not a configuration-aware or native SVG hash audit; do not replace the combined checkpoint when source-hash visibility is incomplete.


Queue freshness is determined by the actual configuration-aware inventory observation timestamp (checked_at), not filesystem modification time. Copying, checking out or touching a snapshot does not refresh it. Metadata-only observations do not replace configuration-aware evidence. Milestone reconciliation reads committed main only.


### Live configuration-aware refresh (2026-12-01)

Figma Plugin API access restored. Load the Figma skill and open a session before reading review page 3:2. Enumerate exact Review / source-ID frames, source SHA-256 text and candidate frames. Read native width/height and each candidate and descendant VECTOR exportSettings. Count SVG ID configuration only when format is SVG and svgIdAttribute is true. Preserve known historical internal frame IDs; exclude transient wrappers from publication. Resolve source hashes with project_inventory.board_sha against the catalogue; fail closed on mismatch or duplicate boards. Record the actual observation timestamp, not a file timestamp. Under the shared release claim, update shared-live-inventory.json atomically and refresh the exact board/candidate/source/eligible-vector-ID checkpoint from committed main, then run coordination_queue.py --limit 5 and project_coordination.py audit. Do not treat vector membership or export settings as fresh mask or SVG byte verification. Older candidate frames with missing individual settings still require source-specific review and configuration before handoff.


Select the milestone live-ID checkpoint by its recorded timezone-aware checked_at observation, not file modification time. Ignore malformed, timezone-free and future observations; metadata-only reads must not renew the configuration-aware queue.


The audit reports dated ingestion export verification separately from earlier live geometry checkpoints. Match exact source hash, source ID, board, candidate, submission, export SHA-256 and eligible evidence before counting; paths-only checks are not eligibility evidence. These sets overlap and must not be summed. Metadata-only reads cannot reopen the shared dispatch queue.


### Withdrawal of superseded public variants

The tracked docs/reconstruction-withdrawals.json record binds a withdrawal to its original source and published SVG hashes, evidence path and reason. A source-checked correction containing unresolved paths does not authorize replacing a public frame. The exporter validates the explicit withdrawal, withholds the frame and deletes obsolete downloadable assets. Remove a withdrawal only after a new publication review of verified candidate geometry. Local verification: [desktop](reconstruction-withdrawal-desktop.jpg), [mobile](reconstruction-withdrawal-mobile.jpg).
