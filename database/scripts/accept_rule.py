"""Accept or reject candidate figures from AWS answers and shape features, in place of a contact-sheet review.

    python accept_rule.py candidates <ranked json> <work dir> [workers]
    python accept_rule.py fit <work dir> [model id]...
    python accept_rule.py write <ranked json> <work dir> <out ranked json> [workers]

candidates: lists every candidate of the sheet-labelled plates (review.json without "method"), of unreviewed solid
plates (rule-eligible components, single.json) and of thin-line plates (groups.json), with shape features
(<work dir>/features.json) and the lists mantle_review.py reads. Ask both models the group question twice
(<work dir>/normal and <work dir>/strict, MANTLE_VARIANT=strict for the second).
fit: with model ids, only those models' answers are used, on the candidates all of them answered (the default is
Qwen3-VL and Kimi, which the writing step needs); the rule goes to rule-<n models>.json. Logistic regression and boosted trees on the sheet labels, leave-one-plate-out; the operating point is the largest
recall with precision of at least 0.85. Writes <work dir>/rule.json and scores.json.
write: review.json (with "method") for unreviewed plates, specs for kept groups, audit.txt and the ranking. Only where
fit met the aim; a review.json without "method" is never touched. Needs numpy, scipy and Pillow.
"""
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy import ndimage, optimize
from scipy.spatial import ConvexHull

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_trace as at  # noqa: E402
import group_specs as gs  # noqa: E402
import group_strokes  # noqa: E402

PRECISION, RECALL = .85, .4
VERDICTS = ("figure", "part", "annotation", "several", "natural")
MOTIFS = {"boat": ("boat", "ship"), "human": ("human", "person", "man", "anthropomorph", "warrior"), "animal": ("animal", "deer", "elk", "horse", "bird", "fish", "reindeer", "bull", "dog", "snake", "serpent"),
          "round": ("cup", "circle", "ring", "disc", "dot", "wheel", "sun", "spiral", "oval"), "foot": ("foot", "sole", "hand"),
          "line": ("line", "stroke", "curve", "arc", "bar", "crack", "scratch"), "text": ("text", "number", "letter", "digit", "arrow", "scale", "frame"),
          "none": ("unknown", "none", "unclear", "fragment", "noise", "texture", "")}
QUESTIONS = ("normal", "strict")


def labels_of(folder):
    """{component id: kept} from a contact-sheet review, or None."""
    review = folder / "review.json"
    if not review.exists():
        return None
    review = gs.read(review)
    if "method" in review:
        return None
    rejected = {int(i) for i in review.get("reject", {})}
    kept = set(gs.read(folder / "spec.json").get("eligible", [])) - rejected
    return {**{i: 0 for i in rejected}, **{i: 1 for i in kept}}


def shape(mask, width, plate_side, plate_area):
    pixels = int(mask.sum())
    h, w = mask.shape
    padded = np.pad(mask, 1)
    edge = padded & ~ndimage.binary_erosion(padded)
    ys, xs = np.nonzero(edge)
    corners = np.concatenate([np.c_[xs + dx, ys + dy] for dx in (0, 1) for dy in (0, 1)])
    py, px = np.nonzero(mask)
    spread = np.linalg.eigvalsh(np.cov(np.stack([px, py]).astype(float)) + np.eye(2) / 12) if pixels > 2 else np.ones(2)
    stroke = group_strokes.stroke_width(padded)
    return {"area": np.log(w * h / plate_area), "ink": np.log(pixels / plate_area), "fill": pixels / (w * h),
            "solidity": pixels / ConvexHull(corners).volume, "edge": float(edge.sum()) / pixels, "elong": np.log(np.sqrt(spread[1] / spread[0])),
            "hole": np.log(ndimage.binary_fill_holes(mask).sum() / pixels), "stroke_rel": np.log(stroke / plate_side), "stroke_plate": stroke / width,
            "size_strokes": np.log(max(w, h) / stroke), "ratio": np.log(max(w, h) / min(w, h)), "px_side": np.log(max(w, h))}


