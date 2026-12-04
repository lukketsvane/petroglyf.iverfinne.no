# Data model

## Authority and derived representations

The migrated archive is a fixed research snapshot, not the editable web database. Its Parquet tables and scientific SVGs are the input to the generated SQLite catalogue. The web atlas is a curated projection with its own exclusions and review decisions. The local release candidate is a separately generated derivative.

| Table | Primary key | Meaning |
|---|---|---|
| sources | source_id | Archival source record, attribution, source SHA-256 and recorded terms |
| sites | site_uid | Archaeological site or panel record |
| figures | figure_id | A traced region of a source, with original vector path and metadata |
| dual_trace_qa | figure_id | Independent tracing comparison where available |
| figure_audit | figure_id | SVG byte hash, geometry consistency, coordinate status and optional site link |
| source_audit | source_id | Raw availability/checksum and coordinate plausibility |
| site_audit | site_uid | Coordinate plausibility |
| atlas_decisions | figure_id | Explicit exclusion or review decision and reason |
| provenance | key | Source revision and input fingerprints |

The generated figure_catalog SQL view joins these records. A figure has a source foreign key, and its source hash must match that source. Site links are created only from an exact country and panel identifier match; ambiguous or absent matches remain unlinked. A site record is not a single carving, and several traces can come from the same source.

## Coordinates

Latitude and longitude use WGS84 (EPSG:4326). Source-reported coordinates and precision are retained without artificial displacement. Status values:

- reported: numerically valid, passing the coarse country bounds where available.
- missing: both coordinates absent.
- invalid: incomplete, non-finite or out-of-range coordinate pair.
- outside_country_bounds: fails a coarse plausibility check.

These checks are not archaeological verification. Site centroids must not be interpreted as exact individual carving positions. A release nulls invalid coordinates rather than inventing replacements.

## Geometry and scale

The scientific record retains the original SVG, including its viewBox and separate figure, cup-mark, crack and uncertainty layers. The release includes the original figure path, viewBox, even-odd fill rule and original SVG hash; it does not include raw photographs or overlay images.

A matched geometry status establishes equality between the archived SVG path and the database record, not fidelity to the rock surface. Width, height and area in pixels are not physical measurements. Absolute scale must remain unknown unless documented calibration is present.

## Quality

The archived dual_trace_qa_status is retained. Verified_pass means that the existing independent tracing procedure agreed within its criteria, not that a specialist authenticated the motif. The atlas decisions record known annotation/scale-bar exclusions and items requiring review. Never overwrite a source record to conceal disagreement.

## Example query

~~~sql
SELECT figure_id, site, motif_class, trace_severity, coordinate_status
FROM figure_catalog
WHERE country = 'NO'
  AND motif_family = 'vessel'
  AND coalesce(atlas_decision, '') != 'exclude';
~~~

For a full source-to-figure audit, join by source_id and compare the source SHA-256. For evaluation splits, group by source hash and site to prevent sibling-crop leakage.

## Scenes and elements (schema version 2)

The catalogue now includes source_frames, scenes, elements, scene_members, element_relations and scene_relations. See [Scenes and elements](SCENES.md) for their semantics, native-coordinate transforms and validation requirements. Automatic source compositions are not reviewed archaeological scene interpretations.

## Ingested Figma submissions (schema version 3)

A validated Figma submission becomes catalogue records through a registry that the catalogue build replays; nothing is written to the database by hand. Each file `research/ingestions/<source SHA-256>.json` pins one validated submission of one source frame: the source ID and SHA-256, the native frame, the Figma candidate, the submission ID, the reviewer and recorded method, the SHA-256 of the stored candidate SVG and of every submitted path, and each path's count status. The registry contains no geometry. The build reads the geometry from the local submission store (`data/figma-review/submissions/`, an immutable input) and refuses any byte that does not match the pinned checksums.

| Table or view | Primary key | Meaning |
|---|---|---|
| ingestions | frame_id | The integrated submission of a source frame: checksum, Figma candidate, reviewer, method, count unit and evidence record |
| ingested_elements | element_id | Each ingested element: its Figma layer name (`path_id`), path checksum and `count_status` |
| archive_beside_candidate (view) | frame_id, element_id | Archived regions that share a source frame with a Figma candidate |
| element_catalog (view) | element_id | One row per element with representation, count status, source attribution and site-level context |

Ingested elements are rows in `elements` of kind `figma_trace` with `review_status = 'candidate'`, their own native path and an identity transform. They belong to a scene of kind `candidate_composition` (`candidate:<source SHA-256>`), separate from the frame's archive composition, which is left exactly as it was. Their ID is `fg_<first 12 hex of the source SHA-256>_<Figma layer name>`; the layer name is a working label, never a classification, and `motif_class` stays `unclassified_motif` until a classification is separately evidenced. Every path of the pinned submission is recorded: `count_status` is `eligible` for a source-identified primary candidate group and `withheld` for an observation the reviewer kept but excluded from counts. A stored export is ingested only if it is a plain Figma export: one optional group, paths with their own solid fill, absolute straight segments, closed subpaths inside the native frame and no transforms. Ingested geometry is identical to that export; this is not archaeological authentication, and ingestion upgrades no review status.

An ingested frame holds two independent, unreconciled tracings of the same source image: the archived regions and the Figma candidate. Use one representation per frame, never their sum. The archive stays the default because the candidate is unapproved; candidate totals are reported separately, in the count unit of their evidence record, and are not counts of carvings. `archive_beside_candidate` lists the archived regions of ingested frames from live state; sharing a frame is not a rejection, a supersession or a same-carving link.

`element_catalog` exposes site, coordinates and dating as site-level context of the source (`site_context_*`), with their level, precision, provenance, method and citation. For archived elements they come from the figure record; for Figma candidates they are taken from the source's archived figures only where single-valued, and are null otherwise. Coordinates are null unless their status is `reported`. `source_licence` and `source_rights_holder` are the archive's terms for the source image, not a licence of the contribution.

Existing derived outputs do not contain Figma candidates: review packs, local compositions, the public scene payloads and the release draft are unchanged by an ingestion. Publishing candidate geometry is a separate, gated decision that must carry the ingestion records with it.
