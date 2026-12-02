from collections import Counter
import csv
import hashlib
import io
import json
import math
import re
from uuid import UUID
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .ingest import path_geometry


SOURCES = {
    "bohuslan_report_16": (
        "panel_motif_count",
        "https://hallristning.se/filer/Tanum.pdf",
        "https://hallristning.se/filer/Tanum.pdf",
        ("panels.csv",),
    ),
    "hirada": (
        "individual_motif",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("motifs.json",),
    ),
    "hirada_surfaces": (
        "rock_art_surface",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("surfaces.jsonl",),
    ),
    "hirada_scenes": (
        "rock_art_scene",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("scenes.jsonl",),
    ),
    "hirada_rocks": (
        "rock_art_rock",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("rocks.jsonl",),
    ),
    "hirada_sites": (
        "rock_art_site",
        "https://www.hirada.org/",
        "https://www.hirada.org/about",
        ("sites.jsonl",),
    ),
    "hirada_zones": (
        "rock_art_zone",
        "https://www.hirada.org/",
        "https://www.hirada.org/about",
        ("zones.jsonl",),
    ),
    "era": (
        "panel_motif_count",
        "https://doi.org/10.5284/1138794",
        "https://archaeologydataservice.ac.uk/about/policies/use-access-to-data/ads-terms-of-use-and-access/",
        ("ERA_PANELS.csv", "ERA_MOTIFS.csv", "ERA_MOTIF_TYPES.csv"),
    ),
    "moyano": (
        "individual_motif",
        "https://doi.org/10.5281/zenodo.22644490",
        "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        ("vector-snapshot.zip",),
    ),
    "raraa_vermelhosa": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/QROJWY",
        "https://datarepositorium.uminho.pt/dataset.xhtml?persistentId=doi%3A10.34622%2Fdatarepositorium%2FQROJWY",
        ("motifs.csv",),
    ),
    "raraa_meijapao": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/CGN80B",
        "https://datarepositorium.uminho.pt/dataset.xhtml?persistentId=doi%3A10.34622%2Fdatarepositorium%2FCGN80B",
        ("motifs.csv",),
    ),
    "raraa_meijapao_xml": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/KZEINV",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("motivo.xml", "afloramento.xml"),
    ),
    "raraa_jose_esteves_3": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/XCHSEP",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"output_{i}.jpeg" for i in range(1, 11)),
    ),
    "raraa_jose_esteves_8": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/PONZKO",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"VZE-rocha08_{i}.jpeg" for i in range(1, 22)),
    ),
    "raraa_jose_esteves_19": (
        "individual_motif",
        "https://doi.org/10.34622/datarepositorium/XQGWV8",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        ("sheets.json",) + tuple(f"VZE-Rocha19_{i}.jpeg" for i in range(1, 64)),
    ),
    "kuuku_iyu": (
        "individual_motif",
        "https://doi.org/10.5281/zenodo.15694058",
        "https://zenodo.org/records/12730323",
        ("Marshall2018v03.csv",),
    ),
    "wadi_al_ajal": (
        "rock_art_surface",
        "https://doi.org/10.7488/ds/2609",
        "https://datashare.ed.ac.uk/items/c975d85d-ed74-4567-a4e0-7f7ac03a2098",
        ("7_DATABASE_FINAL_2019.xlsx",),
    ),
    "scrap": (
        "panel_motif_count",
        "https://doi.org/10.1186/s40494-024-01183-8",
        "https://www.nature.com/articles/s40494-024-01183-8",
        ("MCA_Motifs_Data.csv",),
    ),
    "awunbarna": (
        "individual_motif",
        "https://doi.org/10.1080/03122417.2024.2397899",
        "https://digital.library.adelaide.edu.au/items/004c9970-12db-4579-a7f5-21752a773e81",
        ("table1.csv",),
    ),
    "rupe_magna": (
        "individual_motif",
        "https://doi.org/10.5281/zenodo.21300390",
        "https://zenodo.org/records/21300390",
        ("record.json",),
    ),
    "irish_nms": (
        "rock_art_surface",
        "https://heritagedata.maps.arcgis.com/sharing/rest/content/items/c1723d27615347f5aae767c65489de62/data",
        "https://creativecommons.org/licenses/by/4.0/",
        ("irish_nms_prehistoric_rock_art.csv",),
    ),
    "rings_in_the_rock": (
        "rock_art_surface",
        "https://doi.org/10.5281/zenodo.24136769",
        "https://creativecommons.org/licenses/by/4.0/",
        ("carved_rocks.csv",),
    ),
    "lower_amur": (
        "rock_art_surface",
        "https://aurockart.ru/catalog/",
        "https://aurockart.ru/project/",
        ("surface-inventory.json",),
    ),
}

SCHEMA = """
CREATE TABLE external_sources (
    source_id TEXT PRIMARY KEY NOT NULL,
    record_kind TEXT NOT NULL CHECK(record_kind IN (
        'individual_motif','panel_motif_count','rock_art_surface','rock_art_scene','rock_art_rock','rock_art_site','rock_art_zone'
    )),
    source_url TEXT NOT NULL,
    terms_url TEXT NOT NULL,
    input_sha256 TEXT NOT NULL
);
CREATE TABLE source_observations (
    source_id TEXT NOT NULL REFERENCES external_sources(source_id),
    record_id TEXT NOT NULL,
    record_code TEXT NOT NULL,
    parent_id TEXT NOT NULL,
    identity_status TEXT NOT NULL CHECK(identity_status IN ('unique','conflict')),
    reported_count INTEGER CHECK(reported_count > 0),
    attributes TEXT NOT NULL,
    PRIMARY KEY(source_id, record_id, record_code, parent_id, attributes)
);
CREATE INDEX source_observations_code ON source_observations(source_id, record_code);
CREATE INDEX source_observations_parent ON source_observations(source_id, parent_id);
"""


