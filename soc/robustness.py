from pathlib import Path

import pandas as pd
import numpy as np
import joblib

from sklearn.base import clone

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix
)

ROOT = Path(__file__).resolve().parent

DATA = ROOT / "datasets" / "prepared"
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

train = pd.read_csv(DATA / "train.csv")
validation = pd.read_csv(DATA / "validation.csv")
test = pd.read_csv(DATA / "test.csv")

initial = joblib.load(
    MODELS / "random_forest.joblib"
)


# Simulation de variations de mesure
# independantes des labels et des predictions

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


# Augmentation des donnees d'entrainement

augmented = sensor_variation(train, seed=886)

combined = pd.concat(
    [train, augmented],
    ignore_index=True
)

print("=== APPRENTISSAGE ROBUSTE ===")
print("Train original :", len(train))
print("Train augmente :", len(augmented))
print("Total apprentissage :", len(combined))

# Meme architecture et hyperparametres

robust = clone(initial)

robust.fit(
    combined[FEATURES],
    combined["label"]
)

joblib.dump(
    robust,
    MODELS / "robust_random_forest.joblib"
)

print("Modele robuste sauvegarde")


# Fonction d'evaluation

def evaluate(dataset, condition, model, data):

    actual = data["label"]

    predicted = model.predict(
        data[FEATURES]
    )

    tn, fp, fn, tp = confusion_matrix(
        actual,
        predicted,
        labels=[0, 1]
    ).ravel()

    return {
        "dataset": dataset,
        "condition": condition,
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
        "fpr": fp / max(1, fp + tn),
        "fnr": fn / max(1, fn + tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp)
    }


# Evaluation avant et apres defense

comparisons = []

for dataset, data, seed in [
    ("validation", validation, 888),
    ("test", test, 887)
]:

    modified = sensor_variation(data, seed)

    comparisons.extend([

        evaluate(
            dataset,
            "Initial / Original",
            initial,
            data
        ),

        evaluate(
            dataset,
            "Initial / Perturbed",
            initial,
            modified
        ),

        evaluate(
            dataset,
            "Defense / Original",
            robust,
            data
        ),

        evaluate(
            dataset,
            "Defense / Perturbed",
            robust,
            modified
        )

    ])

results = pd.DataFrame(comparisons)

results.to_csv(
    RESULTS / "robustness_comparison.csv",
    index=False
)

columns = [
    "condition",
    "accuracy",
    "precision",
    "recall",
    "f1",
    "fpr",
    "fnr",
    "fp",
    "fn"
]

for name in ["validation", "test"]:

    print(f"\n=== ROBUSTESSE {name.upper()} ===")

    print(
        results.loc[
            results["dataset"] == name,
            columns
        ].round(4).to_string(index=False)
    )

print("\nEvaluation de robustesse terminee")
