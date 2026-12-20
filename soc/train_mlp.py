from pathlib import Path
import copy
import json
import time

import numpy as np
import pandas as pd
import joblib
import torch

from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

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

torch.manual_seed(42)
torch.set_num_threads(2)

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

# Chargement des donnees

train = pd.read_csv(DATA / "train.csv")
validation = pd.read_csv(DATA / "validation.csv")
test = pd.read_csv(DATA / "test.csv")

# Pretraitement

preprocessor = ColumnTransformer([
    (
        "numeric",
        Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler())
        ]),
        NUMERIC
    ),
    (
        "protocol",
        Pipeline([
            ("impute", SimpleImputer(strategy="most_frequent")),
            (
                "encode",
                OneHotEncoder(
                    handle_unknown="ignore",
                    sparse_output=False
                )
            )
        ]),
        ["protocol"]
    )
])

# Apprentissage du pretraitement sur train uniquement

X_train = preprocessor.fit_transform(train[FEATURES])
X_val = preprocessor.transform(validation[FEATURES])
X_test = preprocessor.transform(test[FEATURES])

def tensor(data):
    return torch.tensor(
        np.array(data, copy=True),
        dtype=torch.float32
    )

X_train = tensor(X_train)
X_val = tensor(X_val)
X_test = tensor(X_test)

y_train = tensor(
    train["label"].to_numpy()
).reshape(-1, 1)

# Construction du MLP

input_size = X_train.shape[1]

model = nn.Sequential(
    nn.Linear(input_size, 32),
    nn.ReLU(),
    nn.Linear(32, 16),
    nn.ReLU(),
    nn.Linear(16, 1)
)

print("=== ARCHITECTURE MLP ===")
print(model)

print("\nVariables d'entree :", input_size)

# Gestion du desequilibre des classes

positive = int(train["label"].sum())
negative = len(train) - positive

weight = torch.tensor([
    negative / positive
])

loss_function = nn.BCEWithLogitsLoss(
    pos_weight=weight
)

optimizer = torch.optim.Adam(
    model.parameters(),
    lr=0.003
)

loader = DataLoader(
    TensorDataset(X_train, y_train),
    batch_size=128,
    shuffle=True,
    generator=torch.Generator().manual_seed(42)
)

# Prediction

def predict(X):

    model.eval()

    with torch.no_grad():

        scores = torch.sigmoid(model(X))

    return (
        scores.reshape(-1).numpy() >= 0.5
    ).astype(int)

# Entrainement

EPOCHS = 30

best_f1 = -1
best_state = None
best_epoch = 0

history = []

start = time.perf_counter()

print("\n=== APPRENTISSAGE ===")

for epoch in range(1, EPOCHS + 1):

    model.train()

    total_loss = 0

    for X_batch, y_batch in loader:

        optimizer.zero_grad()

        output = model(X_batch)

        loss = loss_function(output, y_batch)

        loss.backward()

        optimizer.step()

        total_loss += loss.item() * len(X_batch)

    average_loss = total_loss / len(X_train)

    val_prediction = predict(X_val)

    val_f1 = f1_score(
        validation["label"],
        val_prediction,
        zero_division=0
    )

    history.append({
        "epoch": epoch,
        "loss": average_loss,
        "validation_f1": val_f1
    })

    if val_f1 > best_f1:

        best_f1 = val_f1
        best_epoch = epoch

        best_state = copy.deepcopy(
            model.state_dict()
        )

    print(
        f"Epoch {epoch:02d}/{EPOCHS} | "
        f"Loss={average_loss:.4f} | "
        f"Validation F1={val_f1:.4f}"
    )

elapsed = time.perf_counter() - start

# Restaurer le meilleur modele selon la validation

model.load_state_dict(best_state)

print("\nMeilleure epoch :", best_epoch)
print("Meilleur F1 validation :", round(best_f1, 4))
print("Temps total :", round(elapsed, 2), "secondes")

# Evaluation

def evaluate(name, actual, predicted):

    tn, fp, fn, tp = confusion_matrix(
        actual,
        predicted,
        labels=[0, 1]
    ).ravel()

    return {
        "model": "mlp_pytorch",
        "dataset": name,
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

validation_result = evaluate(
    "validation",
    validation["label"],
    predict(X_val)
)

# Selection du modele operationnel uniquement
# selon les resultats de validation

previous = pd.read_csv(
    RESULTS / "blue_model_comparison.csv"
)

candidates = pd.concat([
    previous[previous["dataset"] == "validation"],
    pd.DataFrame([validation_result])
], ignore_index=True)

candidates = candidates[
    candidates["model"] != "majority_baseline"
]

best_model = candidates.sort_values(
    ["f1", "recall", "model"],
    ascending=[False, False, True]
).iloc[0]

selection = {
    "model": str(best_model["model"]),
    "criterion": "validation_f1",
    "validation_f1": float(best_model["f1"])
}

# Evaluation finale du MLP

test_result = evaluate(
    "test",
    test["label"],
    predict(X_test)
)

mlp_results = pd.DataFrame([
    validation_result,
    test_result
])

# Sauvegarde

joblib.dump(
    preprocessor,
    MODELS / "mlp_preprocessor.joblib"
)

torch.save(
    model.state_dict(),
    MODELS / "mlp_weights.pt"
)

with (MODELS / "mlp_config.json").open("w") as file:

    json.dump({
        "features": FEATURES,
        "input_size": input_size,
        "hidden_layers": [32, 16],
        "threshold": 0.5,
        "best_epoch": best_epoch
    }, file, indent=4)

with (RESULTS / "model_selection.json").open("w") as file:
    json.dump(selection, file, indent=4)

pd.DataFrame(history).to_csv(
    RESULTS / "mlp_history.csv",
    index=False
)

mlp_results.to_csv(
    RESULTS / "mlp_comparison.csv",
    index=False
)

comparison = pd.concat([
    previous,
    mlp_results
], ignore_index=True)

comparison.to_csv(
    RESULTS / "blue_all_models.csv",
    index=False
)

# Affichage final

columns = [
    "model", "accuracy", "precision",
    "recall", "f1", "fp", "fn"
]

print("\n=== COMPARAISON VALIDATION ===")

print(
    comparison.loc[
        comparison["dataset"] == "validation",
        columns
    ].round(4).to_string(index=False)
)

print("\n=== COMPARAISON TEST ===")

print(
    comparison.loc[
        comparison["dataset"] == "test",
        columns
    ].round(4).to_string(index=False)
)

print("\n=== MATRICE DE CONFUSION MLP ===")

print(np.array([
    [test_result["tn"], test_result["fp"]],
    [test_result["fn"], test_result["tp"]]
]))

print("\n=== MODELE OPERATIONNEL RETENU ===")
print(json.dumps(selection, indent=4))

print("\nEntrainement termine")
