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
