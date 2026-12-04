"""Draw the documented ship pairs at their relative positions on each original sheet."""

import base64
import hashlib
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"research/results/levin-registratorpar.json"
OUTPUT = ROOT.parent/"website/public/levin/figurar/registratorpar.svg"
WIDTH, HEIGHT = 518.4, 520
SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)


def element(parent, tag, **attrs):
    return ET.SubElement(parent, f"{{{SVG}}}{tag}",
                         {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def label(parent, x, y, content, size=10, colour="#fff", **attrs):
    node = element(parent, "text", x=x, y=y, font_size=size, fill=colour, **attrs)
    node.text = content


def degrees(value):
    return f"{value:+.2f}°".replace("-", "−").replace(".", ",")


def gray_crop(red, crop, width):
    # The red channel suppresses red editorial marks. Retain the scanned
    # strokes in grayscale; zero maps to light gray on the black plot.
    source = red.crop(crop).point([round(255*max(0, min(1, (242-i)/218))) for i in range(256)])
    target = min(source.width, max(1, round(width*5)))
    if target < source.width:
        source = source.resize((target, max(1, round(source.height*target/source.width))),
                               Image.Resampling.LANCZOS)
    source = source.point([round(207*(i/255)**0.65) for i in range(256)])
    source.info.clear()
    out = io.BytesIO()
    source.save(out, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def sheet(parent, data, x, y, width, height):
    path = ROOT/"helleristninger"/data["raw_path"]
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != data["sha256"]:
            raise ValueError(f"Source mismatch: {path}")
    with Image.open(path) as image:
        red = image.convert("RGB").getchannel("R")
    crops = [h["crop_xyxy"] for h in data["hulls"]]
    min_x, min_y = min(c[0] for c in crops), min(c[1] for c in crops)
    span_x, span_y = max(c[2] for c in crops)-min_x, max(c[3] for c in crops)-min_y
    scale = min(width/span_x, height/span_y)
    ox = x+(width-span_x*scale)/2-min_x*scale
    oy = y+(height-span_y*scale)/2-min_y*scale
    for hull in data["hulls"]:
        x0, y0, x1, y1 = hull["crop_xyxy"]
        w, h = (x1-x0)*scale, (y1-y0)*scale
        picture = element(parent, "image", x=ox+x0*scale, y=oy+y0*scale,
                          width=w, height=h, preserveAspectRatio="none")
        picture.set(f"{{{XLINK}}}href", gray_crop(red, (x0, y0, x1, y1), w))
        points = " ".join(f"{ox+px*scale:.3f},{oy+py*scale:.3f}" for px, py in hull["profile_xy"])
        for stroke, thickness in [("#000", 2.4), ("#fff", 1.1)]:
            element(parent, "polyline", points=points, fill="none", stroke=stroke,
                    stroke_width=thickness, stroke_linejoin="round", stroke_linecap="round")


def render():
    sites = json.loads(DATA.read_text(encoding="utf-8"))["sites"]
    root = ET.Element(f"{{{SVG}}}svg", {"width": "7.2in", "height": f"{HEIGHT/72:.6f}in",
                       "viewBox": f"0 0 {WIDTH} {HEIGHT}", "role": "img",
                       "aria-labelledby": "title description"})
    element(root, "title", id="title").text = "Vinkelen mellom to kjølar"
    element(root, "desc", id="description").text = (
        "Åtte utsnitt frå fire kalkeringar. På Tossene snur vinkelen mellom dei to kjølane "
        "frå negativ til positiv. På Tanum ligg vinklane nær kvarandre.")
    element(root, "rect", width=WIDTH, height=HEIGHT, fill="#000")
    g = element(root, "g", font_family="Arial, Helvetica, sans-serif")
    label(g, 16, 27, "Vinkelen mellom to kjølar", 19, font_weight="bold")
    element(g, "rect", x=17, y=40, width=12, height=7, fill="#cfcfcf")
    label(g, 35, 47, "Kalkering", 9, "#ddd")
    element(g, "path", d="M100 44h17", stroke="white", stroke_width=1.2)
    label(g, 123, 47, "Målt del av kjølkanten", 9, "#ddd")
    panels = [(76, 134, 84, "Øvre høgre kjøl målt mot nedre venstre."),
              (252, 311, 161, "Nedste kjøl målt mot øvste venstre.")]
    for site, (top, art_y, art_height, description) in zip(sites, panels):
        element(g, "path", d=f"M16 {top-14}H502", stroke="#565656", stroke_width=0.7)
        label(g, 16, top+4, site["panel"], 14, font_weight="bold")
        label(g, 502, top+3, "Endring " + degrees(site["change_deg"]), 11,
              text_anchor="end", font_weight="bold")
        label(g, 16, top+20, description, 9, "#ccc")
        for i, data in enumerate(site["sheets"]):
            left = 16+i*250
            medium = "papir" if "(Paper)" in data["catalogue_title"] else "plast"
            label(g, left, top+44, f"{data['year']} · {medium}", 10)
            label(g, left+236, top+44, degrees(data["signed_angle_deg"]), 11,
                  text_anchor="end", font_weight="bold")
            sheet(g, data, left, art_y, 236, art_height)
    element(g, "path", d="M16 484H502", stroke="#565656", stroke_width=0.7)
    label(g, 16, 498, "Positiv vinkel går med klokka. Utsnitta står på sine opphavlege plassar på kvart ark.", 9, "#ccc")
    label(g, 16, 512, "Kvart ark har eigen målestokk. Breidd og høgd er skalerte likt.", 9, "#ccc")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    OUTPUT.write_bytes(render())