def plate_candidates(item):
    folder, kind = item
    try:
        info, image, labels, components, left_out = group_strokes.load(folder)
        boxes = {c["id"]: c["bbox"] for c in components}
        if kind == "thin":
            listed = gs.read(folder / "groups.json")["candidates"]
        else:
            known = labels_of(folder) if kind == "labelled" else None
            ids = sorted(known) if known is not None else gs.read(folder / "spec.json").get("eligible", [])
            listed = [{"ids": [i], "bbox": boxes[i], "pixels": components[i - 1]["pixels"]} for i in ids]
            (folder / "single.json").write_text(json.dumps({"source_id": info["source_id"], "candidates": listed}) + "\n", encoding="utf8")
        width = group_strokes.stroke_width(labels[::2, ::2] if max(labels.shape) > 6000 else labels) * (2 if max(labels.shape) > 6000 else 1)
        thin = at.thin_line_plate(components, labels, set(at.isolated_figures(components, labels, left_out)))
        known = labels_of(folder) if kind == "labelled" else None
        rows = {}
        for c in listed:
            x0, y0, x1, y1 = c["bbox"]
            mask = np.isin(labels[y0:y1, x0:x1], c["ids"])
            rows[f"{folder.name}/{gs.key(c)}"] = {"folder": folder.as_posix(), "source_id": info["source_id"], "kind": kind, "ids": c["ids"],
                                                  "label": None if known is None else known.get(c["ids"][0]),
                                                  "shape": {**shape(mask, width, max(labels.shape), labels.size), "members": np.log(len(c["ids"])), "thin_plate": float(thin),
                                                            "plate_stroke": np.log(width / max(labels.shape)), "plate_count": np.log(len(listed))}}
        return rows, None
    except (Exception, SystemExit) as error:
        return {}, f"{folder.name}: {error}"[:160]


def candidates(ranked, work, workers):
    why = gs.blocked()
    batch = Path(gs.read(ranked)[0]["folder"]).parent
    todo = [(f, "labelled") for f in sorted(p.parent for p in batch.glob("*/review.json")) if labels_of(f)]
    thin, solid = [], []
    for entry in gs.read(ranked):
        folder = Path(entry["folder"])
        if why(folder):
            continue
        if entry["flag"] == "thin_lines" and (folder / "groups.json").exists():
            thin.append((folder, "thin"))
        elif entry["flag"] is None and entry["eligible_v2"] > 0:
            solid.append((folder, "solid"))
    thin.sort(key=lambda t: -len(gs.read(t[0] / "groups.json")["candidates"]))
    todo += thin + solid
    features, errors = {}, []
    with ProcessPoolExecutor(workers) as executor:
        for rows, error in executor.map(plate_candidates, todo):
            features.update(rows)
            errors += [error] if error else []
    work.mkdir(parents=True, exist_ok=True)
    (work / "features.json").write_text(json.dumps(features), encoding="utf8")
    for name, kinds in (("single", ("labelled", "solid")), ("groups", ("thin",))):
        mine = {k: v for k, v in features.items() if v["kind"] in kinds}
        (work / f"{name}.only.json").write_text(json.dumps(list(mine)), encoding="utf8")
        (work / f"{name}.folders.txt").write_text(chr(10).join(dict.fromkeys(v["folder"] for v in mine.values())), encoding="utf8")
    count = {kind: sum(v["kind"] == kind for v in features.values()) for kind in ("labelled", "solid", "thin")}
    print(json.dumps({"plates": len(todo), "candidates": count, "labelled_kept": sum(v["label"] == 1 for v in features.values()), "errors": errors[:3], "failed": len(errors)}))


def load_answers(work):
    out, used = {}, {}
    for question in QUESTIONS:
        for log in sorted((work / question).glob("answers.*.jsonl")):
            model = log.name[len("answers."):-len(".jsonl")]
            total = used.setdefault(model, [0, 0])
            for row in map(json.loads, log.read_text(encoding="utf8").splitlines()):
                out.setdefault((row["source_id"], row["path_id"]), {})[question, model] = row["answer"]
                total[0] += row["prompt_tokens"]
                total[1] += row["completion_tokens"]
    return out, used


