import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256 as hash_bytes
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from urllib.parse import urlsplit

import pyarrow as pa
import pyarrow.parquet as pq

from .catalog import ARCHIVE, ATLAS, DATABASE, ROOT, TABLES, connect_readonly, fingerprint, read_json, require, sha256, verify_connection, verify_inputs
from .ingest import path_geometry
from .toro_muerto import SOURCE as TORO_MUERTO_SOURCE
from .nordbornholm import H37_SOURCE, PANEL_SOURCE
from . import public_catalogue
from .source_observations import BEAST_TECHNIQUES, RARAA_OUTLINE_SOURCES

from .scenes import SCENE_COLUMNS, SCENE_KEYS

DEFAULT_OUTPUT = ROOT / "data/releases/v0.2.0-draft"
KEYS = {**{k:(v,) for k,v in TABLES.items()}, **SCENE_KEYS, "registry_records": ("record_id",),
        "registry_outlines": ("record_id",), "depiction_observations": ("record_id",),
        "catalogue_observations": ("observation_id",)}
PUBLIC_COLUMNS = {
    "figures": "figure_id site_uid site_panel_id site_panel_id_provenance site region core_region country lat lon geo_precision_m geo_precision_label geo_level coordinates_provenance coordinate_status site_link_status date_from_year date_to_year dating_method dating_precision_years dating_citation period period_label motif_family motif_class svg_figures_d view_box fill_rule svg_sha256 scale_calibrated scale_source width_px height_px area_px2 vertex_count solidity compactness aspect_ratio hole_count component_count source_id source_archive sha256 source_url media_type crop_x crop_y crop_w crop_h method tracer confidence dual_trace_qa_status trace_severity trace_iou atlas_decision atlas_reason raw_status literature_refs".split(),
    "sites": "site_uid site_panel_id askeladden_id raa_id lamning_id shfa_site_id site_name parish_or_kommune region_or_fylke core_region country lat lon geo_precision_m geo_level coord_source coordinate_status date_from_year date_to_year dating_method dating_precision_years dating_text dating_citation period period_label motif_summary archives source_url".split(),
    "sources": "source_id source_archive source_folder media_type quarantined sha256 source_url site region country raw_status".split(),
    "dual_trace_qa": "figure_id core_region source_archive media_type motif_family polygon_iou hausdorff_px mean_boundary_dist_px area_delta_pct topology_agreement severity cause_category".split(),
    "registry_records": "record_id parent_record_id record_kind country classification".split(),
    "registry_outlines": "record_id width_px height_px path_d fill_rule".split(),
    "depiction_observations": "record_id site_id technique scientific_name common_name taxon_uncertain reported_count".split(),
    "catalogue_observations": public_catalogue.SCHEMA.names,
}
PUBLIC_COLUMNS.update(SCENE_COLUMNS)
EXTRA = {k: pa.string() for k in "site_uid coordinate_status site_link_status svg_sha256 view_box fill_rule atlas_decision atlas_reason raw_status trace_severity".split()}
EXTRA["trace_iou"] = pa.float64()
REGISTRY_CLASSES = {
    "BR": {"rock_art": "rock_art"},
    "PE": {"rock_engraving": "rock_engraving"},
    "SE": {"Hällristning": "rock_carving", "Bildristning": "image_carving", "Hällmålning": "rock_painting"},
    "DK": {"Skåltegn": "cup_mark_site", "Helleristning/billedsten": "rock_carving_or_picture_stone"},
}
PORTUGUESE_MOTIF_SOURCES = (
    "raraa_meijapao", "raraa_meijapao_xml", "raraa_vermelhosa", "raraa_vermelhosa_1",
    "raraa_jose_esteves_3", "raraa_jose_esteves_7", "raraa_jose_esteves_8", "raraa_jose_esteves_19",
)
REGISTRY_CARD = (
    "The Brazilian records represent documented rock-art sites. "
    "Toro Muerto records are engraved boulders. "
    "`registry_records` contains Nordic rock-art register entries, individually recorded Swedish cup marks, ships, footprints, rings and human figures, Danish ships, Portuguese engravings, and early medieval Pictish stone symbols. "
    "Each motif links to its register entry, rock outcrop, or symbol stone by `parent_record_id`. Site entries can cover multiple carvings and can also appear in the `sites` table. "
    "This configuration contains catalogue identifiers, record types, countries and classifications."
)
OUTLINES_CARD = (
    "`registry_outlines` contains vector outlines extracted from the published Côa Valley motif drawings. "
    "Join on `record_id` in `registry_records`. Each path uses the documented sheet's pixel coordinates and even-odd fill. "
    "The vector reproduces the extracted drawing at its original raster size."
)
DEPICTIONS_CARD = (
    "`depiction_observations` contains published wildlife depiction observations from rock-art contexts in Egypt and Nubia. "
    "Rows identify literature records at documented contexts. Individual records may describe several depicted animals. "
    "Counts appear where the source gives an exact number, and technique or species certainty may vary by observation."
)


