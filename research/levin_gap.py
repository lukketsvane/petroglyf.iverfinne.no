"""Predict hidden segments of mapped contours. Run python -m research.levin_gap."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import struct

import numpy as np
from shapely.affinity import affine_transform
from shapely.geometry import LineString

from research.levin_revision_geometry import surface
from scripts.import_moyano_pilot import DEFAULT_EXTRACTED_DIR, read_dbf, read_polygonz_shapefile

PLAN = Path(__file__).with_name("levin_gap_plan.json")
OUTPUT = PLAN.parent / "results/levin-gap.json"
SHA256_METHOD = "SHA-256 of file bytes. For JSON only, convert CRLF and lone CR to LF before hashing."
INTERIOR = np.arange(11, 30) / 40
X = np.r_[.20, .25, INTERIOR, .75, .80]


def digest(path):
    if path.suffix.lower() == ".json":
        data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        return hashlib.sha256(data).hexdigest()
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def profile(shape, azimuth):
    angle = math.radians(azimuth)
    c, s = math.cos(angle), math.sin(angle)
    cx, cy = shape.centroid.coords[0]
    framed = affine_transform(shape, (c, -s, s, c, -c*cx + s*cy, -s*cx - c*cy))
    xmin, ymin, xmax, ymax = framed.bounds
    span = xmax-xmin
    heights = []
    for fraction in X:
        x = xmin + fraction*span
        line = LineString([(x, ymin-1), (x, ymax+1)])
        section = framed.intersection(line)
        if section.is_empty:
            return None
        heights.append(section.bounds[3])
    return (np.array(heights)-heights[1]) / span


def baselines(y):
    t = (INTERIOR-.25)/.50
    start, end = y[1], y[-2]
    slope0, slope1 = (start-y[0])/.05, (y[-1]-end)/.05
    chord = (1-t)*start + t*end
    smooth = ((2*t**3-3*t**2+1)*start + (t**3-2*t**2+t)*.5*slope0
              + (-2*t**3+3*t**2)*end + (t**3-t**2)*.5*slope1)
    return chord, smooth


def load_profiles(folder):
    dbf = folder / "data/shp/AspebergetFigures.dbf"
    shp = dbf.with_suffix(".shp")
    all_rows = read_dbf(dbf)
    with dbf.open("rb") as file:
        count = struct.unpack("<I", file.read(8)[4:])[0]
    if len(all_rows) != count:
        raise ValueError("A deleted DBF record would offset the geometry join")
    flow = Counter()
    eligible = {}
    for index, row in enumerate(all_rows, 1):
        if row["Type"] != "Ship":
            continue
        flow["ships"] += 1
        if row["Depiction"] != "Complete":
            flow["partial_or_other_depiction"] += 1
        elif row["Update"] != "No":
            flow["known_or_possible_update"] += 1
        else:
            eligible[index] = row
    if len({r["DIGARVID"] for r in eligible.values()}) != len(eligible):
        raise ValueError("Ship identifiers are not unique")
    shapes = read_polygonz_shapefile(shp, record_numbers=set(eligible))["records"]
    if {r["record_number"] for r in shapes} != set(eligible):
        raise ValueError("Missing SHP records")
    sites = defaultdict(dict)
    seen = set()
    excluded = []
    for record in shapes:
        row = eligible[record["record_number"]]
        ship, site = row["DIGARVID"], row["RAAnr"]
        try:
            geometry, _ = surface(record["rings"])
        except ValueError:
            flow["invalid_footprint"] += 1
            excluded.append([ship, "invalid_footprint"])
            continue
        key = geometry.normalize().wkb
        if key in seen:
            flow["exact_duplicate"] += 1
            excluded.append([ship, "exact_duplicate"])
            continue
        seen.add(key)
        y = profile(geometry, row["Orient"])
        if y is None:
            flow["missing_section"] += 1
            excluded.append([ship, "missing_section"])
            continue
        sites[site][ship] = y
        flow["included"] += 1
    if sum(n for k,n in flow.items() if k != "ships") != flow["ships"]:
        raise AssertionError("Ship flow does not balance")
    hashes = {p.name:digest(p) for p in (shp, dbf, PLAN)}
    return sites, dict(flow), excluded, hashes


def score(sites):
    shapes = {site:np.mean([y[2:-2]-baselines(y)[0] for y in rows.values()], axis=0)
              for site, rows in sites.items()}
    folds = {}
    for site, rows in sorted(sites.items()):
        template = np.mean([shape for other, shape in shapes.items() if other != site], axis=0)
        ships = []
        for ship, y in sorted(rows.items()):
            chord, smooth = baselines(y)
            models = {"chord":chord, "template":chord+template, "smooth":smooth}
            error = {k:float(100*np.sqrt(np.mean((pred-y[2:-2])**2))) for k,pred in models.items()}
            ships.append(dict(id=ship, y_pct=(100*y).round(7).tolist(), error=error))
        errors = {k:mean(r["error"][k] for r in ships) for k in models}
        folds[site] = dict(n=len(ships), errors=errors, template_pct=(100*template).round(7).tolist(),
                           gain_chord=errors["chord"]-errors["template"],
                           gain_smooth=errors["smooth"]-errors["template"], ships=ships)
    errors = {k:mean(v["errors"][k] for v in folds.values()) for k in ("chord", "template", "smooth")}
    gains = {}
    for rival in ("chord", "smooth"):
        by_site = [r["gain_"+rival] for r in folds.values()]
        omission = [mean(by_site[:i]+by_site[i+1:]) for i in range(len(by_site))]
        gains[rival] = dict(mean=mean(by_site), positive_panels=sum(x>0 for x in by_site),
                            omit_evaluation_panel_range=[min(omission), max(omission)])
    return dict(panel_weighted_errors=errors, gains=gains, folds=folds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted_dir", nargs="?", type=Path, default=DEFAULT_EXTRACTED_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    sites, flow, excluded, hashes = load_profiles(args.extracted_dir)
    result = dict(source="10.5281/zenodo.22644490", plan=PLAN.name, sha256_method=SHA256_METHOD, sha256=hashes, flow=flow,
                  geometry_exclusions=excluded, n_panels=len(sites), x=X.tolist(),
                  unit="percent of projected width", inference="exploratory; equal panel weights")
    if len(sites) >= 3 and flow["included"] >= 5:
        result.update(score(sites))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
