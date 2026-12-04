"""Test the frozen Aspeberget curve on other Bohuslän panels in the same release."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
import struct

import numpy as np
from scipy.spatial import ConvexHull
from scipy.spatial.distance import cdist

from research.levin_gap import OUTPUT as TRAINING_FILE, SHA256_METHOD, X, baselines, digest
from scripts.import_moyano_pilot import DEFAULT_EXTRACTED_DIR, read_dbf, read_polygonz_shapefile

PLAN = Path(__file__).with_name("levin_transfer_plan.json")
OUTPUT = PLAN.parent / "results/levin-transfer.json"
FLANK = np.r_[np.linspace(.05,.245,24), np.linspace(.755,.95,24)]


def load_rows(path):
    rows = read_dbf(path)
    with path.open("rb") as stream:
        records = struct.unpack("<I", stream.read(8)[4:])[0]
    if records != len(rows) or len({r["DIGARVID"] for r in rows}) != len(rows):
        raise ValueError("Deleted or duplicate records invalidate SHP/DBF join")
    return rows


def batches(path, indices):
    ordered = sorted(indices)
    for start in range(0, len(ordered), 64):
        batch = set(ordered[start:start+64])
        records = read_polygonz_shapefile(path, record_numbers=batch)["records"]
        if {r["record_number"] for r in records} != batch:
            raise ValueError("Incomplete SHP/DBF join")
        yield from records


def segments(rings):
    coordinates = [np.array(r, dtype=float)[:,:2] for r in rings]
    if any(not np.array_equal(r[0],r[-1]) for r in coordinates):
        raise ValueError("Open ring")
    return np.concatenate([r[:-1] for r in coordinates]), np.concatenate([r[1:] for r in coordinates])


def shape_hash(a,b):
    base = a.min(axis=0)
    u, v = (np.rint((p-base)*10000).astype("<i8") for p in (a,b))
    swap = (u[:,0] > v[:,0]) | ((u[:,0] == v[:,0]) & (u[:,1] > v[:,1]))
    edges = np.concatenate((np.where(swap[:,None],v,u),np.where(swap[:,None],u,v)), axis=1)
    return hashlib.sha256(edges[np.lexsort(edges.T[::-1])].tobytes()).digest()


def sections(a,b,locations):
    left = np.minimum(a[:,0], b[:,0])
    right = np.maximum(a[:,0], b[:,0])
    output = []
    for x in locations:
        mask = (left <= x) & (x < right)
        if not mask.any():
            return None
        p,q = a[mask], b[mask]
        y = p[:,1]+(x-p[:,0])*(q[:,1]-p[:,1])/(q[:,0]-p[:,0])
        output.append([y.min(), y.max()])
    return np.array(output)


def profile(a,b):
    hull = a[ConvexHull(a).vertices]
    distances = cdist(hull, hull, "sqeuclidean")
    i,j = np.unravel_index(np.argmax(distances),distances.shape)
    along = hull[j]-hull[i]
    along /= np.linalg.norm(along)
    if along[0] < 0 or (along[0] == 0 and along[1] < 0):
        along *= -1
    side = np.array([-along[1],along[0]])
    transform = np.array([along,side]).T
    a,b = (a-hull[i])@transform, (b-hull[i])@transform
    length, width = np.ptp(a, axis=0)
    if length < 2.5*width:
        return "aspect", None, None
    origin = a.min(axis=0)
    a,b = (a-origin)/length, (b-origin)/length
    flanks = sections(a,b,FLANK)
    if flanks is None:
        return "empty_flank", None, None
    rough = np.mean(np.abs(np.diff(flanks.reshape(2,24,2),n=2,axis=1)),axis=(0,1))
    if rough[0] == rough[1]:
        return "ambiguous_side", None, None
    if rough[0] < rough[1]:
        a,b = np.array([1.,0.])-a, np.array([1.,0.])-b
        side = -side
    y = sections(a,b,X)
    if y is None:
        return "empty_interior", None, None
    azimuth = math.degrees(math.atan2(side[0], side[1])) % 360.
    return None, y[:,1]-y[1,1], azimuth


def frozen(training):
    means = []
    for fold in training["folds"].values():
        residuals = []
        for row in fold["ships"]:
            y = np.array(row["y_pct"])/100
            residuals.append(y[2:-2]-baselines(y)[0])
        means.append(np.mean(residuals,axis=0))
    return np.mean(means,axis=0)


def predict(profiles, template):
    records = []
    for row, distance, y in profiles:
        chord, smooth = baselines(y)
        models = {"chord": chord, "smooth": smooth, "template": chord+template}
        rms = {k: float(100*np.sqrt(np.mean((y[2:-2]-pred)**2))) for k,pred in models.items()}
        records.append(dict(id=row["DIGARVID"], panel=row["RAAnr"], distance_km=distance, rms=rms))
    return records


def metrics(records, min_km, site_weight):
    groups = defaultdict(list)
    for row in records:
        if row["distance_km"] > min_km:
            groups[row["panel"]].append(row["rms"])
    panels = {p:{k:mean(r[k] for r in group) for k in group[0]} for p,group in sorted(groups.items())}
    weights = {p:1.0 if site_weight else len(groups[p]) for p in panels}
    if not panels:
        return dict(panels=0,ships=0)
    errors = {k:sum(panels[p][k]*w for p,w in weights.items())/sum(weights.values()) for k in next(iter(panels.values()))}
    return dict(panels=len(panels), ships=sum(map(len,groups.values())), rms=errors,
                gain={k:errors[k]-errors["template"] for k in ("chord","smooth")},
                positive_panels={k:sum(r[k]>r["template"] for r in panels.values()) for k in ("chord","smooth")},
                panel_errors=panels)


def analyse(root):
    shp = root/"data/shp"
    aspe = shp/"AspebergetFigures.shp"
    region = shp/"BohuslanShips.shp"
    training = json.loads(TRAINING_FILE.read_text(encoding="utf-8"))
    trained = frozen(training)
    source_rows = load_rows(aspe.with_suffix(".dbf"))
    source_ships = {i:r for i,r in enumerate(source_rows,1) if r["Type"]=="Ship"}
    aspe_ids = {r["DIGARVID"]:r for r in source_rows}
    identifiers = {k:{r[k].strip().casefold().replace(" ","") for r in source_rows if r[k]}
                   for k in ("RAAnr","Lamningsnr")}
    seen, centres = set(), []
    training_ids = {s["id"] for f in training["folds"].values() for s in f["ships"]}
    diagnostic_flow = Counter()
    diagnostic_residuals = defaultdict(list)
    for rec in batches(aspe,source_ships):
        x,y,xx,yy = rec["bbox_m"]
        centres.append([(x+xx)/2,(y+yy)/2])
        a,b = segments(rec["rings"])
        seen.add(shape_hash(a,b))
        source_row = source_ships[rec["record_number"]]
        if source_row["DIGARVID"] in training_ids:
            cause, heights, _ = profile(a,b)
            diagnostic_flow[cause or "included"] += 1
            if not cause:
                diagnostic_residuals[source_row["RAAnr"]].append(heights[2:-2]-baselines(heights)[0])
    centres = np.array(centres)
    rows = load_rows(region.with_suffix(".dbf"))
    sample, flow, calibration_flow = {}, Counter(), Counter()
    for i,row in enumerate(rows,1):
        match = aspe_ids.get(row["DIGARVID"])
        if match or row["Scale"]=="Aspeberget":
            flow["known_aspe"]+=1
            if match and match["Type"]=="Ship":
                calibration_flow["matched_ids"]+=1
                sample[i]=(row,match,None)
            continue
        if any(row[k] and row[k].strip().casefold().replace(" ","") in ids for k,ids in identifiers.items()):
            flow["aspe_panel"]+=1
            continue
        if not row["RAAnr"]:
            flow["missing_panel"]+=1
            continue
        if row["Notes"].strip():
            flow["notes"]+=1
            continue
        distance = float(np.linalg.norm(centres-np.array([row["X"],row["Y"]]),axis=1).min()/1000)
        if distance<=1:
            flow["aspe_buffer"]+=1
            continue
        sample[i]=(row,None,distance)
    calibration,profiles=[],[]
    for rec in batches(region,sample):
        row, match, distance = sample[rec["record_number"]]
        a,b = segments(rec["rings"])
        if not match:
            key = shape_hash(a,b)
            if key in seen:
                flow["duplicate"]+=1
                continue
            seen.add(key)
        cause, y, direction = profile(a,b)
        counter = calibration_flow if match else flow
        if cause:
            counter[cause]+=1
            continue
        counter["included"]+=1
        if match:
            angle = abs((direction-match["Orient"]+180)%360-180)
            calibration.append(dict(id=row["DIGARVID"],panel=row["RAAnr"],angle_error_deg=angle))
        else:
            profiles.append((row, distance, y))

    by_panel=defaultdict(list)
    for row in calibration:
        by_panel[row["panel"]].append(row["angle_error_deg"]<=45)
    agreement=mean(mean(g) for g in by_panel.values()) if by_panel else None
    gate = len(calibration)>=40 and len(by_panel)>=5 and agreement>=.75
    records = predict(profiles, trained)
    summary=dict(archive="10.5281/zenodo.22644490", plan=PLAN.name, region_total=len(rows), flow=dict(flow),
                 sha256_method=SHA256_METHOD,
                 sha256={p.name:digest(p) for p in (aspe,aspe.with_suffix(".dbf"),region,
                                                     region.with_suffix(".dbf"),PLAN,TRAINING_FILE)},
                 curve_pct=(100*trained).round(8).tolist(),
                 calibration=dict(flow=dict(calibration_flow),panels=len(by_panel),
                                  correct=sum(sum(v) for v in by_panel.values()),by_panel_accuracy=agreement,
                                  median_angle_error_deg=median(r["angle_error_deg"] for r in calibration),
                                  passed=bool(gate),records=calibration),
                 eligible=records)
    if len(records)>=30 and len({r["panel"] for r in records})>=10:
        summary.update(primary=metrics(records,1,True), five_km=metrics(records,5,True),
                       boat_weighted=metrics(records,1,False))
        diagnostic = dict(status="Post hoc after the regional orientation check and locked transfer scores.",
                          definition="Same flank-based edge rule on the original Aspeberget training set and external panels.",
                          train_flow=dict(diagnostic_flow),
                          train_panel_counts={p:len(rs) for p,rs in sorted(diagnostic_residuals.items())})
        if len(diagnostic_residuals)>=3 and diagnostic_flow["included"]>=5:
            template = np.mean([np.mean(v, axis=0) for v in diagnostic_residuals.values()],axis=0)
            also = predict(profiles, template)
            diagnostic.update(curve_pct=(100*template).round(8).tolist(), primary=metrics(also,1,True),
                              five_km=metrics(also,5,True), boat_weighted=metrics(also,1,False),
                              ship_template_rms={r["id"]:r["rms"]["template"] for r in also})
        summary["same_geometry_diagnostic"] = diagnostic
    if sum(flow.values())!=len(rows):
        raise ValueError("Regional sample flow does not balance")
    return summary


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted_dir",nargs="?",type=Path,default=DEFAULT_EXTRACTED_DIR)
    parser.add_argument("--output",type=Path,default=OUTPUT)
    args=parser.parse_args()
    args.output.write_text(json.dumps(analyse(args.extracted_dir),ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf-8")
