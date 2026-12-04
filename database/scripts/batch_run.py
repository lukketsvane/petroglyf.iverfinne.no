"""Take a batch of traced plates through Figma and into the catalogue; every step can be run again.

Usage: python scripts/batch_run.py prepare <batch json>
       python scripts/batch_run.py upload <batch json> <marker>
       python scripts/batch_run.py boards <batch json> [section node ID]
       python scripts/batch_run.py finish <batch json> <marker>
<batch json> is a list of traced plate folders (scripts/batch_trace.py), best kept under .local/batch-run/<name>.json.
State is kept beside it in <name>-run/. <marker> is a string the running session has printed; upload URLs and board
rows are read from that session's own transcript, so no model re-types them. Run with the interpreter that has
numpy, scipy and Pillow.

Between prepare and upload: ask upload_assets for one URL per pending plate with currentPageId set to 3:2.
Between upload and finish: generate code with boards, run the emitted boards.js in use_figma, and write
<folder>/review.json for every plate: {"model": "...", "tiles": n, "reject": {"<component id>": "<reason>"}}.
"""
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote

from figma_board_code import board_config, write_code

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
VENV = str(ROOT / ".venv/Scripts/python.exe")
TRANSCRIPTS = Path.home() / ".claude/projects/C--Users-Iver-Documents-github-petroglyf-iverfinne-no"
CLAIMS = ROOT / ".local/database-trace-claims.json"
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}
LIMIT = 10 * 1000 * 1000
MAX_PIXELS = 4096
USAGE = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
os.environ["PYTHONIOENCODING"] = "utf-8"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf8")