def inputs(archive):
    base = archive / "metadata/source-observations"
    for source_id, (_, _, _, names) in SOURCES.items():
        paths = [base / source_id / name for name in names]
        measured = base / source_id / "measurements.csv"
        if source_id == "bohuslan_report_16" and measured.is_file():
            paths.append(measured)
        drawings = base / source_id / "source-drawings.zip"
        if source_id == "wadi_al_ajal" and drawings.is_file():
            paths.append(drawings)
        zone_links = base / source_id / "rock-zone-links.jsonl"
        if source_id == "hirada_rocks" and zone_links.is_file():
            paths.append(zone_links)
        if any(path.is_file() for path in paths):
            yield source_id, {path.name: path.read_bytes() for path in paths}


def fingerprint(sources):
    return {
        source: {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        for source, files in sources.items()
    }


def canonical(attributes):
    return json.dumps(attributes, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def hirada(files):
    entries = set()
    for row in json.loads(files["motifs.json"]):
        record_id = str(UUID(row["id"]))
        code = row["motif_code"].strip()
        parent_id = str(UUID(row["surface_id"]))
        if not re.match(r"^[A-Z]{3}-.+(?:-|\.)Mo\d+", code):
            raise ValueError(f"Invalid HiRADa motif code: {code!r}")
        keys = (
            "scene_id", "height", "width", "motif_size_id", "motif_direction_id", "motif_drawing_id",
            "production_technique_id", "uncertain_technique", "patina_id", "motif_category_id",
            "uncertain_category", "motif_identification_id", "uncertain_motif", "number_in_group",
            "motif_style_id", "uncertain_style", "period_id", "uncertain_period",
        )
        attributes = {key: None if row[key] == -999 else row[key] for key in keys}
        if attributes["scene_id"] is not None:
            attributes["scene_id"] = str(UUID(attributes["scene_id"]))
        entries.add((record_id, code, parent_id, canonical(attributes)))
    if not entries:
        raise ValueError("Empty HiRADa motif response")
    ids = Counter(row[0] for row in entries)
    codes = Counter(row[1] for row in entries)
    for record_id, code, parent_id, attributes in sorted(entries):
        yield record_id, code, parent_id, "unique" if ids[record_id] == codes[code] == 1 else "conflict", None, attributes


def hirada_surfaces(files):
    seen_ids, seen_codes = set(), set()
    for line in files["surfaces.jsonl"].splitlines():
        row = json.loads(line)
        record_id = str(UUID(row["record_id"]))
        code = row["observed_surface_code_prefix"]
        accepted, conflicts = row["accepted_motif_links"], row["conflicting_motif_links"]
        if (record_id in seen_ids or code in seen_codes or not re.fullmatch(r"[A-Z]{3}-.+[-.]Su[0-9]+", code)
                or row["source_id"] != "hirada" or row["record_kind"] != "rock_art_surface"
                or type(accepted) is not int or type(conflicts) is not int
                or accepted < 0 or conflicts < 0 or accepted + conflicts == 0):
            raise ValueError(f"Invalid or repeated HiRADa surface identity: {record_id!r}")
        seen_ids.add(record_id)
        seen_codes.add(code)
        attributes = {"motif_source_id": "hirada", "code_provenance": "observed_motif_code_prefix",
                      "accepted_motif_links": accepted, "conflicting_motif_links": conflicts}
        yield record_id, code, "hirada", "unique", None, canonical(attributes)
    if not seen_ids:
        raise ValueError("Empty HiRADa surface inventory")


def verify_hirada_surface_links(db):
    pattern = re.compile(r"([A-Z]{3}-.+[-.]Su[0-9]+)[-.]Mo[0-9]+.*")
    motif_links = Counter()
    for identifier, code, status in db.execute(
        "SELECT parent_id,record_code,identity_status FROM source_observations WHERE source_id='hirada'"
    ):
        prefix = pattern.fullmatch(code)
        if not prefix:
            raise ValueError(f"HiRADa motif code has no surface prefix: {code!r}")
        motif_links[identifier, prefix[1], status] += 1
    surface_links = {}
    for identifier, prefix, attributes in db.execute(
        "SELECT record_id,record_code,attributes FROM source_observations WHERE source_id='hirada_surfaces'"
    ):
        values = json.loads(attributes)
        for status, field in (("unique", "accepted_motif_links"), ("conflict", "conflicting_motif_links")):
            if values[field]:
                surface_links[identifier, prefix, status] = values[field]
    if motif_links != surface_links:
        raise ValueError("HiRADa surface snapshot differs from the motif parent links")


def hirada_scenes(files):
    for line in files["scenes.jsonl"].splitlines():
        row = json.loads(line)
        record_id = str(UUID(row["record_id"]))
        surface = str(UUID(row["parent_surface_id"]))
        if row["source_id"] != "hirada" or row["record_kind"] != "rock_art_scene" or type(row["motif_link_count"]) is not int:
            raise ValueError(f"Invalid HiRADa scene identity: {record_id}")
        attributes = {key: row[key] for key in ("observed_rock_code_prefix", "motif_link_count")}
        yield record_id, record_id, surface, "unique", None, canonical(attributes)


def hirada_rocks(files):
    links = {}
    for line in files.get("rock-zone-links.jsonl", b"").splitlines():
        row = json.loads(line)
        prefix = row["observed_rock_code_prefix"]
        if prefix in links:
            raise ValueError(f"Repeated HiRADa rock-zone link: {prefix}")
        links[prefix] = str(UUID(row["zone_id"]))
    if "rock-zone-links.jsonl" in files and not links:
        raise ValueError("Empty HiRADa rock-zone crosswalk")
    for line in files["rocks.jsonl"].splitlines():
        row = json.loads(line)
        code = row["observed_rock_code_prefix"]
        if row["source_id"] != "hirada" or row["record_kind"] != "rock_art_rock" or not isinstance(row["child_surface_ids"], list):
            raise ValueError(f"Invalid HiRADa rock identity: {code}")
        attributes = {"child_surface_ids": row["child_surface_ids"], "code_provenance": "observed_motif_code_prefix"}
        yield code, code, links.pop(code, "hirada"), "unique", None, canonical(attributes)
    if links:
        raise ValueError("HiRADa rock-zone crosswalk includes unknown rock codes")


def hirada_sites(files):
    seen = set()
    for line in files["sites.jsonl"].splitlines():
        row = json.loads(line)
        code, region = row["record_code"], row["region_code"]
        if (not code.startswith(region + "-") or code in seen or row["record_kind"] != "rock_art_site"
                or row["map_class"] not in (1, 2, 3) or row["source_url"] != f"https://www.hirada.org/sites/{code}"):
            raise ValueError(f"Invalid or repeated HiRADa site: {code}")
        seen.add(code)
        yield code, code, region, "unique", None, canonical({
            "site_name": row["site_name"], "map_class": row["map_class"], "source_url": row["source_url"],
        })


def hirada_zones(files):
    identifiers, codes = set(), set()
    for line in files["zones.jsonl"].splitlines():
        row = json.loads(line)
        record_id = str(UUID(row["record_id"]))
        code, site = row["record_code"], row["site_code"]
        if (not re.fullmatch(re.escape(site) + r"[-.]Zo[0-9]+", code)
                or record_id in identifiers or code in codes or row["record_kind"] != "rock_art_zone"
                or row["source_url"] != f"https://www.hirada.org/sites/{site}"):
            raise ValueError(f"Invalid or repeated HiRADa zone: {code}")
        identifiers.add(record_id)
        codes.add(code)
        yield record_id, code, site, "unique", None, canonical({
            "zone_name": row["zone_name"], "source_url": row["source_url"],
        })


def verify_hirada_site_zone_links(db):
    sites = {row[0] for row in db.execute("SELECT record_id FROM source_observations WHERE source_id='hirada_sites'")}
    zones = {}
    for record_id, code, site in db.execute(
        "SELECT record_id,record_code,parent_id FROM source_observations WHERE source_id='hirada_zones'"
    ):
        if site not in sites:
            raise ValueError(f"HiRADa zone has an unknown parent site: {code}")
        zones[code] = record_id
    rocks = db.execute("SELECT record_code,parent_id FROM source_observations WHERE source_id='hirada_rocks'").fetchall()
    if not rocks or any(zones.get(re.split(r"[-.]Ro", rock)[0]) != zone for rock, zone in rocks):
        raise ValueError("HiRADa rock-zone links differ from the publisher zone codes")


def verify_hirada_hierarchy(db):
    code_pattern = re.compile(r"([A-Z]{3}-.+?[-.]Ro[0-9]+)[-.]Su[0-9]+[-.]Mo[0-9]+.*")
    surfaces, rocks, scenes = {}, {}, Counter()
    for surface, code, attributes in db.execute(
        "SELECT parent_id,record_code,attributes FROM source_observations WHERE source_id='hirada'"
    ):
        match = code_pattern.fullmatch(code)
        if not match or surfaces.setdefault(surface, match[1]) != match[1]:
            raise ValueError(f"HiRADa surface has conflicting or missing rock evidence: {surface}")
        rock = match[1]
        rocks.setdefault(rock, set()).add(surface)
        scene = json.loads(attributes)["scene_id"]
        if scene is not None:
            scenes[scene, surface, rock] += 1
    expected_scenes = {(scene, surface, rock, count) for (scene, surface, rock), count in scenes.items()}
    expected_rocks = {(rock, tuple(sorted(children))) for rock, children in rocks.items()}
    actual_scenes = []
    for scene, surface, attributes in db.execute(
        "SELECT record_id,parent_id,attributes FROM source_observations WHERE source_id='hirada_scenes'"
    ):
        values = json.loads(attributes)
        actual_scenes.append((scene, surface, values["observed_rock_code_prefix"], values["motif_link_count"]))
    actual_rocks = [(rock, tuple(json.loads(attributes)["child_surface_ids"]))
                    for rock, attributes in db.execute(
                        "SELECT record_id,attributes FROM source_observations WHERE source_id='hirada_rocks'")]
    surface_ids = {row[0] for row in db.execute(
        "SELECT record_id FROM source_observations WHERE source_id='hirada_surfaces'")}
    if (not expected_scenes or surface_ids != surfaces.keys()
            or len({row[0] for row in actual_scenes}) != len(actual_scenes)
            or set(actual_scenes) != expected_scenes or set(actual_rocks) != expected_rocks):
        raise ValueError("HiRADa scene or rock snapshot differs from the motif hierarchy")


def csv_rows(data, delimiter=",", legacy_encoding="cp1252"):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode(legacy_encoding)
    return csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)


def bohuslan_report_16(files):
    measurements = {}
    if "measurements.csv" in files:
        if hashlib.sha256(files["measurements.csv"]).hexdigest() != "51f2dd06815fb820185fea0d6c9e877409c87f35f42486d5d0acbb686386b17f":
            raise ValueError("Bohuslän measurements differ from the reviewed transcription")
        measurements = {row["kmr_lamning_id"]: row for row in csv_rows(files["measurements.csv"])}
    seen = set()
    for row in csv_rows(files["panels.csv"]):
        kmr = row["kmr_lamning_id"]
        count, page = int(row["cup_marks_reported"]), int(row["report_printed_page"])
        if (not re.fullmatch(r"L[0-9]{4}:[0-9]+", kmr) or kmr in seen or count <= 0 or page <= 0
                or row["report_url"] != SOURCES["bohuslan_report_16"][1]):
            raise ValueError(f"Invalid Bohuslän cupmark observation: {kmr}")
        seen.add(kmr)
        parent = f"raa:{kmr}"
        attributes = {"motif_type": "cupmark", "report_printed_page": page, "report_url": row["report_url"],
                      "report_sha256": "185d0d8a59b8340b2fa71e532e48d10300af5a194bc037fe5d63089f2a774e7b"}
        if "measurements.csv" in files:
            measured = measurements.pop(kmr)
            if any(measured[key] != row[key] for key in row) or measured["catalogue_site_uid"] != parent:
                raise ValueError(f"Bohuslän source tables disagree for {kmr}")
            for key in ("carved_area_length_m", "carved_area_width_m", "cup_diameter_min_cm", "cup_diameter_max_cm",
                        "cup_depth_min_cm", "cup_depth_max_cm"):
                attributes[key] = float(measured[key])
            for key in ("sweref_99_tm_northing_m", "sweref_99_tm_easting_m"):
                attributes[key] = int(measured[key])
            for key in ("raa_id", "locality", "national_registry_url", "other_reported_figures", "observation_note"):
                attributes[key] = measured[key] or None
        yield f"{kmr}:cupmarks", kmr, parent, "unique", count, canonical(attributes)
    if not seen or measurements:
        raise ValueError("Incomplete Bohuslän panel transcription")


def era(files):
    panels = {row["PANEL_ID"]: row for row in csv_rows(files["ERA_PANELS.csv"])}
    types = {row["MOTIF_TYPE_ID"]: row["NAME"] for row in csv_rows(files["ERA_MOTIF_TYPES.csv"])}
    declared = set()
    for row in csv_rows(files["ERA_MOTIFS.csv"]):
        panel_id, type_id = row["PANEL_ID"], row["MOTIF_TYPE_ID"]
        panel = panels[panel_id]
        if type_id not in types:
            raise ValueError(f"Unknown ERA motif type: {type_id}")
        if panel["IS_PUBLIC"] != "1" or not row["VALUE"].strip():
            continue
        count = int(row["VALUE"])
        if count <= 0:
            continue
        record_id = f"{panel_id}:{type_id}"
        parent_id = panel["ERA_ID"].strip()
        code = f"{parent_id}:{type_id}"
        if not parent_id or code in declared:
            raise ValueError(f"Ambiguous ERA panel and motif type: {code}")
        declared.add(code)
        yield record_id, code, parent_id, "unique", count, canonical({
            "panel_id": panel_id,
            "panel_version": panel["VERSION"],
            "motif_type_id": type_id,
            "motif_type": types[type_id],
        })
    if not declared:
        raise ValueError("No public positive ERA motif counts")


def moyano(files):
    ns = "{http://www.w3.org/2000/svg}"
    panels, seen = {}, set()
    with ZipFile(io.BytesIO(files["vector-snapshot.zip"])) as snapshot:
        manifest = json.loads(snapshot.read("manifest.json"))
        if manifest["doi"] != "10.5281/zenodo.22644490" or manifest["commercial_ok"] != 0:
            raise ValueError("Unexpected Moyano source or reuse terms")
        source_digests = manifest["source_file_sha256"]
        if not source_digests or any(not re.fullmatch("[0-9a-f]{64}", v) for v in source_digests.values()):
            raise ValueError("Missing Moyano source file checksums")
        for panel in manifest["panels"]:
            key = panel["panel_id"]
            data = snapshot.read(panel["svg_path"])
            root = ET.fromstring(data)
            box = [float(value) for value in panel["view_box"].split()]
            paths = list(root.iter(ns + "path"))
            by_id = {path.attrib["id"]: path for path in paths}
            if (key in panels or hashlib.sha256(data).hexdigest() != panel["svg_sha256"]
                    or root.tag != ns + "svg" or root.get("data-panel-id") != key
                    or root.get("viewBox") != panel["view_box"] or panel["orientation"] != "north-up"
                    or len(box) != 4 or not all(math.isfinite(value) for value in box)
                    or min(box[2:]) <= 0 or any(node.get("transform") for node in root.iter())
                    or len(by_id) != len(paths) or len(paths) != panel["figure_count"]):
                raise ValueError(f"Invalid Moyano vector panel: {key}")
            panels[key] = (panel, box, by_id)
        for row in manifest["figures"]:
            record_id, parent_id = row["digarvid"], row["lamningsnr"]
            panel, (x, y, width, height), paths = panels[parent_id]
            path = paths.pop(row["panel_path_id"])
            geometry = path.attrib["d"]
            digest = hashlib.sha256(geometry.encode()).hexdigest()
            x0, y0, x1, y1 = path_geometry(geometry)["bounds"]
            if (record_id in seen or path.get("data-digarvid") != record_id or digest != row["panel_path_sha256"]
                    or path.get("fill-rule") != row["fill_rule"] or row["panel_svg_path"] != panel["svg_path"]
                    or not (x - .001 <= x0 < x1 <= x + width + .001 and y - .001 <= y0 < y1 <= y + height + .001)):
                raise ValueError(f"Invalid Moyano motif geometry: {record_id}")
            seen.add(record_id)
            attributes = {key: row[key] for key in (
                "source_dataset", "geometry_origin", "motif_family", "motif_class", "moyano_type",
                "moyano_subtype", "phase", "date_from_year", "date_to_year", "fill_rule", "site_uid",
            )}
            attributes.update(geometry_d=geometry, geometry_sha256=digest, panel_svg_sha256=panel["svg_sha256"],
                              view_box_mm=panel["view_box"], orientation=panel["orientation"],
                              archived_figures_on_panel=panel["existing_catalog_figure_count"])
            yield record_id, record_id, parent_id, "unique", None, canonical(attributes)
        if not seen or any(paths for _, _, paths in panels.values()):
            raise ValueError("Moyano motif manifest does not cover every panel path")


def raraa(files):
    seen = set()
    for row in csv_rows(files["motifs.csv"], delimiter=";", legacy_encoding="cp850"):
        record_id = row["n_inventario_mot"].strip()
        if not re.fullmatch(r"(?:VRM003|MJ001)-\d+", record_id) or record_id in seen:
            raise ValueError(f"Invalid or repeated RARAA inventory ID: {record_id!r}")
        seen.add(record_id)
        keys = ("estilo", "tecnica", "patine", "grupo", "tipo", "sub_tipo", "motivo_figura")
        attributes = {key: row[key].strip() or None for key in keys}
        yield record_id, record_id, record_id.split("-")[0], "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty RARAA motif inventory")


