"""Review traced paths on Amazon Bedrock's bedrock-mantle endpoint: one chat completion per path, on demand.

    python mantle_review.py records <job dir> <model id> [workers]
    python mantle_review.py plates <out dir> <model id> <workers> <plate folder | @file with folders>...
    python mantle_review.py apply <out dir> <plate folder | @file with folders>...

records: <job dir> holds records.jsonl and index.json from `bedrock_batch.py prepare`.
plates: crops are rendered on the fly, plate by plate, for the components that pass the eligibility rule (spec.json
`eligible`, plus the ids a contact-sheet review rejected in review.json), so nothing large is stored. Set MANTLE_CLASSES
(for example figure,dot) to add every traced component of those first-guess classes.
Answers are appended to <dir>/answers.<model>.jsonl; a rerun only sends what has no answer yet.
apply: writes <plate folder>/review.json from every answers file in <out dir>: a rule-eligible component is kept only
where every model answered "carving". A review.json written by a contact-sheet review is left alone.
Signs requests with the current AWS sign-in through boto3; region eu-north-1. `plates` needs numpy, scipy and Pillow.
"""
import base64
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bedrock_batch import BAND, OTHER, PROMPT, REGION, TARGET  # noqa: E402

CREDENTIALS = boto3.Session(region_name=REGION).get_credentials()
URL = f"https://bedrock-mantle.{REGION}.api.aws/v1/chat/completions"


def ask(model, jpeg):
    body = json.dumps({"model": model, "max_tokens": 200, "messages": [{"role": "user", "content": [
        {"type": "text", "text": PROMPT}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + jpeg}}]}]}).encode()
    last = ""
    for attempt in range(4):
        request = AWSRequest(method="POST", url=URL, data=body, headers={"Content-Type": "application/json"})
        SigV4Auth(CREDENTIALS.get_frozen_credentials(), "bedrock-mantle", REGION).add_auth(request)
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=dict(request.headers), method="POST"), timeout=120) as response:
                out = json.loads(response.read())
            text, usage = out["choices"][0]["message"].get("content") or "", out.get("usage") or {}
            try:
                answer = json.loads(text[text.index("{"):text.rindex("}") + 1])
            except ValueError:
                answer = {"verdict": "unparsed", "note": text[:120]}
            return answer, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        except urllib.error.HTTPError as error:
            last = f"{error.code} {error.read().decode(errors='replace')[:160]}"
            if error.code not in (408, 429, 500, 502, 503, 504, 529):
                break
        except Exception as error:
            last = f"{type(error).__name__}: {error}"[:160]
        time.sleep(3 * (attempt + 1))
    return {"verdict": "error", "note": last}, 0, 0


def records(job):
    index = json.loads((job / "index.json").read_text(encoding="utf8"))
    with open(job / "records.jsonl", encoding="utf8") as lines:
        for line in lines:
            row = json.loads(line)
            entry = index[row["recordId"]]
            yield entry["source_id"], entry["path_id"], row["modelInput"]["messages"][0]["content"][0]["source"]["data"]


def crops(folder):
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    import trace_source
    scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
    wanted = set(json.loads((folder / "spec.json").read_text(encoding="utf8")).get("eligible", []))
    if (folder / "review.json").exists():
        wanted |= {int(re.sub(r"\D", "", key) or 0) for key in json.loads((folder / "review.json").read_text(encoding="utf8")).get("reject", {})}
    info = json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))
    if os.environ.get("MANTLE_CLASSES"):
        wanted |= {c["id"] for c in info["components"] if c.get("guess") in os.environ["MANTLE_CLASSES"].split(",")}
    _, image, _ = trace_source.source_record(scene["source_id"], trace_source.shared_root())
    labels = trace_source.ink_components(image, info["mask"])[0]
    pixels = np.asarray(image)
    owner = np.zeros(int(labels.max()) + 1, dtype=np.int32)
    for number, element in enumerate(scene["elements"], 1):
        owner[element["components"]] = number
    elements = owner[labels]
    for number, (element, found) in enumerate(zip(scene["elements"], ndimage.find_objects(elements, len(scene["elements"]))), 1):
        if found is None or not wanted & set(element["components"]):
            continue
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
        yield scene["source_id"], element["path_id"], base64.b64encode(buffer.getvalue()).decode()


