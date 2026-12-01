# Petroglyf

A scientific research catalogue and visual explorer of Nordic rock art.

**Website:** https://petroglyf.iverfinne.no/
**Form explorer:** https://petroglyf.iverfinne.no/view/

**Scene explorer:** https://petroglyf.iverfinne.no/scenes/

**Figma tracing workspace:** https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2


The objective is to document publicly recorded rock carvings across the Nordic region, preserving source geometry, archaeological context, provenance, uncertainty and attribution. The collection is incomplete and is not an authenticated census of individual ancient motifs.

## Quick start

Requires Node.js 24 and Python 3.11. Run from the repository root.

~~~powershell
npm ci
npm run dev
~~~

Open http://localhost:3000/. The Next.js application serves both the geographic atlas and the form explorer.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-research.txt
.\.venv\Scripts\python.exe -m research.catalog build
.\.venv\Scripts\python.exe -m research.scenes export
.\.venv\Scripts\python.exe -m research.workbench check
.\.venv\Scripts\python.exe -m research.catalog check
.\.venv\Scripts\python.exe -m research.release build
.\.venv\Scripts\python.exe -m research.release check
~~~

The Python commands require the local research snapshot. Restore it once with the import script described below. The public atlas builds without the private archive.

## Project layout

| Directory | Responsibility |
|---|---|
| app/ | Next.js pages, shared shell and public data routes |
| atlas/ | Curated web data and existing map/form rendering engines |
| public/scene-data/ | Generated native SVG path payloads, loaded one composition at a time |
| research/ | Catalogue construction, integrity audits and dataset exports |
| scripts/ | Snapshot restoration and public register generation |
| tests/ | Data validation and browser regression tests |
| docs/ | Data model, methodology, release process and development guide |
| helleristninger/ | Immutable local research snapshot; original legacy paths preserved |
| data/ | Generated SQLite database, audit reports and release candidates |
| .local/ | Private machine-specific notes and configuration |

The last three directories are excluded from Git and from deployment. The public application is intentionally separate from the full research archive. Generated files must not be treated as editable source records.

## Research baseline

The imported source snapshot contains 26,260 figure records, 27,136 site records, 7,007 source records and 1,314 independent dual-trace comparisons. These are record counts, not counts of distinct authenticated carvings or unique archaeological sites.

The initial local release candidate contains 26,026 vector tracings and the linked site, source and QA tables. It is not yet published. Known atlas exclusions are withheld; other uncertainties remain explicit. The scene-aware catalogue adds 3,937 partial source compositions with original element placements. See [Scene model](docs/SCENES.md), [Data model](docs/DATA_MODEL.md), [Data policy](docs/DATA_POLICY.md) and [Release process](docs/RELEASE.md).

## Tracing contributions

Use the [Figma review workflow](docs/FIGMA_REVIEW.md) to prepare source-aligned editable batches, propose revisions, and submit validated SVGs without overwriting the archive.

## Restore the research snapshot

The historical corpus was migrated from the sibling jigsaw repository. The importer defaults to the exact historical source revision, not the moving main branch. Fetch the original source repository, then run:

~~~powershell
python scripts/import_research.py
~~~

The importer verifies Git blob hashes and available raw-file checksums, preserves the source repository and refuses to overwrite an existing research archive. For an alternative source or revision, run the command with --help. A new machine may lack private source files that were never stored in Git.

After restoration, the catalogue and release tools work entirely inside Petroglyf.

## Checks

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
npm test
npm run build
~~~

Run the browser tests against an active development server. Set ATLAS_URL to test a different deployment. The Python catalogue and release checks additionally validate the full local research snapshot.

Vercel publishes the static Next.js export from main. All development changes are made in the local CYGNUS checkout, tested, committed and pushed normally.

## Research development

Read [Development guide](docs/DEVELOPMENT.md) before modifying source data or importing additional records. Documentation, code identifiers, interface text and newly authored dataset documentation are in English. Original place names, archival terminology and quoted source metadata retain their original language.
