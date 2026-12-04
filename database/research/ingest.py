"""Reproducible ingestion of validated Figma submissions into the catalogue.

A registry record under research/ingestions/ pins one validated submission of one
source frame by hash. The catalogue build replays every record, so ingested
elements survive a rebuild. Geometry is never stored in Git: it is read from the
local submission store and checked against the pinned hashes.

An ingested frame holds two independent tracings of the same source image: the
archived regions and the Figma candidate. They are alternatives, never a sum.
"""
import argparse
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "research/ingestions"
SUBMISSIONS = ROOT / "data/figma-review/submissions"
KIND = "figma_trace"
SVG = "{http://www.w3.org/2000/svg}"
SHA = re.compile(r"[0-9a-f]{64}")
SUBMISSION = re.compile(r"[0-9a-f]{24}")
NODE = re.compile(r"\d+:\d+")
ARCHIVE_ID = re.compile(r"[A-Za-z0-9_-]+")
PATH_ID = re.compile(r"new-[A-Za-z0-9_-]+")
TOKEN = re.compile(r"\s*(?:([MLHVZ])|([-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?))\s*,?", re.ASCII)
FILL = re.compile(r"black|#[0-9a-fA-F]{6}")
ALLOWED = {"svg": {"width", "height", "viewBox", "fill"}, "g": {"id"}, "path": {"id", "d", "fill", "fill-rule", "clip-rule"}}
UNCLASSIFIED = "unclassified_motif"
FIELDS = {"schema_version", "source_id", "source_sha256", "frame_id", "view_box", "submission_id", "candidate_svg_sha256",
          "figma_candidate", "figma_url", "evidence_record", "review_status", "reviewer", "method", "count_unit",
          "eligibility_reason", "source_mask_iou", "minimum_element_iou", "paths"}
