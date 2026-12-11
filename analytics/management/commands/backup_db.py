"""Verified SQLite backup command (integrity-checked copy plus a manifest).

Usage:
    python manage.py backup_db
    python manage.py backup_db --output D:/rise-backups
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

SQLITE_ENGINE = 'django.db.backends.sqlite3'


class Command(BaseCommand):
    help = 'Create a verified backup of the SQLite database (integrity-checked copy + manifest).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--output',
            default=None,
            help='Backup directory (default: <BASE_DIR>/backup).',
        )
        parser.add_argument(
            '--database',
            default='default',
            help='DATABASES alias to back up (default: default).',
        )

    def handle(self, *args, **options):
        config = settings.DATABASES.get(options['database'])
        if config is None:
            raise CommandError(f"Unknown database alias: {options['database']}")
        if config['ENGINE'] != SQLITE_ENGINE:
            raise CommandError(
                'backup_db only supports SQLite databases '
                f"({SQLITE_ENGINE}); got {config['ENGINE']}."
            )

        source = Path(config['NAME'])
        if not source.exists():
            raise CommandError(f'Database file not found: {source}')

        output_dir = (
            Path(options['output']) if options['output'] else Path(settings.BASE_DIR) / 'backup'
        )
        output_dir.mkdir(parents=True, exist_ok=True)

        created = datetime.now(timezone.utc)
        stamp = created.strftime('%Y%m%d-%H%M%S-%f')
        destination = output_dir / f'rise-{stamp}.sqlite3'

        integrity = self._copy_and_check(source, destination)
        if integrity != 'ok':
            destination.unlink(missing_ok=True)
            raise CommandError(f'Backup integrity check failed: {integrity}')

        manifest = output_dir / f'rise-{stamp}.manifest.txt'
        manifest.write_text(
            f'source: {source}\n'
            f'backup: {destination.name}\n'
            f'created_utc: {created.isoformat()}\n'
            f'integrity_check: {integrity}\n'
            f'bytes: {destination.stat().st_size}\n',
            encoding='utf-8',
        )

        self.stdout.write(
            self.style.SUCCESS(
                f'Backed up {source} -> {destination} '
                f'(integrity_check=ok, {destination.stat().st_size} bytes)'
            )
        )

    def _copy_and_check(self, source, destination):
        """Copy the database with SQLite's backup API, then verify the copy."""
        try:
            source_conn = sqlite3.connect(str(source))
            destination_conn = sqlite3.connect(str(destination))
        except sqlite3.Error as exc:  # pragma: no cover - connection setup failure
            raise CommandError(f'Backup failed: {exc}') from exc

        try:
            source_conn.backup(destination_conn)
            destination_conn.commit()
            row = destination_conn.execute('PRAGMA integrity_check').fetchone()
            return row[0] if row else 'unknown'
        except sqlite3.Error as exc:
            destination.unlink(missing_ok=True)
            raise CommandError(f'Backup failed: {exc}') from exc
        finally:
            destination_conn.close()
            source_conn.close()
