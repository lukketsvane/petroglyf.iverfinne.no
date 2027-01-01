"""Bring a verified catalogue and the commit that needs it into the shared checkout together.

The catalogue file and the working tree are shared, so they must change as one step.
Run from the shared checkout on main once the commits to integrate are committed there
(an integration worktree whose HEAD holds them works as well):

    python scripts/catalog_cutover.py stage     build and verify data/catalog-staging/ with this checkout's code
    python scripts/catalog_cutover.py swap      swap the catalogue, fast-forward main, check; add --push to publish

While data/catalog.cutover.lock exists a "stale" or "schema changed" message means wait, not rebuild.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
import time

WORKTREE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKTREE))
from research import catalog, ingest  # noqa: E402

WEB_PATHS = ("website", "vercel.json")
SITE_DATA = ("website/atlas/figures.json", "website/atlas/scenes.json", "website/atlas/shape-metrics.json", "website/atlas/forms-lite.json", "website/atlas/thumbs-*.json", "website/public/scene-data", "website/public/catalogue-data")


def refresh_site(root):
    """Regenerate the website's data from the new catalogue and commit it, so new entries appear without code changes."""
    for module, action in (("research.scenes", "export"), ("research.workbench", "check")):
        subprocess.check_call([sys.executable, "-m", module, action], cwd=root, stdout=subprocess.DEVNULL)
    subprocess.check_call([sys.executable, "-m", "research.public_catalogue"], cwd=root, stdout=subprocess.DEVNULL)
    git(root, "add", "--all", "--", *SITE_DATA)
    if subprocess.call(["git", "-C", str(root.parent), "diff", "--cached", "--quiet", "--", *SITE_DATA]):
        git(root, "commit", "--quiet", "-m", "Refresh website data from the catalogue", "--", *SITE_DATA)
        return True
    return False


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root.parent), *args], text=True).strip()


