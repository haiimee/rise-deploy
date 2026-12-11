import sqlite3
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings


class BackupCommandTests(SimpleTestCase):
    def test_backup_creates_verified_copy_with_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source.sqlite3"
            conn = sqlite3.connect(source)
            conn.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, note TEXT)")
            conn.execute("INSERT INTO sample (note) VALUES ('hello')")
            conn.commit()
            conn.close()

            with override_settings(
                DATABASES={
                    "default": {
                        "ENGINE": "django.db.backends.sqlite3",
                        "NAME": str(source),
                    }
                }
            ):
                stdout = StringIO()
                call_command("backup_db", "--output", tmp, stdout=stdout)

            backups = sorted(tmp_path.glob("rise-*.sqlite3"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(len(list(tmp_path.glob("rise-*.manifest.txt"))), 1)

            copy = sqlite3.connect(backups[0])
            rows = copy.execute("SELECT note FROM sample").fetchall()
            copy.close()
            self.assertEqual(rows, [("hello",)])
            self.assertIn("integrity_check=ok", stdout.getvalue())

    def test_backup_fails_cleanly_when_database_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does-not-exist.sqlite3"
            with override_settings(
                DATABASES={
                    "default": {
                        "ENGINE": "django.db.backends.sqlite3",
                        "NAME": str(missing),
                    }
                }
            ):
                with self.assertRaises(CommandError):
                    call_command("backup_db", "--output", tmp, stdout=StringIO())

    def test_backup_rejects_non_sqlite_databases(self):
        with override_settings(
            DATABASES={
                "default": {
                    "ENGINE": "django.db.backends.postgresql",
                    "NAME": "rise",
                }
            }
        ):
            with self.assertRaises(CommandError):
                call_command("backup_db", stdout=StringIO())
