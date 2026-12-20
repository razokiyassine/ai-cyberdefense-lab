import csv
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent

FEATURES = [
    "duration_s",
    "src_bytes",
    "dst_bytes",
    "failed_logins",
    "connections",
    "packets",
    "protocol"
]

OBSERVATION_FIELDS = [
    "event_id",
    "timestamp"
] + FEATURES

with (BASE / "replay.csv").open() as file:
    data = list(csv.DictReader(file))

scenarios = {
    "S01": "replay-auth",
    "S02": "replay-network"
}

for scenario, group in scenarios.items():

    records = [
        row for row in data
        if row["group"] == group
    ]

    assert len(records) == 60
    assert len(set(r["event_id"] for r in records)) == len(records)

    observations = BASE / f"{scenario}_observations.csv"
    ground_truth = BASE / f"{scenario}_ground_truth.csv"

    with observations.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=OBSERVATION_FIELDS
        )

        writer.writeheader()

        for row in records:
            writer.writerow({
                key: row[key]
                for key in OBSERVATION_FIELDS
            })

    with ground_truth.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["event_id", "kind", "label"]
        )

        writer.writeheader()

        for row in records:
            writer.writerow({
                "event_id": row["event_id"],
                "kind": row["kind"],
                "label": row["label"]
            })

    counts = Counter(row["kind"] for row in records)

    print(f"\n=== Scenario {scenario} ===")
    print(f"Observations : {len(records)}")

    for kind, count in counts.items():
        print(f"{kind} : {count}")

    print(f"Observations : {observations.name}")
    print(f"Ground truth : {ground_truth.name}")
