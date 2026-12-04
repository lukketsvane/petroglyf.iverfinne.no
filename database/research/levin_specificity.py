"""Run the planned matched nonship control for the Aspeberget masked contour."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely.affinity import affine_transform
from shapely.geometry import box

from research.levin_gap import SHA256_METHOD, baselines, digest, load_profiles, profile
from research.levin_revision_geometry import surface
from scripts.import_moyano_pilot import DEFAULT_EXTRACTED_DIR, read_dbf, read_polygonz_shapefile

PLAN = Path(__file__).with_name("levin_specificity_plan.json")
OUTPUT = PLAN.parent / "results/levin-specificity.json"
CALIPERS = np.log([2.0, 1.5])


def visible_geometry(geometry, azimuth):
    angle = math.radians(azimuth)
    c, s = math.cos(angle), math.sin(angle)
    cx, cy = geometry.centroid.coords[0]
    framed = affine_transform(geometry, (c, -s, s, c, -c*cx+s*cy, -s*cx-c*cy))
    left, bottom, right, top = framed.bounds
    width = right-left
    bounds = [framed.intersection(box(start, bottom-1, stop, top+1)).bounds
              for start, stop in [(left, left+width/4), (right-width/4, right)]]
    height = max(b[3] for b in bounds)-min(b[1] for b in bounds)
    return width, width/height


def candidates(folder):
    prior, _, _, hashes = load_profiles(folder)
    dbf = folder / "data/shp/AspebergetFigures.dbf"
    rows = {i:r for i,r in enumerate(read_dbf(dbf), 1)
            if r["Depiction"] == "Complete" and r["Update"] == "No"
            and r["Type"] not in ("Indeterminate", "Cupmark", "", None)}
    records = read_polygonz_shapefile(dbf.with_suffix(".shp"), record_numbers=set(rows))["records"]
    if {r["record_number"] for r in records} != set(rows):
        raise ValueError("Incomplete geometry join")
    districts = defaultdict(list)
    counts = {"ship": Counter(), "nonship": Counter()}
    seen, ids = set(), set()
    for feature in sorted(records, key=lambda r:(rows[r["record_number"]]["Type"] != "Ship", r["record_number"])):
        row = rows[feature["record_number"]]
        identifier, panel, kind = row["DIGARVID"], row["RAAnr"], row["Type"]
        group = "ship" if kind == "Ship" else "nonship"
        tally = counts[group]
        tally["complete_unrevised"] += 1
        if kind == "Ship" and identifier not in prior.get(panel, {}):
            tally["excluded_in_gap_study"] += 1
            continue
        try:
            geometry, _ = surface(feature["rings"])
        except ValueError:
            tally["invalid_geometry"] += 1
            continue
        key = geometry.normalize().wkb
        if key in seen or identifier in ids:
            tally["duplicate"] += 1
            continue
        seen.add(key)
        ids.add(identifier)
        width, elongation = visible_geometry(geometry, row["Orient"])
        if elongation < 1.5:
            tally["insufficient_elongation"] += 1
            continue
        y = prior[panel][identifier] if kind == "Ship" else profile(geometry, row["Orient"])
        if y is None:
            tally["missing_sections"] += 1
            continue
        chord = baselines(y)[0]
        districts[panel].append(dict(id=identifier, kind=kind, width=width, elongation=elongation,
                                     covariates=np.log([width, elongation]), residual=y[2:-2]-chord))
        tally["eligible"] += 1
    for tally in counts.values():
        assert sum(n for k,n in tally.items() if k != "complete_unrevised") == tally["complete_unrevised"]
    hashes[PLAN.name] = digest(PLAN)
    return districts, counts, hashes


def distance(a, b):
    return np.abs(a["covariates"]-b["covariates"]) / CALIPERS


def match(rows):
    ships = sorted((r for r in rows if r["kind"] == "Ship"), key=lambda r:r["id"])
    controls = sorted((r for r in rows if r["kind"] != "Ship"), key=lambda r:r["id"])
    if not controls or not ships:
        return []
    # One extra match must dominate any change in the costs of valid edges.
    penalty = 2*len(ships)+1
    costs = np.full((len(ships), len(controls)+len(ships)), float(penalty))
    for i, a in enumerate(ships):
        for j, b in enumerate(controls):
            d = distance(a, b)
            costs[i, j] = d @ d if d.max() <= 1 else 2*penalty
    ii, jj = linear_sum_assignment(costs)
    return [(ships[i], controls[j]) for i,j in zip(ii, jj) if costs[i, j] < penalty]


def comparable_pairs(test, pairs):
    return [(ship, other) for ship, other in pairs if distance(test, ship).max() <= 1
            and distance(test, other).max() <= 1]


def assess(districts, counts, hashes):
    pairs = {p:match(rows) for p,rows in sorted(districts.items())}
    predictions, folds = {}, {}
    for panel, rows in sorted(districts.items()):
        entries = []
        for test in sorted((r for r in rows if r["kind"] == "Ship"), key=lambda r:r["id"]):
            support = {p:comparable_pairs(test, ps) for p,ps in pairs.items() if p != panel}
            support = {p:ps for p,ps in support.items() if ps}
            entry = dict(id=test["id"], width=test["width"], elongation=test["elongation"],
                         training={p:[[s["id"], c["id"]] for s,c in ps] for p,ps in support.items()},
                         supported=len(support)>=2)
            entries.append(entry)
            if entry["supported"]:
                predictions[(panel, test["id"])] = (test, support)
        if entries:
            folds[panel] = dict(candidates=len(entries), supported=sum(e["supported"] for e in entries),
                                ships=entries)
    kept = {p:fold for p,fold in folds.items() if fold["supported"]}
    result = dict(source="10.5281/zenodo.22644490", plan=PLAN.name,
                  sha256_method=SHA256_METHOD, sha256=hashes, flow=counts,
                  training_pairs={p:[dict(ship=a["id"], nonship=b["id"], kind=b["kind"],
                                          width_ratio=a["width"]/b["width"],
                                          elongation_ratio=a["elongation"]/b["elongation"])
                                     for a,b in ps] for p,ps in pairs.items() if ps},
                  folds=folds, supported_panels=len(kept), supported_ships=len(predictions))
    if len(kept)<3 or len(predictions)<12:
        return dict(**result, status="insufficient support under the plan")
    for panel, fold in kept.items():
        errors = defaultdict(list)
        for entry in fold["ships"]:
            if not entry["supported"]:
                continue
            test, support = predictions[(panel, entry["id"])]
            models = {"chord":np.zeros_like(test["residual"])}
            for member, which in enumerate(("ship", "nonship")):
                panel_templates = [np.mean([pair[member]["residual"] for pair in ps], axis=0)
                                   for ps in support.values()]
                models[which] = np.mean(panel_templates, axis=0)
            entry["error_pct"] = {name:float(100*np.sqrt(np.mean((test["residual"]-estimate)**2)))
                                  for name,estimate in models.items()}
            for name, error in entry["error_pct"].items():
                errors[name].append(error)
        fold["mean_error_pct"] = {k:mean(v) for k,v in errors.items()}
        fold["gain"] = mean(errors["nonship"])-mean(errors["ship"])
    gains = [f["gain"] for f in kept.values()]
    omissions = [mean(gains[:i]+gains[i+1:]) for i in range(len(gains))]
    return dict(**result, status="scored",
                panel_weighted_error_pct={k:mean(f["mean_error_pct"][k] for f in kept.values())
                                          for k in ("chord", "ship", "nonship")},
                mean_gain=mean(gains), positive_panels=sum(v>0 for v in gains),
                omit_test_panel_range=[min(omissions), max(omissions)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted_dir", nargs="?", type=Path, default=DEFAULT_EXTRACTED_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    result = assess(*candidates(args.extracted_dir))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
