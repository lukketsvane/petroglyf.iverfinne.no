# Petroglyf

![Corpus-scale overview of rock-art forms](database/docs/images/morphology-20261202/corpus-overview.png)

Petroglyf is a research atlas of source-linked rock-art vectors, archaeological records and reconstructed compositions, beginning in the Nordic countries. The aim is a comprehensive global scientific resource.

[Atlas](https://petroglyf.iverfinne.no/) · [Form explorer](https://petroglyf.iverfinne.no/view/) · [Figma](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2) · [Dataset](https://huggingface.co/datasets/lukketsvane/petroglyf)

A similarity tree of 50 selected archived traces, grouped by silhouette distance. Not an evolutionary lineage.

## Visual research

![Corpus detail: 256 numbered display positions](database/docs/images/morphology-20261202/corpus-detail.png)

*Exploratory archive overview and detail, not counts of authenticated carvings.*

![Tree of forms: 50 archived traces in 25 shape clusters](database/docs/images/morphology-20261202/tree-of-forms.png)

![Vessel morphology](database/docs/images/morphology-20261202/vessel-morphology.png)

![Human morphology](database/docs/images/morphology-20261202/human-morphology.png)

[Explore the full morphology atlas](https://petroglyf.iverfinne.no/morphology.html) · [Selection and method](database/docs/images/morphology-20261202/selection.json)

[Getting started](database/docs/GETTING_STARTED.md) · [Database workflow](database/docs/DATABASE_WORKFLOW.md) · [Data model](database/docs/DATA_MODEL.md) · [Agent coordination](AGENTS.md)

## Continue on another computer

~~~powershell
git clone https://github.com/lukketsvane/petroglyf.iverfinne.no.git
cd petroglyf.iverfinne.no
npm --prefix website ci
npm --prefix website run build
~~~

The clone includes the public catalogue, its downloads and the atlas build inputs. To work with the private research catalogue, extract the private workspace archive at the repository root. Keep its directory paths, including `database/data/catalog.sqlite3`, `database/helleristninger/`, and `database/data/figma-review/submissions/`. Restore `database/.local/catalogue-export/key` before regenerating the public catalogue so its record IDs stay stable.

## How data reaches the site and Hugging Face

Run the Python commands below from `database/`. Run the web commands from `website/`.

`database/data/catalog.sqlite3` is the single source. Every catalogue cut-over (`python scripts/catalog_cutover.py swap --push`) regenerates the website's data from it, commits and pushes `main` (Vercel deploys), and replaces the Hugging Face dataset with a fresh release. New catalogue entries need no website code.

- Website data only: `python -m research.scenes export`, `python -m research.public_catalogue`, then `python -m research.workbench check`.
- Dataset only: `python -m research.release publish`. Log in once with `hf auth login`; the repository is `PETROGLYF_HF_REPO` or `<your user>/petroglyf`.