def plate(folder):
    try:
        return list(crops(folder))
    except (Exception, SystemExit) as error:
        print("skipped", folder.name, str(error)[:160])
        return []


def run(directory, model, workers, groups):
    directory.mkdir(parents=True, exist_ok=True)
    log = directory / f"answers.{re.sub(r'[^A-Za-z0-9.]+', '-', model)}.jsonl"
    done = set()
    if log.exists():
        done = {(r["source_id"], r["path_id"]) for r in map(json.loads, log.read_text(encoding="utf8").splitlines()) if r["answer"].get("verdict") != "error"}
    totals, verdicts = {"sent": 0, "prompt_tokens": 0, "completion_tokens": 0}, {}
    with ThreadPoolExecutor(workers) as executor, open(log, "a", encoding="utf8") as out:
        for group in groups:
            todo = [item for item in group if item[:2] not in done]
            for (source_id, path_id, _), (answer, prompt, completion) in zip(todo, executor.map(lambda item: ask(model, item[2]), todo)):
                out.write(json.dumps({"source_id": source_id, "path_id": path_id, "answer": answer, "prompt_tokens": prompt, "completion_tokens": completion}, ensure_ascii=False) + "\n")
                totals["sent"] += 1
                totals["prompt_tokens"] += prompt
                totals["completion_tokens"] += completion
                verdicts[str(answer.get("verdict"))] = verdicts.get(str(answer.get("verdict")), 0) + 1
            out.flush()
    print(json.dumps({"model": model, **totals, "verdicts": verdicts}))


def apply(directory, folders):
    answers = {}
    for log in sorted(directory.glob("answers.*.jsonl")):
        model = log.name[len("answers."):-len(".jsonl")]
        for row in map(json.loads, log.read_text(encoding="utf8").splitlines()):
            answers.setdefault((row["source_id"], row["path_id"]), {})[model] = row["answer"]
    models = sorted({model for answer in answers.values() for model in answer})
    for folder in folders:
        target = folder / "review.json"
        if target.exists() and "method" not in json.loads(target.read_text(encoding="utf8")):
            print("kept the existing contact-sheet review:", folder.name)
            continue
        scene = json.loads((folder / "build/scene.json").read_text(encoding="utf8"))
        eligible = json.loads((folder / "spec.json").read_text(encoding="utf8")).get("eligible", [])
        paths = {element["components"][0]: element["path_id"] for element in scene["elements"] if len(element["components"]) == 1}
        reject = {}
        for component in eligible:
            got = answers.get((scene["source_id"], paths.get(component)), {})
            said = [str(got.get(model, {}).get("verdict", "no answer")) for model in models]
            if not models or any(verdict != "carving" for verdict in said):
                reject[str(component)] = "; ".join(f"{model}: {verdict}" for model, verdict in zip(models, said)) or "no answer"
        target.write_text(json.dumps({"model": " + ".join(models), "method": "one crop per path on Amazon Bedrock (bedrock-mantle); kept only where every model answered carving",
                                      "tiles": 0, "reject": reject}, indent=1) + "\n", encoding="utf8")
        print(scene["source_id"], "rule-eligible", len(eligible), "rejected", len(reject))


def folders(arguments):
    return [Path(line) for argument in arguments for line in (Path(argument[1:]).read_text(encoding="utf8").split("\n") if argument.startswith("@") else [argument]) if line.strip()]


if __name__ == "__main__":
    mode, directory = sys.argv[1], Path(sys.argv[2])
    if mode == "records":
        run(directory, sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 8, [list(records(directory))])
    elif mode == "plates":
        run(directory, sys.argv[3], int(sys.argv[4]), (plate(folder) for folder in folders(sys.argv[5:])))
    elif mode == "apply":
        apply(directory, folders(sys.argv[3:]))
    else:
        raise SystemExit(__doc__)