def raraa_meijapao_xml(files):
    selected = {"MJ001-018", "MJ002-001", "MJ002-002", "MJ003-001", "MJ003-002", "MJ003-003"}
    parents = {}
    parent_keys = ("id_mon", "id_ed", "id_material")
    for rock in ET.fromstring(files["afloramento.xml"]).findall("RECORD"):
        key = tuple(rock.attrib[field] for field in parent_keys)
        if key in parents:
            raise ValueError(f"Repeated RARAA outcrop key: {key}")
        parents[key] = rock.attrib["n_inventario"].strip()
    seen = set()
    for motif in ET.fromstring(files["motivo.xml"]).findall("RECORD"):
        row = motif.attrib
        record_id = row["n_inventario_mot"].strip()
        if record_id not in selected:
            continue
        parent = parents[tuple(row[field] for field in parent_keys)]
        if record_id in seen or parent != record_id.split("-")[0]:
            raise ValueError(f"Repeated or mislinked RARAA motif: {record_id}")
        seen.add(record_id)
        fields = ("id_motivo", "descricao", "cronologia", "estilo", "tecnica", "patine",
                  "grupo", "tipo", "sub_tipo", "motivo_figura")
        attributes = {field: None if row[field].strip() in ("", "NULL") else row[field].strip() for field in fields}
        yield record_id, record_id, parent, "unique", None, canonical(attributes)
    if seen != selected:
        raise ValueError(f"Missing RARAA inventory IDs: {sorted(selected - seen)}")