def schema_for(archive, name):
    if name == "registry_records":
        return pa.schema([(c, pa.string()) for c in PUBLIC_COLUMNS[name]])
    if name == "depiction_observations":
        types = {"reported_count": pa.int64(), "taxon_uncertain": pa.bool_()}
        return pa.schema([(c, types.get(c, pa.string())) for c in PUBLIC_COLUMNS[name]])
    if name in SCENE_COLUMNS or name == "registry_outlines":
        return pa.schema([(c, pa.int64() if c in ("width_px","height_px") else pa.float64() if c in ("a","b","c","d","e","f") else pa.large_string() if c=="path_d" else pa.string()) for c in PUBLIC_COLUMNS[name]])
    original = pq.read_schema(archive / "dataset" / (name + ".parquet"))
    types = {f.name: f.type for f in original}
    return pa.schema([(c, types[c] if c in types else EXTRA[c]) for c in PUBLIC_COLUMNS[name]])


def public_url(url):
    if not url:
        return True
    p = urlsplit(url)
    return p.scheme in ("http", "https") and bool(p.netloc) and not (p.username or p.password)


def write_registry_records(db, path):
    def key(source, record):
        return hash_bytes(f"{source}:{record}".encode()).hexdigest()

    motif_sources = ("kmr_ostergotland_motifs", "kmr_uppsala_motifs", "kmr_sodermanland_motifs", "kmr_vastmanland_motifs",
                     "kmr_sweden_motifs", "kmr_sweden_non_cup_motifs", "kmr_sweden_written_cup_motifs",
                     "kmr_sweden_specialist_motifs")
    sources = ("kmr_rock_art_se", "ff_rock_art_dk", *motif_sources)
    entries = []
    rows = db.execute(f"""
        SELECT source_id, record_id, parent_id, attributes FROM source_observations
        WHERE identity_status = 'unique' AND source_id IN ({','.join('?' for _ in sources)})
        ORDER BY source_id, record_id
    """, sources)
    for source, record, parent, attributes in rows:
        fields = json.loads(attributes)
        country = "DK" if source == "ff_rock_art_dk" else "SE"
        if source in motif_sources:
            kind, classification, parent_id = "individual_motif", fields["motif_class"], key("kmr_rock_art_se", parent)
        else:
            if country == "SE" and fields["aktualitetsstatus"] != "Bekräftad i fält":
                continue
            field = "lamningstyp" if country == "SE" else "anlaegstype"
            kind, classification, parent_id = "rock_art_site", REGISTRY_CLASSES[country][fields[field]], None
        entries.append(dict(zip(PUBLIC_COLUMNS["registry_records"], (key(source, record), parent_id, kind, country, classification))))
    placeholders = ",".join("?" for _ in PORTUGUESE_MOTIF_SOURCES)
    valid_motifs = db.execute(f"""
        SELECT record_id, parent_id FROM source_observations
        WHERE source_id IN ({placeholders})
        GROUP BY record_id, parent_id HAVING sum(identity_status != 'unique') = 0
        ORDER BY record_id, parent_id
    """, PORTUGUESE_MOTIF_SOURCES).fetchall()
    parents = sorted({parent for _, parent in valid_motifs})
    entries += [dict(zip(PUBLIC_COLUMNS["registry_records"],
                         (key("raraa_outcrop", parent), None, "rock_art_outcrop", "PT", "rock_engraving")))
                for parent in parents]
    for record, parent in valid_motifs:
        require(parent and record.startswith(parent + "-"), "Invalid Portuguese motif inventory identity")
        entries.append(dict(zip(PUBLIC_COLUMNS["registry_records"],
                                (key("raraa_motif", record), key("raraa_outcrop", parent), "individual_motif", "PT", "rock_engraving"))))
    danish_ships = db.execute("""
        SELECT record_id FROM source_observations
        WHERE source_id IN ('nordbornholm_motifs', ?) AND identity_status='unique'
        ORDER BY record_id
    """, (H37_SOURCE,)).fetchall()
    if danish_ships:
        site = key("nordbornholm_site", "hammersholm")
        entries.append(dict(zip(PUBLIC_COLUMNS["registry_records"],
                                (site, None, "rock_art_site", "DK", "rock_carving_or_picture_stone"))))
        entries.extend(dict(zip(PUBLIC_COLUMNS["registry_records"],
                                (key("nordbornholm_motif", record), site, "individual_motif", "DK", "ship")))
                       for (record,) in danish_ships)
    danish_panels = db.execute("""
        SELECT record_id FROM source_observations WHERE source_id=? AND identity_status='unique' ORDER BY record_id
    """, (PANEL_SOURCE,)).fetchall()
    require(not danish_panels or danish_ships, "Missing Hammersholm parent register record")
    entries.extend(dict(zip(PUBLIC_COLUMNS["registry_records"], (key(PANEL_SOURCE, record),
                        key("nordbornholm_site", "hammersholm"), "rock_art_surface", "DK", "rock_engraving")))
                   for (record,) in danish_panels)
    pictish = db.execute("""
        SELECT record_id, parent_id FROM source_observations
        WHERE source_id='pictish_class_i_sproat' AND identity_status='unique'
        ORDER BY record_id
    """).fetchall()
    entries.extend(dict(zip(PUBLIC_COLUMNS["registry_records"],
                            (key("pictish_class_i_stone", parent), None, "rock_art_stone", "GB", "incised_symbol_stone")))
                   for parent in sorted({parent for _, parent in pictish}))
    entries.extend(dict(zip(PUBLIC_COLUMNS["registry_records"],
                            (key("pictish_class_i_motif", record), key("pictish_class_i_stone", parent),
                             "individual_motif", "GB", "incised_symbol")))
                   for record, parent in pictish)
    peruvian_outcrops = db.execute("""
        SELECT record_id FROM source_observations WHERE source_id=? AND identity_status='unique' ORDER BY record_id
    """, (TORO_MUERTO_SOURCE,)).fetchall()
    if peruvian_outcrops:
        parent = key("toro_muerto_site", "toro-muerto")
        entries.append(dict(zip(PUBLIC_COLUMNS["registry_records"],
                            (parent, None, "rock_art_site", "PE", "rock_engraving"))))
        entries.extend(dict(zip(PUBLIC_COLUMNS["registry_records"],
                            (key(TORO_MUERTO_SOURCE, record), parent, "rock_art_outcrop", "PE", "rock_engraving")))
                       for (record,) in peruvian_outcrops)
    brazilian_sites = db.execute(
        "SELECT record_id FROM source_observations WHERE source_id='sicg_iphan_rupestre' AND identity_status='unique' ORDER BY record_id"
    )
    entries.extend(dict(zip(PUBLIC_COLUMNS["registry_records"],
                            (key("sicg_iphan_rupestre", record), None, "rock_art_site", "BR", "rock_art")))
                   for (record,) in brazilian_sites)
    table = pa.Table.from_pylist(entries, schema=schema_for(None, "registry_records"))
    validate_registry_records(table)
    pq.write_table(table, path, compression="zstd")
    return table.num_rows