def run(*args, check=True):
    done = subprocess.run([str(a) for a in args], cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace")
    if check and done.returncode != 0:
        raise SystemExit(f"STOPPED at {Path(str(args[1])).name if len(args) > 1 else args[0]} {' '.join(str(a) for a in args[2:4])}: {(done.stderr or done.stdout).strip()[-600:]}")
    return done


def last_line(done):
    return (done.stderr or done.stdout).strip().splitlines()[-1][-200:] if (done.stderr or done.stdout).strip() else "no output"


def held_claims():
    return {c["source_id"]: c for c in read(CLAIMS)} if CLAIMS.exists() else {}


def build(folder):
    run(sys.executable, SCRIPTS / "trace_source.py", "build", "--spec", folder / "spec.json", "--out", folder / "build")
    return read(folder / "build/scene.json")


def evidence_path(sid):
    return ROOT / "docs/milestone-candidates" / (re.sub(r"[^A-Za-z0-9_-]+", "-", sid).strip("-") + ".json")


def embedded(original):
    """The plate bytes to embed. Figma drops an SVG image wider or taller than 4096 px, so a larger plate goes as a resampled copy."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    with Image.open(original) as image:
        if max(image.size) <= MAX_PIXELS:
            return original.read_bytes()
        small = image.copy()
        small.thumbnail((MAX_PIXELS, MAX_PIXELS), Image.LANCZOS)
        out = io.BytesIO()
        small.save(out, image.format, **({"quality": 90} if image.format == "JPEG" else {}))
        return out.getvalue()


def combined_svg(scene, original, picture, candidate, index):
    """One upload: the original plate as an image at native size, then the candidate group carrying the board facts in its name."""
    width, height = scene["frame"]
    verify = scene["verify"]
    fields = [scene["source_id"], str(index), scene["site"], scene["source_url"], scene["source_sha256"], verify["candidate_svg_sha256"], str(len(candidate))]
    name = "CANDIDATE | " + "|".join(quote(f, safe=":/") for f in fields)
    head, body = candidate.decode("ascii").split(f'<g id="CANDIDATE | {scene["source_id"]}">', 1)
    data = f"data:{TYPES[original.suffix.lower()]};base64," + base64.b64encode(picture).decode("ascii")
    head = head.replace("<svg ", '<svg xmlns:xlink="http://www.w3.org/1999/xlink" ', 1)
    return (f'{head}<image width="{width}" height="{height}" preserveAspectRatio="none" xlink:href="{data}"/>\n<g id="{name}">{body}').encode("ascii")


def prepare(batch, state_dir):
    state = read(state_dir / "state.json") if (state_dir / "state.json").exists() else {"plates": {}}
    ingested = {p.stem for p in (ROOT / "research/ingestions").glob("*.json")}
    live = {c.get("source_id") for c in json.loads(run(VENV, "scripts/project_coordination.py", "status").stdout)}
    (state_dir / "uploads").mkdir(parents=True, exist_ok=True)
    skipped = []
    for entry in read(batch):
        folder = (ROOT / entry).resolve()
        key = folder.name
        if key in state["plates"]:
            continue
        scene = read(folder / "build/scene.json")
        sid, sha = scene["source_id"], scene["source_sha256"]
        original = ROOT / "helleristninger" / scene["raw_path"]
        held = held_claims()
        reason = ("already ingested" if sha in ingested else "has an evidence record" if evidence_path(sid).exists() else
                  "handled by another run (uploads.json)" if (folder / "uploads.json").exists() else
                  "claimed elsewhere" if sid in live and sid not in held else
                  "no rule-eligible component" if not read(folder / "spec.json").get("eligible") else
                  "original is not PNG, JPEG or GIF" if original.suffix.lower() not in TYPES else
                  None)
        if not reason:
            picture = embedded(original)
            if len(picture) * 4 / 3 + (folder / "build/candidate.svg").stat().st_size + 2000 > LIMIT:
                reason = "combined upload would exceed 10 MB"
        if reason:
            skipped.append((key, reason))
            continue
        if sid not in held:
            claim = run(VENV, "scripts/project_coordination.py", "claim", "--owner", "database", "--run", "database-trace-" + sha[:12], "--source-id", sid, "--sha256", sha, check=False)
            if claim.returncode != 0:
                skipped.append((key, "claim refused: " + last_line(claim)[:160]))
                continue
            write(CLAIMS, [*(read(CLAIMS) if CLAIMS.exists() else []), json.loads(claim.stdout)])
        try:
            scene = build(folder)
        except SystemExit as error:
            skipped.append((key, str(error)[:200]))
            continue
        index = len(state["plates"])
        svg = combined_svg(scene, original, picture, (folder / "build/candidate.svg").read_bytes(), index)
        upload = state_dir / "uploads" / f"{index:03d}.svg"
        upload.write_bytes(svg)
        state["plates"][key] = {"source_id": sid, "source_sha256": sha, "folder": str(folder), "index": index, "upload": str(upload),
                                "candidate_sha256": scene["verify"]["candidate_svg_sha256"], "paths": scene["verify"]["paths"]}
        write(state_dir / "state.json", state)
    write(state_dir / "state.json", state)
    folders = [p["folder"] for p in state["plates"].values()]
    tiles = state_dir / "tiles"
    eligible = 0
    if folders:
        out = run(sys.executable, SCRIPTS / "review_candidate_sheets.py", tiles, *folders).stdout
        eligible = sum(json.loads(line)["eligible"] for line in out.strip().splitlines())
    listed = sorted(str(p) for p in tiles.glob("*.jpg"))
    (state_dir / "tiles.txt").write_text("\n".join(listed) + "\n", encoding="utf8")
    for key, reason in skipped:
        print("skip", key, reason)
    print(json.dumps({"prepared": len(folders), "skipped": len(skipped), "rule_eligible": eligible, "tiles": len(listed), "tile_list": str(state_dir / "tiles.txt")}))


def ran_this(path, marker):
    """Whether this session itself ran the runner with the marker; others may merely mention it."""
    data = path.read_bytes()
    if marker.encode() not in data:
        return False
    for line in data.decode("utf8", "replace").splitlines():
        if marker not in line or "batch_run.py" not in line or '"tool_use"' not in line:
            continue
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except (ValueError, AttributeError):
            continue
        for block in content if isinstance(content, list) else []:
            command = block.get("type") == "tool_use" and block.get("name") in ("Bash", "PowerShell") and block.get("input", {}).get("command", "")
            if command and "batch_run.py" in command and marker in command:
                return True
    return False


def transcript(marker):
    found = [p for p in TRANSCRIPTS.glob("*.jsonl") if ran_this(p, marker)]
    if not found:
        raise SystemExit("No transcript ran batch_run.py with this marker")
    return max(found, key=lambda p: p.stat().st_mtime)


def tool_results(path, tool):
    """Text of every result of the named MCP tool, oldest first."""
    ids = set()
    with open(path, encoding="utf8") as lines:
        for line in lines:
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and block.get("name", "").endswith("__" + tool):
                    ids.add(block["id"])
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in ids:
                    body = block.get("content")
                    yield body if isinstance(body, str) else "".join(b.get("text", "") for b in body or [] if isinstance(b, dict))


def json_in(text):
    try:
        return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
    except ValueError:
        return {}


def upload(batch, state_dir, marker):
    state = read(state_dir / "state.json")
    plates = sorted((p for p in state["plates"].values() if not p.get("node")), key=lambda p: p["index"])
    if not plates:
        print(json.dumps({"uploaded": 0, "already": len(state["plates"])}))
        return
    used = set(state.get("used_urls", []))
    digest = lambda url: hashlib.sha256(url.encode()).hexdigest()[:16]
    urls = [u["submitUrl"] for text in tool_results(transcript(marker), "upload_assets") for u in json_in(text).get("uploads", []) if digest(u["submitUrl"]) not in used]
    if len(urls) < len(plates):
        print(f"only {len(urls)} unused upload URLs for {len(plates)} plates; uploading what fits")
    done = failed = 0
    for plate, url in zip(plates, urls[-len(plates):] if urls else []):
        if not url.startswith("https://mcp.figma.com/mcp/upload/"):
            raise SystemExit("Unexpected upload host")
        used.add(digest(url))
        try:
            request = urllib.request.Request(url, data=Path(plate["upload"]).read_bytes(), method="POST", headers={"Content-Type": "image/svg+xml"})
            with urllib.request.urlopen(request, timeout=300) as response:
                answer = json.loads(response.read().decode("utf8"))
            if not answer.get("success") or not answer.get("placedOnNodeId"):
                raise ValueError(json.dumps(answer)[:200])
            plate["node"] = answer.get("placedOnNodeId")
            done += 1
        except Exception as error:  # report and leave out; a new URL is needed to try again
            failed += 1
            print("FAILED", plate["source_id"], str(error)[:200])
        state["used_urls"] = sorted(used)
        write(state_dir / "state.json", state)
    print(json.dumps({"uploaded": done, "failed": failed, "waiting": sum(not p.get("node") for p in state["plates"].values())}))


def boards(state_dir, section_id=None):
    state = read(state_dir / "state.json")
    configs = []
    for plate in sorted(state["plates"].values(), key=lambda p: p["index"]):
        if not plate.get("node") and not plate.get("board"):
            continue
        previous = plate.get("board") or []
        config = board_config(Path(plate["folder"]), combined=True, index=plate["index"],
                              candidateUpload=plate.get("node"), boardId=plate.get("board_id") or (previous[1] if len(previous) > 1 else None))
        if (config["sourceId"], config["sha"], config["expectedSha"], config["paths"]) != (
            plate["source_id"], plate["source_sha256"], plate["candidate_sha256"], plate["paths"]
        ):
            raise SystemExit("Prepared source changed since upload: " + plate["source_id"])
        configs.append(config)
    write_code(state_dir / "boards.js", configs, section_id)


def apply_review(plate):
    """Remove rejected components from the spec and rebuild; the geometry must not change. Returns a problem or None."""
    folder = Path(plate["folder"])
    if not (folder / "review.json").exists():
        return "no review.json"
    review = read(folder / "review.json")
    if not (isinstance(review.get("model"), str) and isinstance(review.get("tiles"), int) and (review["tiles"] > 0 or review.get("method")) and isinstance(review.get("reject"), dict)):
        return "review.json needs model, tiles and reject"
    scene = read(folder / "build/scene.json")
    numbered = {min(e["components"]): e["components"] for e in scene["elements"]}
    rejected = {int(i) for i in review["reject"]}
    if rejected - set(numbered):
        return "review.json rejects unknown ids: " + str(sorted(rejected - set(numbered))[:8])
    spec = read(folder / "spec.json")
    drop = {c for i in rejected for c in numbered[i]}
    spec["eligible"] = [i for i in spec["eligible"] if i not in drop]
    write(folder / "spec.json", spec)
    scene = build(folder)
    if scene["verify"]["candidate_svg_sha256"] != plate["candidate_sha256"]:
        return "candidate changed after the review was applied"
    return None


def push():
    done = run("git", "push", "--quiet", "origin", "main", check=False)
    if done.returncode != 0:
        raise SystemExit("STOPPED: push rejected: " + last_line(done))


def commit(files, message):
    names = [p.relative_to(ROOT).as_posix() for p in files if p.exists()]
    if not names or not run("git", "status", "--porcelain", "--", *names).stdout.strip():
        return False
    run("git", "add", "--", *names)
    run("git", "commit", "--quiet", "-m", message, "--", *names)
    return True


def tokens(path):
    seen, total, since, uploading = set(), 0, [0, 0], False
    with open(path, encoding="utf8") as lines:
        for line in lines:
            try:
                message = json.loads(line).get("message") or {}
                usage = message.get("usage")
            except (ValueError, AttributeError):
                continue
            content = message.get("content")
            uploading = uploading or any(isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name", "").endswith("__upload_assets") for b in (content if isinstance(content, list) else []))
            if not usage or message.get("id") in seen:
                continue
            seen.add(message.get("id"))
            n = sum(usage.get(k) or 0 for k in USAGE)
            total += n
            if uploading:
                since = [since[0] + 1, since[1] + n]
    return {"session_messages": len(seen), "session_tokens": total, "messages_since_upload_assets": since[0], "tokens_since_upload_assets": since[1]}


def finish(batch, state_dir, marker):
    state = read(state_dir / "state.json")
    plates = state["plates"]
    session = transcript(marker)
    mine = {p["source_id"]: p for p in plates.values()}
    for text in tool_results(session, "use_figma"):
        for row in json_in(text).get("batchRows", []):
            if isinstance(row, list) and len(row) == 6 and row[0] in mine:
                plate = mine[row[0]]
                if row[4] is True and (row[5] != plate["candidate_sha256"] or row[3] != plate["paths"] or not row[1] or not row[2]):
                    continue
                if row[1]:
                    plate["board_id"] = row[1]
                plate["board"] = row
    write(state_dir / "state.json", state)
    problems = {}
    for p in plates.values():
        sid, board = p["source_id"], p.get("board")
        if not board or board[4] is not True:
            problems[sid] = "no verified board" + (f": {board[5]}"[:160] if board else "")
        elif not (Path(p["folder"]) / "integration.json").exists():
            problem = apply_review(p)
            if problem:
                problems[sid] = problem
    good = [p for p in plates.values() if p["source_id"] not in problems]
    if not good:
        raise SystemExit("STOPPED, nothing to finish: " + json.dumps(problems))

    boards, result = state_dir / "boards.json", state_dir / "result.json"
    write(boards, [p["board"] for p in good])
    todo = [p["folder"] for p in good if not (Path(p["folder"]) / "integration.json").exists()]
    if todo:
        for line in run(sys.executable, SCRIPTS / "integrate_batch.py", "batch-" + batch.stem, boards, state_dir / "result-new.json", *todo).stdout.splitlines():
            if line.startswith(("FAILED", "skip")):
                print(line[:240])
    integrated = [p for p in good if (Path(p["folder"]) / "integration.json").exists()]
    problems.update({p["source_id"]: "integration failed" for p in good if p not in integrated})
    run(sys.executable, SCRIPTS / "lean_result.py", result, *[p["folder"] for p in integrated])
    unwritten = [p["source_id"] for p in integrated if not evidence_path(p["source_id"]).exists()]
    if unwritten:
        assemble = [sys.executable, SCRIPTS / "assemble_new_evidence.py", result, ROOT, ROOT, "--only", ",".join(unwritten)]
        report = json.JSONDecoder().raw_decode(run(*assemble).stdout)[0]
        problems.update({r["source"]: r["record"][:200] for r in report if r["source"] in unwritten and r["record"].startswith("none")})
        run(*assemble, "--write")
    recorded = [p for p in integrated if evidence_path(p["source_id"]).exists()]
    commit([evidence_path(p["source_id"]) for p in recorded], f"Record evidence for {len(recorded)} batch plates ({batch.stem})")
    push()

    held = held_claims()
    outcomes = {sid: (f"evidence recorded: {evidence_path(sid).name}" if evidence_path(sid).exists() else "left out of the batch: " + problems.get(sid, "not recorded")[:160]) for sid in mine if sid in held}
    if outcomes:
        write(state_dir / "outcomes.json", outcomes)
        run(VENV, SCRIPTS / "release_claims.py", ROOT, CLAIMS, state_dir / "outcomes.json")

    registry = lambda p: ROOT / "research/ingestions" / (p["source_sha256"] + ".json")
    for p in recorded:
        if registry(p).exists():
            continue
        added = run(VENV, "-m", "research.ingest", "add", "--evidence", evidence_path(p["source_id"]), check=False)
        if added.returncode != 0:
            problems[p["source_id"]] = "ingest refused: " + last_line(added)
    ingested = [p for p in recorded if registry(p).exists()]
    commit([registry(p) for p in ingested], f"Ingest {len(ingested)} batch plates ({batch.stem})")
    push()
    if ingested and state.get("cut") != sorted(p["source_id"] for p in ingested):
        run(VENV, SCRIPTS / "catalog_cutover.py", "stage")
        run(VENV, SCRIPTS / "catalog_cutover.py", "swap", "--push")
        state["cut"] = sorted(p["source_id"] for p in ingested)
        write(state_dir / "state.json", state)

    counts = [read(registry(p))["paths"] for p in ingested]
    for sid, problem in sorted(problems.items()):
        print("LEFT OUT", sid, problem)
    print(json.dumps({"plates": len(plates), "ingested": len(ingested), "paths": sum(len(c) for c in counts),
                      "eligible": sum(x["count_status"] == "eligible" for c in counts for x in c), "withheld": sum(x["count_status"] == "withheld" for c in counts for x in c),
                      "failures": len(problems), "head": run("git", "rev-parse", "--short", "HEAD").stdout.strip(), **tokens(session)}))


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("prepare", "upload", "boards", "finish"):
        raise SystemExit(__doc__)
    command = sys.argv[1]
    if len(sys.argv) not in {"prepare": (3,), "upload": (4,), "boards": (3, 4), "finish": (4,)}[command]:
        raise SystemExit(__doc__)
    batch = Path(sys.argv[2]).resolve()
    state_dir = batch.with_name(batch.stem + "-run")
    state_dir.mkdir(parents=True, exist_ok=True)
    if command == "prepare":
        prepare(batch, state_dir)
    elif command == "boards":
        boards(state_dir, sys.argv[3] if len(sys.argv) == 4 else None)
    else:
        {"upload": upload, "finish": finish}[sys.argv[1]](batch, state_dir, sys.argv[3])


if __name__ == "__main__":
    main()