def raraa_jose_esteves_8(files):
    return raraa_rock_sheets(files, "VZE008", range(1, 22))


def raraa_jose_esteves_19(files):
    numbers = [i for i in range(1, 65) if i not in (22, 38, 56, 58)]
    return raraa_rock_sheets(files, "VZE019", numbers, ("VZE019-023", "VZE019-023", "VZE019-030"))


def raraa_rock_sheets(files, outcrop, numbers, repeated=()):
    available = set(files) - {"sheets.json"}
    expected = Counter(f"{outcrop}-{n:03d}" for n in numbers)
    expected.update(repeated)
    accessions = set()
    for row in json.loads(files["sheets.json"])["records"]:
        record_id, name, file_id = row["inventory_id"], row["filename"], row["dataverse_file_id"]
        if (expected[record_id] <= 0 or row["outcrop_id"] != outcrop or name not in available or file_id in accessions
                or row["download_url"] != f"https://datarepositorium.uminho.pt/api/access/datafile/{file_id}"
                or hashlib.sha256(files[name]).hexdigest() != row["sha256"]):
            raise ValueError(f"Invalid RARAA inventory sheet: {record_id}")
        expected[record_id] -= 1
        accessions.add(file_id)
        available.remove(name)
        attributes = {key: row[key] for key in ("dataverse_file_id", "filename", "sha256", "download_url")}
        attributes.update(grupo=row["group"], tipo=row["type"], sub_tipo=row["subtype"], descricao=row["description"])
        status = "conflict" if record_id in repeated else "unique"
        yield record_id, record_id, row["outcrop_id"], status, None, canonical(attributes)
    if available or any(expected.values()):
        raise ValueError(f"Incomplete RARAA inventory for {outcrop}")


