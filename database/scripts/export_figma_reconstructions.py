import argparse
import copy
from contextlib import closing
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

import project_coordination as coordination

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data/figma-review/app-handoff"
OUT = ROOT.parent / "website/public/reconstruction-data"
NS = "http://www.w3.org/2000/svg"
FILE_KEY = "dOPvaWA8tmgTXTdrdirHKz"
FIGMA = f"https://www.figma.com/design/{FILE_KEY}/petroglyf.iverfinne.no"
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

def serial(n):
    return ET.tostring(n, encoding="unicode")

def node_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+[:-][0-9]+", value):
        raise ValueError(f"Invalid Figma node ID: {value!r}")
    return value.replace(":", "-")


def node_order(value):
    return tuple(map(int, value.split("-")))


def handoff(work, previous):
    inventory = json.loads((work / "inventory.json").read_text(encoding="utf-8-sig"))
    if inventory.get("file_key", FILE_KEY) != FILE_KEY:
        raise ValueError("Handoff inventory is for a different Figma file")
    workspace = node_id(inventory.get("workspace_node", "3-2"))
    board_order = {s["source_id"]: index for index, s in enumerate(previous["sources"])}
    frame_order = {v["id"]: index for s in previous["sources"] for index, v in enumerate(s["variants"])}
    previous_sources = {v["id"]: s["source_id"] for s in previous["sources"] for v in s["variants"]}
    nodes = set()
    sources = set()
    boards = inventory["results"]
    for board in boards:
        sid = board["source"]
        if not isinstance(sid, str) or not sid.strip() or sid in sources:
            raise ValueError(f"Invalid or duplicate Figma source board: {sid!r}")
        sources.add(sid)
        for item, field in [(board, "board"), *((frame, "id") for frame in board["frames"])]:
            key = node_id(item[field])
            if key in nodes:
                raise ValueError(f"Duplicate Figma node ID: {key}")
            nodes.add(key)
            item[field] = key
            if field == "id" and previous_sources.get(key, sid) != sid:
                raise ValueError(f"Figma candidate {key} belongs to {previous_sources[key]} (handoff source {sid})")
        board["frames"].sort(key=lambda frame: (frame_order.get(frame["id"], len(frame_order)), node_order(frame["id"])))
    boards.sort(key=lambda board: (board_order.get(board["source"], len(board_order)), node_order(board["board"])))
    return workspace, boards


def native_path(work, key):
    return work / ("5-2-vectors.json" if key == "5-2" else key + ("-native.svg" if key == "14-12" else ".svg"))


def native_svg(f, payload):
    key = f["id"]
    w, h = int(f["w"]), int(f["h"])
    if key == "5-2":
        data = json.loads(payload)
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
        root = ET.fromstring(payload)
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

def committed_manifest():
    return json.loads(subprocess.check_output(
        ["git", "-C", str(ROOT), "show", "HEAD:website/public/reconstruction-data/index.json"],
        encoding="utf8",
    ))


def reviewed_native(f, source_sha256, payload):
    review = f.get("publication_review")
    if not isinstance(review, dict) or review.get("source_sha256") != source_sha256:
        return False
    evidence = review.get("evidence")
    if not evidence or not isinstance(evidence, str):
        return False
    proof = (ROOT / evidence).resolve()
    if not proof.is_relative_to(ROOT) or not proof.is_file():
        return False
    return hashlib.sha256(payload).hexdigest() == review.get("native_sha256")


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


def output_paths(output):
    return (output.with_name(f".{output.name}.export-stage"),
            output.with_name(f".{output.name}.export-previous"))


def discard_output_tree(path):
    def remove_read_only_file(remove, filename, error):
        if os.name != "nt" or remove is not os.unlink or not isinstance(error[1], PermissionError):
            raise error[1]
        current = os.lstat(filename)
        if not stat.S_ISREG(current.st_mode) or current.st_mode & stat.S_IWRITE or current.st_nlink != 1:
            raise error[1]
        os.chmod(filename, stat.S_IWRITE)
        remove(filename)

    shutil.rmtree(path, onerror=remove_read_only_file)


def recover_output(output):
    stage, previous = output_paths(output)
    if previous.exists():
        if output.exists():
            discard_output_tree(previous)
        else:
            os.replace(previous, output)
    if stage.exists():
        discard_output_tree(stage)