def validate_registry_records(table):
    rows = table.to_pylist()
    sites = {r["record_id"]: r["country"] for r in rows if r["record_kind"] == "rock_art_site"}
    outcrops = {r["record_id"]: r["country"] for r in rows if r["record_kind"] == "rock_art_outcrop"}
    stones = {r["record_id"] for r in rows if r["record_kind"] == "rock_art_stone"}
    ids = [r["record_id"] for r in rows]
    require(len(set(ids)) == len(ids) and all(r and len(r) == 64 for r in ids), "Duplicate or missing register record ID")
    for row in rows:
        kind, country, classification, parent = (row[k] for k in ("record_kind", "country", "classification", "parent_record_id"))
        if kind == "rock_art_site":
            require(parent is None and classification in REGISTRY_CLASSES.get(country, {}).values(), "Invalid register site")
        elif kind == "rock_art_stone":
            require(parent is None and country == "GB" and classification == "incised_symbol_stone",
                    "Invalid Pictish stone")
        elif classification == "incised_symbol":
            require(kind == "individual_motif" and country == "GB" and parent in stones,
                    "Invalid or unlinked Pictish motif")
        elif kind == "rock_art_outcrop":
            require(classification == "rock_engraving" and ((country == "PT" and parent is None)
                    or (country == "PE" and sites.get(parent) == "PE")), "Invalid or unlinked rock-art outcrop")
        elif country == "PT":
            require(kind == "individual_motif" and classification == "rock_engraving" and outcrops.get(parent) == country,
                    "Invalid or unlinked Portuguese motif")
        elif kind == "rock_art_surface":
            require(country == "DK" and sites.get(parent) == country and classification == "rock_engraving",
                    "Invalid or unlinked Danish rock-art surface")
        elif country == "DK":
            require(kind == "individual_motif" and classification == "ship" and sites.get(parent) == country,
                    "Invalid or unlinked Danish motif")
        else:
            require(kind == "individual_motif" and country == "SE" and sites.get(parent) == country
                    and classification in {"cup_mark", "ship", "foot", "ring", "human", "animal",
                                           "wheel_cross", "ring_cross", "weapon_figure", "cross"},
                    "Invalid or unlinked register motif")