def kuuku_iyu(files):
    seen, source_ids = set(), set()
    for row in csv_rows(files["Marshall2018v03.csv"]):
        record_id, site, panel, source_id = (row[k].strip() for k in ("MotifID", "Site", "Panel", "ID"))
        parent_id = f"{site}-{panel}"
        if (not site or not panel or not source_id.isdigit()
                or not record_id.casefold().startswith(parent_id.casefold() + "-")
                or record_id in seen or source_id in source_ids):
            raise ValueError(f"Invalid or repeated Kuuku I'yu motif ID: {record_id!r}")
        seen.add(record_id)
        source_ids.add(source_id)
        attributes = {key: row[key].strip() or None for key in (
            "GeneralTechnique", "Specific_technique", "Colour primary", "Category", "General Type",
            "Specific Type", "Contrast state", "Superimposition/Reiterative practice",
        )}
        attributes["source_row_id"] = source_id
        yield record_id, record_id, parent_id, "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Kuuku I'yu motif inventory")


def wadi_al_ajal(files):
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    fields = {
        "E": "Topographic Context", "G": "Orientation", "H": "Vertical Location",
        "I": "Inclination (degrees)", "J": "Stylistic Group",
    }
    with ZipFile(io.BytesIO(files["7_DATABASE_FINAL_2019.xlsx"])) as book:
        strings = ["".join(node.text or "" for node in entry.iter(ns + "t"))
                   for entry in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        rows = ET.fromstring(book.read("xl/worksheets/sheet1.xml")).iter(ns + "row")
        entries = {}
        alias_found = False
        for row in rows:
            values = {}
            for cell in row:
                value = cell.findtext(ns + "v")
                if value is not None:
                    column = re.match(r"[A-Z]+", cell.attrib["r"]).group()
                    values[column] = (strings[int(value)] if cell.get("t") == "s" else value).strip()
            area, panel = values.get("A", ""), values.get("B", "")
            if (area, panel) == ("Area Code", "Panel No"):
                if any(values.get(k) != label for k, label in fields.items()):
                    raise ValueError("Unexpected Wadi al-Ajal workbook headers")
                continue
            if not panel and not values.get("C") and not values.get("D"):
                continue
            record_id = f"{area}:{panel}"
            if not re.fullmatch(r"[A-Z]+", area) or not re.match(r"\d", panel) or record_id in entries:
                raise ValueError(f"Invalid or repeated Wadi al-Ajal panel ID: {record_id!r}")
            if record_id == "ZIN:902.57" and "902.64" in values.get("F", "") and not values.get("C") and not values.get("D"):
                alias_found = True
                continue
            entries[record_id] = (area, {label: values.get(k) or None for k, label in fields.items()})
        if not entries:
            raise ValueError("Empty Wadi al-Ajal surface inventory")
        if alias_found:
            entries["ZIN:902.64"][1]["alternate_record_id"] = "ZIN:902.57"
        if "source-drawings.zip" in files:
            bind_wadi_drawings(entries, files["source-drawings.zip"])
        for record_id, (area, attributes) in entries.items():
            yield record_id, record_id, area, "unique", None, canonical(attributes)


def bind_wadi_drawings(entries, data):
    ns = "{http://www.w3.org/2000/svg}"
    allowed = {"svg", "path", "g", "defs", "clipPath", "use", "pattern", "rect", "mask",
               "linearGradient", "radialGradient", "stop"}
    seen, checked_pdfs = set(), set()
    with ZipFile(io.BytesIO(data)) as drawings:
        for record in json.loads(drawings.read("manifest.json")):
            digest, page = record["pdf_sha256"], record.get("page_number")
            scope = record["scope"]
            pdf_name = f"sources/{digest}.pdf"
            surfaces = record["surface_ids"]
            if (not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or not surfaces or set(surfaces) - entries.keys() or len(set(surfaces)) != len(surfaces)
                    or (digest, page) in seen or record["source_pdf_file"] != pdf_name):
                raise ValueError(f"Invalid or repeated Wadi drawing identity: {record['source_entry']}")
            seen.add((digest, page))
            if digest not in checked_pdfs:
                pdf = drawings.read(pdf_name)
                if not pdf.startswith(b"%PDF") or hashlib.sha256(pdf).hexdigest() != digest:
                    raise ValueError(f"Invalid Wadi source PDF: {pdf_name}")
                checked_pdfs.add(digest)
            if scope in {"source_pdf_only", "overlapping_source_pdf_only"} and page is None and "svg_file" not in record:
                for surface in surfaces:
                    entries[surface][1].setdefault("source_pdfs", []).append(record)
                continue
            name = f"drawings/{digest}-{page}.svg"
            if scope != "native_vector_layer" or type(page) is not int or page < 1 or record.get("svg_file") != name:
                raise ValueError(f"Invalid Wadi drawing page identity: {record['source_entry']}")
            svg = drawings.read(name)
            if b"<!" in svg or hashlib.sha256(svg).hexdigest() != record["svg_sha256"]:
                raise ValueError(f"Invalid Wadi drawing checksum or XML: {name}")
            root = ET.fromstring(svg)
            box = [float(v) for v in root.get("viewBox", "").split()]
            if (root.tag != ns + "svg" or len(box) != 4 or not all(math.isfinite(v) for v in box)
                    or min(box[2:]) <= 0 or root.get("viewBox") != record["view_box_pt"]
                    or not record["native_paths"] or len(list(root.iter(ns + "path"))) != record["native_paths"]):
                raise ValueError(f"Invalid Wadi drawing page frame: {name}")
            for node in root.iter():
                if not node.tag.startswith(ns) or node.tag.removeprefix(ns) not in allowed:
                    raise ValueError(f"Unsupported Wadi drawing content: {name}")
                for key, value in node.attrib.items():
                    if (key.lower().startswith("on") or key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")
                            or any(not url.startswith("#") for url in re.findall(r"url\(\s*([^)]*)\)", value))):
                        raise ValueError(f"External or active SVG content in Wadi drawing: {name}")
            attachment = {**record, "svg": svg.decode("utf8")}
            for surface in surfaces:
                entries[surface][1].setdefault("source_drawings", []).append(attachment)
    if not seen:
        raise ValueError("Empty Wadi al-Ajal drawing bundle")


def scrap(files):
    rows = csv_rows(files["MCA_Motifs_Data.csv"])
    headings = rows.fieldnames
    types = headings[headings.index("CUP"):headings.index("Motif behaviour - LINEAR ROW OF CUPS (3+)")]
    excluded = {
        "PRESENCE OF MODERN GRAFFITI", "INCISED DAMAGE / PLOUGH MARKS",
        "ERASED FEATURES", "OTHER VARIANTS (SEE NOTES)",
    }
    if len(types) != 190 or len(set(types)) != len(types) or not excluded.issubset(types):
        raise ValueError("Unexpected ScRAP motif classification columns")
    seen = set()
    for row in rows:
        panel = row["SCRAP ID"].strip()
        if not panel.isdecimal() or panel in seen or None in row:
            raise ValueError(f"Invalid or repeated ScRAP panel ID: {panel!r}")
        seen.add(panel)
        for motif_type in types:
            if motif_type in excluded:
                continue
            count = row[motif_type].strip()
            if not count:
                continue
            if not count.isdecimal():
                raise ValueError(f"Unexpected ScRAP motif count for panel {panel}: {count!r}")
            if int(count) == 0:
                continue
            record_id = f"{panel}:{motif_type}"
            attributes = {"motif_type": motif_type, "canmore_id": row["CANMORE"].strip() or None}
            yield record_id, record_id, panel, "unique", int(count), canonical(attributes)
    if not seen:
        raise ValueError("Empty ScRAP motif count inventory")


def awunbarna(files):
    seen = set()
    for row in csv_rows(files["table1.csv"]):
        record_id, site, category = (row[k].strip() for k in ("No", "Site No", "Category"))
        if not record_id.isdecimal() or not site.isdecimal() or not category or record_id in seen:
            raise ValueError(f"Invalid or repeated Awunbarna Table 1 ID: {record_id!r}")
        seen.add(record_id)
        attributes = {"source_table": 1, "category": category, "documented_pigment": "blue"}
        yield record_id, record_id, f"AW{site}", "unique", None, canonical(attributes)
    if seen != {str(i) for i in range(1, 27)}:
        raise ValueError("Awunbarna Table 1 is incomplete")


def rupe_magna(files):
    record = json.loads(files["record.json"])
    if record["doi"] != "10.5281/zenodo.21300390":
        raise ValueError("Unexpected Rupe Magna deposit")
    captures = {}
    for file in record["files"]:
        match = re.fullmatch(r"(F\d{2})_(RTI-\d{2})\.zip", file["key"])
        if match:
            figure, session = match.groups()
            if any(item["session"] == session for item in captures.get(figure, [])):
                raise ValueError(f"Repeated Rupe Magna session: {figure}/{session}")
            captures.setdefault(figure, []).append({"session": session, "checksum": file["checksum"]})
    if set(captures) != {f"F{i:02d}" for i in range(1, 12)} or sum(map(len, captures.values())) != 24:
        raise ValueError("Rupe Magna figure or session inventory is incomplete")
    for figure, sessions in sorted(captures.items()):
        attributes = {"technique": "engraving", "rti_captures": sorted(sessions, key=lambda item: item["session"])}
        yield figure, figure, "Rupe Magna", "unique", None, canonical(attributes)


def irish_nms(files):
    seen_ids, seen_codes = set(), set()
    entries = []
    for row in csv_rows(files["irish_nms_prehistoric_rock_art.csv"]):
        record_id = row["ENTITY_ID"].strip()
        code = row["SMRS"].strip()
        county = row["COUNTY"].strip()
        obj_id, itm_e, itm_n = (row[k].strip() for k in ("OBJECTID", "ITM_E", "ITM_N"))
        lat, lon = float(row["LATITUDE"]), float(row["LONGITUDE"])
        if (not record_id or not code or not county or record_id in seen_ids or code in seen_codes
                or not (obj_id.isdecimal() and itm_e.isdecimal() and itm_n.isdecimal())
                or not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180)):
            raise ValueError(f"Invalid or repeated Irish NMS rock art record: {record_id!r}")
        seen_ids.add(record_id)
        seen_codes.add(code)
        attributes = {
            "objectid": int(obj_id),
            "class_code": row["CLASS_CODE"].strip() or None,
            "monument_type": row["MONUMENT_T"].strip() or None,
            "county": county,
            "townland": row["TOWNLAND"].strip() or None,
            "zone_id": row["ZONE_ID"].strip() or None,
            "website_link": row["WEBSITE_LI"].strip() or None,
            "latitude": lat,
            "longitude": lon,
            "itm_e": int(itm_e),
            "itm_n": int(itm_n),
        }
        entries.append((record_id, code, county, "unique", None, canonical(attributes)))
    if not entries:
        raise ValueError("Empty Irish NMS rock art inventory")
    for entry in sorted(entries):
        yield entry


