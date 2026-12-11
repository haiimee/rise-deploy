# Deploying RISE from GitHub

This folder is a standalone, Git-ready copy of the project. It contains
production settings, static assets, the trained model, and a Render Blueprint,
so you can push it to GitHub and go live on Render's free plan.

> **Why not GitHub Pages?** GitHub Pages only hosts static HTML/CSS/JS. RISE is
> a Django app with a database and scikit-learn model, so it needs a Python
> host. The standard free setup is: code on GitHub, app on Render. Render
> redeploys automatically on every push.

---

## 1. Create the GitHub repository

1. Go to <https://github.com/new>.
2. Name it `rise` (or anything you like).
3. Choose **Public** (free Render deploys work with public repos; private works too).
4. **Do not** add a README, `.gitignore`, or license — this folder already has them.
5. Click **Create repository**.

---

## 2. Push this folder

The copy is already a Git repository with an initial commit on `main`.
Open PowerShell in `C:\Users\Jhames\school_wok\rise-deploy` and run:

```powershell
git remote add origin https://github.com/YOUR-USERNAME/rise.git
git push -u origin main
```

If Git asks you to sign in, use a GitHub Personal Access Token as the password
(<https://github.com/settings/tokens>) or sign in through Git Credential Manager.

> Using a different folder? Run the commands from wherever this copy lives.

---

## 3. Deploy on Render

1. Create a free account at <https://render.com> and connect your GitHub account.
2. In the Render dashboard choose **New +** → **Blueprint**.
3. Select the `rise` repository. Render detects `render.yaml`.
4. Click **Apply** / **Create**. Render will:
   - install `requirements.txt`,
   - collect static files (`build.sh`),
   - migrate the database and seed the demo data (`start.sh`),
   - start Gunicorn.
5. Wait for the first build (roughly 3–6 minutes). Open the `onrender.com` URL
   shown on the service page.

### If you prefer a manual Web Service instead of the Blueprint

| Setting | Value |
|---|---|
| Environment | Python |
| Build command | `./build.sh` |
| Start command | `./start.sh` |
| `PYTHON_VERSION` | `3.14.3` |
| `RISE_DEBUG` | `0` |
| `RISE_SECRET_KEY` | click **Generate** |
| `RISE_FORCE_HTTPS` | `1` |
| `RISE_DEMO_MODE` | `1` |
| `RISE_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` |

`RISE_ALLOWED_HOSTS` is completed automatically with Render's public hostname,
and `RISE_CSRF_TRUSTED_ORIGINS` with Render's public URL.

---

## 4. Sign in

Use the demo accounts from the README:

| Username | Password | Role |
|---|---|---|
| `admin` | `RiseAdmin#2026` | Administrator |
| `teacher1` | `teacher123` | Teacher |
| `guidance1` | `guidance123` | Guidance |
| `parent1` | `parent123` | Parent |
| `student1` | `student123` | Student |

> These are demo-only credentials. Anyone who finds the URL can sign in as
> admin. Turn demo mode off before using the app with real people or data.

---

## 5. Updating the site

Every push to `main` triggers a new Render deploy:

```powershell
git add .
git commit -m "Describe your change"
git push
```

---

## Data persistence

The free plan has an **ephemeral disk**. To keep cold starts fast, `start.sh`
restores [`demo/seed.sqlite3`](demo/seed.sqlite3) — a pre-seeded database with
600 synthetic students, attendance, activities, predictions and the demo
accounts. That is fine for a demo, but any data you enter in the UI is lost on
restart/deploy.

For persistent data, add PostgreSQL:

1. Render dashboard → **New +** → **Postgres**, create a free database.
2. Open the web service → **Environment** → add `RISE_DATABASE_URL` with the
   database's **Internal Database URL** (or uncomment the `databases:` section
   in `render.yaml` and redeploy the Blueprint).
3. Redeploy. `bootstrap_demo` detects existing rows, so it will not duplicate
   students; it only fills in what is missing.

The settings also accept `RISE_DATABASE_URL` on Railway, Neon, Supabase, or any
Postgres provider (`postgres://...`).

---

## Turning off demo mode for a real deployment

1. Set `RISE_DEMO_MODE=0` (or delete it). Synthetic students/accounts will no
   longer be created on startup.
2. Create a real administrator. From the Render shell:
   ```bash
   python manage.py createsuperuser
   ```
   Then sign in at `/admin/` (the custom app roles are managed at `/users/`).
3. Set the SMTP variables so **Forgot password** sends real mail:
   `RISE_EMAIL_HOST`, `RISE_EMAIL_PORT`, `RISE_EMAIL_HOST_USER`,
   `RISE_EMAIL_HOST_PASSWORD`, `RISE_FROM_EMAIL`. See `.env.example`.
4. Work through [`docs/DEPLOYMENT-SECURITY-CHECKLIST.md`](docs/DEPLOYMENT-SECURITY-CHECKLIST.md)
   — MFA, backups, monitoring, data privacy, and a custom domain are listed there.
5. If you add a custom domain, add it to `RISE_ALLOWED_HOSTS` and
   `RISE_CSRF_TRUSTED_ORIGINS` (comma-separated), then redeploy.

---

## Troubleshooting

**Build fails at `pip install`** — check the Render build log. Python 3.14
wheels for numpy/pandas/scikit-learn are prebuilt; if a host only offers 3.13,
change `PYTHON_VERSION` in `render.yaml`, `runtime.txt`, `.python-version`, and
the GitHub workflow to `3.13`.

**`DisallowedHost` / `400 Bad Request`** — the public hostname is not in
`ALLOWED_HOSTS`. Add it to `RISE_ALLOWED_HOSTS` and redeploy.

**Pages load without styling** — `build.sh` must run `collectstatic`. Check that
the build log lists copied static files, and confirm `whitenoise` is installed.

**First request is slow** — free Render services sleep after inactivity. The
first request after sleeping takes ~30–60 seconds.

**Database looks empty after a restart** — expected on the free plan; see
[Data persistence](#data-persistence).

---

## Local check before pushing

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py bootstrap_demo
python manage.py runserver
```

To rehearse production locally (static files + no DEBUG):

```powershell
$env:RISE_DEBUG="0"
$env:RISE_SECRET_KEY="local-test-key"
$env:RISE_DEMO_MODE="1"
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py bootstrap_demo
python manage.py runserver
```
