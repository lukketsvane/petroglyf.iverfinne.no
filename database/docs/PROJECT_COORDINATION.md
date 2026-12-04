# Unified Petroglyf workflow

One shared project, not four competing datasets.

- Figma page [01 / Tracing review](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2) is the editable geometry workspace. Archived source documentation is the evidence. The canonical catalogue and source hashes remain in the CYGNUS main repository. Git is the versioned integration snapshot.
- All agents use the shared root `C:\Users\Iver\Documents\GitHub\petroglyf.iverfinne.no`, including when working in isolated Git worktrees. Do not maintain independent milestone totals, duplicate source boards or alternate publication pipelines. Run the coordination commands from `database/`. The sole writable ownership database is `database/.local/coordination.sqlite3`. The exploratory data/coordination/leases.sqlite3 and any alternate claim commands are retired; preserve their evidence and use only scripts/project_coordination.py for claims. The data/coordination register and work queue may be refreshed as derived read-only evidence views, never as a second ownership system.

| Owner | Exclusive responsibility |
|---|---|
| manual-primary | Primary archive reconstruction and source-based review |
| manual-nordic | Disjoint Nordic panels, earlier source-board corrections and constituent motifs |
| kimi-fleet | Existing credit-limited AWS dispatcher and proposal review handoff |
| fidelity-release | Consolidation, export, viewer fidelity, tests, integration and public deployment |
| database | Catalogue schema, reproducible ingestion of validated Figma submissions, source and frame registration, and its bounded review and tracing fleet |

## Claim before changing anything

At the beginning of each run, read this document, docs/NORDIC_WORK_LEDGER.md, docs/FIGMA_REVIEW.md, the current Git state, live Figma boards/comments, and pending fleet results. Refresh the existing fleet Figma claim inventory. Existing source drafts and Figma boards are not free to overwrite. Acquire an exclusive source claim before tracing, editing a board or reviewing its geometry. Use the exact source SHA-256 and a unique run identifier.

From the canonical main repository:

~~~powershell
$c = python scripts/project_coordination.py claim --owner manual-primary --run <unique-run-id> --source-id <source-id> --sha256 <sha256> | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Source already claimed or invalid' }
~~~

A source hash or source ID cannot have two active claims, including aliases and different worktrees. If another agent owns it, select a different source. The Kimi dispatcher acquires the same claims before reserving or dispatching jobs, in addition to its existing credit and exclusive-dispatch safeguards. Its immutable pending results must be consulted before manual review.

After a completed, aborted or explicitly handed-off batch, release only the claim acquired by that run, recording the outcome:

~~~powershell
python scripts/project_coordination.py release --token $c.token --outcome "Figma candidate verified; ledger updated"
~~~

A crashed process can leave a claim. Never delete the registry, automatically steal a claim or reset cost/attempt ledgers; establish that its owner is no longer active before explicit recovery with its saved token. Keep tokens in the local run checkpoint, never in Git or Figma. Worktree claims share .local/coordination.sqlite3 through the Git common directory.

## One publication owner

Only fidelity-release regenerates public/reconstruction-data, edits the public viewer, integrates release changes and deploys candidate geometry. Other agents produce verified native Figma candidates and their source-specific evidence, prepare scoped changes for integration on main, using detached scratch worktrees only where needed, and leave a handoff in the shared work ledger. Do not modify the release inventory or push public geometry independently. Preserve already-running work and reconcile any in-flight commits without force-pushing.

Acquire the release claim BEFORE changing the handoff inventory or output:

~~~powershell
$c = python scripts/project_coordination.py claim --owner fidelity-release --run <unique-run-id> | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Another release is active' }
$env:PETROGLYF_RELEASE_TOKEN = $c.token
~~~

Keep the claim through Figma inventory/export refresh, validation, build, scoped integration, push and production checks. The exporter rejects missing or invalid release tokens before writing. Release the claim in a finally block and unset the environment variable. Use the current public snapshot, preserve concurrent edits, and never revert an already published variant merely because its refresh is pending. Recheck live Figma geometry hashes before publication. Exclude temporary transfer wrappers, empty boards, unresolved ink and ineligible third-party geometry. The native Figma Ready for dev setter may not be supported; export settings and validated handoff are the honest fallback.

Do not impose a Creative Commons licence on verified owner-authored drawings. Distinguish these from third-party archival material; retain actual provenance and reuse terms separately. Keep raw archive assets out of publication. Source uncertainty and the simulated nature of relief depth must remain visible. No new paid inference outside the existing fleet's verified credit gates.

