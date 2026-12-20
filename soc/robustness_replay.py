from pathlib import Path

import pandas as pd
import numpy as np
import joblib

ROOT = Path(__file__).resolve().parent

FEATURES = [
    "duration_s",
    "src_bytes",
    "dst_bytes",
    "failed_logins",
    "connections",
    "packets",
    "protocol"
]

initial = joblib.load(
    ROOT / "models" / "random_forest.joblib"
)

robust = joblib.load(
    ROOT / "models" / "robust_random_forest.joblib"
)


def sensor_variation(data, seed):

    rng = np.random.default_rng(seed)

    modified = data.copy()

    modified["duration_s"] = (
        modified["duration_s"]
        * rng.uniform(0.65, 1.35, len(modified))
    ).round().clip(lower=0)

    for column in ["src_bytes", "dst_bytes"]:

        modified[column] = (
            modified[column]
            * rng.uniform(0.65, 1.35, len(modified))
            / 100
        ).round() * 100

        modified[column] = (
            modified[column].clip(lower=0)
        )

    return modified


outputs = []

for scenario, seed in [
    ("S01", 889),
    ("S02", 890)
]:

    observations = pd.read_csv(
        ROOT / "datasets" / "replay" /
        f"{scenario}_observations.csv"
    )

    modified = sensor_variation(
        observations,
        seed
    )

    output = pd.DataFrame({
        "event_id": observations["event_id"],
        "scenario": scenario,

        "initial_original": initial.predict(
            observations[FEATURES]
        ),

        "initial_perturbed": initial.predict(
            modified[FEATURES]
        ),

        "defense_original": robust.predict(
            observations[FEATURES]
        ),

        "defense_perturbed": robust.predict(
            modified[FEATURES]
        )
    })

    outputs.append(output)

results = pd.concat(
    outputs,
    ignore_index=True
)

results.to_csv(
    ROOT / "results" /
    "robustness_replay_predictions.csv",
    index=False
)

print("Observations traitees :", len(results))

print("\n=== ALERTES PAR CONDITION ===")

print(
    results[
        [
            "initial_original",
            "initial_perturbed",
            "defense_original",
            "defense_perturbed"
        ]
    ].sum()
)

print("\nPredictions sauvegardees")