def matrix(features, got, models):
    """Candidates that have all four answers, with their feature vectors."""
    keys, rows = [], []
    slots = [(q, m) for q in QUESTIONS for m in models]
    share = {}
    for k, v in features.items():
        answers = got.get((v["source_id"], k.split("/")[1]), {})
        if all(s in answers and answers[s].get("verdict") != "error" for s in slots):
            share.setdefault(v["folder"], []).append(sum(answers[s].get("verdict") == "figure" for s in slots) / 4)
    for k, v in features.items():
        answers = got.get((v["source_id"], k.split("/")[1]), {})
        if not all(s in answers and answers[s].get("verdict") != "error" for s in slots):
            continue
        row, words = [], []
        for slot in slots:
            a = answers[slot]
            verdict, motif = str(a.get("verdict")), str(a.get("motif") or "").lower()
            try:
                confidence = float(a.get("confidence") or 0)
            except (TypeError, ValueError):
                confidence = 0.0
            row += [float(verdict == x) for x in VERDICTS]
            row += [confidence * (verdict == "figure"), confidence * (verdict != "figure")]
            kind = next((name for name, stems in MOTIFS.items() if any(s and s in motif for s in stems) or motif in stems), "other")
            row += [float(kind == name) for name in (*MOTIFS, "other")]
            words.append(kind)
        figures = sum(str(answers[s].get("verdict")) == "figure" for s in slots)
        row += [float(figures == n) for n in range(len(slots) + 1)]
        for q in range(len(QUESTIONS)):
            said = words[q * len(models):(q + 1) * len(models)]
            row += [float(len(models) > 1 and len(set(said)) == 1 and said[0] not in ("none", "other"))]
        row += [float(np.mean(share[v["folder"]]))]
        row += [v["shape"][name] for name in sorted(v["shape"])]
        keys.append(k)
        rows.append(row)
    return keys, np.array(rows, float)


def logistic(X, y, Z, penalty=3.0):
    mean, std = X.mean(0), X.std(0) + 1e-9
    A, B = (np.c_[np.ones(len(M)), (M - mean) / std] for M in (X, Z))

    def loss(w):
        s = A @ w
        p = 1 / (1 + np.exp(-s))
        return np.sum(np.logaddexp(0, s) - y * s) + penalty * w[1:] @ w[1:] / 2, A.T @ (p - y) + penalty * np.r_[0, w[1:]]

    w = optimize.minimize(loss, np.zeros(A.shape[1]), jac=True, method="L-BFGS-B").x
    return 1 / (1 + np.exp(-B @ w))


def boosted(X, y, Z, rounds=250, rate=.04, depth=3, leaf=15):
    """Gradient-boosted shallow trees on quantile bins; deterministic."""
    cuts = [np.unique(np.quantile(X[:, j], np.linspace(.03, .97, 24))) for j in range(X.shape[1])]
    bx = np.stack([np.searchsorted(c, X[:, j]) for j, c in enumerate(cuts)], 1)
    bz = np.stack([np.searchsorted(c, Z[:, j]) for j, c in enumerate(cuts)], 1)
    bins = 26
    offset = bx + bins * np.arange(X.shape[1])
    base = np.log(y.mean() / (1 - y.mean()))
    fx, fz = np.full(len(X), base), np.full(len(Z), base)
    for _ in range(rounds):
        p = 1 / (1 + np.exp(-fx))
        g, h = y - p, p * (1 - p)
        nodes = [(np.arange(len(X)), np.arange(len(Z)), 0)]
        while nodes:
            ix, iz, level = nodes.pop()
            split = None
            if level < depth and len(ix) >= 2 * leaf:
                flat = offset[ix].ravel()
                size = bins * X.shape[1]
                G, H, N = (np.bincount(flat, np.repeat(weight[ix], X.shape[1]), size).reshape(-1, bins).cumsum(1) for weight in (g, h, np.ones(len(X))))
                gt, ht, nt = G[:, -1:], H[:, -1:], N[:, -1:]
                gain = G ** 2 / (H + 1) + (gt - G) ** 2 / (ht - H + 1) - gt ** 2 / (ht + 1)
                gain[(N < leaf) | (nt - N < leaf)] = -1
                j, cut = np.unravel_index(np.argmax(gain), gain.shape)
                if gain[j, cut] > 1e-6:
                    split = (j, cut)
            if split:
                j, cut = split
                nodes.append((ix[bx[ix, j] <= cut], iz[bz[iz, j] <= cut], level + 1))
                nodes.append((ix[bx[ix, j] > cut], iz[bz[iz, j] > cut], level + 1))
            else:
                value = rate * g[ix].sum() / (h[ix].sum() + 1)
                fx[ix] += value
                fz[iz] += value
    return 1 / (1 + np.exp(-fz))


