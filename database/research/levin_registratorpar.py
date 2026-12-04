"""Replay the exploratory two-sheet keel comparisons from local SHFA source scans."""

import hashlib
import json
import math
from itertools import product
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "helleristninger"
OUTPUT = ROOT / "research/results/levin-registratorpar.json"
PRIMARY = (160, 1, 0.25)
SETTINGS = list(product((96, 160, 208), (0, 1, 2), (0.20, 0.25, 0.30)))

# Each ship has a crop and two coarse landmarks that set the direction for
# sampling the underside of the hull. Coordinates belong to the stated preview.
SHEETS = {
    "133007": ("shfa_bw_wave3", 1000, 1969, [
        ((107, 117, 399, 300), (138, 174), (392, 180)),
        ((552, 1, 902, 174), (569, 102), (886, 9)),
    ]),
    "127508": ("nordic_archives", 1000, 2002, [
        ((48, 386, 337, 567), (76, 448), (331, 441)),
        ((568, 271, 943, 388), (605, 279), (935, 287)),
    ]),
    "114447": ("shfa_bw_wave3", 696, 1971, [
        ((32, 143, 189, 239), (55, 153), (181, 212)),
        ((324, 522, 577, 672), (335, 635), (562, 607)),
    ]),
    "130234": ("shfa_bw_wave3", 631, 2016, [
        ((38, 246, 152, 302), (54, 255), (144, 280)),
        ((285, 458, 460, 567), (297, 548), (449, 504)),
    ]),
}
SITES = [
    ("Tossene 114:1", "133007", "127508",
     ["Lower left ship with ring at left stem, figure above and three dots below or right.",
      "Upper right ship with free curved line beneath and multiple bent motifs upon the deck."]),
    ("Tanum 450:1", "114447", "130234",
     ["Upper left ship with branched left stem, crew row and one prominent hooked stroke.",
      "Bottom ship carrying three large round-bodied figures and cross marks at the ends."]),
]


def source_records():
    records = {}
    for folder in sorted({s[0] for s in SHEETS.values()}):
        with (SOURCE/"sources"/folder/"manifest.jsonl").open(encoding="utf-8") as f:
            for line in f:
                record = json.loads(line)
                key = record.get("source_id", "").removeprefix("shfa_")
                if key in SHEETS and SHEETS[key][0] == folder:
                    records[key] = record
    return records


def hull_measurements(red, crop, anchors):
    x0, y0, x1, y1 = crop
    cut = red[y0:y1, x0:x1]
    direction = np.subtract(anchors[1], anchors[0], dtype=float)
    direction /= np.linalg.norm(direction)
    down = np.array([-direction[1], direction[0]])
    angles = {}
    line = None
    for threshold, closing in product((96, 160, 208), (0, 1, 2)):
        mask = cut < threshold
        if closing:
            mask = ndimage.binary_closing(mask, iterations=closing)
        labels, _ = ndimage.label(mask, np.ones((3, 3)))
        largest = 1 + np.argmax(np.bincount(labels.ravel())[1:])
        rows, cols = np.nonzero(labels == largest)
        xy = np.column_stack((cols + x0, rows + y0))
        along, across = xy @ direction, xy @ down
        edges = np.linspace(along.min(), along.max(), 201)
        bins = np.clip(np.searchsorted(edges, along, side="right") - 1, 0, 199)
        bottom = np.full(200, -np.inf)
        np.maximum.at(bottom, bins, across)
        centres = (edges[:-1]+edges[1:])/2
        fractions = (np.arange(200) + 0.5)/200
        for trim in (0.20, 0.25, 0.30):
            use = (fractions >= trim) & (fractions <= 1-trim)
            if not np.isfinite(bottom[use]).all():
                raise ValueError("Missing hull section")
            slope = np.polyfit(centres[use], bottom[use], 1)[0]
            key = (threshold, closing, trim)
            tangent = direction + slope * down
            angles[key] = math.degrees(math.atan2(tangent[1], tangent[0]))
            if key == PRIMARY:
                pick = np.flatnonzero(use)
                # Thirteen observed points for drawing the measured part of the hull.
                pick = pick[np.linspace(0, len(pick)-1, 13).round().astype(int)]
                curve = centres[pick, None]*direction + bottom[pick, None]*down
                line = curve.round(2).tolist()
    return angles, line


