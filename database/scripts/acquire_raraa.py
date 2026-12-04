import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
XML_FILES = {
    "motivo.xml": (9611, "62d011ce2e7103c10f6dee958c38458d7517a2c392678dd277612f07da964d3b"),
    "afloramento.xml": (9608, "3f4b62e81d2cea57555725aca4ea53b1831c1abde08e015897716f31075cf3f5"),
}


def acquire(destination, files, manifest=None):
    if destination.exists():
        for name, (_, expected) in files.items():
            if hashlib.sha256((destination / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Existing RARAA file has a different checksum: {name}")
        if manifest is not None and (destination / "sheets.json").read_bytes() != manifest:
            raise ValueError("Existing RARAA sheet transcription differs from the reviewed inventory")
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / destination.name
        staged.mkdir()
        for name, (file_id, expected) in files.items():
            with urlopen(f"https://datarepositorium.uminho.pt/api/access/datafile/{file_id}", timeout=60) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Publisher checksum differs from the pinned RARAA file: {name}")
            (staged / name).write_bytes(data)
        if manifest is not None:
            (staged / "sheets.json").write_bytes(manifest)
        staged.rename(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Retrieve the pinned Portuguese inventories into the source archive.")
    parser.add_argument("--archive", type=Path, default=ROOT / "helleristninger")
    directory = parser.parse_args().archive / "metadata/source-observations"
    print(acquire(directory / "raraa_meijapao_xml", XML_FILES))
    for rock in (3, 8, 19):
        manifest = (ROOT / f"research/source-inventories/raraa-jose-esteves-rocha-{rock}.json").read_bytes()
        sheets = {r["filename"]: (r["dataverse_file_id"], r["sha256"]) for r in json.loads(manifest)["records"]}
        print(acquire(directory / f"raraa_jose_esteves_{rock}", sheets, manifest))
