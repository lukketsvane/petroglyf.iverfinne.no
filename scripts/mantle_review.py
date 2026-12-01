"""Review traced paths on Amazon Bedrock's bedrock-mantle endpoint: one chat completion per path, on demand.

MANTLE_REGION overrides eu-north-1; MANTLE_ROUTE=responses uses /v1/responses instead of chat completions.

    python mantle_review.py records <job dir> <model id> [workers]
    python mantle_review.py plates <out dir> <model id> <workers> <plate folder | @file with folders>...
    python mantle_review.py apply <out dir> <plate folder | @file with folders>...
    python mantle_review.py kind <out dir> <model id> <workers> <plate folder | @file with folders>...

    python mantle_review.py groups <out dir> <model id> <workers> <plate folder | @file with folders>...

groups: one request per candidate figure in groups.json (group_strokes.py): the plate with the group highlighted and a
close crop (MANTLE_VARIANT=strict adds a stricter question,
MANTLE_GROUPS names another candidate file than groups.json); path_id is "g<first component id>-<members>". MANTLE_ONLY there is a list of "<folder name>/<path_id>".

MANTLE_VARIANT (default none) is a comma-separated list: sharp adds drawing conventions to the question, context
(plates only) adds the whole plate downscaled with the crop's place marked. MANTLE_FLEX=1 asks for the flex service
tier. MANTLE_ONLY=<json list of path ids> restricts `plates` to those paths. `kind` asks once per plate what kind of
drawing it is and writes <out dir>/kinds.<model>.json.

records: <job dir> holds records.jsonl and index.json from `bedrock_batch.py prepare`.
plates: crops are rendered on the fly, plate by plate, for the components that pass the eligibility rule (spec.json
`eligible`, plus the ids a contact-sheet review rejected in review.json), so nothing large is stored. Set MANTLE_CLASSES
(for example figure,dot) to add every traced component of those first-guess classes.
Answers are appended to <dir>/answers.<model>.jsonl; a rerun only sends what has no answer yet.
apply: writes <plate folder>/review.mantle.json from every answers file in <out dir>: a rule-eligible component is kept
only where every model answered "carving". The file is advisory: on 2026-12-01 crops without plate context made both
models accept crack outlines and outline strokes that a contact-sheet review rejects, so it does not replace review.json.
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

REGION = os.environ.get("MANTLE_REGION") or REGION  # models differ by region; the default stays eu-north-1
RESPONSES = os.environ.get("MANTLE_ROUTE") == "responses"  # for models that refuse chat completions
CREDENTIALS = boto3.Session(region_name=REGION).get_credentials()
URL = f"https://bedrock-mantle.{REGION}.api.aws/v1/" + ("responses" if RESPONSES else "chat/completions")


SHARP = (
    "\nHow these plates are drawn: carved figures are solid black shapes or thick strokes. Thin wiggly or branching lines, and thin "
    "closed outlines of irregular patches, are cracks or flaking of the rock: answer natural. Where figures are drawn in outline or "
    "double lines, a single stroke or a segment of an outline is partial. Printed captions, numbers, letters, scale bars, north "
    "arrows, frames and dashed boundary lines are annotation. A solid figure that a crack line merely touches is still carving."
)
CONTEXT = ("\nThe second image is the whole plate, downscaled; the magenta rectangle marks where the crop comes from. "
           "Use it to see how figures, cracks and captions are drawn on this plate.")
KIND = (
    "This is a whole archaeological documentation plate of prehistoric rock carvings, downscaled. How is it drawn?\n"
    'Answer with one JSON object and nothing else: {"kind": "solid" | "outline" | "cracks" | "mixed", "note": "..."}\n'
    "solid = carved figures are filled black shapes or thick strokes. outline = carved figures are drawn as thin or double "
    "contour lines. cracks = most of the ink is thin crack, fissure or flake outlines, with few carved figures. "
    "mixed = solid figures together with a large amount of crack or outline drawing."
)
GROUP = (
    "Both images come from an archaeological documentation plate of prehistoric rock carvings. First: the whole plate, downscaled, "
    "with one group of strokes drawn in magenta inside a magenta box. Second: a close crop of the same group. Judge only the magenta ink.\n"
    "Carved figures (ships, animals, humans, wheels, cup marks, footprints) may be solid or drawn as outlines or double lines.\n"
    'Answer with one JSON object and nothing else: {"verdict": "figure" | "part" | "several" | "natural" | "annotation" | "unclear", '
    '"motif": "one word", "confidence": 0.0-1.0}\n'
    "figure = the magenta ink is one complete carved figure or sign. part = a piece of a larger figure whose other ink is not magenta. "
    "several = two or more separate figures. natural = cracks, fissures, flaking, rock edges. annotation = printed text, numbers, "
    "scale bar, north arrow, frame or boundary line. A meaningless stroke or tangle is not a figure."
)
STRICT = (
    "\nBe strict: most candidates are NOT figures. Answer figure only if you can name what it depicts and nothing of it is missing. "
    "A single line, arc or bar, a piece of an outline, a group of two or more figures, speckle noise or texture from a photograph, "
    "and shapes following cracks are never figure. When in doubt, answer part, natural or unclear."
)
VARIANT = [name for name in os.environ.get("MANTLE_VARIANT", "").split(",") if name]


def ask(model, jpeg, prompt=None):
    images = [jpeg] if isinstance(jpeg, str) else list(jpeg)
    if prompt is None:
        prompt = PROMPT + (SHARP if "sharp" in VARIANT else "") + (CONTEXT if len(images) > 1 else "")
    asked = {"model": model, "max_tokens": 200, "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image}} for image in images]}]}
    if RESPONSES:
        asked = {"model": model, "max_output_tokens": 300, "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt}] + [
            {"type": "input_image", "detail": "auto", "image_url": "data:image/jpeg;base64," + image} for image in images]}]}
    if os.environ.get("MANTLE_FLEX"):
        asked["service_tier"] = "flex"
    body = json.dumps(asked).encode()
    last = ""
    for attempt in range(4):
        request = AWSRequest(method="POST", url=URL, data=body, headers={"Content-Type": "application/json"})
        SigV4Auth(CREDENTIALS.get_frozen_credentials(), "bedrock-mantle", REGION).add_auth(request)
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=dict(request.headers), method="POST"), timeout=120) as response:
                out = json.loads(response.read())
            if RESPONSES:
                text = "".join(part.get("text", "") for item in out.get("output", []) for part in item.get("content") or [] if isinstance(part, dict))
                usage = {"prompt_tokens": (out.get("usage") or {}).get("input_tokens", 0), "completion_tokens": (out.get("usage") or {}).get("output_tokens", 0)}
            else:
                text, usage = out["choices"][0]["message"].get("content") or "", out.get("usage") or {}
            try:
                answer = json.loads(text[text.index("{"):text.rindex("}") + 1])
            except ValueError:
                answer = {"verdict": "unparsed", "note": text[:120]}
            return answer, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        except urllib.error.HTTPError as error:
            last = f"{error.code} {error.read().decode(errors='replace')[:500]}"
            if error.code not in (408, 429, 500, 502, 503, 504, 529):
                break
        except Exception as error:
            last = f"{type(error).__name__}: {error}"[:500]
        time.sleep(3 * (attempt + 1))
    return {"verdict": "error", "note": last}, 0, 0


def records(job):
    index = json.loads((job / "index.json").read_text(encoding="utf8"))
    with open(job / "records.jsonl", encoding="utf8") as lines:
        for line in lines:
            row = json.loads(line)
            entry = index[row["recordId"]]
            yield entry["source_id"], entry["path_id"], row["modelInput"]["messages"][0]["content"][0]["source"]["data"]


def encode(picture):
    buffer = io.BytesIO()
    picture.save(buffer, "JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode()


def overview(image, box=None):
    from PIL import Image, ImageDraw
    scale = min(1.0, 896 / max(image.size))
    small = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
    if box:
        x0, y0, x1, y1 = (round(value * scale) for value in box)
        ImageDraw.Draw(small).rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), outline=TARGET, width=4)
    return encode(small)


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
    only = os.environ.get("MANTLE_ONLY")
    only = set(json.loads(Path(only).read_text(encoding="utf8"))) if only else None
    for number, (element, found) in enumerate(zip(scene["elements"], ndimage.find_objects(elements, len(scene["elements"]))), 1):
        if only is not None and element["path_id"] not in only:
            continue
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
        data = encode(sheet)
        if "context" in VARIANT:
            data = (data, overview(image, (window[1].start, window[0].start, window[1].stop, window[0].stop)))
        yield scene["source_id"], element["path_id"], data


def plate(folder, make=None):
    try:
        return list((make or crops)(folder))
    except (Exception, SystemExit) as error:
        print("skipped", folder.name, str(error)[:500])
        return []


def run(directory, model, workers, groups, question=None):
    directory.mkdir(parents=True, exist_ok=True)
    log = directory / f"answers.{re.sub(r'[^A-Za-z0-9.]+', '-', model)}.jsonl"
    done = set()
    if log.exists():
        done = {(r["source_id"], r["path_id"]) for r in map(json.loads, log.read_text(encoding="utf8").splitlines()) if r["answer"].get("verdict") != "error"}
    totals, verdicts = {"sent": 0, "prompt_tokens": 0, "completion_tokens": 0}, {}
    with ThreadPoolExecutor(workers) as executor, open(log, "a", encoding="utf8") as out:
        for group in groups:
            todo = [item for item in group if item[:2] not in done]
            for (source_id, path_id, _), (answer, prompt, completion) in zip(todo, executor.map(lambda item: ask(model, item[2], question), todo)):
                out.write(json.dumps({"source_id": source_id, "path_id": path_id, "answer": answer, "prompt_tokens": prompt, "completion_tokens": completion}, ensure_ascii=False) + "\n")
                totals["sent"] += 1
                totals["prompt_tokens"] += prompt
                totals["completion_tokens"] += completion
                verdicts[str(answer.get("verdict"))] = verdicts.get(str(answer.get("verdict")), 0) + 1
            out.flush()
    print(json.dumps({"model": model, **totals, "verdicts": verdicts}))


def group_crops(folder):
    import numpy as np
    from PIL import Image, ImageDraw
    import trace_source
    found = json.loads((folder / os.environ.get("MANTLE_GROUPS", "groups.json")).read_text(encoding="utf8"))
    only = os.environ.get("MANTLE_ONLY")
    only = set(json.loads(Path(only).read_text(encoding="utf8"))) if only else None
    wanted = [(f"g{c['ids'][0]}-{len(c['ids'])}", c) for c in found["candidates"]]
    wanted = [(key, c) for key, c in wanted if only is None or f"{folder.name}/{key}" in only]
    if not wanted:
        return
    info = json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))
    _, image, _ = trace_source.source_record(info["source_id"], trace_source.shared_root())
    labels = trace_source.ink_components(image, info["mask"])[0]
    pixels = np.asarray(image)
    scale = min(1.0, 896 / max(image.size))
    small = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
    for key, c in wanted:
        x0, y0, x1, y1 = c["bbox"]
        pad = max(40, int(0.35 * max(x1 - x0, y1 - y0)))
        window = (slice(max(0, y0 - pad), min(image.height, y1 + pad)), slice(max(0, x0 - pad), min(image.width, x1 + pad)))
        crop = pixels[window].copy()
        crop[np.isin(labels[window], c["ids"])] = TARGET
        close = Image.fromarray(crop)
        zoom = min(4.0, 640 / max(close.size))
        close = close.resize((max(1, round(close.width * zoom)), max(1, round(close.height * zoom))), Image.LANCZOS)
        mask = np.isin(labels[y0:y1, x0:x1], c["ids"]).astype(np.uint8) * 255
        left, top = int(x0 * scale), int(y0 * scale)
        spot = Image.fromarray(mask).resize((max(1, round((x1 - x0) * scale)), max(1, round((y1 - y0) * scale))), Image.BOX).point(lambda v: 255 if v > 8 else 0)
        whole = small.copy()
        whole.paste(Image.new("RGB", spot.size, TARGET), (left, top), spot)
        ImageDraw.Draw(whole).rectangle((left - 4, top - 4, left + spot.width + 4, top + spot.height + 4), outline=TARGET, width=2)
        yield info["source_id"], key, (encode(whole), encode(close))


def kinds(directory, model, workers, plates):
    import trace_source
    root = trace_source.shared_root()

    def one(folder):
        source_id = json.loads((folder / "inspect/components.json").read_text(encoding="utf8"))["source_id"]
        answer, prompt, completion = ask(model, overview(trace_source.source_record(source_id, root)[1]), KIND)
        return folder.name, {"source_id": source_id, "answer": answer, "prompt_tokens": prompt, "completion_tokens": completion}

    directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(workers) as executor:
        out = dict(executor.map(one, plates))
    (directory / f"kinds.{re.sub(r'[^A-Za-z0-9.]+', '-', model)}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    print(json.dumps({"model": model, "plates": len(out), "prompt_tokens": sum(r["prompt_tokens"] for r in out.values()),
                      "completion_tokens": sum(r["completion_tokens"] for r in out.values())}))


def apply(directory, folders):
    answers = {}
    for log in sorted(directory.glob("answers.*.jsonl")):
        model = log.name[len("answers."):-len(".jsonl")]
        for row in map(json.loads, log.read_text(encoding="utf8").splitlines()):
            answers.setdefault((row["source_id"], row["path_id"]), {})[model] = row["answer"]
    models = sorted({model for answer in answers.values() for model in answer})
    for folder in folders:
        target = folder / "review.mantle.json"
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
    elif mode == "groups":
        run(directory, sys.argv[3], int(sys.argv[4]), (plate(folder, group_crops) for folder in folders(sys.argv[5:])), GROUP + (STRICT if "strict" in VARIANT else ""))
    elif mode == "kind":
        kinds(directory, sys.argv[3], int(sys.argv[4]), folders(sys.argv[5:]))
    elif mode == "apply":
        apply(directory, folders(sys.argv[3:]))
    else:
        raise SystemExit(__doc__)
