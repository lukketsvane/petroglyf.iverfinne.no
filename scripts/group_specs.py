"""Turn reviewed candidate groups into batchable specs for thin-line plates.

    python group_specs.py pick <ranked json> <work dir> <candidates>
    python group_specs.py second <work dir>
    python group_specs.py write <ranked json> <work dir> <out ranked json> [workers]

pick lists whole plates, those with most candidates first, until at least <candidates> are listed in
<work dir>/only.json (folders in folders.txt). Run `mantle_review.py groups` with MANTLE_VARIANT=strict on that list
with the first model, `second` writes the list the first model accepted to only2.json, run the second model on it, then
`write`: every group both models call a figure becomes eligible in spec.json (joined with `merge`), the previous file is
kept as spec.before-groups.json and the build is verified. Plates that are reviewed, uploaded, ingested or claimed are
left alone. The contact-sheet review remains the gate for ingestion. Needs numpy, scipy and Pillow.
"""
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def key(candidate):
    return f"g{candidate['ids'][0]}-{len(candidate['ids'])}"


def blocked():
    ingested = {p.stem for p in (ROOT / "research/ingestions").glob("*.json")}
    status = subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "scripts/project_coordination.py", "status"], cwd=ROOT, capture_output=True, text=True, check=True)
    claimed = {c.get("source_id") for c in json.loads(status.stdout)}

    def why(folder):
        info = read(folder / "inspect/components.json")
        return ("reviewed" if (folder / "review.json").exists() else "uploaded" if (folder / "uploads.json").exists() else
                "ingested" if info["source_sha256"] in ingested else "claimed" if info["source_id"] in claimed else None)

    return why


def pick(ranked, work, budget):
    why, plates = blocked(), []
    for entry in read(ranked):
        folder = Path(entry["folder"])
        if entry["flag"] != "thin_lines" or not (folder / "groups.json").exists() or why(folder):
            continue
        listed = read(folder / "groups.json")["candidates"]
        if listed:
            plates.append((folder, listed))
    plates.sort(key=lambda p: (-len(p[1]), p[0].name))
    only, folders = [], []
    for folder, listed in plates:
        if len(only) >= budget:
            break
        only += [f"{folder.name}/{key(c)}" for c in listed]
        folders.append(folder.as_posix())
    work.mkdir(parents=True, exist_ok=True)
    (work / "only.json").write_text(json.dumps(only), encoding="utf8")
    (work / "folders.txt").write_text(chr(10).join(folders), encoding="utf8")
    print(json.dumps({"plates": len(folders), "candidates": len(only), "plates_available": len(plates), "candidates_available": sum(len(p[1]) for p in plates)}))


def answers(work):
    """{(source_id, path_id): {model: verdict}} and token totals."""
    out, used = {}, {}
    for log in sorted((work / "answers").glob("answers.*.jsonl")):
        model = log.name[len("answers."):-len(".jsonl")]
        total = used.setdefault(model, [0, 0])
        for row in map(json.loads, log.read_text(encoding="utf8").splitlines()):
            out.setdefault((row["source_id"], row["path_id"]), {})[model] = row["answer"].get("verdict")
            total[0] += row["prompt_tokens"]
            total[1] += row["completion_tokens"]
    return out, used


def listed_by_plate(work):
    folders = {Path(line).name: Path(line) for line in (work / "folders.txt").read_text(encoding="utf8").splitlines()}
    plates = {}
    for item in read(work / "only.json"):
        name, path_id = item.split("/")
        plates.setdefault(folders[name], []).append(path_id)
    return plates


def second(work):
    got, used = answers(work)
    again = []
    for folder, keys in listed_by_plate(work).items():
        source_id = read(folder / "inspect/components.json")["source_id"]
        again += [f"{folder.name}/{k}" for k in keys if "figure" in got.get((source_id, k), {}).values()]
    (work / "only2.json").write_text(json.dumps(again), encoding="utf8")
    print(json.dumps({"accepted_by_first": len(again), "tokens": used}))