def rings_in_the_rock(files):
    atlantic_regions = {"Galicia", "Northern Portugal", "Wales", "Brittany"}
    expected_regions = atlantic_regions | {"Scotland", "Ireland", "England"}
    seen = set()
    entries = []
    for row in csv_rows(files["carved_rocks.csv"]):
        region = row["region"].strip()
        if region not in expected_regions:
            raise ValueError(f"Unexpected Rings in the Rock region: {region!r}")
        if region not in atlantic_regions:
            continue
        upstream = row["source"].strip()
        code = row["record_id"].strip()
        possible_raw = row["possible"].strip()
        if not upstream or not code or possible_raw not in ("True", "False"):
            raise ValueError(f"Invalid Rings in the Rock record: {upstream!r}:{code!r}")
        record_id = f"{upstream}:{code}"
        if record_id in seen:
            raise ValueError(f"Repeated Rings in the Rock record: {record_id!r}")
        seen.add(record_id)
        area = row["area"].strip() or None
        parent_id = f"{region}:{area}" if area else region
        attributes = {
            "region": region,
            "area": area,
            "name": row["name"].strip() or None,
            "record_type": row["record_type"].strip() or None,
            "upstream_source": upstream,
            "record_url": row["record_url"].strip() or None,
            "possible": possible_raw == "True",
        }
        entries.append((record_id, code, parent_id, "unique", None, canonical(attributes)))
    if not entries:
        raise ValueError("Empty Rings in the Rock Atlantic Europe inventory")
    for entry in sorted(entries):
        yield entry


