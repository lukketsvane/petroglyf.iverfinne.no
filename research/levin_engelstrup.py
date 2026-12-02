"""Replay the exploratory two-sheet reading of the upper ship at Engelstrup."""

import argparse
import hashlib
import json
import math
import statistics
from bisect import bisect_left
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "graphic": ("135079", "ad718ea689cd90143164027e1ddcc6a1a5d036cfeea20dedaeb042beb8011295", [1712, 1368], [989, 790]),
    "rubbing": ("134602", "ddd29a5355b8a8c5439b25a1cfe7146772086c4c6d9002676327e3fa96803d61", [1075, 819], [1000, 762]),
}
# Pixel centres read on separate full-sheet previews, origin upper left.
# The fourth landmark is a check. No ship point enters the transformation.
LANDMARKS = [
    ("hovudet over venstre del av båten", [372, 115], [532, 148]),
    ("den store skåla over båten", [564, 109], [666, 159]),
    ("ringen under båten", [408, 534], [530, 428]),
    ("hovudet til venstre for ringen", [319, 452], [473, 367]),
]
GRAPHIC = [[250, 433], [280, 427], [312, 414], [345, 406], [392, 405],
           [440, 404], [495, 403], [545, 400], [595, 397], [645, 397],
           [695, 394], [747, 392], [778, 390], [807, 382], [831, 366],
           [858, 341], [882, 315], [902, 292]]
RUBBING = [[455, 345], [480, 335], [505, 336], [530, 336], [555, 341],
           [580, 343], [605, 346], [630, 350], [655, 351], [680, 355],
           [705, 357], [730, 359], [755, 361], [780, 359], [805, 348],
           [830, 340]]


def fit(rows):
    reference = [complex(*row[1]) for row in rows]
    moving = [complex(*row[2]) for row in rows]
    pc, qc = sum(reference) / len(rows), sum(moving) / len(rows)
    scale_rotation = sum((p-pc) * (q-qc).conjugate() for p, q in zip(reference, moving)) / sum(abs(q-qc)**2 for q in moving)
    return scale_rotation, pc - scale_rotation * qc


def project(point, transform):
    z = transform[0] * complex(*point) + transform[1]
    return [z.real, z.imag]


def height(line, x):
    xs = [point[0] for point in line]
    if xs != sorted(set(xs)) or not xs[0] <= x <= xs[-1]:
        raise ValueError("Section outside a monotone, observed hull")
    i = max(1, bisect_left(xs, x))
    (x0, y0), (x1, y1) = line[i-1:i+1]
    return y0 + (x-x0) * (y1-y0) / (x1-x0)


def compare_midsections(reference, registered):
    """Score two predictions of the reference on the same 101 image columns."""
    width = reference[-1][0] - reference[0][0]
    xs = [reference[0][0] + width * (0.25 + 0.005*step) for step in range(101)]
    # Both ends come from the rubbing. No height on the graphic defines the chord.
    chord = [[x, height(registered, x)] for x in (xs[0], xs[-1])]
    observed = [height(reference, x) for x in xs]

    def rms_pct(prediction):
        squared = [(height(prediction, x) - y)**2 for x, y in zip(xs, observed)]
        return 100 * math.sqrt(statistics.mean(squared)) / width

    trace_rms, chord_rms = rms_pct(registered), rms_pct(chord)
    return dict(trace_rms_pct=trace_rms, chord_rms_pct=chord_rms,
                gain_pp=chord_rms-trace_rms, chord_endpoints=chord)


def analyse():
    sources = {}
    for medium, (identifier, expected, full, preview) in SOURCES.items():
        path = Path("helleristninger/sources/nordic_archives/raw") / f"shfa_{identifier}.jpg"
        with (ROOT/path).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                raise ValueError(f"Source file changed: {path}")
        sources[medium] = dict(id="shfa_"+identifier, url="https://shfa.dh.gu.se/image/"+identifier,
                               sha256=expected, path=path.as_posix(), original_px=full, preview_px=preview)
    comparisons = []
    for omitted in range(len(LANDMARKS)):
        transform = fit([row for j, row in enumerate(LANDMARKS) if j != omitted])
        aligned = [project(p, transform) for p in RUBBING]
        comparison = compare_midsections(GRAPHIC, aligned)
        comparisons.append(dict(omitted_landmark=omitted, **comparison))
    primary = comparisons[3]
    transform = fit(LANDMARKS[:3])
    aligned = [project(p, transform) for p in RUBBING]
    width = GRAPHIC[-1][0] - GRAPHIC[0][0]
    held_out = LANDMARKS[3]
    check = math.dist(held_out[1], project(held_out[2], transform))
    return dict(site="Engelstrup", year=2002, listed_recorders=1, readers=1,
                acquisition_independence="unknown", status="exploratory",
                sources=sources, landmarks=LANDMARKS, fit_landmarks=[0, 1, 2], check_landmark=3,
                graphic=GRAPHIC, rubbing=RUBBING, aligned=[[round(x, 3), round(y, 3)] for x, y in aligned],
                fit=dict(scale=abs(transform[0]), angle_deg=math.degrees(math.atan2(transform[0].imag, transform[0].real)),
                         offset=[transform[1].real, transform[1].imag]),
                span_px=width, measured_fraction=[0.25, 0.75], sections=101,
                hull_rms_pct=primary["trace_rms_pct"], check_landmark_error_pct=100*check/width,
                rms_pct_by_omitted_landmark=[c["trace_rms_pct"] for c in comparisons],
                chord_control=dict(target="graphic", predictor="registered rubbing",
                                   status="post_hoc", primary_omitted_landmark=3,
                                   gain_definition="chord RMS minus trace RMS, percentage points of full horizontal graphic span",
                                   fits=comparisons))


def render_overlay(data, destination):
    """Review the aligned source pixels with the measured lines switched off."""
    from PIL import Image, ImageChops, ImageOps

    def preview(medium):
        source = data["sources"][medium]
        with Image.open(ROOT/source["path"]) as original:
            return original.convert("L").resize(source["preview_px"], Image.Resampling.LANCZOS)

    graphic = preview("graphic")
    rubbing = preview("rubbing")
    rotation, offset = fit(LANDMARKS[:3])
    inverse = 1 / rotation
    shift = -offset * inverse
    aligned = rubbing.transform(graphic.size, Image.Transform.AFFINE,
                                (inverse.real, -inverse.imag, shift.real,
                                 inverse.imag, inverse.real, shift.imag),
                                Image.Resampling.BICUBIC, fillcolor=255)
    # Dark graphic ink appears in red over the grayscale relief of the rubbing.
    red = ImageOps.invert(graphic).point(lambda value: round(0.8 * value))
    result = Image.merge("RGB", (ImageChops.lighter(aligned, red),
                                 ImageChops.subtract(aligned, red),
                                 ImageChops.subtract(aligned, red)))
    result.save(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overlay", type=Path, help="also write the registered source images to a PNG")
    args = parser.parse_args()
    result = analyse()
    if args.overlay:
        render_overlay(result, args.overlay)
    print(json.dumps(result, ensure_ascii=True, indent=2))
