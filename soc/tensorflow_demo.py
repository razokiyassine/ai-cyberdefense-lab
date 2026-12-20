from pathlib import Path

import os
import json

os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
os.environ["TF_NUM_INTRAOP_THREADS"] = "2"
os.environ["TF_NUM_INTEROP_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"

import tensorflow as tf
import numpy as np
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import (
    StandardScaler,
    OneHotEncoder
)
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

tf.keras.utils.set_random_seed(42)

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

# Chargement des datasets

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
        OneHotEncoder(
            handle_unknown="ignore",
            sparse_output=False
        ),
        ["protocol"]
    )
])

X_train = preprocessor.fit_transform(
    train[FEATURES]
).astype(np.float32)

X_val = preprocessor.transform(
    validation[FEATURES]
).astype(np.float32)

X_test = preprocessor.transform(
    test[FEATURES]
).astype(np.float32)

y_train = train["label"].to_numpy(
    dtype=np.float32
).reshape(-1, 1)

# Architecture Keras

model = tf.keras.Sequential([
    tf.keras.layers.Input(
        shape=(X_train.shape[1],)
    ),

    tf.keras.layers.Dense(
        32,
        activation="relu"
    ),

    tf.keras.layers.Dense(
        16,
        activation="relu"
    ),

    tf.keras.layers.Dense(
        1,
        activation="sigmoid"
    )
])

model.compile(
    optimizer=tf.keras.optimizers.Adam(
        learning_rate=0.003
    ),
    loss="binary_crossentropy"
)

model.summary()

# Gestion du desequilibre

positive = int(train["label"].sum())
negative = len(train) - positive

weights = np.where(
    y_train.ravel() == 1,
    negative / positive,
    1.0
).astype(np.float32)


def predict(X):

    scores = model(
        X,
        training=False
    ).numpy().ravel()

    return (scores >= 0.5).astype(int)


# Entrainement

rng = np.random.default_rng(42)

best_f1 = -1
best_epoch = 0
best_weights = None

history = []

EPOCHS = 30
BATCH_SIZE = 128

print("\n=== ENTRAINEMENT TENSORFLOW ===")

for epoch in range(1, EPOCHS + 1):

    indices = rng.permutation(len(X_train))

    model.reset_metrics()

    for start in range(
        0,
        len(indices),
        BATCH_SIZE
    ):

        batch = indices[
            start:start + BATCH_SIZE
        ]

        model.train_on_batch(
            X_train[batch],
            y_train[batch],
            sample_weight=weights[batch]
        )

    val_prediction = predict(X_val)

    val_f1 = f1_score(
        validation["label"],
        val_prediction,
        zero_division=0
    )

    history.append({
        "epoch": epoch,
        "validation_f1": val_f1
    })

    if val_f1 > best_f1:

        best_f1 = val_f1
        best_epoch = epoch

        best_weights = [
            weight.copy()
            for weight in model.get_weights()
        ]

    print(
        f"Epoch {epoch:02d}/{EPOCHS} | "
        f"Validation F1={val_f1:.4f}"
    )

# Restauration du meilleur modele

model.set_weights(best_weights)

# Evaluation finale

predicted = predict(X_test)

actual = test["label"]

tn, fp, fn, tp = confusion_matrix(
    actual,
    predicted,
    labels=[0, 1]
).ravel()

result = {
    "framework": tf.__version__,
    "epochs": EPOCHS,
    "best_epoch": best_epoch,
    "validation_f1": float(best_f1),
    "accuracy": float(
        accuracy_score(actual, predicted)
    ),
    "precision": float(
        precision_score(
            actual, predicted, zero_division=0
        )
    ),
    "recall": float(
        recall_score(
            actual, predicted, zero_division=0
        )
    ),
    "f1": float(
        f1_score(
            actual, predicted, zero_division=0
        )
    ),
    "fp": int(fp),
    "fn": int(fn),
    "tp": int(tp),
    "tn": int(tn)
}

print("\n=== RESULTATS TENSORFLOW ===")

print(json.dumps(
    result,
    indent=4
))

# Sauvegarde

model.save(
    MODELS / "tensorflow_model.keras"
)

joblib.dump(
    preprocessor,
    MODELS / "tensorflow_preprocessor.joblib"
)

with (RESULTS / "tensorflow_demo.json").open("w") as file:

    json.dump(result, file, indent=4)

pd.DataFrame(history).to_csv(
    RESULTS / "tensorflow_history.csv",
    index=False
)

print("\nModele TensorFlow sauvegarde")
