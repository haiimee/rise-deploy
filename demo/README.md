# Pre-seeded demo database

`seed.sqlite3` is a ready-to-run SQLite database containing:

- 600 synthetic students, grades, and attributes
- 10 school days of attendance (6,000 records)
- 66 class activities with 1,800 submissions
- 600 risk predictions from the trained model
- The demo login accounts documented in the README

`start.sh` copies this file to `db.sqlite3` when the app runs without
`RISE_DATABASE_URL` and no database exists yet. This keeps free-tier cold starts
fast instead of seeding and scoring 600 students on every boot.

**Synthetic data only.** Never replace this with real student records; the file
is committed to the repository.
