import copy
from contextlib import closing
import hashlib
import json
import os
import re
import sqlite3
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

import project_coordination as coordination

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data/figma-review/app-handoff"
OUT = ROOT.parent / "website/public/reconstruction-data"
NS = "http://www.w3.org/2000/svg"
FIGMA = "https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no"
ET.register_namespace("", NS)
TAGS = {"svg", "g", "path", "rect", "defs", "clipPath"}
ATTRS = {"id", "d", "fill", "fill-rule", "clip-rule", "clip-path", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "transform", "width", "height", "viewBox", "x", "y", "opacity", "fill-opacity", "stroke-opacity"}

def tag(n):
    return n.tag.rsplit("}", 1)[-1]

def q(name):
    return "{" + NS + "}" + name

def validate(n):
    for child in n.iter():
        assert child.tag.startswith("{" + NS + "}") and tag(child) in TAGS, child.tag
        assert set(child.attrib) <= ATTRS, child.attrib.keys()
        for key, value in child.attrib.items():
            if "url(" in value:
                assert key == "clip-path" and re.fullmatch(r"url\(#[\w.-]+\)", value)
            assert not re.search(r"javascript:|data:|https?://", value, re.I)

def write_json(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))

def serial(n):
    return ET.tostring(n, encoding="unicode")

def native_svg(f):
    key = f["id"].replace(":", "-")
    w, h = int(f["w"]), int(f["h"])
    if key == "5-2":
        data = json.loads((WORK / "5-2-vectors.json").read_text(encoding="utf-8-sig"))
        assert (data["width"], data["height"]) == (w, h)
        assert len(data["children"]) == f["count"]
        group = ET.Element(q("g"), id=f["name"])
        for item in data["children"]:
            assert item["visible"] and item["opacity"] == 1
            a, b = item["transform"]
            fill = "#" + "".join(f"{round(item['fill'][c]*255):02x}" for c in "rgb")
            node = ET.SubElement(group, q("g"), id=item["name"], transform=f"matrix({a[0]} {b[0]} {a[1]} {b[1]} {a[2]} {b[2]})")
            for p in item["paths"]:
                ET.SubElement(node, q("path"), d=p["data"], fill=fill, **{"fill-rule": "evenodd" if p["windingRule"] == "EVENODD" else "nonzero"})
        defs = []
        method = "Figma vectorPaths and native relative transforms; small fragments retained"
    else:
        path = WORK / (key + ("-native.svg" if key == "14-12" else ".svg"))
        root = ET.parse(path).getroot()
        assert root.attrib["viewBox"].split() == ["0", "0", str(w), str(h)], (key, root.attrib)
        matches = [n for n in root.iter(q("g")) if n.get("id") == f["name"]]
        assert len(matches) == 1, (key, len(matches))
        group = copy.deepcopy(matches[0])
        for n in list(group):
            if tag(n) == "rect" and n.get("width") == str(w) and n.get("height") == str(h) and n.get("fill") == "white":
                group.remove(n)
        defs = [copy.deepcopy(n) for n in root.findall(q("defs"))]
        assert len(list(group.iter(q("path")))) == f["count"], (key, f["count"])
        method = "Figma SVG export; native candidate group isolated"
    validate(group)
    for n in defs:
        validate(n)
    assert group.get("transform") is None, (key, group.attrib)
    elements = []
    for i, node in enumerate(group):
        assert tag(node) in ("g", "path"), (key, tag(node))
        assert node.get("id"), (key, i)
        elements.append({"id": node.get("id"), "svg": serial(node)})
    assert len(elements) == len({e["id"] for e in elements})
    assert elements, key
    return group, defs, elements, method

def committed_public():
    manifest = json.loads(subprocess.check_output(
        ["git", "-C", str(ROOT), "show", "HEAD:website/public/reconstruction-data/index.json"],
        encoding="utf8",
    ))
    return {(s["source_id"], v["id"]): (s["source_sha256"], v["svg_sha256"])
            for s in manifest["sources"] for v in s["variants"] if v["public"]}


def reviewed_native(f, source_sha256):
    review = f.get("publication_review")
    if not isinstance(review, dict) or review.get("source_sha256") != source_sha256:
        return False
    evidence = review.get("evidence")
    if not evidence or not isinstance(evidence, str):
        return False
    proof = (ROOT / evidence).resolve()
    if not proof.is_relative_to(ROOT) or not proof.is_file():
        return False
    key = f["id"].replace(":", "-")
    native = WORK / ("5-2-vectors.json" if key == "5-2" else key + ("-native.svg" if key == "14-12" else ".svg"))
    return native.is_file() and hashlib.sha256(native.read_bytes()).hexdigest() == review.get("native_sha256")


def withdrawals(previous):
    path = ROOT / "docs/reconstruction-withdrawals.json"
    result = {}
    if not path.is_file():
        return result
    for r in json.loads(path.read_text(encoding="utf-8-sig")):
        identity = (r["source_id"], r["variant_id"])
        evidence = (ROOT / r["evidence"]).resolve()
        if (identity in result or not re.fullmatch(r"\d+-\d+", identity[1])
            or not r["reason"].strip() or not evidence.is_relative_to(ROOT) or not evidence.is_file()
            or not all(re.fullmatch(r"[a-f0-9]{64}", r[k]) for k in ("source_sha256","svg_sha256"))
            or identity in previous and previous[identity] != (r["source_sha256"], r["svg_sha256"])):
            raise ValueError(f"Invalid publication withdrawal: {identity}")
        result[identity] = r
    return result