def lower_amur(files):
    seen = set()
    for row in json.loads(files["surface-inventory.json"]):
        record_id, site = row["record_id"], row["site_code"]
        context = row["physical_context"]
        if (record_id in seen or not re.fullmatch(r"PN-[A-Z][0-9]{2}-[0-9]{3}-[0-9]{3}", record_id)
                or not re.fullmatch(r"PN-[A-Z][0-9]{2}-[0-9]{3}", site)
                or row["record_type"] != "documented_object_or_surface"
                or row["publisher_source_url"] != SOURCES["lower_amur"][1]
                or context not in {"detached_or_displaced_block", "bedrock_outcrop", "unspecified"}
                or (row["publisher_observation_status"] or "").strip().casefold() == "никогда не существовал"):
            raise ValueError(f"Invalid or repeated Lower Amur inventory record: {record_id}")
        seen.add(record_id)
        fields = ("site_name", "publisher_rows", "aliases", "publisher_observation_status", "object_character",
                  "publisher_image_references", "surface_model_url", "physical_context", "publisher_physical_type")
        attributes = {key: row[key] for key in fields}
        attributes["identifier_site_code"] = record_id.rsplit("-", 1)[0]
        yield record_id, record_id, site, "unique", None, canonical(attributes)
    if not seen:
        raise ValueError("Empty Lower Amur inventory")


