# Petroglyf

![Corpus-scale overview of rock-art forms](docs/images/morphology-20261202/corpus-overview.png)

Petroglyf is a research atlas of source-linked rock-art vectors, archaeological records and reconstructed compositions, beginning in the Nordic countries. The aim is a comprehensive global scientific resource.

[Atlas](https://petroglyf.iverfinne.no/) · [Form explorer](https://petroglyf.iverfinne.no/view/) · [Figma](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2) · [Dataset](https://huggingface.co/datasets/lukketsvane/petroglyf)

A similarity tree of 50 selected archived traces, grouped by silhouette distance. Not an evolutionary lineage.

## Visual research

![Corpus detail: 256 numbered display positions](docs/images/morphology-20261202/corpus-detail.png)

*Exploratory archive overview and detail, not counts of authenticated carvings.*

![Tree of forms: 50 archived traces in 25 shape clusters](docs/images/morphology-20261202/tree-of-forms.png)

![Vessel morphology](docs/images/morphology-20261202/vessel-morphology.png)

![Human morphology](docs/images/morphology-20261202/human-morphology.png)

[Explore the full morphology atlas](https://petroglyf.iverfinne.no/morphology.html) · [Selection and method](docs/images/morphology-20261202/selection.json)

[Getting started](docs/GETTING_STARTED.md) · [Database workflow](docs/DATABASE_WORKFLOW.md) · [Data model](docs/DATA_MODEL.md) · [Agent coordination](AGENTS.md)

## How data reaches the site and Hugging Face

`data/catalog.sqlite3` is the single source. Every catalogue cut-over (`python scripts/catalog_cutover.py swap --push`) regenerates the website's data from it, commits and pushes `main` (Vercel deploys), and replaces the Hugging Face dataset with a fresh release. New catalogue entries need no website code.

- Website data only: `python -m research.scenes export`, then `python -m research.workbench check`.
- Dataset only: `python -m research.release publish`. Log in once with `hf auth login`; the repository is `PETROGLYF_HF_REPO` or `<your user>/petroglyf`.
