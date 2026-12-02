"""Run from the repository root: python -m research.levin_panel_memory [extracted_dir]."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from math import dist, isfinite
from pathlib import Path
from statistics import mean, median

import numpy as np

from scripts.import_moyano_pilot import DEFAULT_EXTRACTED_DIR, read_dbf

SEED = 20261202
RUNS = 9999
OUTPUT = Path(__file__).parent / "results" / "levin-panel-memory.json"


def interval(values):
    return [float(x) for x in np.quantile(values, [.025, .975])]


def overlaps(rows, match_phase=False):
    """Permute upper-motif labels, keeping each upper object's entire set of edges together."""
    objects = defaultdict(list)
    seen = set()
    for row in rows:
        panel = row["Panel"].replace(" ", "")
        edge = (panel, row["Over"], row["Under"])
        if edge in seen or edge[1] == edge[2]:
            raise ValueError(f"Duplicate or self-edge: {edge}")
        seen.add(edge)
        objects[(panel, row["Over"])].append(row)
    blocks = defaultdict(list)
    for (panel, _), edges in objects.items():
        labels = {(r["OverType"], r["OverPhase"]) for r in edges}
        if len(labels) != 1:
            raise ValueError("Inconsistent upper-object coding")
        motif, phase = labels.pop()
        key = (panel, len(edges), phase if match_phase else None)
        blocks[key].append((int(motif == "Human"), sum(r["UnderType"] == "Ship" for r in edges)))
    rng = np.random.default_rng(SEED)
    simulated = np.zeros(RUNS, dtype=int)
    observed = 0
    expected = 0.0
    for values in blocks.values():
        human, ships = np.array(values).T
        observed += int(human @ ships)
        expected += float(human.mean() * ships.sum())
        # A random subset of exactly this many upper objects receives the human label.
        n = int(human.sum())
        if n == len(ships):
            simulated += ships.sum()
        elif n:
            choices = rng.random((RUNS, len(ships))).argsort(axis=1)[:, :n]
            simulated += ships[choices].sum(axis=1)
    counts = np.bincount(simulated)
    return dict(observed=observed, expected=expected, null_interval=interval(simulated),
                histogram={str(k): int(n) for k, n in enumerate(counts) if n},
                p_upper=(1 + int((simulated >= observed).sum())) / (RUNS + 1))


