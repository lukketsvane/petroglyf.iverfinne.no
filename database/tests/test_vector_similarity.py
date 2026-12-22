import base64
import gc
import gzip
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from scripts import evaluate_similarity as evs
from scripts import export_web_similarity as ews
from scripts import vector_similarity_walk as vsw

REPO_ROOT = Path(__file__).resolve().parents[2]
VECTOR_DATA_DIR = REPO_ROOT / "website" / "public" / "vector-data"
_HAS_CAIRO = vsw.cairocffi is not None


def _make_holed_two_component_alpha() -> np.ndarray:
    """Create a 64x64 uint8 mask with 2 foreground components and 1 enclosed hole."""
    alpha = np.zeros((64, 64), dtype=np.uint8)
    # Component 1: hollow 16x16 square at [10..26, 10..26] with a 6x6 hole [15..21, 15..21]
    alpha[10:26, 10:26] = 255
    alpha[15:21, 15:21] = 0
    # Component 2: solid 8x12 rectangle at [38..46, 36..48]
    alpha[38:46, 36:48] = 255
    return alpha


class VectorSimilarityUnitTests(unittest.TestCase):
    def test_segment_reversals_keep_closed_walk_scores(self):
        rng = np.random.default_rng(23)
        emb = rng.normal(size=(720, 32)).astype(np.float32)
        emb /= np.linalg.norm(emb, axis=1, keepdims=True)
        candidates = np.argsort(-(emb @ emb.T), axis=1)[:, 1:21]
        for n in (37, 615):
            subset = rng.choice(len(emb), n, replace=False)
            walk = vsw.build_smooth_walk(subset, emb, candidates, window=55)
            order = np.array(walk["order_indices"])
            self.assertCountEqual(order, subset)
            self.assertGreater(walk["optimized_mean_adj_sim"], walk["greedy_mean_adj_sim"])
            ordered = emb[order]
            expected = (ordered * np.roll(ordered, -1, axis=0)).sum(axis=1)
            np.testing.assert_allclose(walk["step_sims"], expected, atol=0.0000051)
            self.assertAlmostEqual(walk["optimized_mean_adj_sim"], float(expected.mean()), places=5)

    def test_extract_features_from_alpha64_topology_and_projections(self):
        alpha = _make_holed_two_component_alpha()
        packed, soft64, sil32, signed_chamfer32, mask32, desc = vsw._extract_features_from_alpha64(
            alpha, ink_w=38.0, ink_h=36.0, idx=7
        )

        self.assertEqual(len(packed), 4096 // 8)
        self.assertEqual(soft64.shape, (4096,))
        self.assertEqual(soft64.dtype, np.uint8)
        self.assertEqual(sil32.shape, (1024,))
        self.assertEqual(sil32.dtype, np.float32)
        self.assertEqual(signed_chamfer32.shape, (1024,))
        self.assertEqual(signed_chamfer32.dtype, np.float32)
        self.assertEqual(mask32.shape, (1024,))
        self.assertEqual(desc.shape, (46,))
        self.assertFalse(np.isnan(sil32).any())
        self.assertFalse(np.isnan(signed_chamfer32).any())
        self.assertFalse(np.isnan(desc).any())

        # Topology checks: 2 foreground components, 1 hole -> Euler = 1
        n_fg = desc[4]
        hole_count = desc[5]
        euler = desc[6]
        self.assertAlmostEqual(float(n_fg), 2.0, places=5)
        self.assertAlmostEqual(float(hole_count), 1.0, places=5)
        self.assertAlmostEqual(float(euler), 1.0, places=5)

        # Hu moments: 7 finite values in [-12, 12]
        hu = desc[7:14]
        self.assertEqual(hu.shape, (7,))
        self.assertTrue(np.all(np.isfinite(hu)))
        self.assertTrue(np.all((hu >= -12.0) & (hu <= 12.0)))
        self.assertNotEqual(float(np.abs(hu).sum()), 0.0)

        # Signed chamfer bounds [-1, 1], negative inside foreground, positive outside
        self.assertGreaterEqual(float(signed_chamfer32.min()), -1.0)
        self.assertLessEqual(float(signed_chamfer32.max()), 1.0)
        # Pixel (12, 12) in 64x64 -> (6, 6) in 32x32 is inside solid ring (edt_out == 0, edt_in > 0)
        self.assertLess(float(signed_chamfer32[6 * 32 + 6]), 0.0)
        # Pixel (0, 0) in 32x32 is outside foreground
        self.assertGreater(float(signed_chamfer32[0]), 0.0)

        # sil32 non-negative and positive near foreground
        self.assertGreaterEqual(float(sil32.min()), 0.0)
        self.assertGreater(float(sil32[6 * 32 + 6]), 0.1)

        # proj_h (X bins, indices 14..29) and proj_v (Y bins, indices 30..45)
        mask64 = alpha >= 128
        expected_proj_h = mask64.reshape(64, 16, 4).mean(axis=(0, 2)).astype(np.float32)
        expected_proj_v = mask64.reshape(16, 4, 64).mean(axis=(1, 2)).astype(np.float32)
        np.testing.assert_allclose(desc[14:30], expected_proj_h, atol=1e-6)
        np.testing.assert_allclose(desc[30:46], expected_proj_v, atol=1e-6)

        with self.assertRaises(ValueError):
            vsw._extract_features_from_alpha64(np.zeros((64, 64), dtype=np.uint8), 10.0, 10.0, idx=0)

    def test_build_embedding_with_state_deterministic_and_normalized(self):
        rng = np.random.default_rng(123)
        n = 160
        sil32 = rng.uniform(0.0, 1.0, size=(n, 1024)).astype(np.float32)
        chamf32 = rng.uniform(-1.0, 1.0, size=(n, 1024)).astype(np.float32)
        desc = rng.normal(0.0, 1.0, size=(n, 46)).astype(np.float32)

        emb128_a, emb64_a, state_a = vsw.build_embedding_with_state(sil32, chamf32, desc, n_components=128, seed=42)
        emb128_b, emb64_b, state_b = vsw.build_embedding_with_state(sil32, chamf32, desc, n_components=128, seed=42)

        self.assertEqual(emb128_a.shape, (n, 128))
        self.assertEqual(emb128_a.dtype, np.float32)
        self.assertEqual(emb64_a.shape, (n, 64))
        self.assertEqual(emb64_a.dtype, np.int8)
        self.assertGreaterEqual(int(emb64_a.min()), -127)
        self.assertLessEqual(int(emb64_a.max()), 127)

        norms = np.linalg.norm(emb128_a, axis=1)
        np.testing.assert_allclose(norms, np.ones(n, dtype=np.float32), atol=1e-5)

        self.assertEqual(state_a["desc_mean"].shape, (46,))
        self.assertEqual(state_a["desc_std"].shape, (46,))
        self.assertEqual(state_a["pca_mean"].shape, (2094,))
        self.assertEqual(state_a["components_64"].shape, (64, 2094))
        self.assertGreater(float(state_a["evr_128"]), float(state_a["evr_64"]))

        np.testing.assert_array_equal(emb64_a, emb64_b)
        np.testing.assert_allclose(emb128_a, emb128_b, atol=1e-6)
        np.testing.assert_allclose(state_a["components_64"], state_b["components_64"], atol=1e-6)

    def test_export_web_similarity_and_evaluate_synthetic_corpus(self):
        n = 240
        groups = ["grp-a", "grp-b", "grp-c", "grp-d"]
        cats = ["animal", "human", "ship", "symbol"]

        # Build 4 strongly separated categories, each varying smoothly in a low-rank subspace
        # so PCA <= 64 dims captures >99% of variance and top-50 is invariant to 64D/128D.
        sil32 = np.zeros((n, 1024), dtype=np.float32)
        chamf32 = np.zeros((n, 1024), dtype=np.float32)
        desc = np.zeros((n, 46), dtype=np.float32)
        soft64 = np.zeros((n, 4096), dtype=np.uint8)
        mask32 = np.zeros((n, 1024), dtype=np.uint8)
        records = []
        rec_cats = []

        for i in range(n):
            c_idx = i % 4
            sub = i // 4  # 0..59
            theta = (sub / 59.0) * math.pi
            g = groups[i % len(groups)]
            rec_id = f"syn-{c_idx}-{i:04d}"
            records.append([rec_id, cats[c_idx], g, 0])
            rec_cats.append(cats[c_idx])

            b0 = c_idx * 256
            sil32[i, b0 : b0 + 128] = 1.0 + 0.4 * math.cos(theta)
            sil32[i, b0 + 128 : b0 + 256] = 1.0 + 0.4 * math.sin(theta)
            chamf32[i, b0 : b0 + 128] = -0.7 - 0.2 * math.cos(theta)
            chamf32[i, b0 + 128 : b0 + 256] = -0.7 - 0.2 * math.sin(theta)
            desc[i, c_idx * 10 : c_idx * 10 + 5] = 3.0 + math.cos(theta)
            desc[i, c_idx * 10 + 5 : c_idx * 10 + 10] = 3.0 + math.sin(theta)
            mask32[i, b0 : b0 + 256] = 1
            soft64[i, c_idx * 1024 : (c_idx + 1) * 1024] = 220

        emb128, emb64_i8, pca_state = vsw.build_embedding_with_state(sil32, chamf32, desc, n_components=128, seed=42)
        _, nn_idx, nn_comb, nn_cos, nn_siou, nn_chamf = vsw.compute_reranked_neighbors(
            emb128, soft64, chamf32, mask32, cand_k=50, keep_k=12, batch_size=128
        )

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            vec_dir = root / "vector-data"
            sim_dir = vec_dir / "similarity"
            local_dir = root / "local"
            res_dir = root / "results"
            vec_dir.mkdir(parents=True)
            local_dir.mkdir(parents=True)
            res_dir.mkdir(parents=True)

            index_obj = {
                "total": n,
                "groups": [{"key": g, "label": g, "count": n // len(groups)} for g in groups],
                "chunks": [{"file": "paths-000.json.gz", "count": n}],
                "records": records,
            }
            (vec_dir / "index.json").write_text(json.dumps(index_obj), encoding="utf-8")

            np.save(local_dir / "emb_128d.npy", emb128)
            np.save(local_dir / "emb_64d_int8.npy", emb64_i8)
            np.savez_compressed(local_dir / "pca_64d_state.npz", **pca_state)
            np.savez_compressed(
                local_dir / "nn_top12.npz",
                nn_idx=nn_idx,
                nn_comb=nn_comb,
                nn_cos=nn_cos,
                nn_siou=nn_siou,
                nn_chamf=nn_chamf,
                ids=np.array([r[0] for r in records]),
                categories=np.array(rec_cats),
            )

            # Results JSONs required by evaluate_similarity
            (res_dir / "summary.json").write_text(
                json.dumps({"total_vectors": n, "group_count": len(groups), "empty_masks": 0, "nan_count": 0}),
                encoding="utf-8",
            )
            for fn in ("cross_corpus_matches.json", "cross_corpus_matches.csv", "near_duplicates.json"):
                (res_dir / fn).write_text("[]", encoding="utf-8")

            with mock.patch.object(ews, "VECTOR_DATA_DIR", vec_dir), mock.patch.object(
                ews, "SIMILARITY_DIR", sim_dir
            ), mock.patch.object(ews, "DEFAULT_LOCAL_DIR", local_dir), mock.patch.object(
                ews, "export_parity_fixture"
            ):
                export_summary = ews.export_web_artifacts(
                    local_dir=local_dir, similarity_dir=sim_dir, shard_size=128, nn_k=12
                )

            expected_sha = hashlib.sha256("\n".join(r[0] for r in records).encode("utf-8")).hexdigest()
            self.assertEqual(export_summary["total"], n)
            self.assertEqual(export_summary["ids_sha256"], expected_sha)
            self.assertEqual(export_summary["shards"], math.ceil(n / 128))

            manifest = json.loads((sim_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["version"], 1)
            self.assertEqual(manifest["total"], n)
            self.assertEqual(manifest["ids_sha256"], expected_sha)
            self.assertEqual(len(manifest["shards"]), 2)

            # Verify int16 PCA quantization accuracy
            pca_web = json.loads(gzip.decompress((sim_dir / "pca-64d.json.gz").read_bytes()).decode("utf-8"))
            comp_i16 = np.frombuffer(base64.b64decode(pca_web["components_i16_b64"]), dtype="<i2").reshape(64, 2094)
            reconstructed = comp_i16.astype(np.float32) * float(pca_web["comp_scale"])
            max_err = float(np.max(np.abs(reconstructed - pca_state["components_64"])))
            self.assertLess(max_err, 1e-4)

            # Verify shard format & zero self-loops
            s0 = json.loads(gzip.decompress((sim_dir / "nn-000.json.gz").read_bytes()).decode("utf-8"))
            self.assertEqual(len(s0), 128)
            for row_idx, nbs in enumerate(s0):
                self.assertEqual(len(nbs), 12)
                for nb, comb_q, cos_q, siou_q, chamf_q in nbs:
                    self.assertNotEqual(nb, row_idx)
                    for qv in (comb_q, cos_q, siou_q, chamf_q):
                        self.assertGreaterEqual(qv, 0)
                        self.assertLessEqual(qv, 1000)

            with mock.patch.object(evs, "VECTOR_DATA_DIR", vec_dir):
                report = evs.evaluate(local_dir=local_dir, results_dir=res_dir, similarity_dir=sim_dir, seed=42)
            self.assertEqual(report["status"], "PASS", msg=f"Unexpected failures: {report['failures']}")
            self.assertEqual(report["failures"], [])
            self.assertEqual(report["asset_budgets"]["self_loops"], 0)

            # Threshold / alignment failure check: corrupt ids_sha256
            manifest["ids_sha256"] = "0" * 64
            (sim_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with mock.patch.object(evs, "VECTOR_DATA_DIR", vec_dir):
                bad_report = evs.evaluate(local_dir=local_dir, results_dir=res_dir, similarity_dir=sim_dir, seed=42)
            self.assertEqual(bad_report["status"], "FAIL")
            self.assertTrue(any("ids_sha256" in f for f in bad_report["failures"]))
            gc.collect()

    def test_public_similarity_manifest_alignment(self):
        index_path = VECTOR_DATA_DIR / "index.json"
        manifest_path = VECTOR_DATA_DIR / "similarity" / "manifest.json"
        self.assertTrue(index_path.exists(), f"Missing {index_path}")
        self.assertTrue(manifest_path.exists(), f"Missing {manifest_path}")

        index_data = json.loads(index_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["version"], 1)
        self.assertEqual(manifest["total"], index_data["total"])
        self.assertEqual(manifest["total"], len(index_data["records"]))

        expected_sha = hashlib.sha256(
            "\n".join(str(r[0]) for r in index_data["records"]).encode("utf-8")
        ).hexdigest()
        self.assertEqual(manifest["ids_sha256"], expected_sha)

        shard_size = int(manifest["shard_size"])
        self.assertEqual(len(manifest["shards"]), math.ceil(manifest["total"] / shard_size))
        self.assertEqual(sum(int(s["count"]) for s in manifest["shards"]), manifest["total"])
        self.assertTrue((VECTOR_DATA_DIR / "similarity" / manifest["embeddings"]["file"]).exists())
        self.assertTrue((VECTOR_DATA_DIR / "similarity" / manifest["pca_model"]["file"]).exists())

    @unittest.skipUnless(_HAS_CAIRO, "cairocffi unavailable in this environment")
    def test_cairo_rasterize_scale_invariance(self):
        d1 = "M 10 10 L 90 10 L 90 50 L 55 50 L 55 90 L 10 90 Z"
        d2 = "M 25 25 L 225 25 L 225 125 L 137.5 125 L 137.5 225 L 25 225 Z"
        a1, w1, h1 = vsw._rasterize_to_alpha64("0 0 100 100", d1, "nonzero")
        a2, w2, h2 = vsw._rasterize_to_alpha64("0 0 250 250", d2, "nonzero")

        self.assertAlmostEqual(w2 / w1, 2.5, places=3)
        self.assertAlmostEqual(h2 / h1, 2.5, places=3)

        _, _, sil1, ch1, _, desc1 = vsw._extract_features_from_alpha64(a1, w1, h1, idx=0)
        _, _, sil2, ch2, _, desc2 = vsw._extract_features_from_alpha64(a2, w2, h2, idx=1)

        cos_sil = float(np.dot(sil1, sil2) / (np.linalg.norm(sil1) * np.linalg.norm(sil2)))
        self.assertGreater(cos_sil, 0.995)
        self.assertLess(float(np.max(np.abs(ch1 - ch2))), 0.05)
        self.assertAlmostEqual(float(desc1[4]), float(desc2[4]), places=5)
        self.assertAlmostEqual(float(desc1[5]), float(desc2[5]), places=5)

    def test_tokenize_svg_path_boundary_cases(self):
        self.assertEqual(vsw.tokenize_svg_path(""), [])
        with self.assertRaises(ValueError):
            vsw.tokenize_svg_path("not-a-path")
        ops = vsw.tokenize_svg_path("M 10 10 20 20 A 5 5 0 1030 30 z")
        self.assertEqual([cmd for cmd, _ in ops], ["M", "L", "A", "z"])

    def test_extract_features_degenerate_masks(self):
        all_fg = np.full((64, 64), 255, dtype=np.uint8)
        _, _, sil, ch, _, desc_all = vsw._extract_features_from_alpha64(all_fg, 100.0, 100.0, idx=0)
        self.assertFalse(np.isnan(sil).any())
        self.assertFalse(np.isnan(ch).any())
        self.assertGreaterEqual(float(ch.min()), -1.0)
        self.assertLessEqual(float(ch.max()), 0.0)
        self.assertAlmostEqual(float(desc_all[4]), 1.0, places=5)
        self.assertAlmostEqual(float(desc_all[5]), 0.0, places=5)

        faint = np.zeros((64, 64), dtype=np.uint8)
        faint[20:40, 20:40] = 10
        _, _, _, _, _, desc_faint = vsw._extract_features_from_alpha64(faint, 20.0, 20.0, idx=1)
        self.assertAlmostEqual(float(desc_faint[4]), 1.0, places=5)

    @unittest.skipUnless(_HAS_CAIRO, "cairocffi unavailable in this environment")
    def test_cairo_rasterize_boundary_cases(self):
        # evenodd holed concentric same-winding geometry vs nonzero
        holed_d = "M 10 10 L 90 10 L 90 90 L 10 90 Z M 30 30 L 70 30 L 70 70 L 30 70 Z"
        a_eo, w_eo, h_eo = vsw._rasterize_to_alpha64("0 0 100 100", holed_d, "evenodd")
        _, _, _, _, _, desc_eo = vsw._extract_features_from_alpha64(a_eo, w_eo, h_eo, idx=0)
        a_nz, w_nz, h_nz = vsw._rasterize_to_alpha64("0 0 100 100", holed_d, "nonzero")
        _, _, _, _, _, desc_nz = vsw._extract_features_from_alpha64(a_nz, w_nz, h_nz, idx=1)
        self.assertAlmostEqual(float(desc_eo[5]), 1.0, places=5)
        self.assertAlmostEqual(float(desc_nz[5]), 0.0, places=5)

        # 1px hairline fallback
        a_hair, w_hair, h_hair = vsw._rasterize_to_alpha64("0 0 100 100", "M 0 0 L 100 0", "nonzero")
        self.assertGreater(int(a_hair.max()), 0)
        _, _, _, _, _, desc_hair = vsw._extract_features_from_alpha64(a_hair, w_hair, h_hair, idx=2)
        self.assertAlmostEqual(float(desc_hair[4]), 1.0, places=5)

        # Empty path raises ValueError; invalid/zero viewBox falls back to [0, 0, 100, 100]
        with self.assertRaises(ValueError):
            vsw._rasterize_to_alpha64("0 0 100 100", "", "nonzero")
        a_zero_vb, w_z, h_z = vsw._rasterize_to_alpha64("0 0 0 0", "M 0 0 L 100 0", "nonzero")
        self.assertGreater(int(a_zero_vb.max()), 0)
        self.assertAlmostEqual(w_z, 100.0, places=3)
        self.assertAlmostEqual(h_z, 100.0, places=3)

    def test_country_normalization_and_continent_inference(self):
        self.assertEqual(vsw._normalize_country_code("India"), "IN")
        self.assertEqual(vsw._normalize_country_code("Russia"), "RU")
        self.assertEqual(vsw._normalize_country_code("UK"), "GB")
        self.assertEqual(vsw._normalize_country_code("NON_NORDIC"), "")
        self.assertEqual(vsw._infer_continent("RU", "onega-wave1", "Besov Nos"), "Europe")
        self.assertEqual(vsw._infer_continent("RU", "siberia-baikal-wave1", "Shishkino"), "Asia")
        self.assertEqual(vsw._infer_continent("CL", "rapa-nui-wave1", "Orongo"), "Oceania")
        self.assertEqual(vsw._infer_continent("CL", "chile-hurtado-wave1", "Hurtado"), "South America")
        self.assertEqual(vsw._infer_continent("NA", "brandberg-amis-wave1", "Amis"), "Africa")

    def test_near_convex_blob_filter_and_cross_corpus_selection(self):
        # Solid disc (convex blob) vs articulated concave L-shape with hole (non-blob)
        yy, xx = np.mgrid[0:64, 0:64]
        blob_alpha = (((xx - 32) ** 2 + (yy - 32) ** 2) <= 18 ** 2).astype(np.uint8) * 255
        _, _, _, _, m_blob, d_blob = vsw._extract_features_from_alpha64(blob_alpha, 36.0, 36.0, idx=0)
        self.assertTrue(vsw._is_near_convex_blob(m_blob, d_blob))

        fig_alpha = _make_holed_two_component_alpha()
        _, _, _, _, m_fig, d_fig = vsw._extract_features_from_alpha64(fig_alpha, 38.0, 36.0, idx=1)
        self.assertFalse(vsw._is_near_convex_blob(m_fig, d_fig))

        # Concave single-component C/U shape (0 holes, 1 component, low solidity) -> NOT a blob
        u_alpha = np.zeros((64, 64), dtype=np.uint8)
        u_alpha[8:56, 8:16] = 255
        u_alpha[48:56, 8:56] = 255
        u_alpha[8:56, 48:56] = 255
        _, _, _, _, m_u, d_u = vsw._extract_features_from_alpha64(u_alpha, 48.0, 48.0, idx=2)
        self.assertFalse(vsw._is_near_convex_blob(m_u, d_u))

        mask32 = np.vstack([m_blob, m_blob, m_fig, m_u, m_fig, m_u])
        desc = np.vstack([d_blob, d_blob, d_fig, d_u, d_fig, d_u])
        meta_rows = [
            {"id": "b0", "group": "g1", "label": "dot", "category": "symbol", "country": "SE", "continent": "Europe", "site_panel_id": "s0"},
            {"id": "b1", "group": "g2", "label": "dot", "category": "symbol", "country": "IN", "continent": "Asia", "site_panel_id": "s1"},
            {"id": "f0", "group": "g1", "label": "ship", "category": "ship", "country": "SE", "continent": "Europe", "site_panel_id": "s2"},
            {"id": "f1", "group": "g3", "label": "ship", "category": "ship", "country": "NO", "continent": "Europe", "site_panel_id": "s3"},
            {"id": "f2", "group": "g4", "label": "human", "category": "human", "country": "SE", "continent": "Europe", "site_panel_id": "s4"},
            {"id": "f3", "group": "g5", "label": "human", "category": "human", "country": "PE", "continent": "South America", "site_panel_id": "s5"},
        ]
        # Blob pair has highest raw score (0.95) but must be dropped; multi-continent (SE-PE) ranks above same-continent (SE-NO)
        candidates = [
            (0.95, 0, 1, 0.97, 0.93, 0.94),
            (0.88, 2, 3, 0.90, 0.80, 0.89),
            (0.85, 4, 5, 0.87, 0.78, 0.86),
        ]
        selected = vsw.select_cross_corpus_matches(candidates, meta_rows, mask32, desc, target=2)
        self.assertEqual(len(selected), 2)
        self.assertEqual((selected[0]["id_a"], selected[0]["id_b"]), ("f2", "f3"))
        self.assertTrue(selected[0]["is_cross_continent"])
        self.assertEqual((selected[1]["id_a"], selected[1]["id_b"]), ("f0", "f1"))
        self.assertTrue(selected[1]["is_cross_country"])
        self.assertFalse(selected[1]["is_cross_continent"])

    def test_reranked_neighbors_multithreaded_matches_single_thread(self):
        rng = np.random.default_rng(7)
        n = 120
        emb = rng.normal(0.0, 1.0, size=(n, 128)).astype(np.float32)
        emb = vsw._l2_normalize(emb)
        soft64 = rng.integers(0, 256, size=(n, 4096), dtype=np.uint8)
        chamf32 = rng.uniform(-1.0, 1.0, size=(n, 1024)).astype(np.float32)
        mask32 = (chamf32 < 0).astype(np.uint8)
        mask32[:, 0] = 1

        res1 = vsw.compute_reranked_neighbors(emb, soft64, chamf32, mask32, cand_k=20, keep_k=12, batch_size=32, workers=1)
        res4 = vsw.compute_reranked_neighbors(emb, soft64, chamf32, mask32, cand_k=20, keep_k=12, batch_size=32, workers=4)
        for a, b in zip(res1, res4):
            np.testing.assert_allclose(a, b, atol=1e-6)

    @unittest.skipUnless(_HAS_CAIRO, "cairocffi unavailable in this environment")
    def test_incremental_raster_cache_reuses_matching_items(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cache_path = Path(tmp) / "raster_cache.npz"
            meta1 = [{"id": "a"}, {"id": "b"}]
            svg1 = [
                ("0 0 100 100", "M 10 10 L 90 10 L 90 90 L 10 90 Z", "nonzero"),
                ("0 0 100 100", "M 20 20 L 80 20 L 50 80 Z", "nonzero"),
            ]
            sha1 = hashlib.sha256(b"a\nb").hexdigest()
            s64_1, sl32_1, sc32_1, m32_1, d_1 = vsw._load_or_rasterize_features(
                meta1, svg1, sha1, cache_path, workers=1, save_cache=True
            )

            meta2 = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
            svg2 = svg1 + [("0 0 100 100", "M 10 10 L 90 10 L 90 40 L 40 40 L 40 90 L 10 90 Z", "nonzero")]
            sha2 = hashlib.sha256(b"a\nb\nc").hexdigest()
            with mock.patch.object(vsw, "_extract_single", wraps=vsw._extract_single) as spy:
                s64_2, sl32_2, sc32_2, m32_2, d_2 = vsw._load_or_rasterize_features(
                    meta2, svg2, sha2, cache_path, workers=1, save_cache=True
                )
                self.assertEqual(spy.call_count, 1)
            np.testing.assert_array_equal(s64_2[:2], s64_1)
            np.testing.assert_array_equal(sl32_2[:2], sl32_1)
            np.testing.assert_array_equal(sc32_2[:2], sc32_1)
            np.testing.assert_array_equal(m32_2[:2], m32_1)
            np.testing.assert_array_equal(d_2[:2], d_1)


if __name__ == "__main__":
    unittest.main()
