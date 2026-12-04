import argparse
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import tempfile
from xml.etree import ElementTree as ET

import pyarrow as pa
import pyarrow.parquet as pq

from . import ingest, source_observations
from .scenes import ANNOTATIONS, build_scenes, validate_scenes, scene_summary

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "helleristninger"
DATABASE = ROOT / "data/catalog.sqlite3"
ATLAS = ROOT.parent / "website/atlas"
VERSION = 6
TABLES = {"sources": "source_id", "sites": "site_uid", "figures": "figure_id", "dual_trace_qa": "figure_id"}
SVG = "{http://www.w3.org/2000/svg}"
BOUNDS = {"NO": (57.5, 71.6, 4, 32), "SE": (55, 69.5, 10, 25), "DK": (54.4, 58, 7.5, 16), "FI": (59.5, 70.2, 19, 32)}
QA_STATUS = {"pass": "verified_pass", "minor": "disagreement_minor", "moderate": "disagreement_moderate", "major": "disagreement_major"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def json_sha256(path):
    """Checksum of the parsed content, so line-ending conversion on checkout cannot make the catalogue look stale."""
    return hashlib.sha256(json.dumps(read_json(path), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")).hexdigest()


def quote(name):
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ValueError(f"Invalid identifier: {name}")
    return '"' + name + '"'


def coordinate_status(row):
    lat, lon = row.get("lat"), row.get("lon")
    if lat is None and lon is None:
        return "missing"
    if lat is None or lon is None or not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        return "invalid"
    if row.get("country") in BOUNDS:
        s, n, w, e = BOUNDS[row["country"]]
        if not (s <= lat <= n and w <= lon <= e):
            return "outside_country_bounds"
    return "reported"


def safe_path(root, rel):
    root = root.resolve()
    path = (root / rel).resolve()
    require(path.is_relative_to(root), f"Path outside archive: {rel}")
    return path


def geometry(root, row):
    path = safe_path(root, row["svg_path"])
    result = {"status": "missing", "svg_sha256": None, "view_box": None, "fill_rule": None}
    if not path.is_file():
        return result
    raw = path.read_bytes()
    result["svg_sha256"] = hashlib.sha256(raw).hexdigest()
    result["status"] = "invalid_svg"
    try:
        tree = ET.fromstring(raw)
        vb = tree.attrib["viewBox"]
        nums = list(map(float, vb.replace(",", " ").split()))
        layer = tree.find(f"{SVG}g[@id='figures']")
        paths = layer.findall(f"{SVG}path") if layer is not None else []
        if len(nums) != 4 or not all(math.isfinite(x) for x in nums) or min(nums[2:]) <= 0:
            return result
        if tree.tag != SVG + "svg" or tree.attrib.get("data-figure-id") != row["figure_id"] or len(paths) != 1:
            return result
        result["view_box"] = vb
        result["fill_rule"] = paths[0].get("fill-rule")
        if not paths[0].get("d") or paths[0].get("d") != row["svg_figures_d"] or result["fill_rule"] != "evenodd":
            result["status"] = "geometry_mismatch"
            return result
        result["status"] = "matched"
    except (ET.ParseError, KeyError, ValueError):
        pass
    return result


def raw_status(root, row):
    path = safe_path(root, row["raw_path"]) if row["raw_path"] else None
    if not path or not path.is_file():
        return "missing"
    return "matched" if sha256(path) == row["sha256"] else "hash_mismatch"


def arrow_sql(t):
    if pa.types.is_boolean(t) or pa.types.is_integer(t):
        return "INTEGER"
    if pa.types.is_floating(t):
        return "REAL"
    if pa.types.is_string(t) or pa.types.is_large_string(t):
        return "TEXT"
    raise TypeError(f"Unsupported Arrow type: {t}")


def load_table(db, name, table):
    pk = TABLES[name]
    columns = [f"{quote(f.name)} {arrow_sql(f.type)}" + (" PRIMARY KEY NOT NULL" if f.name == pk else "") for f in table.schema]
    if name == "figures":
        columns.append("FOREIGN KEY(source_id) REFERENCES sources(source_id)")
    if name == "dual_trace_qa":
        columns.append("FOREIGN KEY(figure_id) REFERENCES figures(figure_id)")
    db.execute(f"CREATE TABLE {quote(name)} ({','.join(columns)})")
    db.executemany(
        f"INSERT INTO {quote(name)} VALUES ({','.join('?' for _ in table.schema)})",
        (tuple(row.values()) for batch in table.to_batches(max_chunksize=512) for row in batch.to_pylist()),
    )


def verify_connection(db):
    require(db.execute("PRAGMA user_version").fetchone()[0] == VERSION, "Catalogue schema changed; rebuild it")
    validate_scenes(db)
    ingest.validate(db)
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite integrity failure")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "Foreign-key failure")
    require(db.execute("SELECT count(*) FROM figures JOIN sources USING(source_id) WHERE figures.sha256 IS NOT sources.sha256").fetchone()[0] == 0, "Source hash mismatch")
    for table, audit, key in [("figures", "figure_audit", "figure_id"), ("sources", "source_audit", "source_id"), ("sites", "site_audit", "site_uid")]:
        require(db.execute(f"SELECT count(*) FROM {table} LEFT JOIN {audit} USING({key}) WHERE {audit}.{key} IS NULL").fetchone()[0] == 0, f"Missing {audit} rows")
    require(db.execute("SELECT count(*) FROM figures WHERE date_from_year > date_to_year").fetchone()[0] == 0, "Reversed figure dates")
    for severity, status in QA_STATUS.items():
        require(db.execute("SELECT count(*) FROM dual_trace_qa JOIN figures USING(figure_id) WHERE severity=? AND dual_trace_qa_status IS NOT ?", (severity, status)).fetchone()[0] == 0, "QA status mismatch")
    require(db.execute("SELECT count(*) FROM figures LEFT JOIN dual_trace_qa USING(figure_id) WHERE dual_trace_qa_status='verified_pass' AND coalesce(severity,'')!='pass'").fetchone()[0] == 0, "Unsubstantiated trace pass")


def summarize(db):
    def tally(sql):
        return dict(db.execute(sql).fetchall())
    return {
        "schema_version": VERSION,
        "scenes": scene_summary(db),
        "ingestions": ingest.summary(db),
        "source_observations": source_observations.summary(db),
        "counts": {t: db.execute(f"SELECT count(*) FROM {quote(t)}").fetchone()[0] for t in TABLES},
        "figures_by_country": tally("SELECT country,count(*) FROM figures GROUP BY country"),
        "sites_by_country": tally("SELECT country,count(*) FROM sites GROUP BY country"),
        "trace_status": tally("SELECT dual_trace_qa_status,count(*) FROM figures GROUP BY dual_trace_qa_status"),
        "figure_coordinates": tally("SELECT coordinate_status,count(*) FROM figure_audit GROUP BY coordinate_status"),
        "site_coordinates": tally("SELECT coordinate_status,count(*) FROM site_audit GROUP BY coordinate_status"),
        "source_coordinates": tally("SELECT coordinate_status,count(*) FROM source_audit GROUP BY coordinate_status"),
        "geometry": tally("SELECT geometry_status,count(*) FROM figure_audit GROUP BY geometry_status"),
        "atlas_decisions": tally("SELECT decision,count(*) FROM atlas_decisions GROUP BY decision"),
        "site_links": tally("SELECT site_link_status,count(*) FROM figure_audit GROUP BY site_link_status"),
        "licences": tally("SELECT licence,count(*) FROM figures GROUP BY licence"),
        "raw_source_files": tally("SELECT raw_status,count(*) FROM source_audit GROUP BY raw_status"),
        "scale_calibrated": db.execute("SELECT count(*) FROM figures WHERE scale_calibrated=1").fetchone()[0],
    }


def inputs(archive, atlas):
    files = {t: archive / "dataset" / (t + ".parquet") for t in TABLES}
    decisions = {k: atlas / (k + "-figures.json") for k in ("excluded", "review")}
    return files, decisions


def fingerprint(archive, atlas, registry=ingest.REGISTRY, ingestion=True, observations=None):
    files, decisions = inputs(archive, atlas)
    return {
        **({
            "ingestion_sha256": ingest.fingerprint(registry),
            "source_observations_sha256": source_observations.fingerprint(
                dict(source_observations.inputs(archive)) if observations is None else observations,
                include_registrations=True,
            ),
        } if ingestion else {}),
        "scene_annotations_sha256": json_sha256(ANNOTATIONS),
        "source_manifest_sha256": {p.relative_to(archive).as_posix():sha256(p) for p in sorted((archive/"sources").glob("*/manifest.jsonl"))},
        "source_commit": read_json(archive / "MIGRATION_MANIFEST.json")["source_commit"],
        "parquet_sha256": {k: sha256(p) for k, p in files.items()},
        "atlas_decision_sha256": {k: json_sha256(p) for k, p in decisions.items()},
    }


def verify_inputs(db, archive, atlas, registry=ingest.REGISTRY, ingestion=True):
    """Review packs depend only on the archive, so they pass ingestion=False and stay usable while the registry grows."""
    stored = {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM provenance") if ingestion or k not in {"ingestion_sha256", "source_observations_sha256"}}
    require(stored == fingerprint(archive, atlas, registry, ingestion), "Catalogue is stale: rebuild it")


def build(archive=ARCHIVE, output=DATABASE, atlas=ATLAS, registry=ingest.REGISTRY, submissions=ingest.SUBMISSIONS):
    archive, output, atlas = map(Path, (archive, output, atlas))
    files, decision_files = inputs(archive, atlas)
    observations = dict(source_observations.inputs(archive))
    provenance = fingerprint(archive, atlas, registry, observations=observations)
    excluded = read_json(decision_files["excluded"])
    review = read_json(decision_files["review"])
    require(not excluded.keys() & review.keys(), "Conflicting atlas decisions")
    decisions = {i: ("exclude", reason) for i, reason in excluded.items()} | {i: ("review", reason) for i, reason in review.items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="catalog-", dir=output.parent) as temp:
        stage = Path(temp) / "catalog.sqlite3"
        with closing(sqlite3.connect(stage)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute(f"PRAGMA user_version={VERSION}")
            for name, path in files.items():
                table = pq.read_table(path)
                load_table(db, name, table)
                print(f"Imported {name}: {table.num_rows:,}", flush=True)
            db.executescript("""
                CREATE TABLE provenance (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL);
                CREATE TABLE atlas_decisions (figure_id TEXT PRIMARY KEY REFERENCES figures(figure_id), decision TEXT NOT NULL CHECK(decision IN ('exclude','review')), reason TEXT NOT NULL);
                CREATE TABLE source_audit (source_id TEXT PRIMARY KEY REFERENCES sources(source_id), coordinate_status TEXT NOT NULL, raw_status TEXT NOT NULL);
                CREATE TABLE site_audit (site_uid TEXT PRIMARY KEY REFERENCES sites(site_uid), coordinate_status TEXT NOT NULL);
                CREATE TABLE figure_audit (figure_id TEXT PRIMARY KEY REFERENCES figures(figure_id), site_uid TEXT REFERENCES sites(site_uid), site_link_status TEXT NOT NULL, coordinate_status TEXT NOT NULL, geometry_status TEXT NOT NULL, svg_sha256 TEXT, view_box TEXT, fill_rule TEXT);
                CREATE INDEX figures_country ON figures(country);
                CREATE INDEX figures_source ON figures(source_id);
                CREATE INDEX figures_motif ON figures(motif_family, motif_class);
                CREATE INDEX figures_dates ON figures(date_from_year,date_to_year);
                CREATE INDEX sites_country ON sites(country);
                CREATE INDEX sites_panel ON sites(country,site_panel_id);
                CREATE INDEX figure_audit_site ON figure_audit(site_uid);
            """)
            db.executemany("INSERT INTO provenance VALUES (?,?)", [(k, json.dumps(v, sort_keys=True)) for k, v in provenance.items()])
            archived = {row[0] for row in db.execute("SELECT figure_id FROM figures")}
            db.executemany("INSERT INTO atlas_decisions VALUES (?,?,?)", ((i, *decision) for i, decision in decisions.items() if i in archived))
            sites = pq.read_table(files["sites"]).to_pylist()
            site_lookup = {}
            for r in sites:
                if r["site_panel_id"]:
                    site_lookup.setdefault((r["country"], r["site_panel_id"]), []).append(r["site_uid"])
            db.executemany("INSERT INTO site_audit VALUES (?,?)", ((r["site_uid"], coordinate_status(r)) for r in sites))
            print("Checking original source availability and hashes", flush=True)
            db.executemany("INSERT INTO source_audit VALUES (?,?,?)", ((r["source_id"], coordinate_status(r), raw_status(archive, r)) for r in pq.read_table(files["sources"]).to_pylist()))
            count = 0
            for batch in pq.ParquetFile(files["figures"]).iter_batches(batch_size=512, columns=["figure_id", "country", "site_panel_id", "lat", "lon", "svg_path", "svg_figures_d"]):
                rows = []
                for r in batch.to_pylist():
                    matches = site_lookup.get((r["country"], r["site_panel_id"]), [])
                    status = "exact" if len(matches) == 1 else "ambiguous" if matches else "unlinked"
                    g = geometry(archive, r)
                    rows.append((r["figure_id"], matches[0] if len(matches) == 1 else None, status, coordinate_status(r), g["status"], g["svg_sha256"], g["view_box"], g["fill_rule"]))
                db.executemany("INSERT INTO figure_audit VALUES (?,?,?,?,?,?,?,?)", rows)
                count += len(rows)
                if count % 4096 == 0:
                    print(f"Audited {count:,} vector records", flush=True)
            db.execute("""
                CREATE VIEW figure_catalog AS
                SELECT f.*, a.site_uid, a.site_link_status, a.coordinate_status, a.geometry_status, a.svg_sha256, a.view_box, a.fill_rule,
                    d.decision AS atlas_decision, d.reason AS atlas_reason, sa.raw_status,
                    q.severity AS trace_severity, q.polygon_iou AS trace_iou
                FROM figures f JOIN figure_audit a USING(figure_id)
                JOIN source_audit sa USING(source_id)
                LEFT JOIN atlas_decisions d USING(figure_id)
                LEFT JOIN dual_trace_qa q USING(figure_id)
            """)
            print("Reconstructing source compositions and replaying validated Figma submissions", flush=True)
            candidate_decisions = {i: decision for i, decision in decisions.items() if i not in archived}
            build_scenes(db, archive, before_annotations=lambda: ingest.apply(db, registry, submissions, candidate_decisions))
            db.executescript(ingest.VIEWS)
            source_observations.apply(db, observations)
            verify_connection(db)
            summary = summarize(db)
            db.commit()
        stage.replace(output)
    report = {**provenance, **summary}
    (output.parent / "catalog-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def connect_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "check"], default="build", nargs="?")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--atlas", type=Path, default=ATLAS)
    parser.add_argument("--registry", type=Path, default=ingest.REGISTRY)
    parser.add_argument("--submissions", type=Path, default=ingest.SUBMISSIONS)
    args = parser.parse_args()
    if args.action == "build":
        report = build(args.archive, args.database, args.atlas, args.registry, args.submissions)
    else:
        with closing(connect_readonly(args.database)) as db:
            verify_connection(db)
            verify_inputs(db, args.archive, args.atlas, args.registry)
            report = summarize(db)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