def main():
    coordination.require_release(coordination.registry(), os.environ.get("PETROGLYF_RELEASE_TOKEN"))
    inv = json.loads((WORK / "inventory.json").read_text(encoding="utf-8-sig"))["results"]
    with closing(sqlite3.connect(ROOT / "data/catalog.sqlite3")) as db:
        db.row_factory = sqlite3.Row
        records = {r["source_id"]: dict(r) for r in db.execute("select source_id,site,country,source_url,sha256,rights_holder,licence,licence_url from sources")}
    previous = committed_public()
    withdrawn = withdrawals(previous)
    reconciled = set()
    published = set()
    pending = {}
    rows = []
    for board in inv:
        sid = board["source"]
        source = records.get(sid)
        eligible = bool(source and source["licence"] in ("CC BY 4.0", "CC BY-SA 4.0", "CC0", "Public domain"))
        notes = [s for s in board["text"] if re.search(r"candidate|unresolved|partial|pending|provisional|rights|excluded|reconstruction|alternate|partition|mounted|continuous rock panel", s, re.I)]
        url = next((m.group(0) for s in board["text"] if (m := re.search(r"https?://[^\s|]+", s))), "")
        sha = next((m.group(0) for s in board["text"] if (m := re.search(r"[a-f0-9]{64}", s))), "")
        row = {"source_id":sid,"site":board["site"],"figma_url":FIGMA+"?node-id="+board["board"].replace(":","-"),"source_url":source["source_url"] if source else url,"source_sha256":source["sha256"] if source else sha,"rights_holder":source["rights_holder"] if source else (board["text"][1] if len(board["text"])>1 else ""),"licence":source["licence"] if source else "Unverified reuse rights","licence_url":source["licence_url"] if source else "","notes":notes,"status":"candidate","handoff":"svg_configured" if all(f["configured"] for f in board["frames"]) else "pending_export_configuration","variants":[]}
        for f in board["frames"]:
            variant = {"id":f["id"].replace(":","-"),"name":f["name"],"width":f["w"],"height":f["h"],"vector_layers":f["count"],"figma_url":FIGMA+"?node-id="+f["id"].replace(":","-"),"status":"unresolved_ink" if f["name"].startswith("UNRESOLVED INK") else "candidate","export_configured":f["configured"]}
            identity = (sid, variant["id"])
            hold = f.get("publication_hold")
            if identity in withdrawn:
                record = withdrawn[identity]
                if record["source_sha256"] != row["source_sha256"]:
                    raise ValueError(f"Source mismatch for publication withdrawal: {identity}")
                hold = record["reason"]
                reconciled.add(identity)
            reviewed = False
            if eligible and not hold and variant["status"] == "candidate" and f["configured"]:
                reviewed = reviewed_native(f, row["source_sha256"])
            if eligible and not hold and variant["status"] == "candidate" and f["configured"] and (identity in previous or reviewed):
                group, defs, elements, method = native_svg(f)
                viewbox = f"0 0 {int(f['w'])} {int(f['h'])}"
                metadata = {"source_id":sid,"source_url":row["source_url"],"source_sha256":row["source_sha256"],"rights_holder":row["rights_holder"],"licence":row["licence"],"licence_url":row["licence_url"],"figma_url":variant["figma_url"],"review_status":"candidate_not_approved","adaptation":method}
                if row["licence"] == "CC BY-SA 4.0":
                    metadata.update({"adaptation_licence":"CC BY-SA 4.0","adaptation_licence_url":row["licence_url"]})
                root = ET.Element(q("svg"), viewBox=viewbox, fill="none")
                ET.SubElement(root, q("metadata")).text = json.dumps(metadata, ensure_ascii=False)
                for d in defs:
                    root.append(d)
                root.append(group)
                svg = serial(root)
                path = OUT / (variant["id"] + ".svg")
                svg_hash = hashlib.sha256(svg.encode("utf-8")).hexdigest()
                if not reviewed and previous.get(identity) != (row["source_sha256"], svg_hash):
                    raise ValueError(f"{identity}: changed published geometry requires fresh publication review")
                published.add(identity)
                pending[path] = svg.encode("utf-8")
                variant.update({"public":True,"element_count":len(elements),"svg_url":"/reconstruction-data/"+path.name,"geometry_url":"/reconstruction-data/"+variant["id"]+".json","svg_sha256":svg_hash,"method":method})
                pending[OUT / (variant["id"]+".json")] = (json.dumps({"id":variant["id"],"viewBox":viewbox,"defs":"".join(serial(d) for d in defs),"group_attributes":group.attrib,"elements":elements,"metadata":metadata}, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                variant["geometry_sha256"] = hashlib.sha256(pending[OUT / (variant["id"]+".json")]).hexdigest()
            else:
                variant.update({"public":False,"reason":hold or ("Unresolved source ink" if variant["status"]=="unresolved_ink" else "Reuse rights not verified" if not eligible else "Export configuration pending" if not f["configured"] else "Source-verified publication review pending")})
            row["variants"].append(variant)
        rows.append(row)
    manifest = {"schema":1,"workspace":FIGMA+"?node-id=3-2","review_status":"candidate_not_approved","sources":rows}
    missing = set(previous) - published - reconciled
    if missing:
        raise ValueError(f"Previously published candidates missing or withheld: {sorted(missing)}; reconcile before release")
    OUT.mkdir(exist_ok=True)
    for path, data in pending.items():
        path.write_bytes(data)
    for _, key in reconciled:
        for suffix in (".svg", ".json"):
            (OUT / (key + suffix)).unlink(missing_ok=True)
    write_json(OUT/"index.json", manifest)
    public = [v for r in rows for v in r["variants"] if v["public"]]
    print(json.dumps({"boards":len(rows),"configured_frames":sum(len(r["variants"]) for r in rows),"public_variants":len(public),"public_elements":sum(v["element_count"] for v in public),"withheld_frames":sum(not v["public"] for r in rows for v in r["variants"]) }))

if __name__ == "__main__":
    main()
