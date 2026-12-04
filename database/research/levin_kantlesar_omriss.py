"""Export the measured outlines of the twelve examples used in the contour reader."""

import argparse
import json
import math
from pathlib import Path
from statistics import median
from xml.etree import ElementTree as ET

import numpy as np
from shapely.affinity import affine_transform

from research.levin_gap import profile
from research.levin_revision_geometry import surface
from scripts.import_moyano_pilot import DEFAULT_EXTRACTED_DIR, read_dbf, read_polygonz_shapefile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research/results/levin-gap.json"
DEST = ROOT.parent / "website/public/levin/figurar/omriss"


def choose_ship(fold):
    gains = {row["id"]: row["error"]["chord"] - row["error"]["template"] for row in fold["ships"]}
    centre = median(gains.values())
    return min(gains, key=lambda key: (round(abs(gains[key] - centre), 10), key))


def outline(records, row, expected, destination):
    shape, _ = surface(records["rings"])
    np.testing.assert_allclose(100*profile(shape, row["Orient"]), expected, atol=6e-8, rtol=0)
    angle = math.radians(row["Orient"])
    c, s = math.cos(angle), math.sin(angle)
    x0, y0 = shape.centroid.coords[0]
    shape = affine_transform(shape, (c, -s, s, c, -c*x0+s*y0, -s*x0-c*y0))
    left, top, right, bottom = shape.bounds
    unit = (right-left)/1000
    def ring(coords):
        return "M"+" ".join(f"{(x-left)/unit:.2f},{(y-top)/unit:.2f}" for x,y in coords)+"Z"
    # As in the scoring program, maximum local y points towards the viewer.
    # SVG puts that edge at the bottom. Keep the scale identical on both axes.
    height = (bottom-top)/unit
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"-10 -10 1020 {height+20:.2f}",
                     role="img", attrib={"aria-labelledby": "title desc"})
    ET.SubElement(svg, "title", id="title").text = f"Registrert skipsomriss på {row['RAAnr']}"
    ET.SubElement(svg, "desc", id="desc").text = (
        f"DIGARV {row['DIGARVID']}. Ned på arket vender mot den katalogførte sjåaren. "
        "Kvitt viser det kartlagde arealet. Horisontal og vertikal målestokk er like.")
    ET.SubElement(svg,"metadata").text = f"DIGARV, doi:10.5281/zenodo.22644490, AspebergetFigures, {row['DIGARVID']}; CC BY-NC-SA 4.0."
    ET.SubElement(svg, "rect", x="-10", y="-10", width="1020", height=f"{height+20:.2f}", fill="#000")
    parts = shape.geoms if shape.geom_type == "MultiPolygon" else [shape]
    for polygon in parts:
        path = " ".join(ring(r.coords) for r in [polygon.exterior, *polygon.interiors])
        ET.SubElement(svg, "path", d=path, fill="#eee", attrib={"fill-rule": "evenodd"})
    ET.ElementTree(svg).write(destination, encoding="utf-8", xml_declaration=True)


def export(source, destination):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    selection = {}
    for fold in data["folds"].values():
        identifier = choose_ship(fold)
        selection[identifier] = next(v["y_pct"] for v in fold["ships"] if v["id"] == identifier)
    dbf = source/"data/shp/AspebergetFigures.dbf"
    rows = {i:r for i,r in enumerate(read_dbf(dbf),1) if r["DIGARVID"] in selection}
    destination.mkdir(parents=True, exist_ok=True)
    shapes = read_polygonz_shapefile(dbf.with_suffix(".shp"), record_numbers=set(rows))["records"]
    assert len(selection) == len(rows) == len(shapes) == data["n_panels"]
    for shape in shapes:
        row = rows[shape["record_number"]]
        name = row["DIGARVID"]
        outline(shape, row, selection[name], destination/(name+".svg"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path, default=DEFAULT_EXTRACTED_DIR)
    parser.add_argument("--destination",type=Path, default=DEST)
    args = parser.parse_args()
    export(args.source, args.destination)
