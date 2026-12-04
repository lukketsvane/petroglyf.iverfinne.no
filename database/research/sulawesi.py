import csv
import hashlib
import io
import json
from pathlib import Path


SOURCE = "sulawesi_oktaviana_2026"
PAPER = "https://doi.org/10.1038/s41586-025-09968-y"
SNAPSHOT = "sulawesi-oktaviana-2026.csv"
CLASSES = {"hand_stencil": "hand_stencil", "human_figure": "human", "geometric": "geometric"}


def inventory():
    return (Path(__file__).with_name("source-inventories") / SNAPSHOT).read_bytes().replace(b"\r\n", b"\n")


def observations(files):
    data = files[SNAPSHOT]
    if hashlib.sha256(data).hexdigest() != "92ae2c3eadb866c62b65d86e157ebd777d1bde5a50c0ab8ae44a354eda1d7e59":
        raise ValueError("Unexpected reviewed Sulawesi motif inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        sample = row["sample_id"]
        site = row["site"]
        fields = {
            "site_name": site,
            "sample_id": sample,
            "alternate_sample_id": row["alternate_sample_id"] or None,
            "motif_class": CLASSES[row["motif_type"]],
            "publication_figure": row["figure"],
        }
        age = {
            "minimum_age_ka": float(row["minimum_age_ka"]),
            "maximum_age_ka": float(row["maximum_age_ka"]) if row["maximum_age_ka"] else None,
        }
        if row["older_pigment_minimum_age_ka"]:
            fields["pigment_layers"] = {
                "older": {"minimum_age_ka": float(row["older_pigment_minimum_age_ka"])},
                "second": age,
            }
        else:
            fields.update(age)
        attributes = json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        yield sample, sample, site, "unique", 1, attributes