def write_registry_outlines(db, path):
    rows = db.execute(f"""
        SELECT record_id, json_extract(attributes, '$.outline') FROM source_observations
        WHERE source_id IN ({','.join('?' for _ in RARAA_OUTLINE_SOURCES)})
          AND identity_status='unique' AND json_type(attributes, '$.outline')='object'
        ORDER BY record_id
    """, RARAA_OUTLINE_SOURCES)
    entries = []
    for record, attributes in rows:
        outline = json.loads(attributes)
        entries.append(dict(record_id=hash_bytes(f"raraa_motif:{record}".encode()).hexdigest(),
                            width_px=outline["width_px"], height_px=outline["height_px"],
                            path_d=outline["path_d"], fill_rule="evenodd"))
    table = pa.Table.from_pylist(entries, schema=schema_for(None, "registry_outlines"))
    pq.write_table(table, path, compression="zstd")
    return table.num_rows


def write_depiction_observations(db, path):
    rows = db.execute("""
        SELECT record_id, parent_id, reported_count, attributes FROM source_observations
        WHERE source_id='beast_rock_art' AND identity_status='unique'
          AND json_extract(attributes, '$.publication_eligible')=1
        ORDER BY record_id
    """)
    entries = []
    for record, parent, count, attributes in rows:
        details = json.loads(attributes)
        entries.append(dict(record_id=hash_bytes(record.encode()).hexdigest(), site_id=parent.removeprefix("beast:site:"),
                            technique=BEAST_TECHNIQUES[details["Depiction type/Object"]],
                            scientific_name=details.get("Scientific_Name") or None, common_name=details["Common_Name"],
                            taxon_uncertain=bool(details.get("ID_Certainty")), reported_count=count))
    table = pa.Table.from_pylist(entries, schema=schema_for(None, "depiction_observations"))
    pq.write_table(table, path, compression="zstd")
    return table.num_rows


