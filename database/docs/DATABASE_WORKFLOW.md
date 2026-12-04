# Database and Figma workflow

Scope for the next instance: database schema, source ingestion, geometry, metadata, deduplication, validation and agent coordination. Leave the website, visual design and relief viewer unchanged.

## Shared workspace

- Repository: [main](https://github.com/lukketsvane/petroglyf.iverfinne.no/tree/main). No additional named branches.
- CYGNUS: the canonical local checkout contains the original archive, generated catalogue at `database/data/catalog.sqlite3`, and pending source-specific evidence.
- [Figma / Tracing review](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2): authoritative editable geometry and contributor revisions. Preserve existing boards, native coordinates, individual paths and stable IDs.
- Git contains the validated integration snapshot and durable evidence, not the complete private archive.

## Existing relational schema

~~~text
sources -> figures -> figure_audit -> sites (optional site link)
sources -> source_frames -> scenes
source_frames -> elements
figures -> elements (optional archived figure reference)
scenes -> scene_members <- elements
~~~

Arrows denote foreign-key relationships, not processing order. `element_relations` and `scene_relations` store explicitly evidenced relationships; do not infer them from proximity. Coordinates, dating ranges, classification, provenance and confidence belong to the existing records. See [Data model](DATA_MODEL.md) and [Scene model](SCENES.md).

## Continuous ingestion

~~~text
Discover Nordic sources
  -> resolve canonical source ID + SHA-256
  -> deduplicate and acquire shared source claim
  -> trace scene and independently editable motifs in Figma
  -> review metadata, geometry, exclusions and provenance
  -> export native SVG with IDs and validate submission
  -> integrate eligible records into catalogue and versioned snapshot
  -> reconcile audit and select next unclaimed source
~~~

Uncertain matches or failed validation return to review, not publication. New catalogue integration must be demonstrated and tested end-to-end; an editable Figma candidate is not automatically a new published atlas figure. Preserve the immutable archive and implement reproducible ingestion rather than ad hoc SQL changes that a rebuild would discard.

## Catalogue ingestion

Work on `main` in the shared checkout. The catalogue file and the working tree change in one step. Run these commands from `database/`.

~~~powershell
.venv\Scripts\python.exe -m research.ingest add --evidence docs/milestone-candidates/<record>.json
git commit research/ingestions -m "Ingest <source>"
.venv\Scripts\python.exe scripts/catalog_cutover.py stage
.venv\Scripts\python.exe scripts/catalog_cutover.py swap --push
~~~

A new plate goes through `scripts/new_source_prepare.py` (claim, ink components), a tracing spec, `scripts/trace_source.py build`, `scripts/figma_upload.py` and `scripts/figma_board_code.py` (editable vectors and review board in Figma, export checked by SHA-256), `scripts/integrate_traced_source.py` (submission, round trip), a source review, and `scripts/assemble_new_evidence.py`.

Before `add`, export the candidate frame from Figma with its configured SVG setting and confirm that its SHA-256 equals the stored submission: the catalogue ingests what Figma holds now, not a stale draft.

`add` turns a committed evidence record into a registry record under `research/ingestions/`. It fails closed unless the source SHA-256 matches the catalogue and the original file, the frame has reported dimensions, the archival reference is unchanged since submission, the record names one validated submission whose stored SVG has the recorded export checksum and Figma candidate, the round trip is recorded as exact, no integration blocker and no second evidence record exist, the source is unclaimed, every submitted path is either eligible or explicitly excluded, and every path is a `new-*` path in native coordinates inside the frame. A record without an eligible group is skipped. Repeating `add` changes nothing; replacing an integrated submission requires `--supersede`.

`catalog_cutover.py stage` builds `data/catalog-staging/` with the committed code and verifies it against the shared inputs. `swap` takes `data/catalog.cutover.lock`, keeps the previous catalogue as a hard link, replaces the catalogue, fast-forwards main, runs both checks from the shared checkout and pushes. It refuses during a release claim, when an ingested source is claimed, and when the commits touch website inputs. The build replays the registry, so ingested elements survive every rebuild. The tables and the counting rule are in [Data model](DATA_MODEL.md).

## Start here

Read [agent instructions](../../AGENTS.md), [coordination](PROJECT_COORDINATION.md), [Figma review](FIGMA_REVIEW.md), [data policy](DATA_POLICY.md) and the latest [work ledger](NORDIC_WORK_LEDGER.md). Inspect current SQLite foreign keys, live Figma inventory, and pending jobs before making changes. Use the existing coordination registry and one publication owner; avoid duplicate workers or spending outside existing fleet gates. Use Copilot CLI for eligible bounded jobs if available. Keep dated, geolocated, tagged and source-linked geometry scientifically traceable, record unknowns explicitly, and distinguish the existing atlas count from independently verified new motifs.

First deliverable: one reproducible source-to-Figma-to-catalogue test with exact source identity, unique stable IDs, verified SVG geometry, valid foreign keys and repeat ingestion producing no duplicates. Commit only verified changes to main.
