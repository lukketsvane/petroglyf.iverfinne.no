import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

try:
    import astra_fleet as fleet
except (ModuleNotFoundError, OSError) as exc:
    raise unittest.SkipTest(str(exc)) from exc


class FleetTests(unittest.TestCase):
    def test_proposal_validation(self):
        good = {"groups": [{"components": [1, 2], "kind": "boat", "uncertain": False}]}
        self.assertEqual(fleet.parse_proposal(json.dumps(good), {1, 2}), good)
        for groups in [
            [{"components": [9], "kind": "boat", "uncertain": False}],
            [{"components": [1], "kind": "boat", "uncertain": False}] * 2,
            [{"components": [1, 1], "kind": "boat", "uncertain": False}],
            [{"components": [1], "kind": "invented", "uncertain": False}],
        ]:
            with self.assertRaises(ValueError):
                fleet.parse_proposal(json.dumps({"groups": groups}), {1, 2})

    def test_worker_materializes_only_validated_source_ink(self):
        im = Image.new("RGB", (400, 400), "white")
        draw = ImageDraw.Draw(im)
        draw.rectangle((50, 50, 100, 60), fill="black")
        draw.rectangle((50, 150, 100, 160), fill="black")
        _, components = fleet.labels_for(im)
        ids = [c["component_id"] for c in components]
        job = {"source_id": "test", "sha256": "a" * 64, "components": components}
        proposal = {"groups": [{"components": [ids[0]], "kind": "boat", "uncertain": True}]}
        response = {"stopReason": "end_turn", "output": {"message": {"content": [{"text": json.dumps(proposal)}]}}, "usage": {"outputTokens": 12}}
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            for name in ("source.jpg", "numbered.jpg"):
                im.save(folder / name)
            with patch.object(fleet, "read_source", return_value=im), patch.object(fleet, "aws", return_value=response) as call:
                result = fleet.worker(folder, job)
            self.assertEqual(result["candidate_groups"], 1)
            self.assertEqual(call.call_args.kwargs["body"]["modelId"], fleet.MODEL)
            self.assertEqual(call.call_args.kwargs["body"]["inferenceConfig"]["maxTokens"], fleet.MAX_OUTPUT)
            scene = fleet.load(folder / "scene.json")
            self.assertEqual(scene["count_toward_milestone"], 0)
            self.assertEqual(scene["unassigned_component_ids"], [ids[1]])
            self.assertGreaterEqual(scene["elements"][0]["mask_iou"], .985)
            self.assertTrue((folder / "composition.svg").is_file())

    def test_account_block_prevents_worker_calls(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            fleet.save(out / "jobs" / "a" / "job.json", {"source_id": "test"})
            with patch.object(fleet, "OUT", out), patch.object(fleet, "claimed", return_value=set()), patch.object(fleet, "probe", side_effect=RuntimeError("AccessDeniedException")), patch.object(fleet, "worker") as worker:
                result = fleet.run(10)
            self.assertEqual(result["status"], "blocked")
            self.assertEqual(result["worker_calls"], 0)
            worker.assert_not_called()
            self.assertFalse((out / "pilot-used.json").exists())

    def test_pilot_is_single_use(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            for i in range(12):
                fleet.save(out / "jobs" / str(i) / "job.json", {"source_id": str(i)})
            with patch.object(fleet, "OUT", out), patch.object(fleet, "claimed", return_value=set()), patch.object(fleet, "probe", return_value={"status": "ready"}), patch.object(fleet, "worker", return_value={"status": "pending_figma_review"}) as worker:
                result = fleet.run(10)
                self.assertEqual(len(result["results"]), 10)
                self.assertEqual(worker.call_count, 10)
                with self.assertRaises(RuntimeError):
                    fleet.run(10)


if __name__ == "__main__":
    unittest.main()