def validate_export(output):
    output = Path(output)
    manifest = read_json(output / "MANIFEST.json")
    require(manifest["status"] == "draft_not_published", "Unexpected release status")
    keys = set(KEYS)
    for name in ("registry_records", "registry_outlines", "depiction_observations", "catalogue_observations"):
        if name + ".parquet" not in manifest["files"]:
            keys.remove(name)
    require(set(manifest["files"]) == {"README.md", *(name + ".parquet" for name in keys)}, "Unexpected manifest files")
    require({p.name for p in output.iterdir()} == set(manifest["files"]) | {"MANIFEST.json"}, "Unexpected release contents")
    tables = {}
    for name, checksum in manifest["files"].items():
        require(sha256(output / name) == checksum, "Release hash mismatch: " + name)
        if name.endswith(".parquet"):
            key = name[:-8]
            t = pq.read_table(output / name)
            require(t.column_names == PUBLIC_COLUMNS[key], "Unexpected release fields")
            require(t.num_rows == manifest["rows"][key], "Release count mismatch")
            ids = list(zip(*(t[k].to_pylist() for k in KEYS[key])))
            require(all(None not in row for row in ids) and len(set(ids)) == len(ids), "Duplicate or missing ID")
            tables[key] = t
    if "registry_records" in tables:
        validate_registry_records(tables["registry_records"])
    if "catalogue_observations" in tables:
        public_catalogue.validate_table(tables["catalogue_observations"])
    if "registry_outlines" in tables:
        require("registry_records" in tables, "Missing registry for outlines")
        motifs = {r["record_id"] for r in tables["registry_records"].to_pylist()
                  if r["country"] == "PT" and r["record_kind"] == "individual_motif"}
        for row in tables["registry_outlines"].to_pylist():
            x0, y0, x1, y1 = path_geometry(row["path_d"])["bounds"]
            require(row["record_id"] in motifs and row["fill_rule"] == "evenodd"
                    and 0 <= x0 < x1 <= row["width_px"] and 0 <= y0 < y1 <= row["height_px"],
                    "Invalid or unlinked registry outline")
    if "depiction_observations" in tables:
        depictions = tables["depiction_observations"]
        require(depictions.schema == schema_for(None, "depiction_observations"), "Unexpected depiction observation types")
        for row in depictions.to_pylist():
            require(all(row[k] and len(row[k]) == 64 and all(c in "0123456789abcdef" for c in row[k]) for k in ("record_id", "site_id"))
                    and row["technique"] in BEAST_TECHNIQUES.values() and row["common_name"] and row["taxon_uncertain"] is not None
                    and (row["reported_count"] is None or row["reported_count"] > 0), "Invalid rock-art depiction observation")
    f, s, a, q = (tables[k] for k in ("figures", "sites", "sources", "dual_trace_qa"))
    require(set(f["source_id"].to_pylist()) <= set(a["source_id"].to_pylist()), "Unlinked figure sources")
    require(set(x for x in f["site_uid"].to_pylist() if x is not None) <= set(s["site_uid"].to_pylist()), "Unlinked site")
    require(set(q["figure_id"].to_pylist()) <= set(f["figure_id"].to_pylist()), "Unlinked QA")
    require(all(f["svg_figures_d"].to_pylist()), "Missing geometry")
    require("exclude" not in f["atlas_decision"].to_pylist(), "Excluded geometry exported")
    for t in (f, s, a):
        require(all(public_url(x) for x in t["source_url"].to_pylist()), "Unexpected source URL")
    frames, scenes, elements = (tables[k].to_pylist() for k in ("source_frames","scenes","elements"))
    frame_ids={r["frame_id"] for r in frames}
    scene_frames={r["scene_id"]:r["frame_id"] for r in scenes}
    element_frames={r["element_id"]:r["frame_id"] for r in elements}
    figure_ids=set(f["figure_id"].to_pylist())
    source_ids=set(a["source_id"].to_pylist())
    require(all(r["source_id"] in source_ids for r in frames),"Unlinked frame source")
    require(all(r["frame_id"] in frame_ids and (r["parent_scene_id"] is None or scene_frames.get(r["parent_scene_id"])==r["frame_id"]) for r in scenes),"Invalid scene hierarchy")
    require(all(r["frame_id"] in frame_ids and ((r["figure_id"] in figure_ids and r["kind"]=="archive_trace") or (r["figure_id"] is None and r["kind"] in ("manual_trace","figma_trace") and r["path_d"])) for r in elements),"Unlinked element")
    require(all(r["scene_id"] in scene_frames and r["element_id"] in element_frames and scene_frames[r["scene_id"]]==element_frames[r["element_id"]] for r in tables["scene_members"].to_pylist()),"Invalid membership")
    require(all(r["parent_element_id"] in element_frames and r["child_element_id"] in element_frames for r in tables["element_relations"].to_pylist()),"Unlinked component")
    require(all(r["scene_id"] in scene_frames and r["related_scene_id"] in scene_frames for r in tables["scene_relations"].to_pylist()),"Unlinked scene relation")
    return manifest