def shared_root():
    return Path(git(WORKTREE, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve().parent / "database"


def require(condition, message):
    if not condition:
        raise SystemExit("Cut-over refused: " + message)


def paths(root):
    data = root / "data"
    return {"live": data / "catalog.sqlite3", "staging": data / "catalog-staging/catalog.sqlite3", "previous": data / "catalog.previous.sqlite3",
            "lock": data / "catalog.cutover.lock", "marker": data / "catalog-staging/staged.json",
            "archive": root / "helleristninger", "submissions": data / "figma-review/submissions"}


def verify(database, root):
    """The staged or live catalogue must be accepted with the canonical inputs and the committed registry."""
    p = paths(root)
    with closing(catalog.connect_readonly(database)) as db:
        catalog.verify_connection(db)
        catalog.verify_inputs(db, p["archive"], root.parent / "website/atlas", ingest.REGISTRY)
        report = ingest.check(db, WORKTREE, ingest.REGISTRY, p["submissions"])
    require(catalog.json_sha256(catalog.ANNOTATIONS) == catalog.json_sha256(root / "research/scene_annotations.json"), "scene annotations differ between worktree and shared checkout")
    return report


def stage(root):
    p = paths(root)
    require(git(WORKTREE, "status", "--porcelain") == "", "the integration worktree has uncommitted changes")
    require(shutil.disk_usage(p["live"].parent).free > 2 * p["live"].stat().st_size, "not enough free disk space for a staged catalogue")
    shutil.rmtree(p["staging"].parent, ignore_errors=True)
    catalog.build(p["archive"], p["staging"], root.parent / "website/atlas", ingest.REGISTRY, p["submissions"])
    report = verify(p["staging"], root)
    p["marker"].write_text(json.dumps({"commit": git(WORKTREE, "rev-parse", "HEAD"), "ingestions": report}, indent=2) + "\n", encoding="utf8")
    return {"staged": str(p["staging"]), **json.loads(p["marker"].read_text(encoding="utf8"))}


def replace_with_retry(source, target, seconds=600, pause=0.25):
    """Windows refuses to replace a file another process has open; nothing has changed until this succeeds."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            require(time.monotonic() < deadline, "the live catalogue stayed open in another process")
            time.sleep(pause)


def preconditions(root, commit):
    p = paths(root)
    git(root, "fetch", "--quiet", "origin")
    main, origin = git(root, "rev-parse", "main"), git(root, "rev-parse", "origin/main")
    ancestor = lambda older, newer: subprocess.call(["git", "-C", str(root), "merge-base", "--is-ancestor", older, newer]) == 0
    # From the shared checkout, main already holds the commits and may be ahead of origin; from a worktree it must be level.
    require(git(root, "rev-parse", "--abbrev-ref", "HEAD") == "main" and (main == origin or (root == WORKTREE and ancestor(origin, main))),
            "shared checkout must be on main and level with origin/main, or ahead of it when run from that checkout")
    require(ancestor(main, commit), "the commit does not continue from main; rebase the integration worktree")
    changed = git(root, "diff", "--name-only", origin, commit).splitlines()
    require(not [c for c in changed if c.split("/")[0] in WEB_PATHS], "the commit touches website inputs")
    require(not changed or git(root, "status", "--porcelain", "--", *changed) == "","the shared checkout has local changes in files this commit updates")
    sources = {"source:" + Path(c).stem for c in changed if c.startswith("database/research/ingestions/")}
    with closing(sqlite3.connect((root / ".local/coordination.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)) as claims:
        held = {r[0] for r in claims.execute("SELECT resource FROM claims")}
    require("release" not in held, "a release is in progress")
    require(not sources & held, "a source being ingested is claimed: " + ", ".join(sorted(sources & held)))
    require(p["marker"].is_file() and json.loads(p["marker"].read_text(encoding="utf8"))["commit"] == commit, "stage this exact commit first")
    return changed


def swap(root, push=False):
    p = paths(root)
    commit = git(WORKTREE, "rev-parse", "HEAD")
    preconditions(root, commit)
    verify(p["staging"], root)
    with open(p["lock"], "x", encoding="utf8") as lock:
        lock.write(commit + "\n")
    try:
        preconditions(root, commit)
        p["previous"].unlink(missing_ok=True)
        os.link(p["live"], p["previous"])
        replace_with_retry(p["staging"], p["live"])
        if subprocess.call(["git", "-C", str(root), "merge", "--ff-only", "--quiet", commit]) != 0:
            replace_with_retry(p["previous"], p["live"])
            raise SystemExit("Cut-over rolled back: fast-forward failed")
        shutil.copyfile(p["staging"].parent / "catalog-audit.json", p["live"].parent / "catalog-audit.json")
        checks = {}
        for module in ("research.catalog", "research.ingest"):
            checks[module] = subprocess.run([sys.executable, "-m", module, "check"], cwd=root, capture_output=True, text=True).returncode
        require(not any(checks.values()), f"post-swap checks failed {checks}; previous catalogue kept at {p['previous']}")
        for record in ingest.load_registry(root / "research/ingestions"):
            for name in ("candidate.svg", "revision.json"):
                os.chmod(p["submissions"] / record["source_sha256"] / record["submission_id"] / name, stat.S_IREAD)
        site = refresh_site(root)
        dataset = None
        if push:
            subprocess.check_call(["git", "-C", str(root), "push", "--quiet", "origin", "main"])
            dataset = subprocess.run([sys.executable, "scripts/hub_dataset.py", "publish", str(p["staging"].parent / "hub")], cwd=root, capture_output=True, text=True).returncode == 0
        p["previous"].unlink(missing_ok=True)
        shutil.rmtree(p["staging"].parent, ignore_errors=True)
    finally:
        p["lock"].unlink(missing_ok=True)
    with closing(catalog.connect_readonly(p["live"])) as db:
        return {"commit": commit, "pushed": push, "site_refreshed": site, "dataset_published": dataset, "main": git(root, "rev-parse", "main"), **ingest.summary(db)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["stage", "swap"])
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    root = shared_root()
    print(json.dumps(stage(root) if args.action == "stage" else swap(root, args.push), indent=2))


if __name__ == "__main__":
    main()
