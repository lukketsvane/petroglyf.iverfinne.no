"""Review traced paths with an Amazon Bedrock batch job, one record per path.

A record is one image (a crop of the original plate beside the same crop with the traced path filled red and the
other traced paths tinted blue) and a fixed question. The answer is one JSON object per path. Batch jobs have their
own quotas and half the on-demand price; the job reports exact token counts.

    prepare <job dir> <source folder>...               records.jsonl and index.json (needs numpy, scipy, Pillow)
    submit  <job dir> <model id> <bucket> <role arn>   upload the records and start the job
    collect <job dir>                                  once the job has ended: verdicts.json and usage.json

A source folder is one made by auto_trace.py or trace_source.py build (build/scene.json, build/labels.npy).
submit and collect call the AWS CLI in eu-north-1.
"""
import base64
import io
import json
import subprocess
import sys
from pathlib import Path

REGION = "eu-north-1"
TARGET, OTHER, BAND = (235, 0, 190), (40, 90, 230), (90, 90, 90)
PROMPT = (
    "This image comes from an archaeological documentation plate of prehistoric rock carvings: a black ink drawing on white. "
    "Left: a crop of the plate. Right: the same crop with ONE ink shape filled magenta and the other traced shapes tinted blue. "
    "Any other colour is part of the plate itself. Judge the magenta shape only.\n"
    "Answer with one JSON object and nothing else:\n"
    '{"verdict": "carving" | "partial" | "merged" | "annotation" | "natural" | "unclear", "motif": "...", "confidence": 0.0-1.0, "note": "..."}\n'
    "carving = one complete carved figure, sign or cup mark. partial = only part of a figure whose remaining ink is not magenta. "
    "merged = two or more separate figures joined in the magenta fill. annotation = printed text, digits, letters, scale bar, "
    "north arrow, legend, frame or border line. natural = crack, fissure, rock edge or damage drawn on the plate. "
    "motif = a short English noun for a carving (boat, human, animal, footsole, cup mark, circle, wheel cross, weapon, unknown), "
    "otherwise an empty string. note = at most 12 words."
)