def build_card(counts, stats, provenance):
    configs = "\n".join(f"  - config_name: {name}\n    data_files:\n      - split: train\n        path: {name}.parquet" for name in KEYS)
    return f"""---
pretty_name: Petroglyf Nordic Rock Art
language:
  - en
license: other
license_name: mixed-source-provenance
license_link: https://github.com/lukketsvane/petroglyf.iverfinne.no/blob/main/database/docs/DATA_POLICY.md
tags:
  - archaeology
  - rock-art
  - cultural-heritage
  - svg
  - geospatial
  - research
configs:
{configs}
---

# Petroglyf: Nordic Rock Art

![Corpus-scale overview of rock-art forms](https://raw.githubusercontent.com/lukketsvane/petroglyf.iverfinne.no/main/database/docs/images/morphology-20261202/corpus-overview.png)

Petroglyf is a research atlas of source-linked rock-art vectors, archaeological records and reconstructed compositions, beginning in the Nordic countries.

[Atlas](https://petroglyf.iverfinne.no/) · [Form explorer](https://petroglyf.iverfinne.no/view/) · [Figma](https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2) · [GitHub](https://github.com/lukketsvane/petroglyf.iverfinne.no)

*Shape similarity, not evolutionary ancestry. The figures below show selected archived vectors in original orientation, normalized for display.*

## Visual research

![Corpus detail: 256 numbered display positions](https://raw.githubusercontent.com/lukketsvane/petroglyf.iverfinne.no/main/database/docs/images/morphology-20261202/corpus-detail.png)

*Exploratory archive overview and detail, not counts of authenticated carvings.*

![Tree of forms: 50 archived traces in 25 shape clusters](https://raw.githubusercontent.com/lukketsvane/petroglyf.iverfinne.no/main/database/docs/images/morphology-20261202/tree-of-forms.png)

![Vessel morphology](https://raw.githubusercontent.com/lukketsvane/petroglyf.iverfinne.no/main/database/docs/images/morphology-20261202/vessel-morphology.png)

![Human morphology](https://raw.githubusercontent.com/lukketsvane/petroglyf.iverfinne.no/main/database/docs/images/morphology-20261202/human-morphology.png)

[Full morphology atlas](https://petroglyf.iverfinne.no/morphology.html) · [Selection, method and image hashes](https://raw.githubusercontent.com/lukketsvane/petroglyf.iverfinne.no/main/database/docs/images/morphology-20261202/selection.json)

## Dataset contents

**Research release candidate (v0.2.0), not fully archaeologically validated.** The tables contain derived vector paths, associated metadata and register records.

| Configuration | Records |
|---|---:|
| figures | {counts['figures']:,} |
| sites | {counts['sites']:,} |
| sources | {counts['sources']:,} |
| dual_trace_qa | {counts['dual_trace_qa']:,} |
| source_frames | {counts['source_frames']:,} |
| scenes | {counts['scenes']:,} |
| elements | {counts['elements']:,} |
| scene_members | {counts['scene_members']:,} |
| element_relations | {counts['element_relations']:,} |
| scene_relations | {counts['scene_relations']:,} |
| registry_records | {counts['registry_records']:,} |
| registry_outlines | {counts['registry_outlines']:,} |
| depiction_observations | {counts['depiction_observations']:,} |
| catalogue_observations | {counts['catalogue_observations']:,} |

`catalogue_observations` indexes the uniquely identified observations in the SQLite catalogue using public IDs, record kinds, broad classifications and reported counts. The same snapshot format is browsable in the [catalogue](https://petroglyf.iverfinne.no/catalogue/).

{REGISTRY_CARD}

{OUTLINES_CARD}

{DEPICTIONS_CARD}

## Scenes and elements

Each source composition reassembles existing traces using their original crop offsets. It is a partial reconstruction of a source image, not a verified archaeological scene. Source-frame dimensions and their evidence status are retained. Elements have independent identities, affine transforms and many-to-many scene memberships; manually authored component and cross-source scene relationships are distinct from automatic placement. Archived elements reference the original figure path; manual elements carry their own path. Elements of kind `figma_trace`, grouped in `candidate_composition` scenes, are retraced in Figma from the source and passed independent source review (`review_status` candidate); they are not archaeologically approved. They can depict the same ink as archive regions of the same frame, so never add the two representations together. Render elements independently with their recorded transforms and fill rules, not as one concatenated even-odd path. The archive's original extraction limit was 24 regions per source, so completeness must never be inferred. Multiple source observations may depict the same physical panel; they are not automatically merged.

The figures configuration preserves the archived vector path, original viewBox and even-odd fill rule. Known atlas exclusions and unmatched geometry are omitted. Review records and automated trace disagreements remain explicitly flagged. Independent trace agreement is not archaeological authentication. The source catalogue includes metadata for quarantined images; image content is not included.

## Quality and coverage

- Independent trace-agreement passes included: {stats['trace_agreement_passes']:,}.
- Figures without an independent second trace: {stats['not_dual_traced']:,}.
- Coordinates are reported source locations, often site centroids, not measured positions of individual carvings. Country bounding-box checks are only a plausibility screen. Coordinates failing that screen are null in this export.
- No absolute physical scale is inferred where none is documented.
- Nordic coverage is incomplete. Missing records are not evidence that no carvings exist.

## Geometry and provenance

Ancient motifs are distinct from modern source representations. The vector catalogue keeps source IDs, links and checksums as provenance.

## Usage

~~~python
from datasets import load_dataset
figures = load_dataset("parquet", data_files="figures.parquet", split="train")
~~~

The Hub train split is a storage convention, not an evaluation partition. Group by source SHA-256 and archaeological site when designing machine-learning train/test splits. Never randomly split sibling crops from the same source.

## Reproducibility

Source snapshot: {provenance['source_commit']}.

MANIFEST.json contains file checksums, row counts and input fingerprints. Preparation and validation code is available at [Petroglyf](https://github.com/lukketsvane/petroglyf.iverfinne.no). Cite the source institutions and the exact release revision alongside the project.
"""


