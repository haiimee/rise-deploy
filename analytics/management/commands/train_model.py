from django.core.management.base import BaseCommand, CommandError

from analytics.ml import dataset, train
from analytics.ml.features import FEATURE_COLUMNS


class Command(BaseCommand):
    help = "Train the at-risk classifier and save it to ml_models/. Uses DB data, or a CSV with --csv."

    def add_arguments(self, parser):
        parser.add_argument("--csv", help="Optional path to a training CSV. Columns must include the feature set and either 'at_risk' or grade columns to derive labels.")
        parser.add_argument("--school-year", default=dataset.DEFAULT_SCHOOL_YEAR)
        parser.add_argument("--term", default=dataset.DEFAULT_TERM)
        parser.add_argument("--min-rows", type=int, default=200)

    def handle(self, *args, **options):
        csv_path = options["csv"]
        if csv_path:
            frame = dataset.load_csv(csv_path)
        else:
            frame = dataset.build_dataset_from_db(options["school_year"], options["term"])

        required = set(FEATURE_COLUMNS)
        missing = required - set(frame.columns)
        if missing:
            raise CommandError(f"Dataset is missing required columns: {sorted(missing)}")

        if "at_risk" not in frame.columns:
            frame["at_risk"] = [
                dataset.derive_at_risk(gwa, failed)
                for gwa, failed in zip(frame["gwa"], frame["failed_subjects"])
            ]

        if len(frame) < options["min_rows"]:
            raise CommandError(
                f"Only {len(frame)} labeled rows available (minimum {options['min_rows']}). "
                "Run `python manage.py seed_demo_data` to generate demo data, or pass --csv."
            )

        X = frame[FEATURE_COLUMNS].astype(float)
        y = frame["at_risk"].astype(int)

        self.stdout.write(
            f"Training on {len(frame)} samples, "
            f"{int(y.sum())} at-risk ({y.sum() / len(y) * 100:.1f}%)."
        )
        model, metrics = train.train_model(X.to_numpy(), y.to_numpy())

        train.save_model(model, metrics)

        self.stdout.write(self.style.SUCCESS(f"\nModel v{metrics['model_version']} trained and saved to ml_models/."))
        self.stdout.write(f"Accuracy:          {metrics['accuracy'] * 100:.2f}%")
        self.stdout.write(f"Cross-val (CV-5):  {metrics['cv_mean_accuracy'] * 100:.2f}% +/- {metrics['cv_std_accuracy'] * 100:.2f}%")
        self.stdout.write(f"Precision:         {metrics['precision'] * 100:.2f}%")
        self.stdout.write(f"Recall (at-risk):  {metrics['recall'] * 100:.2f}%")
        self.stdout.write(f"F1 score:          {metrics['f1_score'] * 100:.2f}%")
        self.stdout.write(f"Confusion matrix:  {metrics['confusion_matrix']}")