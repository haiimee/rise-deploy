"""One-shot, idempotent demo bootstrap for a fresh deployment.

The start script calls this only when RISE_DEMO_MODE=1. It is safe to run on
every container start: each step checks whether its data already exists, so a
persistent database is not duplicated and an ephemeral one (free tiers) is
rebuilt automatically.

For a real deployment leave RISE_DEMO_MODE unset and create your own admin
account with ``python manage.py createsuperuser`` instead.
"""

from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from accounts.models import User
from analytics.ml import dataset
from analytics.models import (
    AttendanceRecord,
    ClassActivity,
    RiskPrediction,
    Student,
)


class Command(BaseCommand):
    help = (
        "Prepare a demo deployment: seed synthetic students/records, train the "
        "model if missing, generate predictions, and create demo accounts. "
        "Idempotent."
    )

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=600)
        parser.add_argument("--school-year", default=dataset.DEFAULT_SCHOOL_YEAR)
        parser.add_argument("--term", default=dataset.DEFAULT_TERM)
        parser.add_argument(
            "--skip-accounts",
            action="store_true",
            help="Do not create the demo login accounts (safer for shared hosts).",
        )

    def handle(self, *args, **options):
        school_year = options["school_year"]
        term = options["term"]
        model_path = Path(settings.BASE_DIR) / "ml_models" / "model.joblib"

        if not Student.objects.exists():
            self.stdout.write("No students found — seeding demo data...")
            call_command(
                "seed_demo_data",
                count=options["count"],
                school_year=school_year,
                term=term,
            )
        else:
            self.stdout.write("Students already present — skipping student seed.")

        # Seeding is idempotent, but skipping it entirely keeps cold starts fast
        # when the pre-seeded demo database was restored.
        if not AttendanceRecord.objects.exists() or not ClassActivity.objects.exists():
            call_command("seed_records_demo", school_year=school_year, term=term)
        else:
            self.stdout.write("Attendance/activities already present — skipping records seed.")

        if not model_path.exists():
            self.stdout.write("No saved model — training...")
            call_command(
                "train_model",
                school_year=school_year,
                term=term,
            )
        else:
            self.stdout.write("Saved model found — skipping training.")

        if not RiskPrediction.objects.filter(
            school_year=school_year, term=term
        ).exists():
            call_command("run_predictions", school_year=school_year, term=term)
        else:
            self.stdout.write("Predictions already present — skipping scoring.")

        if options["skip_accounts"]:
            self.stdout.write("Skipping demo accounts (--skip-accounts).")
        elif User.objects.filter(username="admin").exists():
            self.stdout.write("Demo accounts already present — skipping account seed.")
        else:
            call_command(
                "seed_demo_accounts",
                school_year=school_year,
                term=term,
            )

        self.stdout.write(self.style.SUCCESS("Demo bootstrap complete."))