MODELS = {"logistic": logistic, "boosted trees": boosted}


def held_out(job):
    name, X, y, train, test = job
    return test, MODELS[name](X[train], y[train], X[test])


def operating_point(scores, y):
    order = np.argsort(-scores)
    precision = np.cumsum(y[order]) / np.arange(1, len(y) + 1)
    recall = np.cumsum(y[order]) / y.sum()
    ok = np.flatnonzero((precision >= PRECISION) & (np.arange(1, len(y) + 1) >= 30))
    best = int(ok.max()) if ok.size else None
    pairs = {f"recall {r}": round(float(precision[np.searchsorted(recall, r)]), 3) for r in (.2, .3, .4, .5, .6, .7)}
    if best is None:
        return None, 0.0, 0.0, pairs
    return float(scores[order][best]), float(precision[best]), float(recall[best]), pairs


DEFAULT_MODELS = ["moonshotai.kimi-k2.5", "qwen.qwen3-vl-235b-a22b-instruct"]


def fit(work, models=None):
    features = gs.read(work / "features.json")
    got, used = load_answers(work)
    models = sorted(models or DEFAULT_MODELS)
    used = {m: used[m] for m in models}
    keys, X = matrix(features, got, models)
    train = np.array([features[k]["label"] is not None for k in keys])
    y = np.array([features[k]["label"] or 0 for k in keys], float)
    plate = np.array([k.split("/")[0] for k in keys])
    report = {"models": models, "labelled": int(train.sum()), "kept": int(y[train].sum()), "plates": len(set(plate[train])), "tokens": used}
    best = None
    with ProcessPoolExecutor(6) as executor:
        for name in MODELS:
            scores = np.zeros(len(keys))
            jobs = [(name, X, y, train & (plate != p), train & (plate == p)) for p in sorted(set(plate[train]))]
            for test, value in executor.map(held_out, jobs):
                scores[test] = value
            threshold, precision, recall, pairs = operating_point(scores[train], y[train])
            report[name] = {"threshold": threshold, "precision": round(precision, 3), "recall": round(recall, 3), "precision_at": pairs}
            if threshold is not None and (best is None or recall > best[0]):
                best = (recall, precision, name, threshold, scores)
    # simple answer-only baselines, for comparison
    slot = {q: [got[features[k]["source_id"], k.split("/")[1]] for k in keys] for q in QUESTIONS}
    for question in QUESTIONS:
        said = np.array([all(a[question, m].get("verdict") == "figure" for m in models) for a in slot[question]])
        report[f"both figure, {question}"] = {"precision": round(float(y[train & said].mean()), 3), "recall": round(float(y[train & said].sum() / y[train].sum()), 3)}
    if best:
        recall, precision, name, threshold, held = best
        everything = MODELS[name](X[train], y[train], X)
        value = np.where(train, held, everything)
        (work / ("scores.json" if models == sorted(DEFAULT_MODELS) else f"scores-{'+'.join(m.split('.')[0] for m in models)}.json")).write_text(json.dumps({k: float(s) for k, s in zip(keys, value)}), encoding="utf8")
        own = work / "own-group-labels.json"
        if own.exists():
            mine = gs.read(own)
            judged = [(mine[k], float(s)) for k, s in zip(keys, everything) if k in mine]
            kept = [real for real, s in judged if s >= threshold]
            report["own group labels"] = {"judged": len(judged), "kept": len(kept), "precision": round(sum(kept) / max(len(kept), 1), 3), "recall": round(sum(kept) / max(sum(r for r, _ in judged), 1), 3)}
        report["chosen"] = {"model": name, "threshold": threshold, "precision": round(precision, 3), "recall": round(recall, 3), "met": recall >= RECALL}
    (work / ("rule.json" if models == sorted(DEFAULT_MODELS) else f"rule-{'+'.join(m.split('.')[0] for m in models)}.json")).write_text(json.dumps(report, indent=1) + "\n", encoding="utf8")
    print(json.dumps(report))


