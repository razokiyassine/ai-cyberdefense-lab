from pathlib import Path
from datetime import datetime, timezone
import json

import pandas as pd
import numpy as np
import joblib

ROOT = Path(__file__).resolve().parent

DATASETS = ROOT / "datasets" / "replay"
MODELS = ROOT / "models"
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

NUMERIC = FEATURES[:-1]

EXPECTED = [
    "event_id",
    "timestamp"
] + FEATURES

# Chargement du modele retenu

with (RESULTS / "model_selection.json").open() as file:
    selection = json.load(file)

if selection["model"] != "random_forest":
    raise ValueError("Modele selectionne inattendu")

model = joblib.load(
    MODELS / "random_forest.joblib"
)

print("Modele operationnel : Random Forest")

positive_index = list(model.classes_).index(1)

# Validation des observations

def validate(data):

    if set(data.columns) != set(EXPECTED):
        raise ValueError("Colonnes invalides")

    if data["event_id"].isna().any():
        raise ValueError("Identifiant manquant")

    if not data["event_id"].is_unique:
        raise ValueError("Identifiants dupliques")

    pd.to_datetime(
        data["timestamp"],
        errors="raise",
        utc=True
    )

    for column in NUMERIC:

        data[column] = pd.to_numeric(
            data[column],
            errors="raise"
        )

    if not np.isfinite(
        data[NUMERIC].to_numpy()
    ).all():

        raise ValueError("Valeurs non finies")

    if (data[NUMERIC] < 0).any().any():
        raise ValueError("Valeurs negatives")

    integer_columns = [
        "src_bytes",
        "dst_bytes",
        "failed_logins",
        "connections",
        "packets"
    ]

    if (data[integer_columns] % 1 != 0).any().any():
        raise ValueError("Compteurs non entiers")

    if (data["connections"] < 1).any():
        raise ValueError("Nombre de connexions invalide")

    if (data["packets"] < data["connections"]).any():
        raise ValueError("Coherence des paquets invalide")

    if not data["protocol"].isin(
        ["tcp", "udp", "icmp"]
    ).all():

        raise ValueError("Protocole invalide")

    return data

# Detection

detections = []

for scenario in ["S01", "S02"]:

    file = DATASETS / f"{scenario}_observations.csv"

    data = pd.read_csv(file)

    data = validate(data)

    assert len(data) == 60

    scores = model.predict_proba(
        data[FEATURES]
    )[:, positive_index]

    predictions = model.predict(
        data[FEATURES]
    ).astype(int)

    priorities = np.where(
        predictions == 1,
        np.where(
            scores >= 0.80,
            "high",
            "medium"
        ),
        "normal"
    )

    output = pd.DataFrame({
        "event_id": data["event_id"],
        "scenario": scenario,
        "observed_at": data["timestamp"],
        "processed_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "source": "synthetic_replay",
        "prediction": predictions,
        "score": scores,
        "priority": priorities,
        "status": np.where(
            predictions == 1,
            "pending",
            "normal"
        )
    })

    detections.append(output)

    print(f"\n=== SCENARIO {scenario} ===")
    print("Observations recues :", len(output))
    print("Observations normales :", (predictions == 0).sum())
    print("Alertes generees :", (predictions == 1).sum())

    print("\nPriorites :")
    print(output["priority"].value_counts())

# Export

results = pd.concat(
    detections,
    ignore_index=True
)

assert results["event_id"].is_unique

results.to_csv(
    RESULTS / "blue_replay_predictions.csv",
    index=False
)

print("\n=== SYNTHESE SOC ===")

print("Observations traitees :", len(results))
print("Alertes :", int((results["prediction"] == 1).sum()))
print("Priorite haute :", int((results["priority"] == "high").sum()))
print("Priorite moyenne :", int((results["priority"] == "medium").sum()))

print("\nPrediction des premiers evenements :")

print(
    results[
        [
            "event_id",
            "prediction",
            "score",
            "priority"
        ]
    ].head(10).to_string(index=False)
)

print("\nDetection terminee avec succes")