def apply(db, sources):
    db.executescript(SCHEMA)
    checksums = fingerprint(sources)
    for source_id, files in sources.items():
        record_kind, source_url, terms_url, _ = SOURCES[source_id]
        db.execute("INSERT INTO external_sources VALUES (?,?,?,?,?)",
                   (source_id, record_kind, source_url, terms_url, canonical(checksums[source_id])))
        load = {
            "hirada": hirada, "hirada_surfaces": hirada_surfaces, "hirada_scenes": hirada_scenes, "hirada_rocks": hirada_rocks,
            "hirada_sites": hirada_sites, "hirada_zones": hirada_zones,
            "bohuslan_report_16": bohuslan_report_16, "era": era, "moyano": moyano, "raraa_vermelhosa": raraa,
            "raraa_meijapao": raraa, "raraa_meijapao_xml": raraa_meijapao_xml,
            "raraa_jose_esteves_3": lambda f: raraa_rock_sheets(f, "VZE003", (1, 2, 3, 4, 5, 6, 7, 8, 10, 11)),
            "raraa_jose_esteves_8": raraa_jose_esteves_8,
            "raraa_jose_esteves_19": raraa_jose_esteves_19,
            "kuuku_iyu": kuuku_iyu, "wadi_al_ajal": wadi_al_ajal,
            "scrap": scrap, "awunbarna": awunbarna, "rupe_magna": rupe_magna,
            "irish_nms": irish_nms, "rings_in_the_rock": rings_in_the_rock, "lower_amur": lower_amur,
        }[source_id]
        db.executemany("INSERT INTO source_observations VALUES (?,?,?,?,?,?,?)",
                       ((source_id, *record) for record in load(files)))
    if "hirada_surfaces" in sources:
        verify_hirada_surface_links(db)
    if "hirada_scenes" in sources or "hirada_rocks" in sources:
        verify_hirada_hierarchy(db)
    if "hirada_sites" in sources or "hirada_zones" in sources or "rock-zone-links.jsonl" in sources.get("hirada_rocks", {}):
        verify_hirada_site_zone_links(db)


def summary(db):
    return {
        source: {"record_kind": kind, "unique_records": unique, "conflicted_rows": conflicts}
        for source, kind, unique, conflicts in db.execute("""
            SELECT source_id, record_kind, sum(identity_status='unique'), sum(identity_status='conflict')
            FROM source_observations JOIN external_sources USING(source_id)
            GROUP BY source_id, record_kind ORDER BY source_id
        """)
    }
