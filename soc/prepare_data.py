from pathlib import Path
import pandas as pd
import json

ROOT = Path(__file__).resolve().parent

DATASETS = ROOT / "datasets"
OUTPUT = DATASETS / "prepared"
RESULTS = ROOT / "results"

FEATURES = [
    "duration_s",
    "src_bytes",
    "dst_bytes",
    "failed_logins",
    "connections",
    "packets",
    "protocol"
]

OUTPUT.mkdir(exist_ok=True)
RESULTS.mkdir(exist_ok=True)

raw = pd.read_csv(DATASETS / "telemetry_raw.csv")

print("=== AUDIT DES DONNEES ===")
print("Observations brutes :", len(raw))
print("Colonnes :", len(raw.columns))

# Suppression des doublons exacts

clean = raw.drop_duplicates().copy()

removed = len(raw) - len(clean)

print("Doublons supprimes :", removed)
print("Observations restantes :", len(clean))

assert clean["event_id"].is_unique
assert set(clean["label"]) == {0, 1}

# Valeurs manquantes

missing = clean[FEATURES].isna().sum()

print("\n=== VALEURS MANQUANTES ===")
print(missing)

# Verification des partitions

assert set(clean["split"]) == {
    "train",
    "validation",
    "test"
}

splits = {
    name: clean[clean["split"] == name].copy()
    for name in ["train", "validation", "test"]
}

names = list(splits)

for i in range(len(names)):
    for j in range(i):

        first = splits[names[i]]
        second = splits[names[j]]

        assert set(first["group"]).isdisjoint(
            set(second["group"])
        )

        assert set(first["event_id"]).isdisjoint(
            set(second["event_id"])
        )

print("\nSeparation des groupes : OK")

quality = {
    "rows_raw": len(raw),
    "duplicates_removed": removed,
    "rows_clean": len(clean),
    "missing": missing.to_dict(),
    "splits": {}
}

print("\n=== DISTRIBUTION DES DATASETS ===")

for name, frame in splits.items():

    normal = int((frame["label"] == 0).sum())
    suspect = int((frame["label"] == 1).sum())

    print(
        f"{name}: {len(frame)} observations | "
        f"normal={normal} | suspect={suspect}"
    )

    frame.to_csv(
        OUTPUT / f"{name}.csv",
        index=False
    )

    quality["splits"][name] = {
        "total": len(frame),
        "normal": normal,
        "suspect": suspect
    }

with (RESULTS / "data_quality.json").open("w") as file:
    json.dump(quality, file, indent=4)

print("\nPreparation terminee avec succes")