## One count and one checkpoint

Update `data/figma-review/shared-live-inventory.json` from the actual live Figma review page, using board records with source_id, board_id, sha, frames and each permanent candidate frame's id/name/paths/configured/native dimensions. Retain the current inventory rather than agent-specific copies. Run:

~~~powershell
python scripts/project_coordination.py status
python scripts/project_coordination.py audit
~~~

The audit writes `.local/project-status.json`: source boards, review frames, active claims, local public snapshot asset-hash checks, deduplicated submission-backed milestone evidence and withheld evidence. Exportable groups include provisional connected regions and alternates; they are not the strict 10,000-motif milestone. The strict count requires source identity, eligible stable IDs, explicit exclusions, exact round-trip and a validated submission linked to current Figma. Equivalent local evidence without a submission remains separately pending reconciliation. Recheck live export hashes before counting revised geometry as current. Do not count archive copies, alternative partitions, ambiguous fragments, model proposals or repeated exports twice.

Append concise source-specific checkpoints to docs/NORDIC_WORK_LEDGER.md. Record source ID/hash, current Figma node IDs, validated export hash, evidence path, unresolved work and next action. The release agent verifies the production manifest and assets using the existing browser tests, reports a single shared count and updates the live snapshot. All four tasks continue useful bounded work without an end date; no extra schedulers, unbounded workers or duplicate AWS dispatchers.

## Unified audit evidence

The same audit now reconciles catalogue, fleet jobs and attempts, staging, Figma, stored export checksums, public variants and milestone evidence by exact source SHA-256. Its source_register and milestone_evidence fields are derived views, not a second authority. Maintain only .local/coordination.sqlite3 for claims and .local/project-status.json for consolidated status.

Refresh data/figma-review/shared-live-inventory.json from the actual Figma workspace. For the live element-ID checkpoint, collect the current milestone candidate records from committed main, read each candidate and its containing source board in Figma, verify exact source SHA-256 and stable element names (unique matches only), and save data/coordination/milestone-live-<timestamp>.json. The JSON contains file_key, page_id, checked_at, and records with source_sha256, candidate_id, board_id, source_confirmed, inside_board, and confirmed_ids. Use the current timestamp and include missing/duplicate IDs. Do not infer confirmation from local exports. The audit exposes the checkpoint filename; a checkpoint is not a fresh live-export hash. Refresh it before reporting new milestone totals.

Only submission-backed pairs with matching stored SVG hash, verified round-trip and live ID evidence count toward the strict target. Equivalent evidence without submission remains separate. Multiple competing primary revisions of the same source are withheld pending reconciliation. Keep prior snapshots as historical evidence; do not create a second active claim database or independent count.

## Live geometry reconciliation

The release coordinator can run `python scripts/verify_live_milestone.py` after collecting current Figma frame IDs, board IDs, export SHA-256 values and stable element names in `data/figma-review/shared-live-verification-*.json`. Where the live SVG serialization differs, save the actual downloaded SVG to `data/coordination/milestone-raw-exports/<node-id-with-hyphen>.svg`. The verifier compares each named path and the native composition against checksum-verified stored evidence, rather than treating different serialized bytes as changed geometry. Keep these snapshots dated and refresh after any edit. The canonical `project_coordination.py audit` intersects this checkpoint with the current source register and includes it under milestone.live_geometry_checkpoint. Formal submission-backed and independently verified groups remain separate; do not add the two independent count systems or count alternate revisions.

## Catalogue cut-over

The catalogue file `data/catalog.sqlite3` and the working tree are shared, so a change that needs a new catalogue reaches both in one step, run by the database owner. Commits are made on main in the shared checkout; `python scripts/catalog_cutover.py stage` builds and verifies `data/catalog-staging/` with that worktree's code, and `swap --push` takes `data/catalog.cutover.lock`, replaces the catalogue, fast-forwards main, re-runs the catalogue and ingestion checks from the shared checkout and pushes. Nobody runs `research.catalog build` against the shared catalogue while others work. While the lock file exists, a "stale" or "schema changed" message means wait, not rebuild. The cut-over refuses during a release claim, when a source being ingested is claimed, and when its commits touch website inputs. Review packs and submissions do not depend on the ingestion registry and stay usable while it grows. `data/figma-review/submissions/` is an immutable build input: never edit or delete a stored submission.

The database owner claims sources like any other owner before its fleet reviews or traces them. Catalogue ingestion itself reads only validated submissions and refuses a source that someone else has claimed.
