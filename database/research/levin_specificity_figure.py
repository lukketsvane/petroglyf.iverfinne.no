"""Render the matched Aspeberget contour comparison from its recorded errors."""

import json
import math
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research/results/levin-specificity.json"
OUTPUT = ROOT.parent / "website/public/levin/figurar/kontrollmotiv.svg"
SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)


def tag(parent, name, **attrs):
    return ET.SubElement(parent, f"{{{SVG}}}{name}",
                         {k.replace("_", "-"):str(v) for k,v in attrs.items()})


def label(g, x, y, s, size=13, colour="#fff", **attrs):
    tag(g, "text", x=x, y=y, fill=colour, font_size=size, **attrs).text = s


def fmt(v):
    return f"{v:.2f}".replace(".", ",")


def render(r):
    if r["status"] != "scored":
        raise ValueError("No scored comparison")
    err = r["panel_weighted_error_pct"]
    gains = [(site, fold["gain"]) for site,fold in r["folds"].items() if fold["supported"]]
    pairs = [pair for panel in r["training_pairs"].values() for pair in panel]
    kinds = Counter(x["kind"] for x in pairs)
    w, h = 518.4, 370
    root = ET.Element(f"{{{SVG}}}svg", {"width":"7.2in", "height":f"{h/72:.6f}in",
                      "viewBox":f"0 0 {w} {h}", "role":"img", "aria-labelledby":"title desc"})
    tag(root, "title", id="title").text = "Kva spår den skjulte skipskanten?"
    tag(root, "desc", id="desc").text = (
        f"Skipsmalen gav {fmt(err['ship'])} prosent feil, ei rett line {fmt(err['chord'])} "
        f"og andre motiv {fmt(err['nonship'])}. Skipsmalen slo dei andre motiva på "
        f"{r['positive_panels']} av {len(gains)} felt.")
    tag(root, "rect", width=w, height=h, fill="#000")
    g = tag(root, "g", font_family="Arial, Helvetica, sans-serif")
    label(g, 16, 29, "Kva spår den skjulte skipskanten?", 20, font_weight="bold")
    label(g, 16, 51, f"{r['supported_ships']} skip på {len(gains)} felt. Kvart felt tel likt.", 13, "#ccc")
    label(g, 16, 81, "Feil i prosent av skipsbreidda", 14, font_weight="bold")

    left, right = 185, 496
    hi = max(1, math.ceil(max(err.values())))
    def bar_x(value):
        return left + (right-left)*value/hi
    for value in range(hi+1):
        x = bar_x(value)
        tag(g, "path", d=f"M{x:.2f} 94v90", stroke="#393939", stroke_width=0.6)
        label(g, x, 201, str(value), 11, "#ccc", text_anchor="middle")
    for i, (key, title) in enumerate([("ship", "Boge frå andre skip"), ("chord", "Rett line"),
                                      ("nonship", "Boge frå andre motiv")]):
        y = 110 + i*31
        label(g, 16, y+4, title, 13)
        label(g, left-10, y+4, fmt(err[key]), 13, text_anchor="end", font_weight="bold")
        tag(g, "rect", x=left, y=y-4, width=bar_x(err[key])-left, height=8,
            fill="#fff" if key == "ship" else "#a8a8a8")
    tag(g, "path", d="M16 218H502", stroke="#555", stroke_width=0.75)
    label(g, 16, 244, "Gevinst for skipsbogen på kvart felt", 15, font_weight="bold")
    label(g, 16, 264, "Feilen for andre motiv minus feilen for skip, i prosentpoeng.", 12, "#ccc")

    low, high = min(0, math.floor(min(v for _,v in gains))), max(1, math.ceil(max(v for _,v in gains)))
    def dot_x(v):
        return 23+(491-23)*(v-low)/(high-low)
    tag(g, "path", d="M23 300H491", stroke="#777")
    for value in range(low, high+1):
        x = dot_x(value)
        tag(g, "path", d=f"M{x:.2f} 300v4", stroke="#999")
        label(g, x, 319, str(value), 11, "#ccc", text_anchor="middle")
    # Nearby gains stack vertically; x always represents the recorded gain.
    placed = []
    for site, value in sorted(gains, key=lambda pair:pair[1]):
        x, y = dot_x(value), 289
        while any(math.hypot(x-u, y-v)<9.5 for u,v in placed):
            y -= 9
        dot = tag(g, "circle", cx=f"{x:.3f}", cy=y, r=4, fill="#fff")
        tag(dot, "title").text = f"{site}: {fmt(value)}"
        placed.append((x,y))
    label(g, 16, 347, f"{kinds['Animal']} av {len(pairs)} kontrollfigurar var dyr.", 12, "#ccc")
    label(g, 16, 364, f"Mot rett line var gevinsten for skipsbogen {fmt(err['chord']-err['ship'])} prosentpoeng.", 12, "#ccc")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    OUTPUT.write_bytes(render(json.loads(DATA.read_text(encoding="utf-8"))))
