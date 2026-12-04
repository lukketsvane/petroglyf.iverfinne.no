"""Compare phase outlines in place. Run python -m research.levin_revision_geometry [extracted_dir]."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
import struct

from scipy.optimize import brentq
from shapely import make_valid
from shapely.affinity import affine_transform, scale
from shapely.geometry import Polygon, box

from research.levin_panel_memory import revision_study
from scripts.import_moyano_pilot import DEFAULT_EXTRACTED_DIR, read_dbf, read_polygonz_shapefile

OUTPUT = Path(__file__).parent / "results" / "levin-revision-geometry.json"
END_FRACTIONS = (.15, .20, .25)
TOLERANCES_MM = (0, 2, 5)


def polygon_parts(shape):
    if shape.geom_type == "Polygon":
        yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from polygon_parts(part)


def surface(rings):
    shape = Polygon()
    repaired = 0
    signed_area = 0
    for ring in rings:
        x,y = ring[0][:2]
        signed_area += .5*math.fsum((a[0]-x)*(b[1]-y)-(a[1]-y)*(b[0]-x) for a,b in zip(ring,ring[1:]))
        polygon = Polygon([point[:2] for point in ring])
        if not polygon.is_valid:
            polygon = make_valid(polygon)
            repaired += 1
        for part in polygon_parts(polygon):
            shape = shape.symmetric_difference(part)
    if shape.is_empty or not shape.is_valid or shape.area <= 0:
        raise ValueError("Invalid reconstructed footprint")
    if not math.isclose(abs(signed_area), shape.area, rel_tol=1e-6, abs_tol=1e-12):
        raise ValueError("Plan area disagrees with signed area of native rings")
    return shape, repaired


def boat_frame(old):
    corners = list(old.minimum_rotated_rectangle.exterior.coords)
    edges = [(x2-x1, y2-y1) for (x1,y1),(x2,y2) in zip(corners,corners[1:])]
    dx, dy = max(edges, key=lambda e: math.hypot(*e))
    length = math.hypot(dx,dy)
    if dx < 0 or (dx == 0 and dy < 0):
        dx, dy = -dx, -dy
    c, s = dx/length, dy/length
    x, y = old.centroid.coords[0]
    return [c,s,-s,c,-c*x-s*y,s*x-c*y]


def end_fraction(shape, old_bounds, cutoff, *, perimeter=False):
    left, _, right, _ = old_bounds
    width = right-left
    # The complement also includes additions extending beyond either end.
    _, bottom, _, top = shape.bounds
    middle = box(left+cutoff*width, bottom-1, right-cutoff*width, top+1)
    if perimeter:
        return 1 - shape.intersection(middle).length / shape.length
    return 1 - shape.intersection(middle).area / shape.area


def measure(old, new):
    transform = boat_frame(old)
    a, b = (affine_transform(g, transform) for g in (old,new))
    shared = a.intersection(b).area
    gained = b.difference(a)
    if gained.area <= 0:
        raise ValueError("No added area in linked revision")
    if b.area <= a.area:
        raise ValueError("An enlargement control requires positive net growth")
    # Fit two drafting controls to the same final area, using only the earlier contour.
    radius = brentq(lambda t: a.buffer(t).area-b.area, 0, math.sqrt(b.area), xtol=1e-8)
    uniform = a.buffer(radius)
    factor = math.sqrt(b.area/a.area)
    scaled = scale(a, xfact=factor, yfact=factor, origin="centroid")
    controls = {}
    for name, model in (("widened",uniform),("scaled",scaled)):
        beyond = model.difference(a)
        controls[name] = dict(end_share=end_fraction(beyond,a.bounds,.20),
                              retained=a.intersection(model).area/a.area)
    settings = []
    for mm in TOLERANCES_MM:
        outside = gained if mm == 0 else b.difference(a.buffer(mm/1000))
        for cutoff in END_FRACTIONS:
            share = end_fraction(outside, a.bounds, cutoff) if outside.area > 1e-12 else None
            boundary = end_fraction(a.boundary, a.bounds, cutoff, perimeter=True)
            settings.append(dict(mm=mm, cutoff=cutoff, area_m2=outside.area, end_share=share,
                                 boundary_share=boundary, difference=None if share is None else share-boundary))
    left,bottom,right,top = a.bounds
    return dict(old_m2=a.area, new_m2=b.area, shared_m2=shared, gained_m2=gained.area,
                lost_m2=a.difference(b).area, fraction_retained=shared/a.area,
                length_m=right-left, width_m=top-bottom, settings=settings, controls=controls)


def screen_contact(human, boat, azimuth):
    crossing = human.intersection(boat)
    if crossing.area <= 0:
        return dict(overlap_mm2=0, shallowest=None, deepest=None, bands=[])
    # Rotate the hypothetical viewer azimuth to positive Y, towards the base of the figure.
    angle = math.radians(azimuth)
    c, s = math.cos(angle), math.sin(angle)
    hx, hy = human.centroid.coords[0]
    frame = [c,-s,s,c,-c*hx+s*hy,-s*hx-c*hy]
    body = affine_transform(human, frame)
    crossing = affine_transform(crossing, frame)
    vessel = affine_transform(boat, frame)
    xmin, ymin, xmax, ymax = body.bounds
    depth = ymax-ymin
    deepest = (crossing.bounds[3]-ymin)/depth
    vessel_frame = boat_frame(vessel)
    bounds = affine_transform(vessel, vessel_frame).bounds
    bands = []
    for cutoff in END_FRACTIONS:
        basal = crossing.intersection(box(xmin-1, ymax-cutoff*depth, xmax+1, ymax+1))
        mid_area = 0
        if basal.area > 0:
            aligned = affine_transform(basal, vessel_frame)
            mid_area = basal.area * (1-end_fraction(aligned, bounds, .20))
        bands.append(dict(fraction=cutoff, basal_mm2=basal.area*1e6, central_basal_mm2=mid_area*1e6))
    return dict(overlap_mm2=crossing.area*1e6, shallowest=(crossing.bounds[1]-ymin)/depth,
                deepest=deepest, bands=bands)


def summary(pairs, mm, cutoff, cross_phase=False, control=None):
    panels = defaultdict(lambda: defaultdict(list))
    count = 0
    for p in pairs:
        if cross_phase and p["old_phase"] == p["new_phase"]:
            continue
        score = next(s for s in p["settings"] if s["mm"] == mm and s["cutoff"] == cutoff)
        if score["difference"] is not None:
            difference = score["difference"] if control is None else score["end_share"]-p["controls"][control]["end_share"]
            panels[p["panel"]][p["chain"]].append(difference)
            count += 1
    by_panel = {panel: mean(mean(v) for v in chains.values()) for panel,chains in panels.items()}
    return dict(mm=mm, cutoff=cutoff, control=control or "perimeter", cross_phase=cross_phase, pairs=count, panels=by_panel,
                mean_difference=mean(by_panel.values()) if by_panel else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted_dir", nargs="?", type=Path, default=DEFAULT_EXTRACTED_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    path = args.extracted_dir / "data/shp/AspebergetFigures.shp"
    dbf = path.with_suffix(".dbf")
    crossings_file = args.extracted_dir / "data/csv/SuperimpositionsAspe.csv"
    with crossings_file.open(encoding="utf-8-sig", newline="") as f:
        human_boat = [r for r in csv.DictReader(f) if (r["OverType"],r["UnderType"]) == ("Human","Ship")]
    rows = read_dbf(dbf)
    index = {r["DIGARVID"]: i for i,r in enumerate(rows, 1)}
    with dbf.open("rb") as f:
        if struct.unpack("<I", f.read(8)[4:])[0] != len(rows):
            raise ValueError("Deleted DBF records invalidate positional join")
    revisions = revision_study(rows)
    links = revisions["links"]
    revision_ids = {k for link in links for k in (link["old"],link["new"])}
    contact_ids = {k for r in human_boat for k in (r["Over"],r["Under"])}
    wanted = {index[k]:k for k in revision_ids | contact_ids}
    records = read_polygonz_shapefile(path, record_numbers=set(wanted))["records"]
    shapes = {wanted[r["record_number"]]:surface(r["rings"]) for r in records}
    if len(shapes) != len(wanted):
        raise ValueError("Missing phase geometry")
    parents = {r["new"]:r["old"] for r in links}
    pairs = []
    for r in links:
        root = r["old"]
        while root in parents:
            root = parents[root]
        pair = {k:r[k] for k in ("panel","old","new","old_phase","new_phase")}
        pair.update(measure(shapes[r["old"]][0],shapes[r["new"]][0]))
        pairs.append(dict(chain=root, **pair))
    contacts = []
    for r in human_boat:
        person, vessel = r["Over"], r["Under"]
        row = rows[index[person]-1]
        ship_row = rows[index[vessel]-1]
        if (row["Type"], ship_row["Type"]) != ("Human", "Ship") or row["RAAnr"] != ship_row["RAAnr"]:
            raise ValueError("Inconsistent contact geometry")
        contact = screen_contact(shapes[person][0], shapes[vessel][0], row["Orient"])
        rotations = {}
        for offset in (-10,10):
            trial = screen_contact(shapes[person][0], shapes[vessel][0], row["Orient"]+offset)
            rotations[str(offset)] = trial["bands"]
        contacts.append(dict(human=person, boat=vessel, panel=row["RAAnr"], depiction=row["Depiction"],
                             orientation_deg=row["Orient"], orientation_trials=rotations, **contact))
    dbf_diff = [abs(shapes[k][0].area/rows[index[k]-1]["Area"]-1) for k in revision_ids]
    primary = summary(pairs, 2, .20)
    result = dict(source="10.5281/zenodo.22644490", source_fields=list(rows[0]),
                  sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (path,dbf,crossings_file)},
                  pairs=pairs, unique_versions=len(revision_ids), repaired_rings=sum(n for _,n in shapes.values()),
                  max_relative_difference_from_tabulated_area=max(dbf_diff),
                  median_retained=median(p["fraction_retained"] for p in pairs),
                  minimum_retained=min(p["fraction_retained"] for p in pairs), primary=primary,
                  sensitivity=[summary(pairs, mm, cutoff) for mm in TOLERANCES_MM for cutoff in END_FRACTIONS],
                  distinct_phases=summary(pairs, 2, .20, True), human_boat_contacts=contacts)
    result["drawing_controls"] = {name:summary(pairs,0,.20,control=name) for name in ("widened","scaled")}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