def write(ranked, work, out, workers):
    report = gs.read(work / "rule.json")
    chosen = report.get("chosen")
    if not chosen or not chosen["met"]:
        raise SystemExit("The aim was not met; nothing written")
    features, scores = gs.read(work / "features.json"), gs.read(work / "scores.json")
    why = gs.blocked()
    own = report.get("own group labels")
    # kept groups of thin-line plates are written only if the rule also holds on groups
    groups_ok = bool(own) and own["precision"] >= PRECISION
    plates = {}
    for k, v in features.items():
        if v["kind"] != "labelled" and k in scores and (v["kind"] == "solid" or groups_ok):
            plates.setdefault(v["folder"], []).append((v["ids"], scores[k], v["kind"]))
    models = " + ".join(report["models"])
    method = (f"{chosen['model']} on the answers of both AWS models (group question, normal and strict) and shape features, threshold {chosen['threshold']:.3f}; "
              f"precision {chosen['precision']:.2f}, recall {chosen['recall']:.2f} against contact-sheet labels, leave-one-plate-out")

    def one(item):
        folder, listed = Path(item[0]), item[1]
        existing = folder / "review.json"
        if why(folder) or (existing.exists() and "method" not in gs.read(existing)):
            return None
        kept = [ids for ids, score, _ in listed if score >= chosen["threshold"]]
        reject = {}
        if listed[0][2] == "thin":
            if not kept:
                return None
            try:
                count = gs.apply_groups(folder, kept)
            except ValueError as error:
                return {"folder": str(folder), "error": str(error)}
        else:
            reject = {str(min(ids)): f"rule score {score:.2f}" for ids, score, _ in listed if score < chosen["threshold"]}
            count = len(kept)
        existing.write_text(json.dumps({"model": models, "method": method, "tiles": 0, "reject": reject}, indent=1) + "\n", encoding="utf8")
        if kept:
            names = sorted(min(ids) for ids in kept)
            audit = random.Random(folder.name).sample(names, max(1, round(.02 * len(names))))
            (folder / "audit.txt").write_text(" ".join(map(str, sorted(audit))) + "\n", encoding="utf8")
        return {"source_id": gs.read(folder / "inspect/components.json")["source_id"], "folder": str(folder), "paths": gs.read(folder / "row.json").get("paths", 0),
                "eligible_v2": count, "flag": ""}

    with ThreadPoolExecutor(workers) as executor:
        results = [r for r in executor.map(one, sorted(plates.items())) if r]
    failed = [r for r in results if "error" in r]
    rows = sorted((r for r in results if "error" not in r and r["eligible_v2"]), key=lambda r: (-r["eligible_v2"], r["source_id"]))
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    print(json.dumps({"groups_written": groups_ok, "plates": len(rows), "candidates": sum(r["eligible_v2"] for r in rows), "failed": len(failed), "errors": failed[:2],
                      "top": [[r["source_id"], r["eligible_v2"]] for r in rows[:10]]}, ensure_ascii=False))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "candidates":
        candidates(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 6)
    elif mode == "fit":
        fit(Path(sys.argv[2]), sys.argv[3:])
    elif mode == "write":
        write(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 4)
    else:
        raise SystemExit(__doc__)
