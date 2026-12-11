from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from analytics.models import RiskPrediction, Student
from analytics.ml import dataset, train
from analytics.ml.predictor import Predictor


class Command(BaseCommand):
    help = "Run the saved model against students in a term and store RiskPrediction rows (idempotent per student+term+version)."

    def add_arguments(self, parser):
        parser.add_argument("--school-year", default=dataset.DEFAULT_SCHOOL_YEAR)
        parser.add_argument("--term", default=dataset.DEFAULT_TERM)

    def handle(self, *args, **options):
        try:
            predictor = Predictor()
        except (FileNotFoundError, OSError) as exc:
            raise CommandError(
                "No saved model found in ml_models/. Run `python manage.py train_model` first."
            ) from exc

        school_year = options["school_year"]
        term = options["term"]
        frame = dataset.build_dataset_from_db(school_year, term)
        if frame.empty:
            raise CommandError(
                f"No student attribute/grade data for {school_year} {term}. "
                "Run `python manage.py seed_demo_data` first."
            )

        version = train.MODEL_VERSION
        created = 0
        updated = 0
        by_level = {"LOW": 0, "MODERATE": 0, "HIGH": 0}
        alerts = []

        for _, row in frame.iterrows():
            features = {
                column: float(row[column])
                for column in predictor.feature_columns
            }
            probability, risk_level, risk_score = predictor.predict_record(features)

            student = Student.objects.get(pk=row["student_id"])
            obj, was_created = RiskPrediction.objects.update_or_create(
                student=student,
                school_year=school_year,
                term=term,
                model_version=version,
                defaults={
                    "risk_level": risk_level,
                    "risk_score": risk_score,
                    "probability": probability,
                },
            )
            if was_created:
                created += 1
            else:
                updated += 1
            by_level[risk_level] += 1
            if risk_level in ("HIGH", "MODERATE"):
                alerts.append((student, risk_level, risk_score))

        if alerts:
            from analytics.models import Notification
            from analytics.services import notify_user

            roles = ["TEACHER", "GUIDANCE", "ADMIN"]
            recipients = User.objects.filter(role__in=roles, is_active=True)
            for student, level, score in alerts:
                label = "HIGH risk" if level == "HIGH" else "Moderate risk"
                title = f"{label} flagged: {student.full_name}"
                message = f"Risk score {score}% for {school_year} {term}."
                link = f"/students/{student.pk}/"
                for user in recipients:
                    notify_user(user, Notification.Kind.RISK, title, message, link, student)

        self.stdout.write(
            self.style.SUCCESS(
                f"Predictions stored ({created} created, {updated} updated) for "
                f"{school_year} {term} using model v{version}."
            )
        )
        self.stdout.write(
            f"Risk distribution -> low: {by_level['LOW']}, "
            f"moderate: {by_level['MODERATE']}, high: {by_level['HIGH']}"
        )