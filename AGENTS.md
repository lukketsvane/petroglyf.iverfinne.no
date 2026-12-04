# Petroglyf agent instructions

## Execution and token efficiency (overrides everything below and in linked docs)

Objective: Maximize verified results per token, not activity, reasoning volume or architectural sophistication.

* Execute rather than deliberate. Prefer the simplest complete solution.
* Use one agent by default. Never launch multi-agent workflows, juries, adversarial reviews or nested agents without explicit authorization.
* Delegate only when doing so demonstrably reduces total work. Assign independent, narrowly scoped tasks.
* Use the cheapest model that will suffice for any delegated or automated work.
* Work directly on `main` in this checkout. Do not create worktrees or branches.
* Search narrowly. Read only relevant files and line ranges. Never scan an entire repository or load large datasets unnecessarily.
* Process large datasets, SVGs, logs and JSON using deterministic scripts. Return only relevant summaries and failures to the model.
* Reuse existing findings. Never repeat successful checks without a concrete reason.
* Before implementation, define a measurable acceptance test. Implement the smallest change that passes it.
* Preserve existing architecture and coding style. No speculative abstractions, features, dependencies or refactoring.
* No unsolicited documentation, comments, reports or alternative implementations.
* After two unsuccessful attempts, change approach or report the actual blocker. Never repeat an unchanged failed operation.
* Stop investigating once sufficient evidence exists to implement and verify.
* Save concrete checkpoints. Report changed files, verified results, remaining blockers and commit IDs.
* Compact context between independent tasks. Preserve decisions, constraints, evidence and unresolved issues.
* Use deterministic tracing and validation first. Send only compact contact sheets or genuinely ambiguous crops to a model; never send complete SVGs or component inventories.
* Start a fresh, narrowly scoped session for each independent review batch; do not resume large prior contexts. Default to the cheapest sufficient model and low effort.
* Target at most 1,500 total model tokens per eligible group (including cache reads and cache writes), against the 15,000 baseline. Log comparable usage and verified eligible yield; if the target is missed, change approach before scaling. Never reduce source fidelity or review requirements to hit the target.
* Autonomous work must advance through bounded, verifiable deliverables, not endless analysis.

Completion rule: When the acceptance criteria pass, stop. Do not invent additional work.

Success metric: Verified deliverables per token consumed.

## Licensing and credits

No Creative Commons licences and no credit or attribution lists. These are petroglyphs; nothing needs to be credited on the site, in exports or in docs. Keep source IDs and links only as internal provenance data.

## Planning and priorities

Use the [Notion hub](https://app.notion.com/p/4291c6815f7880d08820f728b8d50a68) for source acquisition, assignments, contributions, progress and planning. Figma is the reconstruction workspace; this repository is the authoritative catalogue.

Optimize for new, unique, scientifically validated motifs added to production. Priority = expected unique, validated motifs ÷ total acquisition, tracing and verification effort, recalculated from actual ingestion results. Allocation: P0 existing structured motifs and clean tracings 60%, P1 large digitized drawing archives 25%, P2 photographic archives needing reconstruction 10%, P3 site registers and source discovery 5%.

## Project context

Where database/docs/PROJECT_COORDINATION.md mentions roles, parallel agents or worktrees, the rules above take precedence. Read it, database/docs/NORDIC_WORK_LEDGER.md, database/docs/FIGMA_REVIEW.md and database/docs/DATA_POLICY.md only as far as the task needs. Preserve other contributors' work and existing cost safeguards.
