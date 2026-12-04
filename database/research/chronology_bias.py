import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3

WINDOW = (-1300, -1100)
SQL = """SELECT f.figure_id,f.country,f.sha256,
 CASE WHEN a.site_link_status='exact' THEN a.site_uid END AS unit,
 f.motif_class,f.date_from_year AS lo,f.date_to_year AS hi,
 f.dating_method,f.dating_citation,f.geo_level,
 d.decision,s.date_from_year AS site_lo,s.date_to_year AS site_hi
 FROM figures f JOIN figure_audit a USING(figure_id)
 LEFT JOIN atlas_decisions d USING(figure_id)
 LEFT JOIN sites s ON a.site_uid=s.site_uid
 ORDER BY f.figure_id"""


def valid_interval(lo, hi):
    return lo is not None and hi is not None and lo <= hi


def date_template(r):
    return r["lo"], r["hi"], r["dating_method"], r["dating_citation"]


def weights(rows, mode):
    if not rows:
        return []
    if mode == "figure":
        return [1 / len(rows)] * len(rows)
    units = Counter(r["unit"] for r in rows)
    frames = Counter((r["unit"], r["sha256"]) for r in rows)
    if mode == "source":
        return [1 / len(frames) / frames[(r["unit"], r["sha256"])] for r in rows]
    if mode == "site":
        return [1 / len(units) / units[r["unit"]] for r in rows]
    sources_per_unit = Counter(unit for unit, _ in frames)
    return [1 / len(units) / sources_per_unit[r["unit"]] / frames[(r["unit"], r["sha256"])] for r in rows]


def share(rows, w, pred):
    return round(100 * math.fsum(v for r, v in zip(rows, w) if pred(r)), 4)


def describe(rows):
    dated = [r for r in rows if valid_interval(r["lo"], r["hi"])]
    templates = Counter(date_template(r) for r in dated)
    sites = {r["unit"] for r in rows if r["unit"] is not None}
    return {
        "figures": len(rows), "dated_figures": len(dated),
        "linked_figures": sum(r["unit"] is not None for r in rows),
        "linked_registry_units": len(sites),
        "source_hashes": len({r["sha256"] for r in rows}),
        "date_templates": len(templates),
        "date_intervals": len({(r["lo"], r["hi"]) for r in dated}),
        "citation_strings": len({r["dating_citation"] for r in dated}),
        "top_date_templates": [
            {"interval": list(k[:2]), "method": k[2], "citation": k[3], "figures": n}
            for k, n in templates.most_common(5)],
        "coordinate_levels": dict(Counter(r["geo_level"] for r in rows)),
        "motif_classes": dict(Counter(r["motif_class"] for r in rows)),
    }


def sensitivity(rows, template, window=WINDOW):
    linked = [r for r in rows if r["unit"] is not None]
    dated = [r for r in linked if valid_interval(r["lo"], r["hi"])]
    counts = Counter(r["unit"] for r in linked)
    sources = {(r["unit"], r["sha256"]) for r in linked}
    class_names = sorted({r["motif_class"] for r in linked})
    result = {"linked_figures": len(linked), "dated_linked_figures": len(dated),
              "registry_units": len(counts), "source_site_units": len(sources),
              "units_with_multiple_source_hashes": sum(n > 1 for n in Counter(u for u, _ in sources).values()),
              "largest_unit_figures": max(counts.values(), default=0), "weighting": {}}
    if not linked:
        return result
    for mode in ("figure", "source", "site", "site_source"):
        w, dw = weights(linked, mode), weights(dated, mode)
        assert math.isclose(math.fsum(w), 1)
        if dated:
            assert math.isclose(math.fsum(dw), 1)
        result["weighting"][mode] = {
            "motif_class_pct": {k: share(linked, w, lambda r: r["motif_class"] == k) for k in class_names},
            "top_date_template_pct_of_dated": share(dated, dw, lambda r: date_template(r) == template) if dated else None,
            "window_forced_pct_of_dated": share(dated, dw, lambda r: r["lo"] >= window[0] and r["hi"] <= window[1]) if dated else None,
            "window_possible_pct_of_dated": share(dated, dw, lambda r: r["lo"] <= window[1] and r["hi"] >= window[0]) if dated else None,
        }
    return result


