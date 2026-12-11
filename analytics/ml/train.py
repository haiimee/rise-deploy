from __future__ import annotations

import json

import joblib
from django.conf import settings
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import cross_val_score, train_test_split

from .features import FEATURE_COLUMNS, derive_at_risk

MODEL_VERSION = "1.0.0"


def feature_importance_table(model):
    names = FEATURE_COLUMNS
    importances = model.feature_importances_
    pairs = sorted(zip(names, importances), key=lambda pair: -pair[1])
    return [
        {"feature": name, "importance": round(float(value), 4)}
        for name, value in pairs
    ]


def current_feature_importances():
    path = model_dir() / "model.joblib"
    if not path.exists():
        return None
    model = joblib.load(path)
    return feature_importance_table(model)


def retrain_from_frame(frame, min_rows=200):
    required = set(FEATURE_COLUMNS)
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    if "at_risk" not in frame.columns:
        frame = frame.copy()
        frame["at_risk"] = [
            derive_at_risk(gwa, failed)
            for gwa, failed in zip(frame["gwa"], frame["failed_subjects"])
        ]

    if len(frame) < min_rows:
        raise ValueError(
            f"Only {len(frame)} labeled rows available (minimum {min_rows})."
        )

    X = frame[FEATURE_COLUMNS].astype(float)
    y = frame["at_risk"].astype(int)
    model, metrics = train_model(X.to_numpy(), y.to_numpy())
    save_model(model, metrics)
    return metrics


def model_dir():
    path = settings.BASE_DIR / "ml_models"
    path.mkdir(exist_ok=True)
    return path


def train_model(X, y, seed=42, cv_folds=5):
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=seed
    )

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=12,
        min_samples_leaf=4,
        class_weight="balanced_subsample",
        random_state=seed,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    cv_scores = cross_val_score(model, X_train, y_train, cv=cv_folds, scoring="accuracy")

    metrics = {
        "model_version": MODEL_VERSION,
        "num_samples": int(len(X)),
        "num_positive_at_risk": int(y.sum()),
        "accuracy": float(accuracy_score(y_test, y_pred)),
        "precision": float(precision_score(y_test, y_pred)),
        "recall": float(recall_score(y_test, y_pred)),
        "f1_score": float(f1_score(y_test, y_pred)),
        "cv_mean_accuracy": float(cv_scores.mean()),
        "cv_std_accuracy": float(cv_scores.std()),
        "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
        "feature_importances": feature_importance_table(model),
    }
    return model, metrics


def save_model(model, metrics):
    directory = model_dir()
    joblib.dump(model, directory / "model.joblib")
    (directory / "features.json").write_text(json.dumps(FEATURE_COLUMNS))
    (directory / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return directory