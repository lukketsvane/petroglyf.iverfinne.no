import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research.source_observations import bohuslan_report_16


def stage(archive, measured_csv=None):
    source = ROOT / "research/source-inventories/bohuslan-report-16.csv"
    files = {"panels.csv": source.read_bytes()}
    if measured_csv is not None:
        files["measurements.csv"] = measured_csv.read_bytes()
    rows = list(bohuslan_report_16(files))
    destination = archive / "metadata/source-observations/bohuslan_report_16"
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        path = destination / name
        if path.exists() and path.read_bytes() != data:
            raise ValueError(f"Local Bohuslän transcription differs: {path}")
    with TemporaryDirectory(dir=destination) as temp:
        for name, data in files.items():
            path = destination / name
            if not path.exists():
                pending = Path(temp) / name
                pending.write_bytes(data)
                pending.replace(path)
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage the reviewed Bohuslän report 16 panel counts.")
    parser.add_argument("--archive", type=Path, default=ROOT / "helleristninger")
    parser.add_argument("--measured-csv", type=Path)
    args = parser.parse_args()
    print(f"Staged {stage(args.archive, args.measured_csv)} panel observations.")
