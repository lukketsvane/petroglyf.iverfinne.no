"""Objective evaluation rubric for Petroglyf embeddings & web similarity artifacts (SPEC §6.1)."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
SIMILARITY_DIR = VECTOR_DATA_DIR / "similarity"
RESULTS_DIR = REPO_ROOT / "database" / "research" / "results" / "vector-similarity-v4"
LOCAL_DIR = REPO_ROOT / "database" / ".local" / "vector-similarity-v4"

POLICY_RE = re.compile(
    r"\b(?:creative\s+commons|cc\s*by(?:\s*-?[a-z0-9.]+)*|cc0|contributor\s*:|licen[cs]e[ds]?|attribution)\b|europeana",
    re.I,
)
CLASSIFIED_CATS = {"animal", "human", "ship", "symbol"}


def _l2_norm(arr: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-8)
    return (arr / norms).astype(np.float32)


def _stratified_sample_indices(records: list[list[Any]], n_eval: int = 500, seed: int = 42) -> np.ndarray:
    n = len(records)
    if n <= n_eval:
        return np.arange(n, dtype=np.int32)
    rng = np.random.default_rng(seed)
    by_grp: dict[str, list[int]] = defaultdict(list)
    for i, rec in enumerate(records):
        by_grp[str(rec[2])].append(i)
    chosen: set[int] = set()
    for grp, idxs in sorted(by_grp.items()):
        chosen.add(int(rng.choice(idxs)))
    rem = n_eval - len(chosen)
    if rem > 0:
        pool = [i for i in range(n) if i not in chosen]
        extra = rng.choice(pool, size=min(rem, len(pool)), replace=False).tolist()
        chosen.update(int(x) for x in extra)
    elif len(chosen) > n_eval:
        chosen = set(rng.choice(sorted(chosen), size=n_eval, replace=False).tolist())
    return np.array(sorted(chosen), dtype=np.int32)


def _infer_categories_from_web_metadata(records: list[list[Any]]) -> list[str]:
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import vector_similarity_walk as vsw

    vmeta_path = VECTOR_DATA_DIR / "metadata.json.gz"
    vmeta_items: dict[str, list[Any]] = {}
    families: list[str] = []
    classes: list[str] = []
    if vmeta_path.exists():
        vm = json.loads(gzip.decompress(vmeta_path.read_bytes()).decode("utf-8"))
        vmeta_items = vm.get("items", {})
        families = vm.get("families", [])
        classes = vm.get("classes", [])

    cats: list[str] = []
    for rec in records:
        rec_id, label, group = str(rec[0]), str(rec[1]), str(rec[2])
        pq_row = None
        row = vmeta_items.get(rec_id)
        if row:
            fam = families[row[3]] if isinstance(row[3], int) and 0 <= row[3] < len(families) else ""
            cls = classes[row[4]] if isinstance(row[4], int) and 0 <= row[4] < len(classes) else ""
            if fam or cls:
                pq_row = {"motif_family": fam, "motif_class": cls}
        cats.append(vsw._infer_category(rec_id, label, group, pq_row, None))
    return cats


def evaluate(
    local_dir: Path = LOCAL_DIR,
    results_dir: Path = RESULTS_DIR,
    similarity_dir: Path = SIMILARITY_DIR,
    seed: int = 42,
) -> dict[str, Any]:
    failures: list[str] = []

    index_data = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
    records = index_data["records"]
    n = int(index_data["total"])
    g = len(index_data["groups"])
    if n != len(records):
        failures.append(f"index.total ({n}) != len(index.records) ({len(records)})")

    expected_sha = hashlib.sha256("\n".join(str(r[0]) for r in records).encode("utf-8")).hexdigest()

    # 1. Summary & Manifest Completeness / Alignment
    summary_path = results_dir / "summary.json"
    manifest_path = similarity_dir / "manifest.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if summary.get("total_vectors") != n:
        failures.append(f"summary.total_vectors ({summary.get('total_vectors')}) != index.total ({n})")
    if summary.get("group_count") != g:
        failures.append(f"summary.group_count ({summary.get('group_count')}) != len(index.groups) ({g})")
    if summary.get("empty_masks") != 0:
        failures.append(f"summary.empty_masks ({summary.get('empty_masks')}) != 0")
    if summary.get("nan_count") != 0:
        failures.append(f"summary.nan_count ({summary.get('nan_count')}) != 0")

    if manifest.get("total") != n:
        failures.append(f"manifest.total ({manifest.get('total')}) != index.total ({n})")
    if manifest.get("ids_sha256") != expected_sha:
        failures.append("manifest.ids_sha256 mismatch with index.records IDs")

    # Embeddings binary check
    emb_path = similarity_dir / manifest["embeddings"]["file"]
    emb_gz_bytes = emb_path.stat().st_size
    emb_raw = gzip.decompress(emb_path.read_bytes())
    if len(emb_raw) != n * 64:
        failures.append(f"embeddings raw byte length {len(emb_raw)} != {n * 64}")
    emb_i8 = np.frombuffer(emb_raw, dtype=np.int8).reshape(n, 64)
    emb64_i8_norm = _l2_norm(emb_i8.astype(np.float32))
    zero_i8_rows = int((np.linalg.norm(emb_i8.astype(np.float32), axis=1) == 0).sum())
    if zero_i8_rows > 0:
        failures.append(f"embeddings-64d-int8 contains {zero_i8_rows} zero-norm rows")

    # PCA model check
    pca_path = similarity_dir / manifest["pca_model"]["file"]
    pca_gz_bytes = pca_path.stat().st_size
    pca_raw = gzip.decompress(pca_path.read_bytes()).decode("utf-8")
    pca_obj = json.loads(pca_raw)
    if pca_obj.get("input_dim") != 2094 or pca_obj.get("dim") != 64:
        failures.append("pca-64d.json.gz input_dim/dim mismatch")
    if len(pca_obj.get("desc_mean", [])) != 46 or len(pca_obj.get("desc_std", [])) != 46:
        failures.append("pca-64d.json.gz desc_mean/desc_std length != 46")
    if len(pca_obj.get("pca_mean", [])) != 2094:
        failures.append("pca-64d.json.gz pca_mean length != 2094")
    comp_bytes = base64.b64decode(pca_obj["components_i16_b64"])
    if len(comp_bytes) != 64 * 2094 * 2:
        failures.append(f"pca-64d components_i16 byte length {len(comp_bytes)} != {64 * 2094 * 2}")

    # Shards check
    shard_size = int(manifest["shard_size"])
    expected_shards = int(math.ceil(n / shard_size))
    shards_meta = manifest.get("shards", [])
    if len(shards_meta) != expected_shards:
        failures.append(f"shard count {len(shards_meta)} != ceil({n}/{shard_size})={expected_shards}")

    max_shard_bytes = 0
    seen_rows = 0
    self_loops = 0
    bad_scores = 0
    bad_indices = 0
    top1_idx = np.empty(n, dtype=np.int32)
    top5_idx = np.full((n, 5), -1, dtype=np.int32)
    top5_cos = np.zeros((n, 5), dtype=np.float32)

    policy_hits: list[str] = []
    for label, text in [("manifest.json", manifest_path.read_text(encoding="utf-8")), ("pca-64d.json.gz", pca_raw)]:
        m = POLICY_RE.search(text)
        if m:
            policy_hits.append(f"{label}: {m.group(0)}")

    for s_idx, sm in enumerate(shards_meta):
        sp = similarity_dir / sm["file"]
        sz = sp.stat().st_size
        max_shard_bytes = max(max_shard_bytes, sz)
        s_raw = gzip.decompress(sp.read_bytes()).decode("utf-8")
        m = POLICY_RE.search(s_raw)
        if m:
            policy_hits.append(f"{sm['file']}: {m.group(0)}")
        rows = json.loads(s_raw)
        if len(rows) != sm["count"] or sm["offset"] != seen_rows:
            failures.append(f"shard {sm['file']} offset/count mismatch")
        for r_off, nbs in enumerate(rows):
            qi = seen_rows + r_off
            if not nbs:
                failures.append(f"empty neighbor list at index {qi}")
                continue
            top1_idx[qi] = int(nbs[0][0])
            for k_i, tup in enumerate(nbs):
                nb, comb_q, cos_q, siou_q, chamf_q = tup
                if nb == qi:
                    self_loops += 1
                if nb < 0 or nb >= n:
                    bad_indices += 1
                for qv in (comb_q, cos_q, siou_q, chamf_q):
                    if not (0 <= qv <= 1000):
                        bad_scores += 1
                if k_i < 5:
                    top5_idx[qi, k_i] = int(nb)
                    top5_cos[qi, k_i] = float(cos_q) / 1000.0
        seen_rows += len(rows)

    if seen_rows != n:
        failures.append(f"total shard rows {seen_rows} != {n}")
    if self_loops > 0:
        failures.append(f"detected {self_loops} self-loops in nn shards")
    if bad_indices > 0:
        failures.append(f"detected {bad_indices} out-of-range neighbor indices")
    if bad_scores > 0:
        failures.append(f"detected {bad_scores} out-of-range quantized scores")

    # Policy cleanliness on research results
    for fn in ("summary.json", "cross_corpus_matches.json", "cross_corpus_matches.csv", "near_duplicates.json"):
        fp = results_dir / fn
        if not fp.exists():
            failures.append(f"missing result file: {fp}")
            continue
        m = POLICY_RE.search(fp.read_text(encoding="utf-8"))
        if m:
            policy_hits.append(f"{fn}: {m.group(0)}")
    if policy_hits:
        failures.append(f"policy violations found: {policy_hits[:5]}")

    # Size budgets (embeddings cap scales dynamically per vector for 100k+ corpora)
    max_emb_bytes = max(int(2.8 * 1024 * 1024), int(math.ceil(n * 54.0)))
    if max_shard_bytes > 150 * 1024:
        failures.append(f"max nn shard size {max_shard_bytes} > 153600 bytes")
    if emb_gz_bytes > max_emb_bytes:
        failures.append(f"embeddings-64d-int8.bin.gz size {emb_gz_bytes} > {max_emb_bytes} bytes")
    if pca_gz_bytes > 600 * 1024:
        failures.append(f"pca-64d.json.gz size {pca_gz_bytes} > 614400 bytes")

    # 2. Variance & Quantization Fidelity
    pca_state = np.load(local_dir / "pca_64d_state.npz")
    evr_128 = float(pca_state["evr_128"])
    evr_64 = float(pca_state["evr_64"])
    if evr_128 < 0.95:
        failures.append(f"128-D EVR {evr_128:.4f} < 0.95")
    if evr_64 < 0.90:
        failures.append(f"64-D EVR {evr_64:.4f} < 0.90")

    emb_128d = np.load(local_dir / "emb_128d.npy")
    if emb_128d.shape != (n, 128):
        failures.append(f"emb_128d shape {emb_128d.shape} != ({n}, 128)")
    if np.isnan(emb_128d).any():
        failures.append("emb_128d contains NaN")
    emb64_f32 = _l2_norm(emb_128d[:, :64])

    eval_idx = _stratified_sample_indices(records, n_eval=500, seed=seed)
    r_idx = np.arange(len(eval_idx))[:, None]

    # Compute each similarity matrix sequentially to keep peak RAM low at 100k+ scale
    sims_128 = emb_128d[eval_idx] @ emb_128d.T
    sims_128[np.arange(len(eval_idx)), eval_idx] = -np.inf
    top50_128 = np.argpartition(sims_128, kth=n - 50, axis=1)[:, -50:]
    top50_128 = top50_128[r_idx, np.argsort(-sims_128[r_idx, top50_128], axis=1)]
    del sims_128

    sims_64f = emb64_f32[eval_idx] @ emb64_f32.T
    sims_64f[np.arange(len(eval_idx)), eval_idx] = -np.inf
    top10_64f = np.argpartition(sims_64f, kth=n - 10, axis=1)[:, -10:]
    del sims_64f

    sims_64i = emb64_i8_norm[eval_idx] @ emb64_i8_norm.T
    sims_64i[np.arange(len(eval_idx)), eval_idx] = -np.inf
    top50_64i = np.argpartition(sims_64i, kth=n - 50, axis=1)[:, -50:]
    top50_64i = top50_64i[r_idx, np.argsort(-sims_64i[r_idx, top50_64i], axis=1)]
    del sims_64i

    rec10_64i_vs_64f: list[float] = []
    rec10_64i_vs_128f: list[float] = []
    rec50_64i_vs_128f: list[float] = []
    for row_i in range(len(eval_idx)):
        s64i_10 = set(top50_64i[row_i, :10].tolist())
        s64f_10 = set(top10_64f[row_i].tolist())
        s128_10 = set(top50_128[row_i, :10].tolist())
        s64i_50 = set(top50_64i[row_i].tolist())
        s128_50 = set(top50_128[row_i].tolist())
        rec10_64i_vs_64f.append(len(s64i_10 & s64f_10) / 10.0)
        rec10_64i_vs_128f.append(len(s64i_10 & s128_10) / 10.0)
        rec50_64i_vs_128f.append(len(s64i_50 & s128_50) / 50.0)

    mean_rec10_64i_64f = float(np.mean(rec10_64i_vs_64f))
    mean_rec10_64i_128f = float(np.mean(rec10_64i_vs_128f))
    mean_rec50_64i_128f = float(np.mean(rec50_64i_vs_128f))

    if mean_rec10_64i_64f < 0.95:
        failures.append(f"64-D int8 vs 64-D float32 Recall@10 {mean_rec10_64i_64f:.4f} < 0.95")
    if mean_rec10_64i_128f < 0.75:
        failures.append(f"64-D int8 vs 128-D float32 Recall@10 {mean_rec10_64i_128f:.4f} < 0.75")
    if mean_rec50_64i_128f < 0.85:
        failures.append(f"64-D int8 vs 128-D float32 Recall@50 {mean_rec50_64i_128f:.4f} < 0.85")

    # 3. Semantic Coherence Margin
    nn_npz_path = local_dir / "nn_top12.npz"
    nn_npz = np.load(nn_npz_path, allow_pickle=False) if nn_npz_path.exists() else None
    if nn_npz is not None and "categories" in nn_npz:
        cats = [str(x) for x in nn_npz["categories"].tolist()]
    else:
        cats = _infer_categories_from_web_metadata(records)

    cat_arr = np.array(cats)
    cls_mask = np.isin(cat_arr, sorted(CLASSIFIED_CATS))
    cls_indices = np.where(cls_mask)[0]

    # Top-1 same-category hit rate on classified records (evaluating classified neighbors, plus raw all-neighbor rate)
    cls_hit_num = 0
    cls_hit_den = 0
    raw_hit_num = 0
    intra_top5_sims: list[float] = []

    if nn_npz is not None:
        nn_all_idx = nn_npz["nn_idx"]
        nn_all_cos = nn_npz["nn_cos"]
    else:
        nn_all_idx = top5_idx
        nn_all_cos = top5_cos

    for qi in cls_indices:
        qcat = cats[qi]
        nb1 = int(top1_idx[qi])
        if cats[nb1] == qcat:
            raw_hit_num += 1
        # First classified neighbor in top-12
        for c_i in range(nn_all_idx.shape[1]):
            nb = int(nn_all_idx[qi, c_i])
            if nb >= 0 and cats[nb] in CLASSIFIED_CATS:
                cls_hit_den += 1
                if cats[nb] == qcat:
                    cls_hit_num += 1
                break
        for c_i in range(min(5, nn_all_idx.shape[1])):
            nb = int(nn_all_idx[qi, c_i])
            if nb >= 0 and cats[nb] == qcat:
                intra_top5_sims.append(float(nn_all_cos[qi, c_i]))

    top1_same_cat_cls = float(cls_hit_num / max(1, cls_hit_den))
    top1_same_cat_raw = float(raw_hit_num / max(1, len(cls_indices)))

    # Random cross-category pairs (deterministic)
    rng = np.random.default_rng(seed)
    by_cat = {c: np.where(cat_arr == c)[0] for c in sorted(CLASSIFIED_CATS)}
    nonempty_cats = [c for c, arr in by_cat.items() if len(arr) > 0]
    cross_sims: list[float] = []
    if len(nonempty_cats) >= 2:
        cat_pairs = [(nonempty_cats[a], nonempty_cats[b]) for a in range(len(nonempty_cats)) for b in range(a + 1, len(nonempty_cats))]
        n_rand = 5000
        for r_i in range(n_rand):
            ca, cb = cat_pairs[r_i % len(cat_pairs)]
            ia = int(rng.choice(by_cat[ca]))
            ib = int(rng.choice(by_cat[cb]))
            cross_sims.append(float(np.dot(emb_128d[ia], emb_128d[ib])))

    mean_intra_top5 = float(np.mean(intra_top5_sims)) if intra_top5_sims else 0.0
    mean_rand_cross = float(np.mean(cross_sims)) if cross_sims else 0.0
    coherence_margin = mean_intra_top5 - mean_rand_cross

    if top1_same_cat_cls < 0.55:
        failures.append(f"top-1 same-category hit rate (classified) {top1_same_cat_cls:.4f} < 0.55")
    if coherence_margin < 0.25:
        failures.append(f"semantic coherence margin {coherence_margin:.4f} < 0.25")

    # Discovery & near-duplicate audit metrics
    cm_path = results_dir / "cross_corpus_matches.json"
    nd_path = results_dir / "near_duplicates.json"
    cm_list = json.loads(cm_path.read_text(encoding="utf-8")) if cm_path.exists() else []
    nd_list = json.loads(nd_path.read_text(encoding="utf-8")) if nd_path.exists() else []
    cm_self = sum(1 for m in cm_list if isinstance(m, dict) and m.get("id_a") == m.get("id_b"))
    nd_self = sum(1 for m in nd_list if isinstance(m, dict) and m.get("id_a") == m.get("id_b"))
    if cm_self > 0:
        failures.append(f"cross_corpus_matches.json contains {cm_self} self-pairs")
    if nd_self > 0:
        failures.append(f"near_duplicates.json contains {nd_self} self-pairs")

    report = {
        "status": "PASS" if not failures else "FAIL",
        "corpus": {
            "total": n,
            "groups": g,
            "ids_sha256": expected_sha,
            "classified_count": int(len(cls_indices)),
        },
        "variance_and_quantization": {
            "evr_128": round(evr_128, 6),
            "evr_64": round(evr_64, 6),
            "n_eval": int(len(eval_idx)),
            "recall10_64i_vs_64f": round(mean_rec10_64i_64f, 6),
            "recall10_64i_vs_128f": round(mean_rec10_64i_128f, 6),
            "recall50_64i_vs_128f": round(mean_rec50_64i_128f, 6),
        },
        "semantic_coherence": {
            "top1_same_cat_classified_nb": round(top1_same_cat_cls, 6),
            "top1_same_cat_all_nb": round(top1_same_cat_raw, 6),
            "mean_intra_top5_cos": round(mean_intra_top5, 6),
            "mean_rand_cross_cos": round(mean_rand_cross, 6),
            "coherence_margin": round(coherence_margin, 6),
        },
        "asset_budgets": {
            "shards": len(shards_meta),
            "max_shard_bytes": max_shard_bytes,
            "embeddings_gz_bytes": emb_gz_bytes,
            "embeddings_bytes_per_vec": round(emb_gz_bytes / max(1, n), 3),
            "max_emb_budget_bytes": max_emb_bytes,
            "pca_gz_bytes": pca_gz_bytes,
            "self_loops": self_loops,
            "policy_hits": len(policy_hits),
        },
        "discovery_audit": {
            "cross_corpus_matches": len(cm_list),
            "cross_country_matches": sum(
                1 for m in cm_list
                if isinstance(m, dict) and m.get("country_a") and m.get("country_b") and m.get("country_a") != m.get("country_b")
            ),
            "cross_continent_matches": sum(
                1 for m in cm_list
                if isinstance(m, dict) and m.get("is_cross_continent")
            ),
            "near_duplicate_pairs": len(nd_list),
            "near_duplicate_cross_group": sum(
                1 for m in nd_list if isinstance(m, dict) and m.get("is_cross_group")
            ),
        },
        "failures": failures,
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-dir", type=Path, default=LOCAL_DIR)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--similarity-dir", type=Path, default=SIMILARITY_DIR)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = evaluate(
        local_dir=args.local_dir,
        results_dir=args.results_dir,
        similarity_dir=args.similarity_dir,
        seed=args.seed,
    )
    print(json.dumps(report, indent=2))
    if report["failures"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
