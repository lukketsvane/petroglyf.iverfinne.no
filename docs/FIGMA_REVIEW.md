# Figma tracing and composition review

[Figma research workspace](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2)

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

1. Use the **01 | Tracing review** page. Duplicate the review board for each source, using the source ID as its name.
2. Import the two SVGs into Figma at their native dimensions. Keep the archival reference locked. Check the actual source image via the manifest link or the recovered local source; do not judge the tracing from its silhouette alone.
3. Edit the candidate, not the archival reference. Keep the full native source frame and independent editable paths. Preserve existing figure IDs; assign each new region a unique `new-...` ID. Separate scene composition, motif interpretation, and mechanical contour cleanup.
4. Exclude a modern scale bar, text, logo, grid or other annotation only when the source confirms it. Uncertain marks remain explicitly uncertain. Do not rotate, thicken, smooth away evidence, close gaps by invention, or equate connected components with archaeological motifs.
5. Outline strokes and remove decorative layers, text, raster images, masks and effects. Export only the native candidate frame as SVG, with **Include "id" attribute** enabled. Keep the original viewBox. The review board, notes and reference frame must not be exported.

## Submit a candidate

~~~powershell
.\.venv\Scripts\python.exe -m research.figma_review submit --pack data/figma-review/batch-001/<frame-sha256> --svg path/to/export.svg --reviewer "Your name" --reason "Source-based explanation of the change" --figma-url "https://www.figma.com/design/..."
~~~

Submission checks the catalogue fingerprint, source identity and native frame, rejects unsafe SVG content and excluded archival annotations, checks stable/unique path IDs, records additions and omissions, and saves the unmodified submitted SVG plus a revision manifest under `data/figma-review/submissions/`. It never replaces the archive or the published geometry.

A reviewer must compare the proposed geometry against the actual source, decide whether regions represent independent motifs or parts of a composition, assess completeness and uncertainty, and approve a separately reviewed integration into the catalogue. Geometry import/export validation does not establish archaeological accuracy.

## First review cases

- Tossene 46:2: `shfa_127397`, source-confirmed modern scale/direction annotation excluded; the remaining three archived paths are retained, not certified as correct.
- Fossum Tanum 255:1: `shfa_108976`, modern museum logo and grid fragments excluded; an uncertain small fragment remains flagged. The Figma candidate re-extracts selected dark regions from the archived plate. Its 46 connected-region paths are not 46 authenticated motifs and it does not claim a complete reconstruction.

The first candidate snapshot is available in `research/review-candidates/fossum-tanum-255-1/`. Raw source images remain in the local research archive. The legacy glyph library remains accessible on page 90; it is not an approval record.
