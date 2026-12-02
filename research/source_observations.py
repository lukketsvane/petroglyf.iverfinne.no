from collections import Counter
import csv
import hashlib
import io
import json
import re
from uuid import UUID


SOURCES = {
    "hirada": (
        "individual_motif",
        "https://www.hirada.org/api/apply-filters",
        "https://www.hirada.org/about",
        ("motifs.json",),
    ),
    "era": (
        "panel_motif_count",
        "https://doi.org/10.5284/1138794",
        "https://archaeologydataservice.ac.uk/about/policies/use-access-to-data/ads-terms-of-use-and-access/",
        ("ERA_PANELS.csv", "ERA_MOTIFS.csv", "ERA_MOTIF_TYPES.csv"),
    ),
}

SCHEMA = """
CREATE TABLE external_sources (
    source_id TEXT PRIMARY KEY NOT NULL,
    record_kind TEXT NOT NULL CHECK(record_kind IN ('individual_motif','panel_motif_count')),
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


def csv_rows(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    return csv.DictReader(io.StringIO(text, newline=""))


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


def apply(db, sources):
    db.executescript(SCHEMA)
    checksums = fingerprint(sources)
    for source_id, files in sources.items():
        record_kind, source_url, terms_url, _ = SOURCES[source_id]
        db.execute("INSERT INTO external_sources VALUES (?,?,?,?,?)",
                   (source_id, record_kind, source_url, terms_url, canonical(checksums[source_id])))
        load = {"hirada": hirada, "era": era}[source_id]
        db.executemany("INSERT INTO source_observations VALUES (?,?,?,?,?,?,?)",
                       ((source_id, *record) for record in load(files)))


def summary(db):
    return {
        source: {"record_kind": kind, "unique_records": unique, "conflicted_rows": conflicts}
        for source, kind, unique, conflicts in db.execute("""
            SELECT source_id, record_kind, sum(identity_status='unique'), sum(identity_status='conflict')
            FROM source_observations JOIN external_sources USING(source_id)
            GROUP BY source_id, record_kind ORDER BY source_id
        """)
    }