def axial(value):
    return (value + 90) % 180 - 90


def sheet(record, spec):
    _, preview_width, year, ships = spec
    path = SOURCE / record["raw_path"]
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != record["sha256"]:
            raise ValueError(f"Changed scan: {path}")
    with Image.open(path) as im:
        red = np.asarray(im.convert("RGB").getchannel("R"))
    scale = red.shape[1]/preview_width
    entries, angles = [], []
    for crop, left, right in ships:
        rect = [round(k*scale) for k in crop]
        anchors = [[round(k*scale) for k in pt] for pt in (left, right)]
        readings, profile = hull_measurements(red, rect, anchors)
        angles.append(readings)
        entries.append(dict(crop_xyxy=rect, landmarks_xy=anchors, profile_xy=profile,
                            keel_angle_deg=round(readings[PRIMARY], 4)))
    delta = {k: axial(angles[1][k]-angles[0][k]) for k in SETTINGS}
    return dict(source_id=record["source_id"], site=record["site"], year=year,
                catalogue_title=record["title"], catalogued_recorder=record["creator"],
                raw_path=record["raw_path"], source_url=record["source_url"],
                sha256=record["sha256"], size_xy=list(red.shape[::-1]), hulls=entries,
                signed_angle_deg=round(delta[PRIMARY], 4),
                absolute_angle_deg=round(abs(delta[PRIMARY]), 4)), delta


def analyse():
    records = source_records()
    result = []
    for panel, older, newer, features in SITES:
        a, d0 = sheet(records[older], SHEETS[older])
        b, d1 = sheet(records[newer], SHEETS[newer])
        contrast = [axial(d1[k]-d0[k]) for k in SETTINGS]
        result.append(dict(panel=panel, matched_by=features, sheets=[a, b],
                           change_deg=round(axial(d1[PRIMARY]-d0[PRIMARY]), 4),
                           sensitivity_range_deg=[round(min(contrast), 4), round(max(contrast), 4)],
                           same_sign_all_settings=all(d0[k]*d1[k]>0 for k in SETTINGS),
                           opposite_sign_all_settings=all(d0[k]*d1[k]<0 for k in SETTINGS)))
    result[0]["sheet_note"] = "A pale dashed vertical line separates the ships on the 1969 sheet. Their relative placement on the sheet may include layout decisions."
    return dict(status="exploratory", sites=result,
                units="Angle of the second keel relative to the first, degrees clockwise in image coordinates, reduced to [-90,90).",
                measurement="Each crop: largest connected ink component in the red channel. Project ink onto the coarse landmark direction, partition its length into 200 equal bins, take the lowermost pixel in each, fit a line to central bins. The graphic samples 13 points of that profile in native pixel coordinates (x right, y down).",
                primary=dict(red_less_than=160, closing_iterations=1, trimmed_each_end=0.25),
                sensitivity="All 27 matched combinations of red thresholds 96/160/208, binary closing iterations 0/1/2, and symmetric trims 0.20/0.25/0.30. Ranges are sensitivity bounds, not confidence intervals.",
                sampling="Two visually identifiable panels selected after inspecting archive thumbnails. One reader matched and cropped all records; not blinded or preregistered.",
                limits="Named recorders differ. Whether they consulted earlier records is unknown. Support, recording date, tracing decisions, and sheet composition vary together. No estimate of between-recorder population variance or change on the rock. Signed changes require consistent handedness; distinctive asymmetric motifs verify sheet handedness in these comparisons.")


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(analyse(), ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
