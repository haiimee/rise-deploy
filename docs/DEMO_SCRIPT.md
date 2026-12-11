# RISE — Demo Walkthrough Script (Defense)

A ~15-minute guided tour of RISE for the capstone defense. Run the app first:

```bash
python manage.py runserver
```

Open **http://127.0.0.1:8000** (or the LAN host and IP if presenting on another machine — see "LAN demo" below).

---

## 0. Landing (1 min)

- Open `/` → signed-out visitor is redirected to the **login page** (`/accounts/login/`).
- Point out the clean design; roles drive everything after login.

---

## 1. Teacher role (4 min)

**Login:** `teacher1` / `teacher123`

1. **Dashboard** (`/dashboard/`) — top stat cards (students, risk counts, intervention activity) and the at-risk table. Mention the numbers come from the live model.
2. **Students** (`/students/`) — master list with LRN, strand, section, and latest risk level per row. Search/filter.
3. **Student detail** (`/students/<pk>/`) — profile, risk badge, grade trend chart, attributes, interventions.
4. **Student report** (`/students/<pk>/report/`) — the printable one-pager:
   - grades by subject for each quarter (Q1–Q4 grid),
   - student attributes,
   - latest prediction (risk level + score + model version),
   - risk history (last 4),
   - **recommendations** auto-generated from the risk level.
   - Click **Print / Save as PDF**.
5. **Add a grade** — `/grades/new/` (choose student, subject, quarter, grade) to show data entry; or show the CSV **import** at `/students/import/` and **export** link on the student list.

> Talking point: *Teachers encode data once; RISE turns it into a per-student risk score and a printable report.*

---

## 2. Guidance / Insights (4 min)

**Login:** `guidance1` / `guidance123`

1. **Insights** (`/insights/`) — three panels:
   - **Risk by section** — which strands/sections carry the most at-risk students,
   - **Weakest subjects** — subjects with the lowest average grade,
   - **Intervention effectiveness** — compares risk score *before* vs *after* an intervention started.
2. **Interventions** (`/interventions/`) — list, then `/interventions/new/` to create one (type, student, notes, start date). Show an existing open intervention being marked **In Progress**.
3. **School report** (`/reports/school/`) — summary by strand and by section + **CSV export**. Point out this is the *early-warning* deliverable for administrators.
4. **Predictions export** — `/reports/predictions/` downloads the latest predictions CSV.
5. Optional: **Retrain** (`/ml/retrain/`) — explain that real school data can be dropped in as CSV to retrain the model from the browser.

> Talking point: *Early warning → targeted intervention → measurable improvement (before/after risk score).*

---

## 3. Parent (2 min)

**Login:** `parent1` / `parent123`

1. **Parent dashboard** (`/parent/`) — sees **only linked children** (Rosa Reyes → Juan Reyes).
2. Opens the **child's student report** — same printable report the teacher sees, but only for her child.
3. Click a student's **View** link → detail. Confirm the parent **cannot** reach staff pages (e.g., `/insights/` → 403).

> Talking point: *Parents are kept in the loop without seeing other students — least-privilege access.*

---

## 4. Student (1.5 min)

**Login:** `student1` / `student123`

1. Auto-redirected to **student dashboard** (`/student/`) — own summary, latest risk level, grade trend.
2. Opens own **report** — student sees their own performance and risk status.

---

## 5. Admin (3 min)

**Login:** `admin` / `RiseAdmin#2026`

1. **User management** (`/users/`, `/users/create/`) — create a new teacher/guidance account; pick a role.
2. **Audit log** (`/activity/`) — recent system activity (who created a student, who retrained the model) — forever-safe accountability feature.
3. **Dashboard + school report** — confirm admin sees the full staff view.

---

## 6. Explain / How-it-works (optional, 1 min)

- `/how-it-works/` — built-in explainer: features → model → risk thresholds → interventions. Great for defense Q&A.
- Behind the scenes (see `ARCHITECTURE.md`):
  - **8 features** (absences, tardiness, attendance, homework, participation, conduct, GWA, failed subjects)
  - Random Forest (300 trees), trained locally on ~600 synthetic students — **no cloud, no internet** (RA 10173-friendly).
  - Thresholds: ≥0.70 HIGH, ≥0.40 MODERATE, else LOW.
  - Retrain with real data anytime via `/ml/retrain/` or `train_model --csv`.

---

## Quick reference: demo accounts

| Username | Password | Role |
|---|---|---|
| admin | RiseAdmin#2026 | Administrator |
| teacher1 | teacher123 | Teacher |
| guidance1 | guidance123 | Guidance |
| parent1 | parent123 | Parent (Rosa Reyes) |
| student1 | student123 | Student (Juan Reyes) |

> ⚠️ Demo-only credentials — never used on a real deployment.

---

## LAN demo (presenting from another machine on the same network)

```bash
# Windows: find your machine's IP
ipconfig            # look for IPv4 Address, e.g. 192.168.1.10

# Start server on all interfaces with the allowed-hosts override
$env:RISE_ALLOWED_HOSTS="localhost,127.0.0.1,192.168.1.10"   # or "*" for a trusted lab
python manage.py runserver 0.0.0.0:8000
```

On the presenting machine open **http://192.168.1.10:8000**. If the lab firewall blocks it, allow port 8000 inbound (or use `*` for ALLOWED_HOSTS on an isolated lab network).

## Pre-demo checklist

- [ ] `python manage.py test accounts analytics` passes (58 tests).
- [ ] Server runs with no errors; hard-refresh pages once (Ctrl+Shift+R).
- [ ] Database seeded: 600+ students, predictions current (`python manage.py run_predictions`).
- [ ] Paper version of this script + login credentials on a card.
- [ ] Print a sample student report and school report **before** the demo (in case the projector fails).