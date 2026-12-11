# RISE — System Architecture

Web-Based AI-Assisted Predictive Analytics System for Student Academic Performance Analysis and Early Intervention in Guimba Senior High School
Guimba Senior High School

---

## 1. Overview

RISE follows the **Django Model-View-Template (MVT)** architecture. The browser talks to Django views, which enforce role-based permissions, render templates, and delegate data access to the ORM. A separate ML module (`analytics/ml/`) builds, stores, and runs a scikit-learn Random Forest classifier entirely on the local machine.

```
┌────────────┐   HTTP / Session auth   ┌──────────────────────────────┐
│  Browser   │ ──────────────────────▶ │  Django (rise/)               │
│  (roles)   │ ◀────────────────────── │  - urls → views               │
└────────────┘      HTML + CSS         │  - permissions per role       │
                                       │  - ORM / parameterized SQL    │
                                       └──────────────┬───────────────┘
                                                      │
                                       ┌──────────────▼───────────────┐
                                       │  Local SQLite (db.sqlite3)    │
                                       │  accounts.User (5 roles)      │
                                       │  analytics.Student, grades,   │
                                       │  attributes, predictions,     │
                                       │  interventions, guardian, log │
                                       └──────────────┬───────────────┘
                                                      │
                                       ┌──────────────▼───────────────┐
                                       │  ML pipeline (analytics/ml)   │
                                       │  features → RandomForest      │
                                       │  model.joblib + metrics.json  │
                                       │  (joblib serialized, local)   │
                                       └──────────────────────────────┘
```

---

## 2. Layers

### 2.1 Presentation (templates)
- Shared base layout `templates/base.html` with role-aware navigation.
- App templates under `analytics/templates/analytics/`.
- Server-rendered (Django Template Language); no external frontend framework.

### 2.2 Application (views/forms/permissions)
- `accounts/views.py` — login/logout, role-aware landing pages.
- `analytics/views.py` — dashboards, CRUD, reports, insights, retrain, audit log.
- `accounts/decorators.py`, `analytics/permissions.py` — reusable `StaffMixin`, role-required mixins, and an access-scoping mixin so parents/students are limited to their own records.
- `analytics/forms.py` + `analytics/admin.py` — validation and model admin.

### 2.3 Domain (models)
Two Django apps:

**accounts**
- `User(AbstractUser)` adds a `role` choice field: ADMIN, TEACHER, GUIDANCE, PARENT, STUDENT.

**analytics**
| Model | Purpose | Key relations |
|---|---|---|
| `Student` | SHS learner master record | unique LRN; 1:1 optional `user` |
| `AcademicRecord` | quarterly subject grade | FK → Student |
| `StudentAttribute` | attendance/participation/conduct metrics | FK → Student |
| `RiskPrediction` | ML output (prob, score, level, model version) | FK → Student |
| `Intervention` | guidance action for a student | FK → Student, optional FK → RiskPrediction |
| `Guardian` | parent ↔ child links | FK → User, FK → Student |
| `ActivityLog` | audit trail | FK → User |

### 2.4 Data access
- All queries go through the Django ORM (parameterized; no raw string-concatenated SQL).

---

## 3. Role Permission Matrix

| Page / area | Admin | Teacher | Guidance | Parent | Student |
|---|---|---|---|---|---|
| Dashboards | staff dashboard | staff dashboard | staff dashboard | children only | own only |
| Students CRUD | ✔ | ✔ | ✔ | ✘ | ✘ |
| Grades & attributes | ✔ | ✔ | ✔ | ✘(view only via child report) | ✘ |
| Predictions & reports | ✔ | ✔ | ✔ | child report | own report |
| Interventions | ✔ | ✔ | ✔ | ✘ | ✘ |
| Insights | ✔ | ✔ | ✔ | ✘ | ✘ |
| ML retrain | ✔ | ✔ | ✔ | ✘ | ✘ |
| School report + CSV | ✔ | ✔ | ✔ | ✘ | ✘ |
| User management | ✔ | ✘ | ✘ | ✘ | ✘ |
| Audit log | ✔ | ✘ | ✘ | ✘ | ✘ |

---

## 4. Machine Learning Pipeline

```
StudentAttribute ──┐
AcademicRecord  ──┐│   (analytics/ml/features.py)
                  ▼▼
  8 features + at_risk label ──▶ build_dataset_from_db() / CSV
                                        │
                          RandomForestClassifier(n_estimators=300,
                                                 max_depth=12,
                                                 class_weight="balanced_subsample")
                                        │
                            5-fold cross-validation + metrics
                                        │
                        joblib.dump → ml_models/model.joblib
                        features.json, metrics.json
                                        │
   Predictor.predict_record(features) ◀─┘
                                        │
   probability ──▶ risk_level:
      >= 0.70  HIGH
      >= 0.40  MODERATE
      else     LOW
```

### 4.1 Features (`analytics/ml/features.py`)
`absences`, `tardiness`, `attendance_rate`, `homework_completion`, `participation`, `conduct_grade`, `gwa`, `failed_subjects`.

### 4.2 Label (`derive_at_risk`)
`at_risk = 1` when `gwa < 80` (the at-risk threshold) **or** `failed_subjects > 0` (any subject below the 75 passing grade).

### 4.3 Model (`analytics/ml/train.py`)
- 300-tree Random Forest, `max_depth=12`, `min_samples_leaf=4`, balanced class weights.
- Stratified 80/20 train/test split; 5-fold cross-validation.
- Metrics persisted to `ml_models/metrics.json`: accuracy, precision, recall, F1, confusion matrix, model version.
- Documented baseline on synthetic data: **99.17% accuracy, precision 100%, recall ~90%**.

### 4.4 Prediction generation
`python manage.py run_predictions` (or the web retrain page) builds features from the live database for the current school year/term and is **idempotent** (updates existing rows instead of duplicating).

### 4.5 Retraining
- CLI: `python manage.py train_model --csv <file>`
- Web: `/ml/retrain/` (staff) — validates required columns, minimum 200 labeled rows, retrains, and logs to the audit trail.

---

## 5. Key Design Decisions

| Decision | Rationale |
|---|---|
| Local-only ML (joblib, no cloud API) | Privacy (RA 10173), zero cost, offline demo resilience |
| Random Forest over deep learning | Interpretable, small tabular feature set, strong results with little data |
| Management commands for seed/train/predict | Reproducible demo setup; one-command data refresh |
| Idempotent predictions | Safe to rerun after retraining or new grading period |
| Role-based permissions + per-record scoping | Least-privilege access; parents/students cannot see other students |
| SQLite | Zero-configuration for school deployment; easy demo portability |

---

## 6. Testing Strategy

- **Unit/integration:** Django `TestCase` for auth, role access, CRUD flows, imports/exports, reports, audit log (`accounts/tests.py`, `analytics/tests.py`).
- **ML tests:** synthetic-data reproducibility, label correctness, training accuracy target, prediction pipeline idempotency (`analytics/ml/tests.py`).
- **Full suite:** `python manage.py test` — 58 tests, all green (~6–7 min, dominated by model training).

---

## 7. Deployment Notes

- **Demo (LAN):** `python manage.py runserver 0.0.0.0:8000` with `RISE_ALLOWED_HOSTS=localhost,127.0.0.1,<teacher-ip>` (or `*` for a trusted lab). See `.env.example`.
- **Production:** set `RISE_DEBUG=False`, a strong `RISE_SECRET_KEY`, HTTPS, a real database, and static serving; run `python manage.py check --deploy`.