def overlap_study(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    human = [r for r in rows if r["OverType"] == "Human"]
    pairs = [r for r in human if r["UnderType"] == "Ship"]
    return dict(records=len(rows), panels=len({r["Panel"].replace(" ", "") for r in rows}),
                upper_human=len(human), human_ship_panels=len({r["Panel"] for r in pairs}),
                human_ship_objects=len({r["Over"] for r in pairs}),
                ship_over_human=sum(r["OverType"] == "Ship" and r["UnderType"] == "Human" for r in rows),
                panel_degree=overlaps(rows), panel_degree_phase=overlaps(rows, True))


def revision_study(rows):
    by_id = {r["DIGARVID"]: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate figure in revision table")
    newer = [r for r in rows if r["Type"] == "Ship" and r["Update"] == "Yes"]
    links = []
    for r in newer:
        old = by_id[r["Updating"]]
        if old["Type"] != "Ship" or old["RAAnr"] != r["RAAnr"] or int(old["Phase"]) > int(r["Phase"]):
            raise ValueError("Inconsistent boat revision")
        links.append(dict(panel=r["RAAnr"], old=old["DIGARVID"], new=r["DIGARVID"],
                          old_phase=int(old["Phase"]), new_phase=int(r["Phase"]),
                          old_area=old["Area"], new_area=r["Area"],
                          area_gain=r["Area"]/old["Area"]-1,
                          same_orientation=r["Orient"] == old["Orient"]))
    previous = {r["DIGARVID"]: r["Updating"] for r in newer}
    chains = []
    for end in sorted(set(previous) - set(previous.values())):
        chain = [end]
        while chain[-1] in previous:
            parent = previous[chain[-1]]
            if parent in chain:
                raise ValueError("Cyclic revision chain")
            chain.append(parent)
        chains.append(chain[::-1])
    if {x for c in chains for x in c} != set(previous) | set(previous.values()):
        raise ValueError("Unresolved revision chain")
    # This is the longest linked sequence, selected by length before inspecting its areas.
    longest = sorted(chains, key=lambda c: (-len(c), c))[0]
    stages = [dict(id=k, phase=by_id[k]["Phase"], area=by_id[k]["Area"],
                   older_bce=by_id[k]["LowerDate"], younger_bce=by_id[k]["UpperDate"]) for k in longest]
    return dict(ship_records=sum(r["Type"] == "Ship" for r in rows), links=links, chains=len(chains),
                panels=len({r["panel"] for r in links}), larger=sum(r["area_gain"]>0 for r in links),
                later_phase=sum(r["new_phase"]>r["old_phase"] for r in links),
                median_area_gain=median(r["area_gain"] for r in links),
                longest=dict(panel=by_id[longest[0]]["RAAnr"], stages=stages))


def ships_from(rows):
    ships = []
    for row in rows:
        phase = row["Phase"]
        if phase not in {f"Phase {i}" for i in range(1, 6)} or row["Crew"] not in {"Crewed", "Uncrewed"}:
            raise ValueError("Unrecognised ship phase or crew")
        if not all(row[k] for k in ("DIGARVID", "Lamningsnr", "Socken", "Hull")):
            raise ValueError("Missing ship metadata")
        xy = (float(row["X"]), float(row["Y"]))
        if not all(isfinite(v) for v in xy):
            raise ValueError("Missing projected coordinates")
        ships.append(dict(id=row["DIGARVID"], panel=row["Lamningsnr"], parish=row["Socken"], xy=xy,
                          phase=int(phase[-1]), hull=row["Hull"], y=int(row["Crew"] == "Crewed")))
    if len({s["id"] for s in ships}) != len(ships):
        raise ValueError("Duplicate ship")
    return ships


def regional_rates(training):
    counts = defaultdict(list)
    for s in training:
        counts[(s["phase"], s["hull"])].append(s["y"])
        counts[(s["phase"], None)].append(s["y"])

    def probability(s):
        ys = counts[(s["phase"], s["hull"])] or counts[(s["phase"], None)]
        return (1 + sum(ys)) / (2 + len(ys))

    return probability


def by_panel(ships):
    panels = defaultdict(list)
    for s in ships:
        panels[s["panel"]].append(s)
    return panels


def predict(ships, holdout="panel", shrink=4):
    panels = by_panel(ships)
    scores = []
    for panel, local in sorted(panels.items()):
        if len({s["phase"] for s in local}) == 1:
            continue
        withheld = {s[holdout] for s in local}
        training = [s for s in ships if s[holdout] not in withheld]
        base = regional_rates(training)
        reference, memory = [], []
        for s in local:
            past = [p for p in local if p["phase"] < s["phase"]]
            if not past:
                continue
            prior = base(s)
            adjustment = sum(p["y"] - base(p) for p in past) / (len(past) + shrink)
            forecast = min(1, max(0, prior + adjustment))
            reference.append((prior - s["y"]) ** 2)
            memory.append((forecast - s["y"]) ** 2)
        scores.append(dict(panel=panel, n=len(reference), reference=mean(reference),
                           memory=mean(memory), gain=mean(reference)-mean(memory)))
    return scores


def horizons(ships):
    panels = by_panel(ships)
    centres = {p: tuple(map(mean, zip(*(s["xy"] for s in rows)))) for p, rows in panels.items()}
    cells = [(place, lag) for place in ("same", "near") for lag in (1, 2)]
    gains = {cell: [] for cell in cells}
    targets = 0
    for panel, local in sorted(panels.items()):
        near = [p for p in panels if p != panel and dist(centres[p], centres[panel]) <= 2000]
        if not near:
            continue
        excluded = set(near) | {panel}
        base = regional_rates([s for s in ships if s["panel"] not in excluded])
        past = defaultdict(list)
        for p in [panel, *near]:
            by_phase = defaultdict(list)
            for s in panels[p]:
                by_phase[s["phase"]].append(s["y"] - base(s))
            for phase, residuals in by_phase.items():
                past[("same" if p == panel else "near", phase)].append(mean(residuals))
        errors = defaultdict(list)
        for s in local:
            contexts = [past[(place, s["phase"]-lag)] for place, lag in cells]
            if not all(contexts):
                continue
            targets += 1
            prior = base(s)
            reference = (prior - s["y"])**2
            for cell, residuals in zip(cells, contexts):
                forecast = min(1, max(0, prior + .5 * mean(residuals)))
                errors[cell].append(reference - (forecast - s["y"])**2)
        if errors:
            for cell in cells:
                gains[cell].append(mean(errors[cell]))
    n = len(gains[cells[0]])
    if not n:
        raise ValueError("No common-support panels")
    # Resample the same panels in every cell so that paired contrasts are meaningful.
    indices = np.random.default_rng(SEED).integers(n, size=(RUNS, n))
    grid = []
    for (place, lag), values in gains.items():
        grid.append(dict(place=place, lag=lag, gain=mean(values),
                         interval=interval(np.asarray(values)[indices].mean(axis=1))))
    return dict(radius_m=2000, adjustment=.5, ships=targets, panels=n, cells=grid)


def forecast_study(path):
    ships = ships_from(read_dbf(path))
    primary = predict(ships)
    gains = np.asarray([s["gain"] for s in primary])
    rng = np.random.default_rng(SEED)
    indices = rng.integers(len(gains), size=(RUNS, len(gains)))
    boot = gains[indices].mean(axis=1)
    sizes = np.asarray([s["n"] for s in primary])
    boat_boot = (gains[indices] * sizes[indices]).sum(axis=1) / sizes[indices].sum(axis=1)
    alternatives = []
    for holdout, shrink in [("panel", 1), ("panel", 8), ("panel", 16), ("parish", 4)]:
        scores = predict(ships, holdout, shrink)
        alternatives.append(dict(holdout=holdout, shrink=shrink, gain=mean(s["gain"] for s in scores)))
    return dict(ships=len(ships), panels=len({s["panel"] for s in ships}),
                observations=sum(s["n"] for s in primary), tested_panels=len(primary),
                reference=mean(s["reference"] for s in primary), memory=mean(s["memory"] for s in primary),
                gain=float(gains.mean()), panel_interval=interval(boot), boat_gain=float(np.average(gains, weights=sizes)),
                boat_interval=interval(boat_boot), horizons=horizons(ships),
                improved_panels=int((gains > 0).sum()), sensitivity=alternatives, panel_scores=primary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted_dir", nargs="?", type=Path, default=DEFAULT_EXTRACTED_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    data = args.extracted_dir / "data"
    pairs = data / "csv/SuperimpositionsAspe.csv"
    ships = data / "shp/BohuslanShips.dbf"
    figures = data / "shp/AspebergetFigures.dbf"
    result = dict(source="10.5281/zenodo.22644490", seed=SEED, draws=RUNS,
                  sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ships, pairs, figures)},
                  crew_forecast=forecast_study(ships), overlaps=overlap_study(pairs),
                  revisions=revision_study(read_dbf(figures)))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
