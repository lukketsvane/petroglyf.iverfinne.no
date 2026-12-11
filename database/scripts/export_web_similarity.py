"""Export precomputed embeddings, PCA projection model, and sharded NN lists for the web."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
SIMILARITY_DIR = VECTOR_DATA_DIR / "similarity"
DEFAULT_LOCAL_DIR = REPO_ROOT / "database" / ".local" / "vector-similarity-v4"


def compute_ids_sha256(records: list[list[Any]]) -> str:
    joined = "\n".join(str(rec[0]) for rec in records)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def _q1000(val: float) -> int:
    return max(0, min(1000, int(round(float(val) * 1000.0))))


def _gz_bytes(raw: bytes) -> bytes:
    return gzip.compress(raw, compresslevel=9, mtime=0)


def export_parity_fixture(
    out_path: Path,
    count: int = 50,
    seed: int = 42,
    local_dir: Path = DEFAULT_LOCAL_DIR,
) -> Path:
    """Export a deterministic multi-group sample with Cairo alpha64 + Python features for JS parity tests."""
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import vector_similarity_walk as vsw

    index_data = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
    records = index_data["records"]
    chunks_meta = index_data["chunks"]

    emb_64d_int8 = np.load(local_dir / "emb_64d_int8.npy")

    by_group: dict[str, list[int]] = defaultdict(list)
    for idx, rec in enumerate(records):
        by_group[str(rec[2])].append(idx)

    rng = np.random.default_rng(seed)
    chosen: list[int] = []
    groups_sorted = sorted(by_group.keys())
    if len(groups_sorted) >= count:
        picked_groups = rng.choice(len(groups_sorted), size=count, replace=False)
        for gi in sorted(picked_groups.tolist()):
            chosen.append(int(rng.choice(by_group[groups_sorted[gi]])))
    else:
        for grp in groups_sorted:
            chosen.append(int(rng.choice(by_group[grp])))
        chosen_set = set(chosen)
        pool = [i for i in range(len(records)) if i not in chosen_set]
        need = min(count - len(chosen), len(pool))
        if need > 0:
            chosen.extend(int(x) for x in rng.choice(pool, size=need, replace=False).tolist())
    chosen.sort()

    needed_chunks = {int(records[i][3]) for i in chosen}
    chunk_cache: dict[int, dict[str, list[str]]] = {}
    for ch_idx in needed_chunks:
        raw = gzip.decompress((VECTOR_DATA_DIR / chunks_meta[ch_idx]["file"]).read_bytes()).decode("utf-8")
        chunk_cache[ch_idx] = json.loads(raw)

    samples: list[dict[str, Any]] = []
    for idx in chosen:
        rec_id, _, group, ch_idx = records[idx]
        entry = chunk_cache[int(ch_idx)][rec_id]
        vb = entry[0]
        d = entry[1]
        fr = entry[2] if len(entry) > 2 else "nonzero"

        alpha64, ink_w, ink_h = vsw._rasterize_to_alpha64(vb, d, fr)
        _, _, sil32, signed_chamfer32, _, desc = vsw._extract_features_from_alpha64(
            alpha64, ink_w, ink_h, idx=idx
        )
        samples.append(
            {
                "index": int(idx),
                "id": str(rec_id),
                "group": str(group),
                "viewBox": str(vb),
                "pathD": str(d),
                "fillRule": str(fr),
                "ink_w": float(ink_w),
                "ink_h": float(ink_h),
                "alpha64_b64": base64.b64encode(alpha64.astype(np.uint8).tobytes(order="C")).decode("ascii"),
                "sil32": [round(float(x), 7) for x in sil32.tolist()],
                "signed_chamfer32": [round(float(x), 7) for x in signed_chamfer32.tolist()],
                "desc": [round(float(x), 7) for x in desc.tolist()],
                "emb64_i8": [int(x) for x in emb_64d_int8[idx].tolist()],
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(samples, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path


def export_web_artifacts(
    local_dir: Path = DEFAULT_LOCAL_DIR,
    similarity_dir: Path = SIMILARITY_DIR,
    shard_size: int = 1024,
    nn_k: int = 12,
) -> dict[str, Any]:
    """Export manifest.json, nn-*.json.gz shards, embeddings-64d-int8.bin.gz, and pca-64d.json.gz."""
    index_data = json.loads((VECTOR_DATA_DIR / "index.json").read_text(encoding="utf-8"))
    records = index_data["records"]
    total = int(index_data["total"])
    if total != len(records):
        raise ValueError(f"index.json total ({total}) != len(records) ({len(records)})")

    emb_64d_int8 = np.load(local_dir / "emb_64d_int8.npy")
    if emb_64d_int8.shape != (total, 64) or emb_64d_int8.dtype != np.int8:
        raise ValueError(f"Unexpected emb_64d_int8 shape/dtype: {emb_64d_int8.shape}, {emb_64d_int8.dtype}")

    pca_npz = np.load(local_dir / "pca_64d_state.npz")
    nn_npz = np.load(local_dir / "nn_top12.npz", allow_pickle=False)
    nn_idx = nn_npz["nn_idx"]
    nn_comb = nn_npz["nn_comb"]
    nn_cos = nn_npz["nn_cos"]
    nn_siou = nn_npz["nn_siou"]
    nn_chamf = nn_npz["nn_chamf"]
    if nn_idx.shape[0] != total:
        raise ValueError(f"nn_top12 rows ({nn_idx.shape[0]}) != index.total ({total})")
    if "ids" in nn_npz:
        expected_ids = [str(r[0]) for r in records]
        actual_ids = [str(x) for x in nn_npz["ids"].tolist()]
        if actual_ids != expected_ids:
            raise ValueError("nn_top12.npz IDs do not match index.json ordered records")

    similarity_dir.mkdir(parents=True, exist_ok=True)
    for old_shard in similarity_dir.glob("nn-*.json.gz"):
        old_shard.unlink()

    # 1. Binary int8 embeddings (N x 64 row-major)
    emb_gz = _gz_bytes(emb_64d_int8.astype(np.int8, copy=False).tobytes(order="C"))
    (similarity_dir / "embeddings-64d-int8.bin.gz").write_bytes(emb_gz)

    # 2. Quantized 64-D PCA model (Int16 little-endian weights)
    components_64 = pca_npz["components_64"].astype(np.float32)
    if components_64.shape != (64, 2094):
        raise ValueError(f"Unexpected components_64 shape: {components_64.shape}")
    max_abs = float(np.max(np.abs(components_64)))
    comp_scale = max_abs / 32767.0 if max_abs > 0.0 else 1.0
    comp_i16 = np.rint(np.clip(components_64 / comp_scale, -32767.0, 32767.0)).astype("<i2")
    components_i16_b64 = base64.b64encode(comp_i16.tobytes(order="C")).decode("ascii")

    pca_obj = {
        "version": 1,
        "input_dim": 2094,
        "dim": 64,
        "desc_mean": [round(float(x), 7) for x in pca_npz["desc_mean"].tolist()],
        "desc_std": [round(float(x), 7) for x in pca_npz["desc_std"].tolist()],
        "pca_mean": [round(float(x), 7) for x in pca_npz["pca_mean"].tolist()],
        "comp_scale": float(comp_scale),
        "components_i16_b64": components_i16_b64,
    }
    pca_gz = _gz_bytes(json.dumps(pca_obj, separators=(",", ":")).encode("utf-8"))
    (similarity_dir / "pca-64d.json.gz").write_bytes(pca_gz)

    # 3. Sharded precomputed Top-12 neighbors (0 self-loops)
    n_shards = int(math.ceil(total / shard_size))
    shards_meta: list[dict[str, Any]] = []
    max_shard_bytes = 0
    k_cols = nn_idx.shape[1]

    for s in range(n_shards):
        offset = s * shard_size
        count = min(shard_size, total - offset)
        shard_rows: list[list[list[int]]] = []
        for i in range(offset, offset + count):
            row: list[list[int]] = []
            for c in range(k_cols):
                nb = int(nn_idx[i, c])
                if nb == i or nb < 0 or nb >= total:
                    continue
                row.append(
                    [
                        nb,
                        _q1000(nn_comb[i, c]),
                        _q1000(nn_cos[i, c]),
                        _q1000(nn_siou[i, c]),
                        _q1000(nn_chamf[i, c]),
                    ]
                )
                if len(row) >= nn_k:
                    break
            shard_rows.append(row)

        shard_name = f"nn-{s:03d}.json.gz"
        shard_gz = _gz_bytes(json.dumps(shard_rows, separators=(",", ":")).encode("utf-8"))
        (similarity_dir / shard_name).write_bytes(shard_gz)
        max_shard_bytes = max(max_shard_bytes, len(shard_gz))
        shards_meta.append({"file": shard_name, "offset": offset, "count": count})

    # 4. Manifest
    ids_sha256 = compute_ids_sha256(records)
    manifest = {
        "version": 1,
        "total": total,
        "ids_sha256": ids_sha256,
        "pca_dim": 128,
        "web_dim": 64,
        "nn_k": nn_k,
        "shard_size": shard_size,
        "shards": shards_meta,
        "embeddings": {
            "file": "embeddings-64d-int8.bin.gz",
            "dtype": "int8",
            "dim": 64,
            "count": total,
            "scale": 127,
        },
        "pca_model": {
            "file": "pca-64d.json.gz",
            "input_dim": 2094,
            "dim": 64,
        },
    }
    (similarity_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 5. Deterministic 50-vector reference parity fixture (if Cairo is available)
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import vector_similarity_walk as vsw

    if vsw.cairocffi is not None:
        export_parity_fixture(local_dir / "parity_fixture_50.json", count=50, seed=42, local_dir=local_dir)

    summary = {
        "total": total,
        "ids_sha256": ids_sha256,
        "shards": len(shards_meta),
        "max_shard_bytes": max_shard_bytes,
        "embeddings_bytes": len(emb_gz),
        "pca_bytes": len(pca_gz),
    }
    print(
        f"[web-export] exported {total} vectors across {len(shards_meta)} shards "
        f"(emb={len(emb_gz)}B, pca={len(pca_gz)}B, max_shard={max_shard_bytes}B)"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-dir", type=Path, default=DEFAULT_LOCAL_DIR)
    parser.add_argument("--out-dir", type=Path, default=SIMILARITY_DIR)
    parser.add_argument("--shard-size", type=int, default=1024)
    parser.add_argument("--export-parity", type=Path, default=None, help="Optional path to write 50-vector parity JSON")
    args = parser.parse_args()

    res = export_web_artifacts(local_dir=args.local_dir, similarity_dir=args.out_dir, shard_size=args.shard_size)
    if args.export_parity is not None:
        export_parity_fixture(args.export_parity, count=50, seed=42, local_dir=args.local_dir)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
