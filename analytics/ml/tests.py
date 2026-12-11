from django.core.management import call_command
from django.test import TestCase

from analytics.models import RiskPrediction, Student
from analytics.ml import dataset, train
from analytics.ml.features import FEATURE_COLUMNS, derive_at_risk
from analytics.ml.predictor import Predictor


class DatasetTests(TestCase):
    def test_generated_frame_has_all_columns(self):
        frame = dataset.generate_synthetic_students(count=100, seed=7)
        for column in FEATURE_COLUMNS + ["at_risk", "strand", "grade_level", "school_year", "term"]:
            self.assertIn(column, frame.columns)

    def test_generated_grades_are_valid_range(self):
        frame = dataset.generate_synthetic_students(count=100, seed=7)
        self.assertTrue((frame["gwa"] >= 60).all())
        self.assertTrue((frame["gwa"] <= 100).all())

    def test_given_seed_generation_is_reproducible(self):
        a = dataset.generate_synthetic_students(count=50, seed=42)
        b = dataset.generate_synthetic_students(count=50, seed=42)
        self.assertTrue(a[FEATURE_COLUMNS].equals(b[FEATURE_COLUMNS]))

    def test_generation_contains_both_classes(self):
        frame = dataset.generate_synthetic_students(count=300, seed=7)
        self.assertEqual(set(frame["at_risk"]), {0, 1})


class LabelTests(TestCase):
    def test_high_gwa_not_at_risk(self):
        self.assertEqual(derive_at_risk(85.0, 0), 0)

    def test_below_threshold_is_at_risk(self):
        self.assertEqual(derive_at_risk(79.0, 0), 1)

    def test_any_failing_subject_is_at_risk(self):
        self.assertEqual(derive_at_risk(90.0, 1), 1)


class TrainingTests(TestCase):
    def test_training_reaches_accuracy_target(self):
        frame = dataset.generate_synthetic_students(count=600, seed=42)
        X = frame[FEATURE_COLUMNS].astype(float).to_numpy()
        y = frame["at_risk"].astype(int).to_numpy()
        model, metrics = train.train_model(X, y)
        self.assertGreaterEqual(metrics["accuracy"], 0.85)
        self.assertGreaterEqual(metrics["cv_mean_accuracy"], 0.85)
        self.assertAlmostEqual(metrics["num_samples"], 600)


class PredictionPipelineTests(TestCase):
    def test_run_predictions_command_creates_rows(self):
        call_command("seed_demo_data", count=200, verbosity=0)
        call_command("train_model", verbosity=0)
        call_command("run_predictions", verbosity=0)
        self.assertEqual(RiskPrediction.objects.count(), 200)
        stored_levels = set(
            RiskPrediction.objects.values_list("risk_level", flat=True)
        )
        self.assertTrue(stored_levels <= {"LOW", "MODERATE", "HIGH"})

    def test_run_predictions_is_idempotent(self):
        call_command("seed_demo_data", count=250, verbosity=0)
        call_command("train_model", verbosity=0)
        call_command("run_predictions", verbosity=0)
        call_command("run_predictions", verbosity=0)
        self.assertEqual(RiskPrediction.objects.count(), 250)