def aws(*args):
    out = subprocess.run(["aws", *args, "--region", REGION, "--output", "json"], capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(out.stderr.strip())
    return json.loads(out.stdout) if out.stdout.strip() else {}


def prepare(job, folders):
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import trace_source
    root = trace_source.shared_root()
    index, lines = {}, []
    for folder in folders:
        scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
        _, image, _ = trace_source.source_record(scene["source_id"], root)
        pixels, labels = np.asarray(image), np.load(folder / "build/labels.npy")
        owner = np.zeros(int(labels.max()) + 1, dtype=np.int32)
        for number, element in enumerate(scene["elements"], 1):
            owner[element["components"]] = number
        elements = owner[labels]
        counts = np.bincount(elements.ravel(), minlength=len(scene["elements"]) + 1)
        for number, (element, found) in enumerate(zip(scene["elements"], ndimage.find_objects(elements, len(scene["elements"]))), 1):
            if found is None or counts[number] != element["pixels"]:
                raise SystemExit("labels.npy does not match scene.json: " + element["path_id"])
            (y0, y1), (x0, x1) = ((s.start, s.stop) for s in found)
            pad = max(60, int(0.75 * max(x1 - x0, y1 - y0)))
            window = (slice(max(0, y0 - pad), min(image.height, y1 + pad)), slice(max(0, x0 - pad), min(image.width, x1 + pad)))
            crop, part = pixels[window], elements[window]
            marked = crop.astype(float)
            others = (part > 0) & (part != number)
            marked[others] = 0.5 * marked[others] + 0.5 * np.array(OTHER)
            marked[part == number] = 0.2 * marked[part == number] + 0.8 * np.array(TARGET)
            scale = min(4.0, 640 / max(crop.shape[:2]))
            size = (max(1, round(crop.shape[1] * scale)), max(1, round(crop.shape[0] * scale)))
            resample = Image.NEAREST if scale > 1 else Image.LANCZOS
            sheet = Image.new("RGB", (2 * size[0] + 12, size[1]), BAND)
            sheet.paste(Image.fromarray(crop).resize(size, resample), (0, 0))
            sheet.paste(Image.fromarray(marked.astype("uint8")).resize(size, resample), (size[0] + 12, 0))
            buffer = io.BytesIO()
            sheet.save(buffer, "JPEG", quality=85)
            record = f"R{len(lines) + 1:010d}"
            index[record] = {"folder": str(folder), "source_id": scene["source_id"], "path_id": element["path_id"]}
            lines.append(json.dumps({"recordId": record, "modelInput": {"anthropic_version": "bedrock-2023-05-31", "max_tokens": 150, "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buffer.getvalue()).decode()}},
                {"type": "text", "text": PROMPT}]}]}}))
    job.mkdir(parents=True, exist_ok=True)
    (job / "records.jsonl").write_text("\n".join(lines) + "\n", encoding="utf8")
    (job / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf8")
    print(json.dumps({"records": len(lines), "sources": len(folders), "bytes": (job / "records.jsonl").stat().st_size}))


def submit(job, model, bucket, role):
    prefix = f"s3://{bucket}/{job.name}"
    subprocess.run(["aws", "s3", "cp", str(job / "records.jsonl"), prefix + "/input/records.jsonl", "--region", REGION, "--only-show-errors"], check=True)
    made = aws("bedrock", "create-model-invocation-job", "--job-name", job.name, "--role-arn", role, "--model-id", model,
               "--input-data-config", json.dumps({"s3InputDataConfig": {"s3Uri": prefix + "/input/records.jsonl"}}),
               "--output-data-config", json.dumps({"s3OutputDataConfig": {"s3Uri": prefix + "/output/"}}))
    (job / "job.json").write_text(json.dumps({"jobArn": made["jobArn"], "model": model, "output": prefix + "/output/"}, indent=1) + "\n", encoding="utf8")
    print(made["jobArn"])


def collect(job):
    info = json.loads((job / "job.json").read_text(encoding="utf8"))
    state = aws("bedrock", "get-model-invocation-job", "--job-identifier", info["jobArn"])
    if state["status"] not in ("Completed", "PartiallyCompleted"):
        print(json.dumps({"status": state["status"], "message": state.get("message", "")}))
        return
    subprocess.run(["aws", "s3", "cp", info["output"], str(job / "output"), "--recursive", "--region", REGION, "--only-show-errors"], check=True)
    index = json.loads((job / "index.json").read_text(encoding="utf8"))
    verdicts, usage, failed = {}, {"input_tokens": 0, "output_tokens": 0}, 0
    for path in (job / "output").rglob("*.jsonl.out"):
        for line in path.read_text(encoding="utf8").splitlines():
            row = json.loads(line)
            entry, output = index[row["recordId"]], row.get("modelOutput")
            try:
                text = next(block["text"] for block in output["content"] if block.get("type") == "text")
                answer = json.loads(text[text.index("{"):text.rindex("}") + 1])
            except (TypeError, KeyError, StopIteration, ValueError):
                failed += 1
                continue
            for key in usage:
                usage[key] += output["usage"][key]
            verdicts.setdefault(entry["source_id"], {})[entry["path_id"]] = answer
    (job / "verdicts.json").write_text(json.dumps(verdicts, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    summary = {"status": state["status"], "model": info["model"], "records": len(index), "failed": failed, **usage}
    (job / "usage.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf8")
    print(json.dumps(summary))


if __name__ == "__main__":
    command, job = sys.argv[1], Path(sys.argv[2])
    if command == "prepare":
        prepare(job, [Path(p) for p in sys.argv[3:]])
    elif command == "submit":
        submit(job, *sys.argv[3:6])
    elif command == "collect":
        collect(job)
    else:
        raise SystemExit(__doc__)
