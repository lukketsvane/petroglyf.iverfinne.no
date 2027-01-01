# Petroglyf

Petroglyf is a free library of 105,857 drawings of rock carvings and paintings from 54 countries and territories, with a world map and a register of 26,029 places in the Nordic countries.

![Somebody draws a ship and then a goat on a stone, and the map lights up where the closest carvings are](docs/front.gif)

## What you can do with it

- [Draw something](https://petroglyf.iverfinne.no/) and find where people carved the shapes closest to yours.
- [Look at the map](https://petroglyf.iverfinne.no/) to see where the places are.
- [Search the library](https://petroglyf.iverfinne.no/vectors/) by name, country, place or your own sketch.
- [Open the files](https://petroglyf.iverfinne.no/for/data/) in a spreadsheet or a map program.
- [Read what it is](https://petroglyf.iverfinne.no/about/), or start at the page for [archaeologists](https://petroglyf.iverfinne.no/for/archaeologists/), [museums](https://petroglyf.iverfinne.no/for/museums/), [teachers](https://petroglyf.iverfinne.no/for/teachers/), [designers](https://petroglyf.iverfinne.no/for/designers/), [people who have found a carving](https://petroglyf.iverfinne.no/for/walkers/) or [the communities the carvings belong to](https://petroglyf.iverfinne.no/for/communities/).

## How far to trust it

We traced nothing from the rock itself: almost every drawing is an outline that a computer program cut out of a picture someone else had made, such as a printed plate, a tracing on plastic, a rubbing or an image of a 3D scan. Many drawings from the image archives show nothing you can recognise, and the names, such as goat, person or ship, are there to search by and are not identifications. A date is a range for a tradition, a region or a site and hardly ever for the single figure, and a point on the map stands for a site, a parish or a whole region and not for the exact spot of a carving. No check by a rock art specialist is recorded, the same carving can be here several times and whole regions are missing, so go back to the source named with a drawing before you build on it.

We ask for no payment and no credit. The drawings were traced from books and archives, and some of those have their own terms, so check the source named on a drawing before you print or sell it.

## How to refer to it

The whole library: Iver Finne (year). *Petroglyf, a library of rock art drawings*. Version of (day) (version). https://petroglyf.iverfinne.no. The [About page](https://petroglyf.iverfinne.no/about/#refer) has the line ready to copy, with the version you are looking at. [CITATION.cff](CITATION.cff) says the same for programs.

One drawing: add its ID, the source named on it and its own address, `https://petroglyf.iverfinne.no/vectors/?inspect=ID`.

## Report a mistake

[Write it in the public list on GitHub](https://github.com/lukketsvane/petroglyf.iverfinne.no/issues/new) (you need a GitHub account). Give the ID of the drawing or the address of the page, what is wrong and how you know. Use the same list if something should be taken down.

## For developers

[Form explorer](https://petroglyf.iverfinne.no/view/), [Figma](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2), [earlier dataset snapshot](https://huggingface.co/datasets/lukketsvane/petroglyf)

![Corpus-scale overview of rock-art forms](database/docs/images/morphology-20261202/corpus-overview.png)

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

`database/data/catalog.sqlite3` is the single source. Every catalogue cut-over (`python scripts/catalog_cutover.py swap --push`) regenerates the website's data from it, commits and pushes `main` (Vercel deploys), and replaces the [dataset on Hugging Face](https://huggingface.co/datasets/lukketsvane/petroglyf) with one made from the files of the site. New catalogue entries need no website code.

- Website data only: `python -m research.scenes export`, `python -m research.public_catalogue`, then `python -m research.workbench check`.
- Dataset only: `python scripts/hub_dataset.py publish <new folder>`. Log in once with `hf auth login`; the repository is `PETROGLYF_HF_REPO` or `lukketsvane/petroglyf`.
