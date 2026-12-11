from __future__ import annotations

import json

import joblib
from django.conf import settings

DEFAULT_HIGH_RISK_THRESHOLD = 0.70
DEFAULT_MODERATE_RISK_THRESHOLD = 0.40

HIGH_RISK_THRESHOLD = DEFAULT_HIGH_RISK_THRESHOLD
MODERATE_RISK_THRESHOLD = DEFAULT_MODERATE_RISK_THRESHOLD
SETTING_HIGH_THRESHOLD_KEY = "risk_threshold_high"
SETTING_MODERATE_THRESHOLD_KEY = "risk_threshold_moderate"


def risk_thresholds():
    """Return (high, moderate) thresholds, honoring admin SystemSetting overrides."""
    try:
        from analytics.models import SystemSetting

        high = SystemSetting.objects.filter(key=SETTING_HIGH_THRESHOLD_KEY).first()
        moderate = SystemSetting.objects.filter(
            key=SETTING_MODERATE_THRESHOLD_KEY
        ).first()
        high_value = float(high.value) if high and high.value else DEFAULT_HIGH_RISK_THRESHOLD
        moderate_value = (
            float(moderate.value)
            if moderate and moderate.value
            else DEFAULT_MODERATE_RISK_THRESHOLD
        )
        return max(0.0, min(1.0, high_value)), max(0.0, min(1.0, moderate_value))
    except Exception:
        return DEFAULT_HIGH_RISK_THRESHOLD, DEFAULT_MODERATE_RISK_THRESHOLD


class Predictor:
    def __init__(self, model_path=None):
        model_path = model_path or settings.BASE_DIR / "ml_models" / "model.joblib"
        self.model = joblib.load(model_path)
        features_path = model_path.with_name("features.json")
        self.feature_columns = json.loads(features_path.read_text())
        self.high_threshold, self.moderate_threshold = risk_thresholds()

    def predict(self, feature_vector):
        values = [feature_vector[column] for column in self.feature_columns]
        probability = float(self.model.predict_proba([values])[0][1])
        return probability

    def predict_record(self, feature_vector):
        probability = self.predict(feature_vector)
        if probability >= self.high_threshold:
            risk_level = "HIGH"
        elif probability >= self.moderate_threshold:
            risk_level = "MODERATE"
        else:
            risk_level = "LOW"
        risk_score = round(probability * 100, 2)
        return probability, risk_level, risk_score

    @property
    def version(self):
        metrics_path = settings.BASE_DIR / "ml_models" / "metrics.json"
        if metrics_path.exists():
            return json.loads(metrics_path.read_text()).get("model_version", "unknown")
        return "unknown"