"""Generate Figma Plugin API code to build or reuse review boards on page 3:2."""

import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return path.read_text(encoding="utf-8")


def board_config(folder, **placement):
    scene = json.loads(read(folder / "build/scene.json"))
    svg = (folder / "build/candidate.svg").read_bytes()
    verify = scene["verify"]
    if hashlib.sha256(svg).hexdigest() != verify["candidate_svg_sha256"]:
        raise ValueError(f'candidate.svg does not match scene.json: {scene["source_id"]}')
    return {
        "sourceId": scene["source_id"], "title": scene["site"], "url": scene["source_url"],
        "sha": scene["source_sha256"], "width": scene["frame"][0], "height": scene["frame"][1],
        "paths": verify["paths"], "expectedSha": verify["candidate_svg_sha256"], "expectedBytes": len(svg),
        **placement,
    }


def write_code(output, configs, section_id=None):
    if not configs or len({c["sourceId"] for c in configs}) != len(configs):
        raise ValueError("Select one or more distinct sources")
    template = read(Path(__file__).with_name("figma_board_template.js"))
    output.write_text(template.replace("__CFGS__", json.dumps({"boards": configs, "sectionId": section_id})),
                      encoding="utf-8")
    print(json.dumps({"sources": [c["sourceId"] for c in configs], "js_bytes": output.stat().st_size}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--section-id", help="Existing native section directly on a recognized review page")
    parser.add_argument("--board-id", help="Existing board ID for a single source")
    args = parser.parse_args()
    if args.board_id and len(args.folders) != 1:
        parser.error("--board-id requires exactly one source folder")
    configs = []
    for folder in args.folders:
        if args.board_id:
            configs.append(board_config(folder, boardId=args.board_id))
            continue
        uploads = json.loads(read(folder / "uploads.json"))
        cfg = board_config(folder, candidateUpload=uploads["candidate_node"], originalUpload=uploads["original_node"])
        if (uploads["source_id"] != cfg["sourceId"] or uploads["candidate_bytes"] != cfg["expectedBytes"]
                or not cfg["candidateUpload"] or not cfg["originalUpload"]
                or uploads.get("candidate_ok") is False or uploads.get("original_ok") is False):
            raise SystemExit("uploads.json does not match the candidate: " + cfg["sourceId"])
        if uploads.get("candidate_sha256", cfg["expectedSha"]) != cfg["expectedSha"]:
            raise SystemExit("Candidate SVG changed since upload: " + cfg["sourceId"])
        configs.append(cfg)
    write_code(args.output, configs, args.section_id)


if __name__ == "__main__":
    main()
