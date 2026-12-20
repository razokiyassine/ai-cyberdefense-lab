from pathlib import Path
import numpy as np
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    classification_report,
    confusion_matrix
)

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
SCENARIOS = ROOT / "scenarios"
RESULTS = ROOT / "results"

RESULTS.mkdir(exist_ok=True)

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
LABELS = ["normal", "auth", "network"]

# Chargement des datasets

train = pd.read_csv(BASE / "train.csv")
validation = pd.read_csv(BASE / "validation.csv")
test = pd.read_csv(BASE / "test.csv")

splits = [train, validation, test]

# Verification de la separation des jeux

for i in range(len(splits)):
    for j in range(i):
        assert set(splits[i]["group"]).isdisjoint(
            set(splits[j]["group"])
        )
        assert set(splits[i]["event_id"]).isdisjoint(
            set(splits[j]["event_id"])
        )

print("Separation des datasets : OK")
print("Train :", len(train))
print("Validation :", len(validation))
print("Test :", len(test))

# Baseline : regles pedagogiques

def rule_prediction(data):
    return np.select(
        [
            data["failed_logins"] >= 4,
            data["connections"] >= 10
        ],
        [
            "auth",
            "network"
        ],
        default="normal"
    )

# Pretraitement

preprocessor = ColumnTransformer([
    (
        "numeric",
        SimpleImputer(strategy="median"),
        NUMERIC
    ),
    (
        "protocol",
        Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore"))
        ]),
        ["protocol"]
    )
])

# Assistant IA

assistant = Pipeline([
    ("preprocessor", preprocessor),
    (
        "classifier",
        DecisionTreeClassifier(
            max_depth=5,
            min_samples_leaf=20,
            class_weight="balanced",
            random_state=42
        )
    )
])

assistant.fit(train[FEATURES], train["kind"])

joblib.dump(assistant, BASE / "assistant.joblib")

print("\nAssistant IA entraine avec succes")

# Evaluation

metrics = []

def evaluate(name, dataset, actual, predicted):

    metrics.append({
        "dataset": dataset,
        "method": name,
        "observations": len(actual),
        "accuracy": accuracy_score(actual, predicted),
        "macro_f1": f1_score(
            actual,
            predicted,
            labels=LABELS,
            average="macro",
            zero_division=0
        )
    })

for name, data in [
    ("Validation", validation),
    ("Test", test)
]:

    evaluate(
        "Rules",
        name,
        data["kind"],
        rule_prediction(data)
    )

    evaluate(
        "AI Decision Tree",
        name,
        data["kind"],
        assistant.predict(data[FEATURES])
    )

# Analyse des scenarios Red Team
# Les etiquettes sont chargees apres les predictions.

predictions = []

recommendations = {
    "normal": "Examiner la baseline",
    "auth": "Examiner le scenario S01",
    "network": "Examiner le scenario S02"
}

for scenario in ["S01", "S02"]:

    observations = pd.read_csv(
        SCENARIOS / f"{scenario}_observations.csv"
    )

    assert len(observations) == 60

    features = observations[FEATURES]

    output = pd.DataFrame({
        "event_id": observations["event_id"],
        "scenario": scenario,
        "pred_rule": rule_prediction(observations),
        "pred_ai": assistant.predict(features),
        "confidence": assistant.predict_proba(features).max(axis=1)
    })

    output["recommendation"] = output["pred_ai"].map(
        recommendations
    )

    predictions.append(output)

predictions = pd.concat(predictions, ignore_index=True)

predictions.to_csv(
    RESULTS / "assistant_predictions.csv",
    index=False
)

# Recuperation des veritables classes pour evaluation

truth = pd.concat([
    pd.read_csv(SCENARIOS / "S01_ground_truth.csv"),
    pd.read_csv(SCENARIOS / "S02_ground_truth.csv")
], ignore_index=True)

assert set(predictions["event_id"]) == set(truth["event_id"])

evaluation = predictions.merge(
    truth,
    on="event_id",
    validate="one_to_one"
)

assert len(evaluation) == 120

evaluate(
    "Rules",
    "S01 + S02",
    evaluation["kind"],
    evaluation["pred_rule"]
)

evaluate(
    "AI Decision Tree",
    "S01 + S02",
    evaluation["kind"],
    evaluation["pred_ai"]
)

# Export des performances

comparison = pd.DataFrame(metrics)

comparison.to_csv(
    RESULTS / "assistant_comparison.csv",
    index=False
)

print("\n=== COMPARAISON DES PERFORMANCES ===")
print(comparison.round(4).to_string(index=False))

print("\n=== RAPPORT DE CLASSIFICATION IA ===")

print(classification_report(
    evaluation["kind"],
    evaluation["pred_ai"],
    labels=LABELS,
    zero_division=0
))

print("\n=== MATRICE DE CONFUSION ===")
print("Classes :", LABELS)

print(confusion_matrix(
    evaluation["kind"],
    evaluation["pred_ai"],
    labels=LABELS
))

print("\n=== EXEMPLES DE RECOMMANDATIONS ===")

print(predictions.head(10).to_string(index=False))

print("\nResultats enregistres dans :", RESULTS)
