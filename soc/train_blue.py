from pathlib import Path
import time

import numpy as np
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder

from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, IsolationForest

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

MODELS.mkdir(exist_ok=True)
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

train = pd.read_csv(DATA / "train.csv")
validation = pd.read_csv(DATA / "validation.csv")
test = pd.read_csv(DATA / "test.csv")

X_train = train[FEATURES]
y_train = train["label"]

# Pretraitement sans fuite de donnees

def preprocessing(scale=True):

    steps = [
        ("imputer", SimpleImputer(strategy="median"))
    ]

    if scale:
        steps.append(("scaler", StandardScaler()))

    return ColumnTransformer([
        ("numeric", Pipeline(steps), NUMERIC),
        (
            "protocol",
            Pipeline([
                (
                    "imputer",
                    SimpleImputer(strategy="most_frequent")
                ),
                (
                    "encoder",
                    OneHotEncoder(handle_unknown="ignore")
                )
            ]),
            ["protocol"]
        )
    ])

# Definition des modeles

models = {

    "logistic_regression": Pipeline([
        ("preprocess", preprocessing()),
        ("model", LogisticRegression(
            max_iter=1000,
            class_weight="balanced",
            random_state=42
        ))
    ]),

    "random_forest": Pipeline([
        ("preprocess", preprocessing(False)),
        ("model", RandomForestClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=2
        ))
    ]),

    "isolation_forest": Pipeline([
        ("preprocess", preprocessing()),
        ("model", IsolationForest(
            n_estimators=100,
            contamination=0.15,
            random_state=42,
            n_jobs=2
        ))
    ])
}

results = []

# Evaluation binaire

def evaluate(model_name, dataset_name, actual, predicted):

    tn, fp, fn, tp = confusion_matrix(
        actual,
        predicted,
        labels=[0, 1]
    ).ravel()

    results.append({
        "model": model_name,
        "dataset": dataset_name,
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
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp
    })

# Baseline : toujours predire normal

for name, data in [
    ("validation", validation),
    ("test", test)
]:

    evaluate(
        "majority_baseline",
        name,
        data["label"],
        np.zeros(len(data), dtype=int)
    )

# Apprentissage des modeles

for name, model in models.items():

    print(f"\nEntraining : {name}")

    start = time.perf_counter()

    if name == "isolation_forest":

        # Apprentissage sur les observations normales
        # connues de notre jeu d'entrainement.

        normal_train = train.loc[
            train["label"] == 0,
            FEATURES
        ]

        model.fit(normal_train)

    else:
        model.fit(X_train, y_train)

    elapsed = time.perf_counter() - start

    print(f"Temps d'apprentissage : {elapsed:.2f} s")

    joblib.dump(
        model,
        MODELS / f"{name}.joblib"
    )

    for dataset_name, data in [
        ("validation", validation),
        ("test", test)
    ]:

        predicted = model.predict(data[FEATURES])

        if name == "isolation_forest":
            predicted = (predicted == -1).astype(int)

        evaluate(
            name,
            dataset_name,
            data["label"],
            predicted
        )

# Comparaison

comparison = pd.DataFrame(results)

comparison.to_csv(
    RESULTS / "blue_model_comparison.csv",
    index=False
)

columns = [
    "model", "accuracy", "precision",
    "recall", "f1", "fpr", "fnr", "fp", "fn"
]

print("\n=== RESULTATS VALIDATION ===")

print(
    comparison.loc[
        comparison["dataset"] == "validation",
        columns
    ].round(4).to_string(index=False)
)

print("\n=== RESULTATS TEST ===")

print(
    comparison.loc[
        comparison["dataset"] == "test",
        columns
    ].round(4).to_string(index=False)
)

print("\n=== MATRICES DE CONFUSION SUR LE TEST ===")

for row in comparison[
    comparison["dataset"] == "test"
].itertuples():

    print(f"\n{row.model}")

    print(np.array([
        [row.tn, row.fp],
        [row.fn, row.tp]
    ]))

print("\nModeles sauvegardes dans :", MODELS)
print("Comparaison sauvegardee dans :", RESULTS)