def site_dates(rows):
    comparable = [r for r in rows if r["unit"] is not None
                  and valid_interval(r["lo"], r["hi"]) and valid_interval(r["site_lo"], r["site_hi"])]
    categories = Counter()
    conflicts = []
    for r in comparable:
        if (r["lo"], r["hi"]) == (r["site_lo"], r["site_hi"]):
            categories["identical"] += 1
        elif r["hi"] < r["site_lo"] or r["lo"] > r["site_hi"]:
            categories["disjoint"] += 1
            conflicts.append(r)
        else:
            categories["overlapping_different"] += 1
    return {"comparable_figures": len(comparable), "counts": dict(categories),
            "disjoint_registry_units": len({r["unit"] for r in conflicts}),
            "disjoint_source_hashes": len({r["sha256"] for r in conflicts}),
            "disjoint_by_country": dict(Counter(r["country"] for r in conflicts)),
            "disjoint_figure_ids": sorted(r["figure_id"] for r in conflicts)}


def analyze(rows):
    retained = [r for r in rows if r["decision"] is None]
    assert len({r["figure_id"] for r in rows}) == len(rows)
    assert all(r["sha256"] for r in rows)
    top = Counter(date_template(r) for r in rows if valid_interval(r["lo"], r["hi"])).most_common(1)[0][0]
    by_country = defaultdict(list)
    for r in retained:
        by_country[r["country"]].append(r)
    return {
        "scope": "Archived figure records, not independent physical motifs. Retained excludes both exclude and review flags in the SQLite snapshot.",
        "unit": "Exact figure_audit link to site_uid; a registry unit may be a site or panel, not proof of a unique carving.",
        "weighting": {"figure": "equal figure records", "source": "equal source-hash/registry-unit combinations", "site": "equal linked registry units", "site_source": "equal registry units and equal source hashes within each unit"},
        "window": list(WINDOW),
        "window_note": "Conditional interval bounds only, not estimated event frequencies: forced = date interval entirely within window; possible = interval intersects window. Denominator is dated linked records under each weighting.",
        "reference_template": list(top),
        "archived": describe(rows),
        "retained": describe(retained),
        "archived_linked_sensitivity": sensitivity(rows, top),
        "retained_linked_sensitivity": sensitivity(retained, top),
        "retained_by_country": {k: describe(v) for k, v in sorted(by_country.items())},
        "retained_linked_sensitivity_by_country": {k: sensitivity(v, top) for k, v in sorted(by_country.items())},
        "archived_site_date_agreement": site_dates(rows),
        "retained_site_date_agreement": site_dates(retained),
        "limitations": [
            "No claim of archaeological authentication, independent dating, physical motif uniqueness or random sampling.",
            "The exact-link subset is not representative of every Nordic country; compare coverage before interpretation.",
            "Equal-site and equal-source weighting are sensitivity analyses, not a correction for unknown sampling probabilities.",
            "Disjoint date intervals indicate catalogue discrepancies to investigate, not proof of erroneous site or figure dating.",
            "The snapshot may differ from current atlas or source manifests. Input-row hash identifies the data analyzed."
        ],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", type=Path, default=Path("data/catalog.sqlite3"))
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        rows = [dict(r) for r in db.execute(SQL)]
        provenance = dict(db.execute("SELECT key,value FROM provenance").fetchall())
    result = analyze(rows)
    result["input_rows_sha256"] = hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    result["catalogue_provenance_sha256"] = hashlib.sha256(json.dumps(provenance, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    content = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf8")
    else:
        print(content)


if __name__ == "__main__":
    main()