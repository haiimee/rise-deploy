# Deploying RISE on Render

RISE is a Django application, so it needs a Python host. Render is the chosen
platform. The repo already contains everything Render needs:

| File | Purpose |
|---|---|
| `render.yaml` | Render Blueprint (build/start commands + env vars) |
| `build.sh` | Installs dependencies and runs `collectstatic` |
| `start.sh` | Restores the demo DB, runs migrations, starts Gunicorn |
| `Procfile` | Fallback process definition for Heroku-style hosts |
| `runtime.txt`, `.python-version` | Pin Python 3.14.3 |
| `demo/seed.sqlite3` | Pre-seeded demo database (600 synthetic students) |
| `ml_models/` | Trained Random Forest model + metrics |

---

## Why Render says "repository not found" / cannot connect

Render can only see repositories that **both** of these can access:

1. The GitHub account connected to Render
   (`Render Dashboard → Account Settings → GitHub`), and
2. The **Render GitHub App** installation, with the repository selected under
   *Repository access*.

A private repository owned by the **Risecaps** organization needs the approval
of a Risecaps owner. If Render is connected to a personal account that is not a
member of the organization, the repo will not appear in Render's list and the
connection will fail even though the URL is correct.

There are two reliable fixes:

### Fix A — Deploy from a public repository (fastest)

Render can deploy a public repository through **Public Git repository** without
any GitHub App permissions.

1. Make the repository public
   (`Repository → Settings → General → Danger Zone → Change visibility`), **or**
   use an existing public deployment repository such as
   `https://github.com/haiimee/rise-deploy`.
2. In Render: **New + → Web Service → Public Git repository**.
3. Paste the repository URL and continue with the settings below.

> The current live service at <https://rise-8ub3.onrender.com> was deployed
> from the public `haiimee/rise-deploy` repository, which is why it works
> without organization permissions.

### Fix B — Keep the repository private and grant the Render app access

A **Risecaps organization owner** must do this:

1. GitHub → **Organization Settings → GitHub Apps → Render → Configure**.
2. Under **Repository access**, choose **Only select repositories** and select
   `Risecaps/rise` (or **All repositories**).
3. Click **Save** / **Install**.
4. In Render, disconnect and reconnect GitHub
   (`Account Settings → GitHub`), then select the repository again.

For a personal private repo, the same setting lives at
**GitHub → Settings → Applications → Render → Configure**.

---

## Option 1 — Update the existing service (same URL)

The existing Render service is already connected to a working repository. The
simplest way to publish the latest code is to push it to that repository.

1. Add the deployment repository as a remote:
   ```powershell
   git remote add deploy https://github.com/haiimee/rise-deploy.git
   ```
2. Push the branch Render watches (`main`):
   ```powershell
   git push deploy master:main
   ```
3. Render redeploys automatically. Watch the deploy log in the dashboard.
4. Open <https://rise-8ub3.onrender.com>.

If the push is rejected with `403`, the signed-in GitHub account does not have
Write access to that repository. Sign in with the repository owner account, or
add the account as a collaborator.

## Option 2 — Create a new Render service (Blueprint)

1. Render Dashboard → **New + → Blueprint**.
2. Connect GitHub and select the repository.
3. Render detects `render.yaml`; click **Apply**.
4. Render will:
   - install `requirements.txt`,
   - collect static files (`build.sh`),
   - restore `demo/seed.sqlite3`, run migrations, and start Gunicorn
     (`start.sh`).
5. Open the generated `onrender.com` URL.

### Manual Web Service settings

| Setting | Value |
|---|---|
| Environment | Python |
| Build command | `bash build.sh` |
| Start command | `bash start.sh` |
| `PYTHON_VERSION` | `3.14.3` |
| `RISE_DEBUG` | `0` |
| `RISE_SECRET_KEY` | click **Generate** |
| `RISE_FORCE_HTTPS` | `1` |
| `RISE_DEMO_MODE` | `1` |
| `RISE_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` |

`RISE_ALLOWED_HOSTS` is completed automatically with Render's public hostname
(`RENDER_EXTERNAL_HOSTNAME`), and `RISE_CSRF_TRUSTED_ORIGINS` with
`RENDER_EXTERNAL_URL`.

---

## Demo data and persistence

The free plan has an **ephemeral disk**. To keep cold starts fast, `start.sh`
restores `demo/seed.sqlite3` on first boot. Data entered through the UI is lost
on restart or redeploy.

For persistent data, create a Render PostgreSQL instance and set
`RISE_DATABASE_URL` to its **Internal Database URL** (or uncomment the
`databases:` block in `render.yaml`). `bootstrap_demo` is idempotent, so it will
not duplicate existing rows.

## Turning off demo mode

1. Set `RISE_DEMO_MODE=0`.
2. Create a real administrator from the Render shell:
   ```bash
   python manage.py createsuperuser
   ```
3. Set the `RISE_EMAIL_*` variables for password-reset email.
4. Work through `docs/DEPLOYMENT-SECURITY-CHECKLIST.md` before go-live.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Repository missing from Render's list | Render GitHub App lacks access; see Fix A or Fix B above. |
| `Repository not found` when connecting | Private repo + wrong GitHub account, or app not installed on the org. |
| `DisallowedHost` / `400 Bad Request` | Add the hostname to `RISE_ALLOWED_HOSTS` (Render sets it automatically; custom domains must be added manually). |
| `CSRF verification failed` | Add the full origin to `RISE_CSRF_TRUSTED_ORIGINS` (e.g. `https://rise-8ub3.onrender.com`). |
| Pages load without CSS | `build.sh` did not run `collectstatic`, or `whitenoise` is missing from `requirements.txt`. |
| Build fails at `pip install` | Check the Python version; this repo pins `3.14.3` in `runtime.txt`, `.python-version`, and `render.yaml`. |
| First request is slow | Render free services sleep after inactivity; the first request can take 30–60 seconds. |
| Database empty after restart | Expected on the free plan; attach PostgreSQL or a persistent disk. |

## Demo accounts

| Username | Password | Role |
|---|---|---|
| `admin` | `RiseAdmin#2026` | Administrator |
| `teacher1` | `teacher123` | Teacher |
| `guidance1` | `guidance123` | Guidance |
| `parent1` | `parent123` | Parent |
| `student1` | `student123` | Student |

Demo-only credentials. Turn demo mode off before using real student data.
