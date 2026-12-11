# RISE — Requirements Specification

**Web-Based AI-Assisted Predictive Analytics System for Student Academic Performance Analysis and Early Intervention in Guimba Senior High School**
Guimba Senior High School

---

## 1. Introduction

### 1.1 Purpose
RISE is a web-based system that identifies senior high school students at risk of academic failure early in the school year, enabling teachers, guidance counselors, and administrators to intervene before failure occurs.

### 1.2 Scope
The system covers student records management, grade and attribute encoding, ML-based risk prediction, intervention tracking, reporting, and role-based access for Admin, Teacher, Guidance, Parent, and Student users.

### 1.3 Definitions, Acronyms, and Abbreviations
| Term | Meaning |
|---|---|
| LRN | Learner Reference Number (12-digit DepEd identifier) |
| GWA | General Weighted Average |
| SHS | Senior High School (Grades 11 and 12) |
| STEM / ABM / HUMSS / GAS / TVL | SHS academic/track strands |
| ML | Machine Learning |
| at risk | Predicted likelihood of failing / falling below target grade |

---

## 2. Stakeholders

| Role | Needs |
|---|---|
| **Administrator** | Manage users, monitor system activity, full visibility |
| **Teacher** | Encode grades/attributes, view students, add interventions, track progress |
| **Guidance Counselor** | View risk predictions school-wide, generate reports, coordinate interventions |
| **Parent/Guardian** | Monitor own child's risk status and records |
| **Student** | View own academic standing and risk status |

---

## 3. Functional Requirements

### 3.1 Authentication and Roles (FR-AUTH)
| ID | Requirement |
|---|---|
| FR-AUTH-1 | The system shall support login/logout for all users. |
| FR-AUTH-2 | The system shall issue role-based access: Admin, Teacher, Guidance, Parent, Student. |
| FR-AUTH-3 | Anonymous users shall be redirected to the login page. |
| FR-AUTH-4 | Parent accounts shall only view the records of their linked children. |
| FR-AUTH-5 | Student accounts shall only view their own records. |
| FR-AUTH-6 | Staff-only pages shall be blocked (HTTP 403) for parent and student roles. |
| FR-AUTH-7 | User creation and the audit log shall be Admin-only. |

### 3.2 Student Management (FR-STU)
| ID | Requirement |
|---|---|
| FR-STU-1 | Authorized staff shall create, view, edit, and search student records keyed by unique LRN. |
| FR-STU-2 | Duplicate LRN values shall be rejected. |
| FR-STU-3 | Staff shall import students in bulk from CSV and export the student list to CSV. |
| FR-STU-4 | Student records shall store LRN, name, sex, birth date, grade level, strand, section, and enrollment status. |

### 3.3 Grades and Attributes (FR-GRA)
| ID | Requirement |
|---|---|
| FR-GRA-1 | Staff shall record quarterly grades per subject (Q1–Q4). |
| FR-GRA-2 | Staff shall record student attributes: absences, tardiness, attendance rate, homework completion, participation, and conduct grade. |
| FR-GRA-3 | The system shall prevent duplicate grade/attribute records for the same student, subject, quarter, and school year. |

### 3.4 Risk Prediction (FR-ML)
| ID | Requirement |
|---|---|
| FR-ML-1 | The system shall compute a risk prediction per student using a trained Random Forest model. |
| FR-ML-2 | Each prediction shall include a probability, risk score, and risk level (LOW / MODERATE / HIGH). |
| FR-ML-3 | Predictions shall be stored per school year and quarter, and idempotent re-runs shall not create duplicates. |
| FR-ML-4 | Staff shall be able to retrain the model from a CSV file with the required feature columns. |
| FR-ML-5 | The model version and training metrics shall be persisted and displayed. |

### 3.5 Interventions (FR-INT)
| ID | Requirement |
|---|---|
| FR-INT-1 | Authorized staff shall create and update intervention records (counseling, tutoring, parent conference, support program, referral, other). |
| FR-INT-2 | Interventions shall be linkable to a student's latest risk prediction and tracked with status and dates. |
| FR-INT-3 | The system shall evaluate intervention effect by comparing risk scores before and after the start date. |

