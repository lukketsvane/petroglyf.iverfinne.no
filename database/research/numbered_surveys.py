import csv
import hashlib
import io
import json
from pathlib import Path


DATASETS = {
    "fariseu-santos-2021.csv": (
        "fariseu_santos_2021",
        "https://hdl.handle.net/10400.26/38284",
        "42913d92456f56cfe62b80466cf51adfc1be16b2dc76c667002e6d462fb766e6",
        "engraving",
    ),
    "bangudae-lee-2017.csv": (
        "bangudae_lee_2017",
        "https://www.academia.edu/35760912/Bangudae_Petroglyphs_and_Prehistoric_Whaling_pdf",
        "0758066bd2bb89cd7c6f9eb102d694d4a23e2116f47fb8845562c918ef32d168",
        "engraving",
    ),
    "nemiscau-vaillancourt-2003.csv": (
        "nemiscau_vaillancourt_2003",
        "https://www.collectionscanada.ca/obj/s4/f2/dsk3/QQLA/TC-QQLA-20920.pdf",
        "d1b20f594bdd6ba75bc7eecf9bd0f10037ae0a3b9c01cab5b7f5a9450cf76bd2",
        "painting",
    ),
}
SOURCES = {
    source: ("individual_motif", url, url, (filename,))
    for filename, (source, url, _, _) in DATASETS.items()
}


def inventory(source_id):
    filename, = SOURCES[source_id][3]
    data = (Path(__file__).with_name("source-inventories") / filename).read_bytes()
    return {filename: data.replace(b"\r\n", b"\n")}


def observations(files):
    (filename, data), = files.items()
    _, _, checksum, technique = DATASETS[filename]
    if hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError(f"Unexpected numbered survey inventory: {filename}")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        attributes = json.dumps({
            "motif_class": row["motif_class"] or None,
            "reported_motif_class": row["reported_motif_class"],
            "source_locator": row["source_locator"],
            "technique": technique,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        yield row["record_id"], row["source_code"], row["parent_id"], "unique", 1, attributes