def build(archive=ARCHIVE, database=DATABASE, atlas=ATLAS, output=DEFAULT_OUTPUT):
    archive, database, atlas, output = map(Path, (archive, database, atlas, output))
    require(not output.exists(), f"Release already exists: {output}. Use a new version directory.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect_readonly(database)) as db, tempfile.TemporaryDirectory(prefix="release-", dir=output.parent) as temp:
        verify_connection(db)
        verify_inputs(db, archive, atlas)
        db.row_factory = sqlite3.Row
        provenance = fingerprint(archive, atlas)
        provenance.pop("source_observations_sha256", None)
        stage = Path(temp) / "candidate"
        stage.mkdir()
        counts = {}
        statuses = Counter()
        where = "geometry_status='matched' AND coalesce(atlas_decision,'')!='exclude' AND coalesce(motif_class,'')!='non_motif_artifact'"
        queries = {
            "figures": f"FROM figure_catalog WHERE {where}",
            "sites": "FROM sites JOIN site_audit USING(site_uid)",
            "sources": "FROM sources JOIN source_audit USING(source_id)",
            "dual_trace_qa": f"FROM dual_trace_qa WHERE figure_id IN (SELECT figure_id FROM figure_catalog WHERE {where})",
        }
        # Figma candidates are released only where source review found them eligible; withheld observations stay out.
        eligible = f"SELECT element_id FROM elements WHERE review_status!='rejected' AND (kind='figma_trace' AND element_id IN (SELECT element_id FROM element_catalog WHERE count_status='eligible') OR kind!='figma_trace' AND (figure_id IS NULL OR figure_id IN (SELECT figure_id FROM figure_catalog WHERE {where})))"
        queries.update({
            "source_frames": "FROM source_frames",
            "scenes": f"FROM scenes WHERE kind!='candidate_composition' OR scene_id IN (SELECT scene_id FROM scene_members WHERE element_id IN ({eligible}))",
            "elements": f"FROM elements WHERE element_id IN ({eligible})",
            "scene_members": f"FROM scene_members WHERE element_id IN ({eligible})",
            "element_relations": f"FROM element_relations WHERE parent_element_id IN ({eligible}) AND child_element_id IN ({eligible})",
            "scene_relations": "FROM scene_relations",
        })
        for name, query in queries.items():
            schema = schema_for(archive, name)
            bools = [f.name for f in schema if pa.types.is_boolean(f.type)]
            cursor = db.execute(f"SELECT {','.join(PUBLIC_COLUMNS[name])} {query} ORDER BY {','.join(KEYS[name])}")
            count = 0
            with pq.ParquetWriter(stage / (name + ".parquet"), schema, compression="zstd") as writer:
                while batch := cursor.fetchmany(512):
                    rows = [dict(r) for r in batch]
                    for r in rows:
                        for key in bools:
                            if r[key] is not None:
                                r[key] = bool(r[key])
                        if name in ("figures", "sites") and r["coordinate_status"] != "reported":
                            r["lat"] = r["lon"] = None
                        if name == "figures":
                            statuses[r["dual_trace_qa_status"]] += 1
                    writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                    count += len(rows)
            counts[name] = count
            print(f"Exported {name}: {count:,}", flush=True)
        counts["registry_records"] = write_registry_records(db, stage / "registry_records.parquet")
        counts["registry_outlines"] = write_registry_outlines(db, stage / "registry_outlines.parquet")
        counts["depiction_observations"] = write_depiction_observations(db, stage / "depiction_observations.parquet")
        catalogue = public_catalogue.export(
            db, public_catalogue.catalogue_key(ROOT / '.local' / 'catalogue-export' / 'key'),
            parquet=stage / 'catalogue_observations.parquet',
        )
        counts['catalogue_observations'] = catalogue['total']
        stats = {"trace_agreement_passes": statuses["verified_pass"], "not_dual_traced": statuses["not_dual_traced"], "qa_status": dict(statuses), "withheld_figures": db.execute("SELECT count(*) FROM figures").fetchone()[0] - counts["figures"]}
        (stage / "README.md").write_text(build_card(counts, stats, provenance), encoding="utf-8", newline="\n")
        manifest = {"version": "0.2.0-draft", "status": "draft_not_published", "provenance": provenance, "rows": counts, "quality": stats, "files": {p.name: sha256(p) for p in sorted(stage.iterdir())}}
        (stage / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        validate_export(stage)
        stage.rename(output)
    return manifest


def publish(repo=None):
    """Build the release from the live catalogue and replace the Hugging Face dataset with it."""
    from huggingface_hub import HfApi
    api = HfApi()
    repo = repo or os.environ.get("PETROGLYF_HF_REPO") or api.whoami()["name"] + "/petroglyf"
    DEFAULT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hub-", dir=DEFAULT_OUTPUT.parent) as temp:
        folder = Path(temp) / "release"
        manifest = build(output=folder)
        api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
        commit = api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=folder, delete_patterns=["*.parquet"],
            commit_message=f"Catalogue update: {manifest['rows']['figures']:,} figures, {manifest['rows']['elements']:,} elements")
    return {"repo": repo, "revision": commit.oid, "rows": manifest["rows"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "check", "publish"], default="build", nargs="?")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--repo", help="Hugging Face dataset repository (default: PETROGLYF_HF_REPO or <user>/petroglyf)")
    args = parser.parse_args()
    manifest = publish(args.repo) if args.action == "publish" else build(output=args.output) if args.action == "build" else validate_export(args.output)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