def install_output(output, pending, removed):
    stage, previous = output_paths(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        if output.exists():
            shutil.copytree(output, stage, symlinks=True)
        else:
            stage.mkdir()
        for name, data in pending.items():
            path = stage / name
            if path.is_symlink():
                path.unlink()
            with path.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        for name in removed:
            (stage / name).unlink(missing_ok=True)
        if output.exists():
            os.replace(output, previous)
        os.replace(stage, output)
    except BaseException:
        recover_output(output)
        raise
    recover_output(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export reviewed candidate geometry from a Figma handoff")
    parser.add_argument("--handoff", type=Path, default=WORK, help="directory containing inventory.json and native exports by Figma node ID")
    parser.add_argument("--output", type=Path, default=OUT, help="directory for the reconstruction preview")
    args = parser.parse_args(argv)
    coordination.require_release(coordination.registry(), os.environ.get("PETROGLYF_RELEASE_TOKEN"))
    output = args.output.resolve()
    recover_output(output)
    baseline = committed_manifest()
    workspace, inv = handoff(args.handoff, baseline)
    catalogue = ROOT / "data/catalog.sqlite3"
    with closing(sqlite3.connect(f"{catalogue.as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        records = {r["source_id"]: dict(r) for r in db.execute("select source_id,site,country,source_url,sha256,rights_holder,licence,licence_url from sources")}
    previous = {(s["source_id"], v["id"]): (s["source_sha256"], v["svg_sha256"])
                for s in baseline["sources"] for v in s["variants"] if v["public"]}
    withdrawn = withdrawals(previous)
    reconciled = set()
    published = set()
    pending = {}
    rows = []
    for board in inv:
        sid = board["source"]
        source = records.get(sid)
        if "source_sha256" in board and (not isinstance(board["source_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", board["source_sha256"])
            or source and source["sha256"] != board["source_sha256"]):
            raise ValueError(f"Invalid or mismatched Figma source checksum: {sid}")
        eligible = bool(source and source["licence"] in ("CC BY 4.0", "CC BY-SA 4.0", "CC0", "Public domain"))
        notes = [s for s in board["text"] if re.search(r"candidate|unresolved|partial|pending|provisional|rights|excluded|reconstruction|alternate|partition|mounted|continuous rock panel", s, re.I)]
        url = next((m.group(0) for s in board["text"] if (m := re.search(r"https?://[^\s|]+", s))), "")
        sha = board.get("source_sha256") or next((m.group(0) for s in board["text"] if (m := re.search(r"[a-f0-9]{64}", s))), "")
        row = {"source_id":sid,"site":board["site"],"figma_url":FIGMA+"?node-id="+board["board"],"source_url":source["source_url"] if source else url,"source_sha256":source["sha256"] if source else sha,"rights_holder":source["rights_holder"] if source else (board["text"][1] if len(board["text"])>1 else ""),"licence":source["licence"] if source else "Unverified reuse rights","licence_url":source["licence_url"] if source else "","notes":notes,"status":"candidate","handoff":"svg_configured" if all(f["configured"] for f in board["frames"]) else "pending_export_configuration","variants":[]}
        for f in board["frames"]:
            variant = {"id":f["id"],"name":f["name"],"width":f["w"],"height":f["h"],"vector_layers":f["count"],"figma_url":FIGMA+"?node-id="+f["id"],"status":"unresolved_ink" if f["name"].startswith("UNRESOLVED INK") else "candidate","export_configured":f["configured"]}
            identity = (sid, variant["id"])
            hold = f.get("publication_hold")
            if identity in withdrawn:
                record = withdrawn[identity]
                if record["source_sha256"] != row["source_sha256"]:
                    raise ValueError(f"Source mismatch for publication withdrawal: {identity}")
                hold = record["reason"]
                reconciled.add(identity)
            payload = None
            reviewed = False
            if eligible and not hold and variant["status"] == "candidate" and f["configured"]:
                path = native_path(args.handoff, f["id"])
                if identity in previous or (f.get("publication_review") and path.is_file()):
                    payload = path.read_bytes()
                    reviewed = reviewed_native(f, row["source_sha256"], payload)
            if payload is not None and (identity in previous or reviewed):
                group, defs, elements, method = native_svg(f, payload)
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
                svg_name = variant["id"] + ".svg"
                svg_hash = hashlib.sha256(svg.encode("utf-8")).hexdigest()
                if not reviewed and previous.get(identity) != (row["source_sha256"], svg_hash):
                    raise ValueError(f"{identity}: changed published geometry requires fresh publication review")
                published.add(identity)
                pending[svg_name] = svg.encode("utf-8")
                geometry_name = variant["id"] + ".json"
                variant.update({"public":True,"element_count":len(elements),"svg_url":"/reconstruction-data/"+svg_name,"geometry_url":"/reconstruction-data/"+geometry_name,"svg_sha256":svg_hash,"method":method})
                pending[geometry_name] = (json.dumps({"id":variant["id"],"viewBox":viewbox,"defs":"".join(serial(d) for d in defs),"group_attributes":group.attrib,"elements":elements,"metadata":metadata}, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                variant["geometry_sha256"] = hashlib.sha256(pending[geometry_name]).hexdigest()
            else:
                variant.update({"public":False,"reason":hold or ("Unresolved source ink" if variant["status"]=="unresolved_ink" else "Reuse rights not verified" if not eligible else "Export configuration pending" if not f["configured"] else "Source-verified publication review pending")})
            row["variants"].append(variant)
        rows.append(row)
    manifest = {"schema":1,"workspace":FIGMA+"?node-id="+workspace,"review_status":"candidate_not_approved","sources":rows}
    missing = set(previous) - published - reconciled
    if missing:
        raise ValueError(f"Previously published candidates missing or withheld: {sorted(missing)}; reconcile before release")
    pending["index.json"] = (json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    removed = {key + suffix for _, key in reconciled for suffix in (".svg", ".json")}
    install_output(output, pending, removed)
    public = [v for r in rows for v in r["variants"] if v["public"]]
    print(json.dumps({"boards":len(rows),"configured_frames":sum(len(r["variants"]) for r in rows),"public_variants":len(public),"public_elements":sum(v["element_count"] for v in public),"withheld_frames":sum(not v["public"] for r in rows for v in r["variants"]) }))

if __name__ == "__main__":
    main()
