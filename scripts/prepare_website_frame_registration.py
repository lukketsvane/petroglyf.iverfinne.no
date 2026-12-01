import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "research/source-frame-proposals/helleristninger-com.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prepare(root):
    root = root.resolve()
    source = root / "data/helleristninger-com"
    index_path = source / "inventory.json"
    batch_path = root / "data/nordic-scenes/batch-002/MANIFEST.json"
    sync_path = root / "research/scene_reconstruction/figma-sync-002.json"
    live_path = root / "data/figma-review/website-registration-live-check.json"
    index, batch, sync, live = map(read, (index_path, batch_path, sync_path, live_path))
    require(digest(source / "index.html") == index["source_sha256"] == batch["source_snapshot_sha256"],
            "Website source snapshot changed")
    require(digest(batch_path) == sync["source_manifest_sha256"], "Reconstruction manifest changed")
    require(live["file_key"] == "dOPvaWA8tmgTXTdrdirHKz" and live["page_id"] == "3:2",
            "Wrong Figma workspace")
    images = {r["sha256"]: r for r in index["images"] if r.get("sha256")}
    board_checks = {r["source_sha256"]: r for r in live["boards"]}
    handoffs = {r["source_sha256"]: r for r in sync["records"]}
    scene_hashes = {r["source_sha256"] for r in batch["scenes"]}
    require(len(scene_hashes) == len(batch["scenes"]) == len(board_checks) == len(handoffs)
            and scene_hashes == set(board_checks) == set(handoffs), "Source board coverage mismatch")
    records = []
    with closing(sqlite3.connect((root / "data/catalog.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        for scene in batch["scenes"]:
            sha = scene["source_sha256"]
            image = images[sha]
            path = (source / image["file"]).resolve()
            require(path.is_relative_to(source.resolve()), "Source outside the source snapshot")
            require(path.stat().st_size == image["bytes"] and digest(path) == sha, "Source bytes changed: " + sha)
            require(image["url"] == scene["source_image_url"], "Source URL mismatch: " + sha)
            with Image.open(path) as im:
                w, h = im.size
                im.verify()
            board, handoff = board_checks[sha], handoffs[sha]
            require([w, h] == [scene["source_width_px"], scene["source_height_px"]]
                    == [board["width"], board["height"]] == handoff["native_frame_px"], "Native dimensions mismatch: " + sha)
            require(handoff["board_url"].split("node-id=")[1].replace("-", ":") == board["board_id"],
                    "Source board mismatch: " + sha)
            candidates = [r for r in board["candidates"] if r["count"] > 0]
            require(candidates, "Missing nonempty candidate frame: " + sha)
            matches = [r[0] for r in db.execute("SELECT source_id FROM sources WHERE sha256=? ORDER BY source_id", (sha,))]
            records.append({
                "frame_id": "frame:" + sha, "source_id": "source:" + sha, "sha256": sha,
                "width_px": w, "height_px": h, "dimensions_status": "verified_native_image_header",
                "coordinate_system": "source_image_px_x_right_y_down", "coverage_status": "partial_or_unknown",
                "raw_path": path.relative_to(root).as_posix(), "raw_path_base": "repository_root",
                "source_url": image["url"], "source_page": index["source_url"],
                "site": scene["site"], "country": scene["country"], "reference": scene["reference"],
                "source_terms": "Unverified source reuse terms",
                "source_terms_are_not_drawing_licence": True,
                "catalogue_exact_hash_matches_at_preparation": matches,
                "figma_board_id": board["board_id"], "candidate_frames_at_preparation": candidates,
                "evidence": {"source_bytes": image["bytes"], "source_hash_verified": True,
                             "figma_source_hash_and_native_dimensions_checked": True,
                             "prior_sync_manifest": sync_path.relative_to(root).as_posix()},
                "registration_status": "existing_source_needs_reconciliation" if matches else "metadata_verified_pending_catalogue_registration",
                "publication_status": "not_promoted",
            })
    return {"schema_version": 1, "status": "verified_metadata_pending_canonical_integration",
            "source_snapshot_sha256": index["source_sha256"],
            "reconstruction_manifest_sha256": digest(batch_path),
            "live_board_checkpoint_sha256": digest(live_path),
            "source_frames": records,
            "summary": {"source_frames": len(records), "exact_catalogue_matches": sum(bool(r["catalogue_exact_hash_matches_at_preparation"]) for r in records),
                        "nonempty_candidate_frames": sum(len(r["candidate_frames_at_preparation"]) for r in records),
                        "candidate_vector_layers_including_revisions": sum(c["count"] for r in records for c in r["candidate_frames_at_preparation"])},
            "note": "Source metadata staging only. Candidate revisions are not distinct carvings, approved submissions or public geometry. Do not import a raw plate into a public release. No CC licence is assigned to owner-authored drawings."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    proposal = prepare(ROOT)
    if args.check:
        require(read(OUTPUT) == proposal, "Registration proposal differs from its verified inputs")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        require(not OUTPUT.exists(), "Registration proposal already exists; preserve prior evidence")
        OUTPUT.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(proposal["summary"], ensure_ascii=True))


if __name__ == "__main__":
    main()
