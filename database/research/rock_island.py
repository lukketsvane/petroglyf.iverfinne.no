import csv
import hashlib
import io
import json
from pathlib import Path


SOURCE = "rock_island_loendorf"
SNAPSHOT = "rock-island-loendorf-1995.csv"
REPORT = "https://www.academia.edu/36545307/Petroglyphs_Grinding_Slicks_and_Cupules_of_the_Rock_Island_Complex_U_8_392_862"
CLASSES = {
    "Anthropomorph": "anthropomorph", "Bird": "bird", "Cross": "cross",
    "Invertebrate": "animal", "Lizard": "animal", "Snake": "animal", "Zoomorph": "animal",
}


def inventory():
    return (Path(__file__).with_name("source-inventories") / SNAPSHOT).read_bytes().replace(b"\r\n", b"\n")


def observations(files):
    data = files[SNAPSHOT]
    if hashlib.sha256(data).hexdigest() != "3d47e0b7d904de9c962176235fd49a8e9192a952cb8b9b6100f481ca986bc0ff":
        raise ValueError("Unexpected Rock Island Table 8.4 inventory")
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        element = row["element_id"]
        boulder = row["boulder_number"]
        reported_class = row["reported_motif_class"]
        attributes = json.dumps({
            "motif_class": CLASSES.get(reported_class), "reported_motif_class": reported_class,
            "source_page": int(row["source_page"]), "source_table": "8.4",
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        yield f"rock-island:{element}", element, f"rock-island:boulder:{boulder}", "unique", 1, attributes