### 3.6 Reporting (FR-REP)
| ID | Requirement |
|---|---|
| FR-REP-1 | Produce a printable per-student academic report including grades by subject per quarter, attributes, risk history, and interventions. |
| FR-REP-2 | Produce a school risk report summarized by strand/section, with CSV export. |
| FR-REP-3 | Export the latest predictions to CSV. |
| FR-REP-4 | Provide an insights view: risk by section, weakest subjects, and intervention effectiveness. |

### 3.7 Activity Logging (FR-AUD)
| ID | Requirement |
|---|---|
| FR-AUD-1 | Admin shall view an audit log of significant system activity (e.g., student creation, model retraining). |

### 3.8 REST API (FR-API)
| ID | Requirement |
|---|---|
| FR-API-1 | The system shall expose a REST API under `/api/v1/` allowing staff to read the student list and individual student details, including the latest risk prediction. |
| FR-API-2 | The API shall list the latest prediction per student and filter by risk level (LOW / MODERATE / HIGH). |
| FR-API-3 | The API shall provide a school summary of risk totals by risk level and by strand. |
| FR-API-4 | The API shall accept a feature vector and return the predicted probability, risk level, and risk score. |
| FR-API-5 | All API endpoints SHALL require authentication and SHALL be restricted to staff roles (Admin, Teacher, Guidance); non-staff and anonymous requests return HTTP 403. |
| FR-API-6 | Invalid request parameters (e.g., unknown risk level, missing/non-numeric features) SHALL return HTTP 400. |

---

## 4. Non-Functional Requirements

### 4.1 Security (NFR-SEC)
| ID | Requirement |
|---|---|
| NFR-SEC-1 | All database queries SHALL use the ORM/parameterized queries (no SQL string concatenation). |
| NFR-SEC-2 | Role-based access control SHALL be enforced on every view. |
| NFR-SEC-3 | Secrets (SECRET_KEY) SHALL come from environment variables, never hardcoded for production. |
| NFR-SEC-4 | Inputs SHALL be validated by Django forms before persistence. |

### 4.2 Data Privacy (NFR-PRIV)
- Student data is processed in accordance with the **Data Privacy Act of 2012 (RA 10173)**.
- The ML model runs locally — no student records are sent to external services.

### 4.3 Usability (NFR-USE)
| ID | Requirement |
|---|---|
| NFR-USE-1 | The interface SHALL use clear, consistent navigation per role. |
| NFR-USE-2 | Reports SHALL be printable from the browser. |
| NFR-USE-3 | CSV import SHALL show field requirements and reject invalid/missing columns clearly. |

### 4.4 Performance & Reliability (NFR-PERF)
| ID | Requirement |
|---|---|
| NFR-PERF-1 | The dashboard and list pages SHALL render within a few seconds for 600-student datasets. |
| NFR-PERF-2 | Prediction generation SHALL be a batch operation that can be rerun idempotently. |
| NFR-PERF-3 | All features SHALL be covered by an automated test suite with no regressions. |

### 4.5 Maintainability (NFR-MNT)
- Code is organized by feature/domain (small, focused modules).
- Management commands automate seeding, training, and prediction.
- Documentation: this document, `ARCHITECTURE.md`, `DEMO_SCRIPT.md`.

---

## 5. Candidate Data Requirements (ML Inputs)

| Feature | Source | Type |
|---|---|---|
| absences | StudentAttribute | integer |
| tardiness | StudentAttribute | integer |
| attendance_rate | StudentAttribute | decimal % |
| homework_completion | StudentAttribute | decimal % |
| participation | StudentAttribute | decimal % |
| conduct_grade | StudentAttribute | decimal |
| gwa | Aggregated from AcademicRecord (per subject term grade) | decimal |
| failed_subjects | Count of subject grades < 75 from AcademicRecord | integer |
| at_risk (label) | Derived: gwa < 80 OR failed_subjects > 0 | integer 0/1 |

---

## 6. Acceptance Criteria Overview

- [ ] All 58 automated tests pass (`python manage.py test`).
- [ ] Each role can log in and sees only permitted menus/pages.
- [ ] A 600-student dataset can be seeded, model trained, and predictions generated end-to-end.
- [ ] Student report, school report, and insights pages render real data.
- [ ] CSV import/export round-trips student data without data loss.
- [ ] Interventions show before/after risk-score change.