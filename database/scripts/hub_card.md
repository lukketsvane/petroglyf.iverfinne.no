---
pretty_name: Petroglyf, $drawings drawings of rock art
license: other
license_name: free-to-use
license_link: LICENSE
language:
- en
size_categories:
- 100K<n<1M
task_categories:
- image-classification
- image-feature-extraction
tags:
- rock-art
- petroglyphs
- archaeology
- prehistory
- cultural-heritage
- svg
- vector-graphics
- line-drawing
- shape
- geospatial
thumbnail: https://huggingface.co/datasets/$repo/resolve/main/images/cover.png
configs:
- config_name: drawings
  default: true
  data_files: drawings/*.parquet
- config_name: catalogue
  data_files: catalogue.parquet
- config_name: nordic_places
  data_files: nordic_places.parquet
- config_name: collections
  data_files: collections.parquet
- config_name: classes
  data_files: classes.parquet
---

![A ship carved at Hemsta in Sweden, and round it 1,101 carvings and paintings from many countries, each placed by the way it leans](images/cover.png)

# Petroglyf

Petroglyf is an open library of rock art. It holds $drawings drawings of carvings and paintings from $countries countries and territories, each with its outline, place, period and source, and a catalogue of $records records from registers and surveys.

Find parallels for a figure, compare how one motif was drawn from place to place, teach a program to read line drawings, or cut a ship in wood. Use it for anything: it is free, and we ask for no credit. There is no photograph and no book page in it, only outlines, small pictures drawn from the outlines, and tables.

## Open it without programming

| File | Size | What it is |
|---|---|---|
$files

## Open it in Python

```python
from datasets import load_dataset

drawings = load_dataset("$repo", split="train")

drawing = drawings[0]
print(drawing["name"], "|", drawing["place"], "|", drawing["source"])
drawing["image"].save("drawing.png")
open("drawing.svg", "w").write(drawing["svg"])
```

This fetches every picture and every outline. For the table alone, read the CSV file with pandas:

```python
import pandas as pd

table = pd.read_csv(
    "https://huggingface.co/datasets/$repo/resolve/main/petroglyf-drawings.csv",
    usecols=["country", "family"],
)
ships = table[table.family == "ships and boats"]
print(ships.country.value_counts())
```

The catalogue is a table of its own: `load_dataset("$repo", "catalogue", split="train")`. Both ways work after `pip install datasets pandas pillow`.

## What is in it

| Table | Rows | One row is |
|---|---|---|
| `drawings` | $drawings | One drawing, with a small picture, its outline and what we know about it. |
| `catalogue` | $records | One record from a register or a survey, without a picture: a figure, a site, a panel or a count. |
| `nordic_places` | $places | One place with rock art in Sweden, Norway, Finland or Denmark. |
| `collections` | $collections | One folder of `tracings.zip`: a book, an archive or a survey that drawings were cut from, or a part of one. |
| `classes` | $classes | One kind of figure, such as a ship or a deer, with other words for it. |

A carving can have both a drawing and a record, so do not add the two numbers together.

Most of the drawings are from $lands. The numbers tell which books and archives were open to us. They do not tell where people carved the most.

The folder `surveys` holds four open surveys in full: Britain, Bohuslän in Sweden, Ireland, and Sweden. All but Bohuslän have measurements.

<details>
<summary>The columns of <code>drawings</code></summary>

| Column | What it holds |
|---|---|
$columns

An empty cell means that we do not know.

</details>

<details>
<summary>The columns of <code>nordic_places</code></summary>

| Column | What it holds |
|---|---|
$place_columns

</details>

<details>
<summary>The kinds of record in <code>catalogue</code></summary>

| `record_kind` | Records | One record is |
|---|---|---|
| `individual_motif` | $individual_motif | One figure. |
| `rock_art_site` | $rock_art_site | One place with rock art. |
| `site_motif_presence` | $site_motif_presence | One kind of figure that the Swedish register notes at a place, without a number. |
| `rock_art_document` | $rock_art_document | One document about rock art in an archive. |
| `panel_motif_count` | $panel_motif_count | How many figures of one kind were counted on a panel or at a place. |
| `rock_art_surface` | $rock_art_surface | One panel. |
| `rock_art_rock` | $rock_art_rock | One rock or outcrop. |
| `rock_art_scene` | $rock_art_scene | One scene of several figures. |
| `rock_art_zone` | $rock_art_zone | One zone with rock art. |

`reported_count` says how many figures a record counts. $placed records, from the four open surveys, say where they are. The others hold only a code, a kind and sometimes a class or a count. Of the $panel_motif_count `panel_motif_count` rows, $bare_counts say neither which kind of figure was counted nor where.

</details>

## How the drawings were made

A computer program cut almost every outline out of a picture: a printed plate, a tracing on plastic, a rubbing or an image of a 3D scan. $book drawings come from books and papers, $archive from public picture archives and $survey from parish surveys in Sweden. The last $ready, from Aspeberget in Sweden and two rocks in Portugal, were published as outlines already. We traced nothing from the rock itself. `source` says where each drawing is from, and `source_url` takes you to the picture, the page or the book for $linked of them.

## How far to trust it

- **The names are for searching.** Only $named drawings have one, and the table below tells how much each is worth.
- **The years are wide.** They belong to a tradition, a region or a site, and hardly ever to the single figure: only $dated_self drawings have years of their own. A minus sign means BCE, and the period `Unknown` means that we have none.
- **The places are rounded** to about a kilometre, and a point can stand for a site, a parish or a whole region. $unplaced drawings have no point on the map.
- **Many outlines are small** and show steps from the pixels of the picture when printed large.
- **One carving can have several drawings**, made by different people in different years.
- **No rock art specialist has checked the whole.** Go back to the source before you build on a single drawing.

| `name_basis` | Drawings | Where the name is from |
|---|---|---|
| `source` | $named_source | The source gives it to this very figure. |
| `spot` | $named_spot | The source gives it to the figure at this spot on the rock. The outline was cut from the plan afterwards, so it can show its neighbour. |
| `plate` | $named_plate | It was given to a whole plate or a whole book, so it can be wrong for this drawing. |
| `archive` | $named_archive | The archive has this word for the whole picture, so it can be wrong for this drawing. |
| `AI model` | $named_AI_model | An AI model suggested it from a small picture, and no person has checked it. |
| `unknown` | $named_unknown | Nobody wrote down where it came from. AI models have looked at a sample of these since, and more names fitted than did not. |
| `none` | $named_none | The drawing has no name yet. |

## If you train a model on it

- There is one split, `train`. Make your own test set by `place` or by `collection`. Rows from one rock or one book look alike, and some show the same carving.
- Shuffle the rows first. They begin with one drawing from each country, the clearest first, then a second from each, and so on.
- Choose your labels by `name_basis`. `source` gives the fewest and the surest.
- `shape` holds 64 numbers for the form of each drawing, and `similar_ids` the twelve drawings most like it.

<img src="https://huggingface.co/datasets/$repo/resolve/main/images/ships.gif" width="400" alt="A grid of carved ships that rock as if on a swell">

*1,600 ships from the dataset. None is turned: each place in the grid goes through the ships by the way they lean.*

## What is left out

- $no_rock_art drawings that turned out to be no rock art: printed letters, scale bars, maps and cracks in the stone.
- $hidden drawings from Australia, Arizona and New Mexico, most of them of people and holy figures. We hold them back until the people whose places they are from have been asked, and nobody has been asked yet.

## The version before this one

This version of $day replaces the one of 5 December 2026, which had 20,302 drawings in fourteen tables. In the new tables `figures` is called `drawings`, `catalogue_observations` is `catalogue`, and `figure_id` is `id`. Names, places and years have been corrected since then; 703 of the old drawings are gone from `tracings.zip`, and 3,120 have changed. The older versions on Hugging Face have been deleted so that six of the hidden drawings do not remain open there.

## How to refer to it

$maker ($year). *Petroglyf, a library of rock art drawings*. Version of $day ($short). https://huggingface.co/datasets/$repo

```bibtex
@misc{petroglyf,
  author = {$maker},
  title = {Petroglyf, a library of rock art drawings},
  year = {$year},
  note = {Version of $day ($short)},
  url = {https://huggingface.co/datasets/$repo}
}
```

For a single drawing, add its `id` and the `source` named on it. The program that made these files, and the history of every correction, are [on GitHub](https://github.com/lukketsvane/petroglyf.iverfinne.no/tree/$commit).

## Mistakes

If something is wrong, or should not be shown, tell us under [Community](https://huggingface.co/datasets/$repo/discussions) or [on GitHub](https://github.com/lukketsvane/petroglyf.iverfinne.no/issues/new). Name the `id` of the drawing.
