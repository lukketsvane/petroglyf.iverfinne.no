# Petroglyf

Petroglyf aims to become the world's largest and most comprehensive scientific database of petroglyphs.

Every carving is individually traced, classified, dated, geolocated and linked to its original sources, preserving both individual motifs and complete compositions.

Starting with the Nordic countries, the ambition is to establish an unprecedented global resource for archaeological research, comparative analysis, education and exploration.

[Atlas](https://petroglyf.iverfinne.no/) · [Form explorer](https://petroglyf.iverfinne.no/view/) · [Scenes](https://petroglyf.iverfinne.no/scenes/) · [Figma](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2) · [Dataset](https://huggingface.co/datasets/lukketsvane/petroglyf)

[Getting started](docs/GETTING_STARTED.md) · [Database workflow](docs/DATABASE_WORKFLOW.md) · [Data model](docs/DATA_MODEL.md) · [Agent coordination](AGENTS.md)

## How data reaches the site and Hugging Face

`data/catalog.sqlite3` is the single source. Every catalogue cut-over (`python scripts/catalog_cutover.py swap --push`) regenerates the website's data from it, commits and pushes `main` (Vercel deploys), and replaces the Hugging Face dataset with a fresh release. New catalogue entries need no website code.

- Website data only: `python -m research.scenes export`, then `python -m research.workbench check`.
- Dataset only: `python -m research.release publish`. Log in once with `hf auth login`; the repository is `PETROGLYF_HF_REPO` or `<your user>/petroglyf`.
