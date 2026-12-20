"""Materialize only the included synthetic inputs; no network access required."""
import argparse
import csv
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "synthetic"
EXPECTED = {
    "telemetry_raw.csv": "0e79279b626938522da5623c312afe79f676ee1e8d46e8597b52d020a9686cac",
    "replay.csv": "accab5849f12ebf22602a00fa1c32a90bc578de7e6c9768e7e78b51cb2700af9",
}


def prepare(root, role):
    for filename, digest in EXPECTED.items():
        content = (SOURCE / filename).read_bytes()
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"Integrity check failed: {filename}")

    if role in ("soc", "all"):
        soc = root / "soc"
        for name in ("datasets/replay", "datasets/prepared", "datasets/nsl_kdd",
                     "models", "logs", "results", "config", "evidence"):
            (soc / name).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / "telemetry_raw.csv", soc / "datasets" / "telemetry_raw.csv")
        print("SOC: synthetic raw dataset copied (6,530 records)")

    if role in ("redteam", "all"):
        red = root / "redteam"
        for name in ("scenarios", "assistant", "results", "config"):
            (red / name).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / "replay.csv", red / "scenarios" / "replay.csv")
        with (SOURCE / "telemetry_raw.csv").open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            fields = reader.fieldnames
            seen = {}
            splits = {key: [] for key in ("train", "validation", "test")}
            for row in reader:
                event_id = row["event_id"]
                if event_id in seen:
                    if seen[event_id] != row:
                        raise ValueError("Conflicting duplicate event")
                    continue
                seen[event_id] = row
                splits[row["split"]].append(row)
        for key, expected in (("train", 4000), ("validation", 1000), ("test", 1500)):
            if len(splits[key]) != expected:
                raise ValueError(f"Unexpected {key} count: {len(splits[key])}")
            with (red / "assistant" / f"{key}.csv").open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(splits[key])
            print(f"RED: {key}: {len(splits[key])} records")
        print("RED: replay.csv copied; run scenarios/prepare_scenarios.py next")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=("soc", "redteam", "all"), default="all")
    args = parser.parse_args()
    prepare(ROOT, args.role)
