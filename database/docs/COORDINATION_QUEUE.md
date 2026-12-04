# Shared source queue

The authoritative ownership registry is `.local/coordination.sqlite3`, operated by `scripts/project_coordination.py`. Figma page 3:2 is the editable geometry authority; the canonical catalogue and archival files provide source identity. Do not acquire leases in a second registry. Preserve historical lease files, and resolve any in-flight legacy lease with its owner before dispatching new work.

This read-only queue consolidates the shared live Figma inventory, catalogue, prior visual triage, existing Kimi job/attempt/result files and active canonical claims. It writes only an atomic derived `data/coordination/work-queue.json` in the common repository. It never dispatches inference, claims sources, counts motifs, edits Figma, or changes publication assets.

Run from the coordination worktree or main once integrated:

```powershell
python scripts/coordination_queue.py --limit 5
python scripts/test_coordination_queue.py -v
```

Refresh `data/figma-review/shared-live-inventory.json` from the actual Figma page first. Offers are disabled if that inventory is older than ten minutes or if the competing legacy lease registry has active leases. Resolve catalogue/hash conflicts before use. Recheck actual Figma and fleet state immediately before acquiring a source claim; a queue offer is not an exclusive claim or an authorization to spend.

The two manual reconstruction workers select disjoint `manual_priority`, `cross_observation_review` or `visual_triage` items, or explicitly coordinate review of an existing board. `fleet_review` and `existing_board_check` are model-proposal review, not new inference. Only the existing Kimi fleet considers `fleet_prepared`, using its existing credit gates, attempt markers, dispatcher lock and canonical source claims. Failed attempts and identity conflicts are not automatically retried. Photographic references are withheld from the automatic vector queue. The fidelity-release owner alone claims publication and updates the existing release pipeline.

Read `.local/project-status.json` for canonical catalogue-submission-backed progress. The supplemental `data/coordination/register.json` records matching stored exports and live Figma vector IDs, including internal candidates whose catalogue registration is still pending. These are different evidence scopes of the same shared milestone, not totals to add together. Exportable groups, pending proposals, prepared jobs and raw ink components never count toward the motif milestone by themselves. Jigsaw and regional research workers consume the verified geometry and provenance handoff; they do not create competing source claims or publication datasets.

Use `docs/PROJECT_COORDINATION.md`, `docs/FIGMA_REVIEW.md`, the per-source manifests and normal scoped Git integration. No unreviewed promotion, implied CC licence on owner-authored drawings, new cost authorization, or duplicate workers is introduced.