PATH_FIELDS = {"path_id", "path_sha256", "fill_rule", "count_status"}
SCHEMA = """
CREATE TABLE ingestions (
    frame_id TEXT PRIMARY KEY REFERENCES source_frames(frame_id),
    submission_id TEXT NOT NULL UNIQUE,
    candidate_svg_sha256 TEXT NOT NULL,
    figma_candidate TEXT NOT NULL,
    figma_url TEXT NOT NULL,
    evidence_record TEXT NOT NULL,
    review_status TEXT NOT NULL CHECK(review_status='candidate'),
    reviewer TEXT NOT NULL,
    method TEXT NOT NULL,
    count_unit TEXT NOT NULL,
    eligibility_reason TEXT,
    source_mask_iou REAL,
    minimum_element_iou REAL,
    record_sha256 TEXT NOT NULL
);
CREATE TABLE ingested_elements (
    element_id TEXT PRIMARY KEY REFERENCES elements(element_id),
    frame_id TEXT NOT NULL REFERENCES ingestions(frame_id),
    path_id TEXT NOT NULL,
    path_sha256 TEXT NOT NULL,
    count_status TEXT NOT NULL CHECK(count_status IN ('eligible','withheld')),
    UNIQUE(frame_id, path_id), UNIQUE(frame_id, path_sha256)
);
CREATE TABLE candidate_atlas_decisions (
    element_id TEXT PRIMARY KEY REFERENCES ingested_elements(element_id),
    decision TEXT NOT NULL CHECK(decision IN ('exclude','review')),
    reason TEXT NOT NULL
);
"""
# Site, coordinates and dating are the archive's site-level context of the source,
# never a measured position or date of an individual element.
VIEWS = """
CREATE VIEW source_site_context AS
SELECT f.source_id, count(*) AS archived_figures,
    count(DISTINCT ifnull(a.site_uid,'')||'|'||ifnull(f.site_panel_id,'')||'|'||a.site_link_status)=1 AS site_single,
    count(DISTINCT ifnull(f.lat,'')||'|'||ifnull(f.lon,'')||'|'||ifnull(f.geo_level,'')||'|'||ifnull(f.geo_precision_m,'')||'|'||ifnull(f.coordinates_provenance,'')||'|'||a.coordinate_status)=1 AS place_single,
    count(DISTINCT ifnull(f.date_from_year,'')||'|'||ifnull(f.date_to_year,'')||'|'||ifnull(f.dating_method,'')||'|'||ifnull(f.dating_precision_years,'')||'|'||ifnull(f.dating_citation,''))=1 AS dating_single,
    max(a.site_uid) AS site_uid, max(f.site_panel_id) AS site_panel_id, max(a.site_link_status) AS site_link_status,
    max(f.lat) AS lat, max(f.lon) AS lon, max(f.geo_level) AS geo_level, max(f.geo_precision_m) AS geo_precision_m,
    max(f.coordinates_provenance) AS coordinates_provenance, max(a.coordinate_status) AS coordinate_status,
    max(f.date_from_year) AS date_from_year, max(f.date_to_year) AS date_to_year, max(f.dating_method) AS dating_method,
    max(f.dating_precision_years) AS dating_precision_years, max(f.dating_citation) AS dating_citation
FROM figures f JOIN figure_audit a USING(figure_id) GROUP BY f.source_id;
CREATE VIEW element_catalog AS
SELECT e.element_id, e.frame_id, e.kind,
    CASE e.kind WHEN 'archive_trace' THEN 'archive' WHEN 'figma_trace' THEN 'figma_candidate' ELSE 'authored' END AS representation,
    e.review_status, e.motif_class, i.count_status,
    EXISTS(SELECT 1 FROM ingestions x WHERE x.frame_id=e.frame_id) AS frame_has_candidate,
    sf.source_id, s.sha256 AS source_sha256, s.source_archive, s.source_url, s.site AS source_site, s.region AS source_region,
    s.country AS source_country, s.rights_holder AS source_rights_holder, s.licence AS source_licence,
    s.licence_url AS source_licence_url, s.commercial_ok AS source_commercial_ok,
    CASE WHEN e.figure_id IS NOT NULL THEN 'archived_figure_record' WHEN c.source_id IS NOT NULL THEN 'sibling_archived_figures' ELSE 'unknown' END AS site_context_basis,
    CASE WHEN e.figure_id IS NOT NULL THEN fa.site_uid WHEN c.site_single THEN c.site_uid END AS site_context_site_uid,
    CASE WHEN e.figure_id IS NOT NULL THEN f.site_panel_id WHEN c.site_single THEN c.site_panel_id END AS site_context_site_panel_id,
    CASE WHEN e.figure_id IS NOT NULL THEN fa.site_link_status WHEN c.site_single THEN c.site_link_status END AS site_context_site_link_status,
    CASE WHEN e.figure_id IS NOT NULL THEN fa.coordinate_status WHEN c.place_single THEN c.coordinate_status END AS site_context_coordinate_status,
    CASE WHEN e.figure_id IS NOT NULL THEN CASE WHEN fa.coordinate_status='reported' THEN f.lat END WHEN c.place_single AND c.coordinate_status='reported' THEN c.lat END AS site_context_lat,
    CASE WHEN e.figure_id IS NOT NULL THEN CASE WHEN fa.coordinate_status='reported' THEN f.lon END WHEN c.place_single AND c.coordinate_status='reported' THEN c.lon END AS site_context_lon,
    CASE WHEN e.figure_id IS NOT NULL THEN f.geo_level WHEN c.place_single THEN c.geo_level END AS site_context_geo_level,
    CASE WHEN e.figure_id IS NOT NULL THEN f.geo_precision_m WHEN c.place_single THEN c.geo_precision_m END AS site_context_geo_precision_m,
    CASE WHEN e.figure_id IS NOT NULL THEN f.coordinates_provenance WHEN c.place_single THEN c.coordinates_provenance END AS site_context_coordinates_provenance,
    CASE WHEN e.figure_id IS NOT NULL THEN f.date_from_year WHEN c.dating_single THEN c.date_from_year END AS site_context_date_from_year,
    CASE WHEN e.figure_id IS NOT NULL THEN f.date_to_year WHEN c.dating_single THEN c.date_to_year END AS site_context_date_to_year,
    CASE WHEN e.figure_id IS NOT NULL THEN f.dating_method WHEN c.dating_single THEN c.dating_method END AS site_context_dating_method,
    CASE WHEN e.figure_id IS NOT NULL THEN f.dating_precision_years WHEN c.dating_single THEN c.dating_precision_years END AS site_context_dating_precision_years,
    CASE WHEN e.figure_id IS NOT NULL THEN f.dating_citation WHEN c.dating_single THEN c.dating_citation END AS site_context_dating_citation,
    g.submission_id, g.reviewer AS contribution_reviewer, g.method AS contribution_method, NULL AS contribution_licence,
    g.evidence_record, i.path_id, i.path_sha256
FROM elements e JOIN source_frames sf USING(frame_id) JOIN sources s USING(source_id)
LEFT JOIN figures f ON f.figure_id=e.figure_id LEFT JOIN figure_audit fa ON fa.figure_id=e.figure_id
LEFT JOIN source_site_context c ON c.source_id=sf.source_id
LEFT JOIN ingested_elements i ON i.element_id=e.element_id LEFT JOIN ingestions g ON g.frame_id=i.frame_id;
-- Archived regions that share a source frame with a Figma candidate: the other representation of the same ink.
-- Live state; not a rejection, a supersession or a same-carving link.
CREATE VIEW archive_beside_candidate AS
SELECT g.frame_id, e.element_id FROM ingestions g JOIN elements e ON e.frame_id=g.frame_id AND e.kind='archive_trace';
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(record):
    """The exact bytes of a registry record: sorted keys, LF, no timestamps."""
    return (json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def element_id(source_sha256, path_id):
    """Globally unique element ID; the Figma layer name stays verbatim in path_id."""
    return f"fg_{source_sha256[:12]}_{path_id}"


def path_geometry(d):
    """Measure an absolute M/L/H/V/Z path. Anything else is refused rather than guessed."""
    d = d.strip()
    tokens, pos = [], 0
    while pos < len(d):
        m = TOKEN.match(d, pos)
        require(m, "Unsupported path syntax; only absolute M, L, H, V and Z are ingested")
        tokens.append(m.group(1) or float(m.group(2)))
        pos = m.end()
    subpaths, current, command, used, x, y, i = [], None, None, True, 0.0, 0.0, 0
    while i < len(tokens):
        t = tokens[i]
        if isinstance(t, str):
            require(used, "Path command without coordinates")
            command, used, i = t, t == "Z", i + 1
            if t == "Z":
                require(current is not None and not current["closed"], "Close without an open subpath")
                current["closed"] = True
                x, y = current["points"][0]
            continue
        open_subpath = current is not None and not current["closed"]
        if command in ("M", "L"):
            require(i + 1 < len(tokens) and not isinstance(tokens[i + 1], str), "Incomplete coordinate pair")
            x, y, i = t, tokens[i + 1], i + 2
            if command == "M":
                require(not open_subpath, "Unclosed subpath")
                current = {"points": [(x, y)], "closed": False}
                subpaths.append(current)
                command = "L"
            else:
                require(open_subpath, "Line without an open subpath")
                current["points"].append((x, y))
        else:
            require(command in ("H", "V") and open_subpath, "Coordinate without an open subpath")
            x, y, i = (t, y, i + 1) if command == "H" else (x, t, i + 1)
            current["points"].append((x, y))
        used = True
    require(used and subpaths, "Empty path")
    area, points = 0.0, []
    for s in subpaths:
        p = s["points"]
        require(s["closed"], "Unclosed subpath")
        require(len(p) >= 3 and all(math.isfinite(v) for q in p for v in q), "Degenerate or non-finite subpath")
        area += abs(sum(p[k][0] * p[(k + 1) % len(p)][1] - p[(k + 1) % len(p)][0] * p[k][1] for k in range(len(p)))) / 2
        points += p
    require(area > 0, "Path encloses no area")
    xs, ys = [q[0] for q in points], [q[1] for q in points]
    return {"subpaths": len(subpaths), "vertices": len(points), "area": area, "bounds": (min(xs), min(ys), max(xs), max(ys))}


def candidate_paths(svg):
    """Return the viewBox and every path of a stored candidate, refusing transforms and unsafe XML."""
    require(svg.isascii() and b"\x00" not in svg and b"<!" not in svg and b"<?" not in svg, "DTD and entities are not allowed; expected a plain ASCII Figma export")
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as error:
        raise ValueError("Candidate is not well-formed XML") from error
    require(root.tag == SVG + "svg", "Expected an SVG document")
    box = [float(v) for v in re.split(r"[\s,]+", root.get("viewBox", "").strip()) if v]
    paths = {}

    def walk(node, depth):
        tag = node.tag.removeprefix(SVG)
        require(node.get("transform") is None, "Transformed geometry is not ingested; export native coordinates")
        require(tag in ALLOWED and (tag == "svg") == (depth == 0) and set(node.attrib) <= ALLOWED[tag], "Not a native Figma export: unexpected element or attribute in " + tag)
        if tag == "path":
            name = node.get("id", "")
            require(ARCHIVE_ID.fullmatch(name) and name not in paths, "Missing, unsafe or duplicate path id: " + name)
            require(FILL.fullmatch(node.get("fill", "")) and node.get("fill-rule", "nonzero") in ("evenodd", "nonzero") and not len(node), "Path needs its own solid fill: " + name)
            paths[name] = {"d": node.get("d", ""), "fill_rule": node.get("fill-rule", "nonzero")}
        for child in node:
            walk(child, depth + 1)

    walk(root, 0)
    return box, paths


def check_record(record, name=None):
    """Structural validation of one registry record, independent of any database."""
    require(isinstance(record, dict) and set(record) == FIELDS, "Unexpected registry fields")
    require(record["schema_version"] == 1, "Unsupported registry version")
    sha = record["source_sha256"]
    require(isinstance(sha, str) and SHA.fullmatch(sha) and record["frame_id"] == "frame:" + sha, "Invalid source identity")
    require(name is None or name == sha + ".json", "Registry file name must be the source SHA-256")
    require(isinstance(record["source_id"], str) and record["source_id"], "Missing source ID")
    box = record["view_box"]
    require(isinstance(box, list) and len(box) == 4 and box[:2] == [0, 0] and all(type(v) is int and v > 0 for v in box[2:]), "Invalid native frame")
    require(isinstance(record["submission_id"], str) and SUBMISSION.fullmatch(record["submission_id"]), "Invalid submission ID")
    require(isinstance(record["candidate_svg_sha256"], str) and SHA.fullmatch(record["candidate_svg_sha256"]), "Invalid candidate checksum")
    require(isinstance(record["figma_candidate"], str) and NODE.fullmatch(record["figma_candidate"]) and isinstance(record["figma_url"], str), "Invalid Figma reference")
    evidence = record["evidence_record"]
    require(isinstance(evidence, str) and evidence and not evidence.startswith("/") and ".." not in evidence.split("/") and "\\" not in evidence, "Evidence record must be a repository-relative path")
    require(record["review_status"] == "candidate", "Only candidate status can be ingested")
    require(all(isinstance(record[k], str) and record[k].strip() for k in ("reviewer", "method", "count_unit")), "Reviewer, method and count unit are required")
    require(record["eligibility_reason"] is None or isinstance(record["eligibility_reason"], str), "Invalid eligibility reason")
    for key in ("source_mask_iou", "minimum_element_iou"):
        require(record[key] is None or (type(record[key]) in (int, float) and 0 <= record[key] <= 1), "Invalid " + key)
    paths = record["paths"]
    require(isinstance(paths, list) and paths, "A registry record needs paths")
    for p in paths:
        require(isinstance(p, dict) and set(p) == PATH_FIELDS, "Unexpected path fields")
        require(isinstance(p["path_id"], str) and PATH_ID.fullmatch(p["path_id"]), "Ingested paths must have new-* IDs")
        require(isinstance(p["path_sha256"], str) and SHA.fullmatch(p["path_sha256"]), "Invalid path checksum")
        require(p["fill_rule"] in ("evenodd", "nonzero") and p["count_status"] in ("eligible", "withheld"), "Invalid fill rule or count status")
    ids = [p["path_id"] for p in paths]
    require(ids == sorted(ids) and len({i.lower() for i in ids}) == len(ids), "Path IDs must be sorted and unique")
    require(any(p["count_status"] == "eligible" for p in paths), "A source without an eligible group is not ingested")
    require(len({p["path_sha256"] for p in paths}) == len(paths), "Two paths of one record have identical geometry")
    return record


def load_registry(registry=REGISTRY):
    registry = Path(registry)
    files = sorted(registry.glob("*.json")) if registry.is_dir() else []
    return [check_record(read_json(f), f.name) for f in files]


def fingerprint(registry=REGISTRY):
    """Checksums of the canonical form, so line-ending conversion cannot change them."""
    return {r["source_sha256"] + ".json": digest(canonical(r)) for r in load_registry(registry)}


def resolve(db, record, submissions=SUBMISSIONS):
    """Check a registry record against the catalogue and the stored submission; return its geometry."""
    sha, frame, box, sid = record["source_sha256"], record["frame_id"], record["view_box"], record["source_id"]
    source = db.execute("SELECT sha256 FROM sources WHERE source_id=?", (sid,)).fetchone()
    require(source and source[0] == sha, "Source identity mismatch: " + sid)
    row = db.execute("SELECT source_id,width_px,height_px FROM source_frames WHERE frame_id=?", (frame,)).fetchone()
    require(row and row[0] == sid and [0, 0, row[1], row[2]] == box, "Source frame mismatch: " + sid)
    folder = Path(submissions) / sha / record["submission_id"]
    require((folder / "revision.json").is_file() and (folder / "candidate.svg").is_file(), "Validated submission is not available locally: " + record["submission_id"])
    revision = read_json(folder / "revision.json")
    svg = (folder / "candidate.svg").read_bytes()
    require(digest(json.dumps(revision, sort_keys=True).encode("utf8"))[:24] == record["submission_id"], "Submission record was altered: " + record["submission_id"])
    require(revision.get("status") == "candidate_pending_review" and revision.get("source_id") == sid and revision.get("source_sha256") == sha
            and revision.get("frame_id") == frame and revision.get("view_box") == box
            and revision.get("candidate_svg_sha256") == record["candidate_svg_sha256"] == digest(svg),
            "Submission identity or checksum mismatch: " + record["submission_id"])
    require(revision.get("reviewer") == record["reviewer"] and revision.get("reason") == record["method"] and (revision.get("figma_url") or "") == record["figma_url"],
            "Submission provenance differs from the registry record: " + sid)
    native, paths = candidate_paths(svg)
    require(native == box and set(paths) == {p["path_id"] for p in record["paths"]}, "The registry record must account for every submitted path: " + sid)
    geometry = {}
    for p in record["paths"]:
        stored = paths[p["path_id"]]
        require(digest(stored["d"].encode("utf8")) == p["path_sha256"] and stored["fill_rule"] == p["fill_rule"], "Path geometry changed: " + p["path_id"])
        left, top, right, bottom = path_geometry(stored["d"])["bounds"]
        require(left >= 0 and top >= 0 and right <= box[2] and bottom <= box[3], "Path leaves the native source frame: " + p["path_id"])
        geometry[p["path_id"]] = stored["d"]
    return geometry


def apply(db, registry=REGISTRY, submissions=SUBMISSIONS, decisions=None):
    """Replay the registry into a catalogue under construction."""
    db.executescript(SCHEMA)
    decisions = dict(decisions or {})
    taken = {r[0].lower() for r in db.execute("SELECT element_id FROM elements")}
    for record in load_registry(registry):
        geometry = resolve(db, record, submissions)
        frame, sha = record["frame_id"], record["source_sha256"]
        scene = "candidate:" + sha
        db.execute("INSERT INTO scenes VALUES (?,?,?,?,?,?,?)", (scene, frame, None, "candidate_composition", record["review_status"], "Figma candidate composition",
                   f"Validated Figma submission {record['submission_id']}: a second, unreconciled representation of this source frame, not additive to its archived regions."))
        db.execute("INSERT INTO ingestions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            frame, record["submission_id"], record["candidate_svg_sha256"], record["figma_candidate"], record["figma_url"],
            record["evidence_record"], record["review_status"], record["reviewer"], record["method"], record["count_unit"],
            record["eligibility_reason"], record["source_mask_iou"], record["minimum_element_iou"], digest(canonical(record))))
        evidence = (f"Validated Figma submission {record['submission_id']} of source {record['source_id']}; evidence in {record['evidence_record']}. "
                    "Candidate pending review: identical to the stored export, not archaeological authentication.")
        for p in record["paths"]:
            name = element_id(sha, p["path_id"])
            require(name.lower() not in taken, "Element ID is already in use: " + name)
            taken.add(name.lower())
            db.execute("INSERT INTO elements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                name, frame, None, KIND, UNCLASSIFIED, record["review_status"], geometry[p["path_id"]], p["fill_rule"], 1, 0, 0, 1, 0, 0, evidence))
            db.execute("INSERT INTO scene_members VALUES (?,?,?)", (scene, name, "Native coordinates of the validated Figma submission"))
            decision = decisions.pop(name, None)
            status = "withheld" if decision and decision[0] == "exclude" else p["count_status"]
            db.execute("INSERT INTO ingested_elements VALUES (?,?,?,?,?)", (name, frame, p["path_id"], p["path_sha256"], status))
            if decision is not None:
                db.execute("INSERT INTO candidate_atlas_decisions VALUES (?,?,?)", (name, *decision))
    require(not decisions, "Atlas decisions reference unknown figures or candidates: " + ", ".join(sorted(decisions)))
    return summary(db)


def validate(db):
    """Invariants of ingested rows; safe to run on a read-only connection."""
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "Ingestion foreign-key failure")
    require(not db.execute(f"""SELECT 1 FROM elements e LEFT JOIN ingested_elements i USING(element_id) LEFT JOIN ingestions g ON g.frame_id=i.frame_id
        LEFT JOIN source_frames sf ON sf.frame_id=e.frame_id LEFT JOIN sources s USING(source_id)
        WHERE (e.kind='{KIND}') != (i.element_id IS NOT NULL) OR (i.element_id IS NOT NULL AND (g.frame_id IS NULL OR e.frame_id!=i.frame_id
            OR e.figure_id IS NOT NULL OR e.path_d IS NULL OR e.review_status!=g.review_status OR e.a!=1 OR e.b!=0 OR e.c!=0 OR e.d!=1 OR e.e!=0 OR e.f!=0
            OR e.element_id!='fg_'||substr(s.sha256,1,12)||'_'||i.path_id)) LIMIT 1""").fetchone(), "Ingested element mismatch")
    require(not db.execute("""SELECT 1 FROM ingestions g WHERE NOT EXISTS(
        SELECT 1 FROM ingested_elements i LEFT JOIN candidate_atlas_decisions d USING(element_id)
        WHERE i.frame_id=g.frame_id AND (i.count_status='eligible' OR d.decision='exclude')) LIMIT 1""").fetchone(), "Ingestion without an eligible or explicitly excluded element")
    require(not db.execute("""SELECT 1 FROM candidate_atlas_decisions d JOIN ingested_elements i USING(element_id)
        WHERE d.decision='exclude' AND i.count_status!='withheld' LIMIT 1""").fetchone(), "Excluded candidate is eligible")
    require(not db.execute("SELECT 1 FROM scenes s LEFT JOIN ingestions g ON s.frame_id=g.frame_id AND s.scene_id='candidate:'||substr(g.frame_id,7) WHERE s.kind='candidate_composition' AND g.frame_id IS NULL LIMIT 1").fetchone(), "Candidate composition without an ingestion")
    require(db.execute("SELECT (SELECT count(*) FROM elements WHERE kind='archive_trace')=(SELECT count(*) FROM figures)").fetchone()[0], "Archived elements must stay one per archived figure")
    for name, path, checksum in db.execute("SELECT element_id,path_d,path_sha256 FROM ingested_elements JOIN elements USING(element_id)"):
        require(digest(path.encode("utf8")) == checksum, "Stored geometry does not match its checksum: " + name)
    return summary(db)


def summary(db):
    one = lambda sql: db.execute(sql).fetchone()[0]
    return {"ingested_frames": one("SELECT count(*) FROM ingestions"),
            "eligible_candidate_groups": one("SELECT count(*) FROM ingested_elements WHERE count_status='eligible'"),
            "withheld_observations": one("SELECT count(*) FROM ingested_elements WHERE count_status='withheld'"),
            "archived_regions_beside_candidates": one("SELECT count(*) FROM ingestions g JOIN elements e ON e.frame_id=g.frame_id AND e.kind='archive_trace'")}


def record_from_evidence(db, entry, evidence, unit, submissions=SUBMISSIONS, archive=None):
    """Derive a registry record from one reviewed evidence entry. Every gate fails closed."""
    from .catalog import safe_path, sha256
    from .figma_review import frame_record, svg_bytes, validate_candidate
    sid, sha, submission = entry.get("source_id"), entry.get("source_sha256"), entry.get("submission_id")
    require(isinstance(sid, str) and sid and isinstance(sha, str) and SHA.fullmatch(sha), "Evidence lacks an exact source identity")
    require(not entry.get("integration_blocker"), f"Evidence records an integration blocker for {sid}: {entry.get('integration_blocker')}")
    require(isinstance(submission, str) and SUBMISSION.fullmatch(submission), "Evidence names no validated submission: " + sid)
    require(entry.get("review_status") == "candidate_not_approved" and isinstance(unit, str) and unit.strip(), "Unexpected evidence review status or count unit: " + sid)
    require(entry.get("roundtrip_differing_pixels") == 0, "Figma round trip is not verified: " + sid)
    eligible, excluded = entry.get("eligible_ids"), entry.get("excluded_from_count", [])
    require(isinstance(eligible, list) and eligible and isinstance(excluded, list) and all(isinstance(i, str) for i in eligible + excluded), "Invalid eligibility lists: " + sid)
    require(len(set(eligible)) == len(eligible) and len(set(excluded)) == len(excluded) and not set(eligible) & set(excluded), "Ambiguous eligibility: " + sid)
    source = db.execute("SELECT sha256 FROM sources WHERE source_id=?", (sid,)).fetchone()
    require(source and source[0] == sha, "Source checksum conflicts with the catalogue: " + sid)
    meta, archived = frame_record(db, "frame:" + sha)
    require(meta["source_id"] == sid and meta["raw_status"] == "matched" and meta["dimensions_status"] == "reported_dimensions", "Source original or native frame is not verified: " + sid)
    if archive is not None:
        require(meta["raw_path"] and sha256(safe_path(Path(archive), meta["raw_path"])) == sha, "Original source bytes do not match the catalogue: " + sid)
    frame, box = meta["frame_id"], [0, 0, meta["width"], meta["height"]]
    folder = Path(submissions) / sha / submission
    require((folder / "revision.json").is_file() and (folder / "candidate.svg").is_file(), "Validated submission is not available locally: " + submission)
    revision, svg = read_json(folder / "revision.json"), (folder / "candidate.svg").read_bytes()
    require(revision.get("candidate_svg_sha256") == entry.get("figma_export_sha256") == digest(svg), "Evidence, submission and stored SVG disagree: " + sid)
    require(revision.get("archive_svg_sha256") == digest(svg_bytes(box, archived)), "Archival reference changed since the submission was validated: " + sid)
    node = re.search(r"node-id=(\d+)-(\d+)", revision.get("figma_url") or "")
    require(node and ":".join(node.groups()) == entry.get("figma_candidate"), "Evidence and submission name different Figma candidates: " + sid)
    changes = validate_candidate(svg, {"view_box": box, "elements": [{k: v for k, v in e.items() if k != "path"} for e in archived]})
    require(changes["paths"] == sorted(revision.get("paths", [])), "The stored candidate differs from its submission record: " + sid)
    require(set(eligible) | set(excluded) == set(changes["paths"]), "Every submitted path must be eligible or explicitly excluded: " + sid)
    require(set(changes["paths"]) == set(changes["added"]), "Only new-* paths can be ingested; corrections to archived regions need their own review: " + sid)
    _, paths = candidate_paths(svg)
    number = lambda key: entry.get(key) if type(entry.get(key)) in (int, float) else None
    record = {
        "schema_version": 1, "source_id": sid, "source_sha256": sha, "frame_id": frame, "view_box": box,
        "submission_id": submission, "candidate_svg_sha256": digest(svg), "figma_candidate": entry["figma_candidate"],
        "figma_url": revision["figma_url"], "evidence_record": evidence, "review_status": "candidate",
        "reviewer": revision.get("reviewer"), "method": revision.get("reason"), "count_unit": unit,
        "eligibility_reason": entry.get("eligibility_reason"), "source_mask_iou": number("source_mask_iou"), "minimum_element_iou": number("minimum_element_iou"),
        "paths": [{"path_id": i, "path_sha256": digest(paths[i]["d"].encode("utf8")), "fill_rule": paths[i]["fill_rule"],
                   "count_status": "eligible" if i in eligible else "withheld"} for i in sorted(paths)],
    }
    check_record(record)
    resolve(db, record, submissions)
    return record


def add(db, evidence_file, root=ROOT, registry=REGISTRY, submissions=SUBMISSIONS, archive=None, source_id=None, supersede=False, claims=None):
    """Create or update registry records from an evidence file. Identical content is a no-op."""
    evidence_file, registry = Path(evidence_file).resolve(), Path(registry)
    relative = evidence_file.relative_to(Path(root).resolve()).as_posix()
    document = read_json(evidence_file)
    entries = [e for e in document.get("records", []) if source_id in (None, e.get("source_id"))]
    require(document.get("schema_version") == 1 and entries, "No matching evidence record")
    recorded = [e.get("source_sha256") for f in sorted(evidence_file.parent.glob("*.json")) for e in read_json(f).get("records", [])]
    claimed = {}
    if claims is not None and Path(claims).is_file():
        with closing(sqlite3.connect(Path(claims).resolve().as_uri() + "?mode=ro", uri=True)) as registry_db:
            claimed = {r[0]: r[1] for r in registry_db.execute("SELECT resource,owner||' '||run_id FROM claims")}
    existing = {r["source_sha256"]: r for r in load_registry(registry)}
    results, writes = [], []
    for entry in entries:
        sid, sha = entry.get("source_id"), entry.get("source_sha256")
        if entry.get("eligible_ids") == []:
            results.append({"source_id": sid, "status": "skipped_no_eligible_group"})
            continue
        require(recorded.count(sha) == 1, f"More than one evidence record for {sid}; reconcile them first")
        require("source:" + str(sha) not in claimed, f"Source {sid} is claimed by {claimed.get('source:' + str(sha))}; ingest after the claim is released")
        record = record_from_evidence(db, entry, relative, document.get("unit"), submissions, archive)
        require(not any(other["source_sha256"][:12] == sha[:12] for other in existing.values() if other["source_sha256"] != sha), "Source checksum prefix collides with another ingested source: " + sid)
        counts = {"eligible": sum(p["count_status"] == "eligible" for p in record["paths"]), "withheld": sum(p["count_status"] == "withheld" for p in record["paths"])}
        status = "added"
        if sha in existing:
            if canonical(existing[sha]) == canonical(record):
                results.append({"source_id": sid, "status": "unchanged", **counts})
                continue
            require(supersede, "Source is already ingested with different content; review the change and pass --supersede: " + sid)
            status = "superseded"
        existing[sha] = record
        writes.append(record)
        results.append({"source_id": sid, "status": status, **counts})
    for record in writes:
        registry.mkdir(parents=True, exist_ok=True)
        target = registry / (record["source_sha256"] + ".json")
        temp = target.with_suffix(".tmp")
        temp.write_bytes(canonical(record))
        temp.replace(target)
    return results


def supported_by(record, document):
    """Whether a registry record is exactly what its committed evidence record states."""
    entries = [e for e in document.get("records", []) if e.get("source_sha256") == record["source_sha256"]]
    status = lambda value: sorted(p["path_id"] for p in record["paths"] if p["count_status"] == value)
    return (len(entries) == 1 and document.get("unit") == record["count_unit"] and entries[0].get("source_id") == record["source_id"]
            and entries[0].get("submission_id") == record["submission_id"] and entries[0].get("figma_export_sha256") == record["candidate_svg_sha256"]
            and entries[0].get("figma_candidate") == record["figma_candidate"] and sorted(entries[0].get("eligible_ids", [])) == status("eligible")
            and sorted(entries[0].get("excluded_from_count", [])) == status("withheld") and entries[0].get("roundtrip_differing_pixels") == 0
            and entries[0].get("review_status") == "candidate_not_approved" and not entries[0].get("integration_blocker"))


def check(db, root=ROOT, registry=REGISTRY, submissions=SUBMISSIONS):
    """Compare the registry, the stored submissions, the evidence records and the built catalogue."""
    try:
        report = validate(db)
        stored = dict(db.execute("SELECT frame_id,record_sha256 FROM ingestions"))
    except sqlite3.OperationalError as error:
        raise ValueError("Catalogue predates ingestion: rebuild it") from error
    records = load_registry(registry)
    require(stored == {r["frame_id"]: digest(canonical(r)) for r in records}, "Catalogue is stale: rebuild it")
    drift = []
    for record in records:
        geometry = resolve(db, record, submissions)
        rows = db.execute("""SELECT i.path_id,e.path_d,i.count_status,d.decision FROM elements e
            JOIN ingested_elements i USING(element_id) LEFT JOIN candidate_atlas_decisions d USING(element_id)
            WHERE i.frame_id=?""", (record["frame_id"],)).fetchall()
        require({path_id: path for path_id, path, _, _ in rows} == geometry, "Catalogue geometry differs from the validated submission: " + record["source_id"])
        expected = {p["path_id"]: p["count_status"] for p in record["paths"]}
        require(all(status == ("withheld" if decision == "exclude" else expected[path_id]) for path_id, _, status, decision in rows),
                "Catalogue eligibility differs from the registry and atlas decisions: " + record["source_id"])
        file = Path(root) / record["evidence_record"]
        if not file.is_file() or not supported_by(record, read_json(file)):
            drift.append(record["source_id"])
    require(not drift, "Evidence changed after ingestion; review and re-run add --supersede: " + ", ".join(drift))
    return report


def shared_claims():
    """The claims registry of the canonical checkout, also when run from a worktree."""
    try:
        common = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(common).resolve().parent / "database/.local/coordination.sqlite3"


def committed(path):
    """Evidence is read as committed, never from another contributor's unsaved edit."""
    path = Path(path).resolve()
    run = lambda *args: subprocess.run(["git", "-C", str(path.parent), *args, "--", path.name], capture_output=True, text=True)
    try:
        return run("ls-files", "--error-unmatch").returncode == 0 and run("status", "--porcelain").stdout.strip() == ""
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("add", "check"):
        p = sub.add_parser(name)
        p.add_argument("--database", type=Path, default=ROOT / "data/catalog.sqlite3")
        p.add_argument("--registry", type=Path, default=REGISTRY)
        p.add_argument("--submissions", type=Path, default=SUBMISSIONS)
        if name == "add":
            p.add_argument("--evidence", type=Path, required=True)
            p.add_argument("--source-id")
            p.add_argument("--archive", type=Path, default=ROOT / "helleristninger")
            p.add_argument("--claims", type=Path, default=shared_claims())
            p.add_argument("--supersede", action="store_true")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if args.command == "add":
            require(committed(args.evidence), "The evidence record must be committed and unmodified")
            result = add(db, args.evidence, ROOT, args.registry, args.submissions, args.archive, args.source_id, args.supersede, args.claims)
        else:
            result = check(db, ROOT, args.registry, args.submissions)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
