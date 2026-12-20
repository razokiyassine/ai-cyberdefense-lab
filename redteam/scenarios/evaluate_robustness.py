from pathlib import Path

import pandas as pd

from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score
)

ROOT = Path(__file__).resolve().parent.parent

predictions = pd.read_csv(
    ROOT / "results" /
    "robustness_replay_predictions.csv"
)

truth = pd.concat([
    pd.read_csv(
        ROOT / "scenarios" /
        "S01_ground_truth.csv"
    ).assign(scenario="S01"),

    pd.read_csv(
        ROOT / "scenarios" /
        "S02_ground_truth.csv"
    ).assign(scenario="S02")

], ignore_index=True)

assert set(predictions["event_id"]) == set(truth["event_id"])

data = predictions.merge(
    truth,
    on=["event_id", "scenario"],
    validate="one_to_one"
)

assert len(data) == 120

rows = []

for scenario in ["S01", "S02", "TOTAL"]:

    frame = (
        data if scenario == "TOTAL"
        else data[data["scenario"] == scenario]
    )

    for condition in [
        "initial_original",
        "initial_perturbed",
        "defense_original",
        "defense_perturbed"
    ]:

        actual = frame["label"]
        predicted = frame[condition]

        tn, fp, fn, tp = confusion_matrix(
            actual,
            predicted,
            labels=[0, 1]
        ).ravel()

        rows.append({
            "scenario": scenario,
            "condition": condition,
            "precision": precision_score(
                actual, predicted, zero_division=0
            ),
            "recall": recall_score(
                actual, predicted, zero_division=0
            ),
            "f1": f1_score(
                actual, predicted, zero_division=0
            ),
            "tp": int(tp),
            "fp": int(fp),
            "fn": int(fn),
            "tn": int(tn)
        })

results = pd.DataFrame(rows)

print("=== ROBUSTESSE DES SCENARIOS ===")

print(
    results.round(4).to_string(index=False)
)

results.to_csv(
    ROOT / "results" /
    "robustness_replay_evaluation.csv",
    index=False
)
