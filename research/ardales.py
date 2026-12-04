import csv
import io
from uuid import UUID

SOURCE = "ardales_2006_reviewed"
SNAPSHOT = "ardales-2006-reviewed-motifs.csv"
PUBLISHER = "https://www.cedma.es/ficha.php?pub=11431"
CLASSES = {"bar", "bird", "bovid", "caprid", "curve", "deer", "equid", "hand", "human", "line", "point", "triangle"}


def reviewed_motifs(files):
    reader = csv.DictReader(io.StringIO(files[SNAPSHOT].decode("utf8")))
    if reader.fieldnames != ["motif_id", "panel_id", "motif_class"]:
        raise ValueError("Unexpected Ardales inventory fields")
    records = {}
    panels = set()
    for row in reader:
        identifier, panel, classification = (row[key] for key in reader.fieldnames)
        if (None in row or identifier in records or classification not in CLASSES
                or any(str(UUID(value)) != value or UUID(value).version != 5 for value in (identifier, panel))):
            raise ValueError("Invalid Ardales inventory record")
        records[identifier] = (panel, classification)
        panels.add(panel)
    if len(records) != 117 or len(panels) != 62 or records.keys() & panels:
        raise ValueError("Unexpected Ardales inventory coverage")
    return records