def apply_groups(folder, accepted):
    """Make the accepted candidates eligible and rebuild. Returns the number of eligible paths in the verified build."""
    spec_file, before = folder / "spec.json", folder / "spec.before-groups.json"
    if not before.exists():
        shutil.copyfile(spec_file, before)
    spec = read(before)
    guess = {c["id"]: c.get("guess") for c in read(folder / "inspect/components.json")["components"]}
    excluded = {i for e in spec.get("exclude", []) for i in e["ids"]}
    merge, eligible = list(spec.get("merge", [])), set(spec.get("eligible", []))
    for ids in accepted:
        if excluded & set(ids):
            continue
        # a single component that is not a first-guess figure can only be asserted as a group of its own
        if len(ids) > 1 or guess.get(ids[0]) != "figure":
            merge.append(ids)
        eligible.update(ids)
    spec_file.write_text(json.dumps({**spec, "merge": merge, "eligible": sorted(eligible)}) + "\n", encoding="utf8")
    built = subprocess.run([sys.executable, str(ROOT / "scripts/trace_source.py"), "build", "--spec", str(spec_file), "--out", str(folder / "build")], capture_output=True, text=True)
    if built.returncode != 0 or read(folder / "build/verify.json")["path_mask_differing_pixels"] != 0:
        shutil.copyfile(before, spec_file)
        raise ValueError(((built.stderr or built.stdout).strip().splitlines() or ["build failed"])[-1][:160])
    count = sum(d["decision"] == "eligible" for d in read(folder / "build/decisions.json").values())
    # regenerable and large; batch_run.py builds again before it draws sheets
    (folder / "build/labels.npy").unlink(missing_ok=True)
    shutil.rmtree(folder / "build/review", ignore_errors=True)
    return count


def write(ranked, work, out, workers):
    got, used = answers(work)
    why = blocked()
    todo = []
    for folder, keys in listed_by_plate(work).items():
        if why(folder):
            continue
        source_id = read(folder / "inspect/components.json")["source_id"]
        candidates = {key(c): c["ids"] for c in read(folder / "groups.json")["candidates"]}
        accepted = [candidates[k] for k in keys if len(got.get((source_id, k), {})) == 2 and set(got[(source_id, k)].values()) == {"figure"}]
        if accepted:
            todo.append((folder, accepted))
    entries, failed = [], []

    def one(item):
        folder, accepted = item
        try:
            return folder, apply_groups(folder, accepted), None
        except ValueError as error:
            return folder, 0, str(error)

    with ThreadPoolExecutor(workers) as executor:
        for folder, count, error in executor.map(one, todo):
            if error:
                failed.append((folder.name, error))
            entries.append((folder, count, "build_failed" if error else ""))
    grouped = len(entries)
    for entry in read(ranked):
        folder = Path(entry["folder"])
        if entry["flag"] is None and entry["eligible_v2"] > 0 and not why(folder):
            entries.append((folder, len(read(folder / "spec.json").get("eligible", [])), ""))
    rows = [{"source_id": read(f / "inspect/components.json")["source_id"], "folder": str(f), "paths": read(f / "row.json").get("paths", 0),
             "eligible_v2": count, "flag": flag} for f, count, flag in entries]
    rows.sort(key=lambda r: (-r["eligible_v2"], r["source_id"]))
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    print(json.dumps({"group_plates": grouped, "group_candidates": sum(c for _, c, _ in entries[:grouped]), "solid_plates": len(entries) - grouped,
                      "solid_candidates": sum(c for _, c, _ in entries[grouped:]), "failed": failed[:3], "tokens": used,
                      "top": [[r["source_id"], r["eligible_v2"]] for r in rows[:10]]}, ensure_ascii=False))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "pick":
        pick(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
    elif mode == "second":
        second(Path(sys.argv[2]))
    elif mode == "write":
        write(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 4)
    else:
        raise SystemExit(__doc__)
