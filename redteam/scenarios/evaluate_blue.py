from pathlib import Path
import pandas as pd

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix
)

ROOT = Path(__file__).resolve().parent.parent

SCENARIOS = ROOT / "scenarios"
RESULTS = ROOT / "results"

predictions = pd.read_csv(
    RESULTS / "blue_replay_predictions.csv"
)

truth = pd.concat([
    pd.read_csv(
        SCENARIOS / "S01_ground_truth.csv"
    ).assign(scenario="S01"),

    pd.read_csv(
        SCENARIOS / "S02_ground_truth.csv"
    ).assign(scenario="S02")

], ignore_index=True)

assert set(predictions["event_id"]) == set(truth["event_id"])

data = predictions.merge(
    truth,
    on=["event_id", "scenario"],
    validate="one_to_one"
)

assert len(data) == 120

metrics = []

def evaluate(name, frame):

    actual = frame["label"]
    predicted = frame["prediction"]

    tn, fp, fn, tp = confusion_matrix(
        actual,
        predicted,
        labels=[0, 1]
    ).ravel()

    row = {
        "scenario": name,
        "observations": len(frame),
        "accuracy": accuracy_score(actual, predicted),
        "precision": precision_score(
            actual, predicted, zero_division=0
        ),
        "recall": recall_score(
            actual, predicted, zero_division=0
        ),
        "f1": f1_score(
            actual, predicted, zero_division=0
        ),
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp
    }

    metrics.append(row)

    print(f"\n=== EVALUATION {name} ===")

    print("Vrais positifs :", tp)
    print("Vrais negatifs :", tn)
    print("Faux positifs :", fp)
    print("Faux negatifs :", fn)

    print("Recall :", round(row["recall"] * 100, 2), "%")
    print("F1 :", round(row["f1"] * 100, 2), "%")

for scenario in ["S01", "S02"]:

    evaluate(
        scenario,
        data[data["scenario"] == scenario]
    )

evaluate("TOTAL", data)

comparison = pd.DataFrame(metrics)

comparison.to_csv(
    RESULTS / "blue_replay_evaluation.csv",
    index=False
)

errors = data[
    data["prediction"] != data["label"]
]

errors.to_csv(
    RESULTS / "blue_replay_errors.csv",
    index=False
)

print("\n=== COMPARAISON FINALE ===")
print(comparison.round(4).to_string(index=False))
