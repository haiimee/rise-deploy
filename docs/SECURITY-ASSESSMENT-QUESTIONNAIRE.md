# APPLICATION & WEBSITE SECURITY ASSESSMENT QUESTIONNAIRE

**Assessment Status Legend:** Implemented = control/process exists and evidence is available. | Partial = incomplete/inconsistent. | Not Implemented = absent. | Evidence Pending = claimed but evidence not yet provided. | Planned = not yet applicable in the current pre-deployment state; control is scheduled to be implemented at deployment.

> No passwords, API keys, secrets, private keys, tokens, or other credentials are disclosed in this document.

---

## APPLICATION / WEBSITE IDENTIFICATION

| Field | Value |
|---|---|
| Asset ID | *(TBD by CAPSTONE asset register)* |
| Application / Website Name | RISE: A Web-Based AI-Assisted Predictive Analytics System for Student Academic Performance Analysis and Early Intervention in Guimba Senior High School |
| Production FQDN / URL | Not yet deployed — development only (`http://localhost:8000`) |
| Environment | Development / Demo (single environment on a Windows workstation) |
| Business Owner | *(TBD — capstone project sponsor / Guimba SHS representative)* |
| Technical Owner | *(TBD — capstone developer)* |
| Criticality | Medium (decision-support tool for student early intervention; not yet in production) |
| Internet Exposure | None — localhost only, no public FQDN, no open ports |
| Hosting / Cloud Provider | None — local Windows workstation |
| Assessment Date | 2026-10-19 |
| Assessor | *(TBD)* |
| YOUR CAPSTONE IT Representative | *(TBD)* |
| Assessment Status | Draft — pre-deployment baseline assessment |

---

## A. OWNERSHIP, PURPOSE & ARCHITECTURE

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| A1 | What is the business purpose of this website/application? | System description / owner confirmation | A.5.9, A.5.2 | **Implemented** — School-based predictive analytics platform for Guimba Senior High School. Predicts student risk of academic underperformance (High/Moderate/Low) from grades, attendance, and learner attributes; supports case notes, interventions, meetings, escalations, parent consent, and parent–teacher messaging to enable early intervention. Evidence: `README.md`, `PROGRESS.md`, in-app "How RISE works" page. | Formal business-owner sign-off to be attached before production. Owner: *(TBD)*. Due: *(TBD)* |
| A2 | Who is the business owner and technical/application owner? | Asset register / RACI | A.5.2, A.5.9 | **Evidence Pending** — Capstone team serves as de-facto technical owner (single-developer project); no formal asset register/RACI exists yet. | Create simple RACI/asset-register entry for RISE. Owner: *(TBD)*. Due: pre-deployment |
| A3 | Is the system Production, Staging, Development, or Test? Are environments separated? | Environment/project structure | A.8.31 | **Partial** — Single Development/Demo environment (local workstation). No production or staging environment exists, so no production/non-production mixing risk today; separation must be established at deployment. Config already externalized via environment variables (`RISE_SECRET_KEY`, `RISE_DEBUG`, `RISE_ALLOWED_HOSTS` in `.env.example`). | Define prod/staging separation plan before go-live. Owner: *(TBD)*. Due: pre-deployment |
| A4 | Provide the high-level architecture: frontend, API/backend, database, storage, external services, and identity provider. | Architecture / data-flow diagram | A.5.9, A.5.14 | **Implemented** — Monolithic Django 6.0.2 application: server-rendered templates (vanilla CSS/JS, no CDN dependencies) + REST API (Django REST Framework 3.18.1); SQLite database (`db.sqlite3`); local filesystem for static/ML artifacts; scikit-learn/joblib offline ML predictor; identity = Django built-in session authentication (custom `accounts.User`, no external IdP); no external services (fully offline). | Attach diagram from Minimum Evidence Package (item 1). Owner: *(TBD)*. Due: *(TBD)* |
| A5 | Identify all domains, subdomains, APIs, mobile components, and external services supporting the application. | Application inventory | A.5.9 | **Implemented (baseline)** — No domain/subdomains (undeclared, not deployed); no mobile components; no external services. API endpoints under `/api/v1/`: `students/`, `students/<pk>/`, `predictions/`, `school-summary/`, `score/` (`analytics/api/urls.py`). | Update inventory when a production FQDN/subdomains are provisioned. Owner: *(TBD)*. Due: at deployment |

---

## B. HOSTING, CLOUD & DEPLOYMENT

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| B1 | Where is the application hosted and which account/project owns production? | Cloud console/project evidence | A.5.23, A.5.9 | **Planned (pre-deployment)** — Not hosted; runs on a local Windows workstation. No cloud account or project exists. | Re-assess when hosting is selected; document owning account. Owner: *(TBD)*. Due: at deployment |
| B2 | Who has administrative access to the hosting/cloud account? | Admin/access list | A.5.18, A.8.2 | **Planned (pre-deployment)** — No hosting account. Local OS account of the developer currently has full control of files and database. | Document hosting admin list at deployment. Owner: *(TBD)*. Due: at deployment |
| B3 | Is MFA enabled for hosting/cloud administrators? | MFA evidence | A.5.17 | **Not Implemented** — No hosting account; no MFA anywhere (application has no MFA either). | Enable MFA on hosting/DNS/admin accounts at deployment. Owner: *(TBD)*. Due: at deployment |
| B4 | Who can deploy or modify production? | RBAC/deployment permissions | A.5.18, A.8.2 | **Not Implemented (pre-deployment)** — No deployment pipeline; code changes made directly by the developer on the working machine (`git` local repository, no remote). | Define deployment role/permissions before go-live. Owner: *(TBD)*. Due: pre-deployment |
| B5 | Are production deployments authorized, tested, and logged? | Deployment history/change records | A.8.32 | **Partial** — Change history exists in local git commits (conventional commit messages); automated test suite (184 tests) run before commits. Formal deployment authorization/log does not exist because there is no production deployment. | Add deployment checklist + deploy log at go-live. Owner: *(TBD)*. Due: pre-deployment |
| B6 | Are production and non-production resources separated? | Project/account/environment evidence | A.8.31 | **Planned (pre-deployment)** — Only one environment (dev/demo) exists. | Re-assess at deployment. Owner: *(TBD)*. Due: at deployment |
| B7 | Are cloud-provider security, privacy, availability, and contractual requirements evaluated? | Vendor assessment/contracts | A.5.19, A.5.20, A.5.23 | **Planned (pre-deployment)** — No cloud provider selected. | Perform vendor evaluation before choosing hosting. Owner: *(TBD)*. Due: at deployment |

---

## C. DOMAIN, TLS & WEB CONFIGURATION

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| C1 | What are the authoritative DNS records and DNS provider? | DNS record export/screenshot — *Cloudflare – 1.1.1.1* | A.8.20, A.5.9 | **Evidence Pending** — No domain is bound to the application yet. Assessor noted Cloudflare as intended/provided DNS provider; DNS record export still to be attached. | Attach DNS export when domain is provisioned. Owner: *(TBD)*. Due: at deployment |
| C2 | Is HTTPS enforced and are valid TLS certificates maintained? | TLS/certificate evidence — *1.3* | A.8.24 | **Partial (code ready) / Not Implemented (deployment)** — Development server serves HTTP only on `localhost`; no TLS certificate yet. Application-side enforcement is now built and opt-in via environment variables: setting `RISE_FORCE_HTTPS=1` enables `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS (`SECURE_HSTS_SECONDS`, default 1 year, include-subdomains) and `SECURE_PROXY_SSL_HEADER`. | Provision valid certificate (TLS 1.2+; target 1.3) and set `RISE_FORCE_HTTPS=1` in production. Owner: *(TBD)*. Due: pre-deployment |
| C3 | Who controls the domain/DNS account, and is administrative MFA enabled? | Ownership/MFA evidence | A.5.17, A.5.18 | **Evidence Pending** — Domain/DNS account ownership and MFA state not yet evidenced. | Document owner; require MFA on Cloudflare admin. Owner: *(TBD)*. Due: at deployment |
| C4 | Are obsolete subdomains, DNS records, certificates, and public endpoints periodically reviewed? | Review records | A.5.9 | **Planned (pre-deployment)** — No subdomains, certificates, or public endpoints exist. | Establish periodic review at deployment. Owner: *(TBD)*. Due: at deployment |
| C5 | Are web-server/security configurations reviewed for unnecessary exposure and secure defaults? | Configuration/security review | A.8.20, A.8.9 | **Implemented (application layer)** — Framework secure defaults active: `SecurityMiddleware`, `XFrameOptionsMiddleware` (clickjacking), `CsrfViewMiddleware`, `ALLOWED_HOSTS` restricted via env, Django admin not used as primary UI, only intended URLs routed. Security headers now configured: `X_FRAME_OPTIONS='DENY'`, `SECURE_CONTENT_TYPE_NOSNIFF=True`, `SECURE_REFERRER_POLICY='same-origin'`; `SECURE_*`/HSTS flags available via `RISE_FORCE_HTTPS` (C2). Remaining work is web-server-level (TLS termination, reverse proxy) at deployment. | Complete web-server/proxy configuration review against the Django deployment checklist at go-live. Owner: *(TBD)*. Due: pre-deployment |

---

## D. APPLICATION SECURITY & SECURE DEVELOPMENT

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| D1 | Where is source code stored and who can access it? | Repository access list | A.8.4 | **Partial** — Local `git` repository on the developer's workstation only; **no remote origin** (no GitHub/GitLab), so access list = local OS user only. Single point of dependency. | Move to an access-controlled remote repository; document collaborators. Owner: *(TBD)*. Due: pre-deployment |
| D2 | Are code changes reviewed, tested, approved, and traceable before production? | Pull requests/change/release records | A.8.25, A.8.32 | **Partial** — Changes are traceable via conventional git commits (e.g., `feat: add case management…`, `151a519 feat: improve login page UI/UX`); TDD workflow with 184 automated tests, all green (including typed input validation: 12-digit LRN, consecutive `YYYY-YYYY` school year, 0-100 grades/percentages, finite API features, and non-reversed date ranges). **Gap:** no peer review/PR approval (single developer), no release records. | Introduce PR review (even with a classmate/supervisor) and release tagging. Owner: *(TBD)*. Due: pre-deployment |
| D3 | Are dependencies, libraries, frameworks, and vulnerabilities monitored and updated? | Dependency reports/patch records | A.8.8, A.8.28 | **Partial** — `requirements.txt` pins Django 6.0.2 and DRF 3.18.1 (current major versions); no automated dependency scanning (no Dependabot/`pip-audit`), `numpy`/`pandas`/`scikit-learn`/`joblib` unpinned. | Add `pip-audit` (or equivalent) to workflow; pin all dependencies; enable advisory monitoring. Owner: *(TBD)*. Due: pre-deployment |
| D4 | Are secrets, passwords, API keys, tokens, and private keys prevented from source/public repositories? | Secret scanning evidence | A.8.24, A.8.28 | **Implemented (application layer)** — Secrets read from environment variables (`RISE_SECRET_KEY`); `.env`, `db.sqlite3`, `logs/` are git-ignored; `.env.example` documents placeholders; no credentials appear in tracked files (repository reviewed). The insecure `SECRET_KEY` fallback is now **DEBUG-only**: when `RISE_DEBUG` is off and `RISE_SECRET_KEY` is unset the process **fails fast** with `ImproperlyConfigured` (tested). **Remaining:** automated secret scanning in CI (gitleaks/`pip-audit`) to be added with the remote repository (D1/D3). | Add CI secret scanning. Owner: *(TBD)*. Due: pre-deployment |
| D5 | Are secure coding practices applied? | Secure development standard/checklist | A.8.25, A.8.28 | **Partial** — Applied by convention: Django ORM (no raw SQL concatenation), CSRF tokens on all forms, template auto-escaping (XSS), form/schema validation (`ModelForm`, DRF serializers), role-based view mixins, password validators (similarity/length/common-password/numeric), session-based auth (no tokens in JS), automated tests incl. permission tests (403 checks). **Gaps:** no written secure-coding checklist, no static analysis (linting/type-check), no formal security review per release. | Adopt a written secure-coding checklist + run a static analyzer (ruff/bandit). Owner: *(TBD)*. Due: pre-deployment |
| D6 | Is security testing/VAPT performed according to risk and authorization? | VAPT report/remediation tracker | A.8.8, A.8.29 | **Not Implemented** — No VAPT/penetration test performed (no production scope to test). Internal test suite covers functional and authorization behavior only. | Schedule authorized VAPT before/at production go-live. Owner: *(TBD)*. Due: pre-deployment |

---

## E. AUTHENTICATION, SESSIONS & ACCESS CONTROL

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| E1 | How do users authenticate? | Authentication architecture | A.5.15, A.5.16 | **Implemented** - Password sign-in via Django's `AuthenticationForm` over server-side sessions (`LoginView` at `/login/`, `LOGOUT_REDIRECT_URL`). `EmailOrUsernameBackend` accepts the registered email or the internal username; public sign-up only collects name (first/middle/last), email, role and password — the username is generated automatically and never shown in the form. The REST API now uses **`SessionAuthentication` only** - `BasicAuthentication` was removed so API credentials are never sent as HTTP Basic (tested: no Basic auth in `DEFAULT_AUTHENTICATION_CLASSES`). Password hashing via Django's default (PBKDF2). | Consider short-lived token auth if the API is ever exposed to non-browser clients. Owner: *(TBD)*. Due: *(TBD)* |
| E2 | Is MFA available and/or mandatory for administrators and high-risk users? | MFA policy/configuration | A.5.17 | **Not Implemented** — No MFA capability or policy. | Add MFA (at minimum for ADMIN) before production. Owner: *(TBD)*. Due: pre-deployment |
| E3 | How are accounts created, approved, changed, disabled, and removed? | Account lifecycle procedure/records | A.5.18 | **Partial** - Students and parents can self-register at `/register/` using first name, optional middle name, last name, an email not already registered, and password (no username field; a unique internal username is generated from the name, and sign-in is by email or generated username); role locked to STUDENT/PARENT, validated passwords, per-IP rate limit with `X-Forwarded-For` spoofing blocked, auto-login, recorded in `ActivityLog` as `user.registered`. Teacher/guidance/admin accounts are created only by an ADMIN through the in-app "Users" screen; disable/delete handled by ADMIN in-app; all lifecycle actions recorded in `ActivityLog`. **Gaps:** no documented lifecycle procedure, no approval/identity verification for self-registered accounts, no periodic deprovisioning for leavers. | Document account lifecycle procedure (joiner/mover/leaver), including approval/verification of self-registered accounts. Owner: *(TBD)*. Due: pre-deployment |
| E4 | Are application roles based on job responsibilities and least privilege? | RBAC/role matrix | A.5.15, A.5.18 | **Implemented** — Five roles: `ADMIN`, `TEACHER`, `GUIDANCE`, `PARENT`, `STUDENT` on custom `accounts.User`. Server-enforced via `RoleRequiredMixin` (`STAFF_MIXIN_ROLES = TEACHER, GUIDANCE`), ADMIN passes staff/role gates; parents restricted to own children; students to own records; API gated by `IsAuthenticated` + `IsStaffRole` (staff roles only). 184 automated tests include negative permission checks (403s). | Attach role matrix (Minimum Evidence Package item 5). Owner: *(TBD)*. Due: *(TBD)* |
| E5 | Are privileged accounts separated from normal user accounts? | Admin account inventory | A.8.2 | **Partial** — ADMIN role separated functionally; no shared admin login observed; superuser used for administration. **Gap:** no separate named privileged accounts policy / no privileged-account inventory. | Create privileged account inventory; prohibit shared admin credentials. Owner: *(TBD)*. Due: pre-deployment |
| E6 | Are access rights periodically reviewed? | Access review evidence | A.5.18 | **Not Implemented** — No periodic access review process (single small user base; user management screen exists but no review schedule). | Define quarterly access review (even a simple checklist). Owner: *(TBD)*. Due: pre-deployment |
| E7 | Are sessions, password reset, and account recovery protected? | Security design/test evidence | A.8.5, A.8.26 | **Implemented (application layer)** — Sessions: server-side Django sessions; `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_AGE` 12h with sliding refresh (`SESSION_SAVE_EVERY_REQUEST`), `SESSION_COOKIE_SAMESITE='Lax'`, `CSRF_COOKIE_SAMESITE='Lax'`; `LOGIN_URL` redirect protection. Self-service **password reset is now implemented** (`/password_reset/` → email link → confirm → complete) using Django's one-time token flow; the link is exposed as "Forgot password?" on the login page, and email uses the console backend in dev (SMTP via `RISE_EMAIL_*` env vars in production). | Configure real SMTP backend and session/CSRF secure cookies (C2) at deployment. Owner: *(TBD)*. Due: pre-deployment |

---

## F. DATA, PRIVACY & INFORMATION HANDLING

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| F1 | What information does the application collect, process, transmit, or store? | Data inventory/data-flow | A.5.12, A.5.13 | **Partial** — Data inventory derivable from models but not formally documented: student records (name, LRN, strand, enrollment), grades, attendance, learner attributes, ML risk predictions + explanations, interventions/case notes/meetings/escalations, consents, parent–teacher messages, notification + activity logs, user accounts (first/middle/last name, email — unique at signup, generated username, password hash, role). | Produce formal data inventory + data-flow diagram. Owner: *(TBD)*. Due: pre-deployment |
| F2 | Does it process personal, employee, client, financial, operational, or confidential information? | Classification/records | A.5.12, A.5.34 | **Not Implemented (classification)** — Yes, it processes **personal data of minors** (students: identity + academic + attendance), staff/guardian contact data, and confidential case notes/messages. No formal data classification scheme or processing record exists. | Classify data (at least Public/Internal/Confidential) and create processing record. Owner: *(TBD)*. Due: pre-deployment |
| F3 | Where is data stored, including databases, object storage, backups, and logs? | Data-flow/storage inventory | A.5.9, A.5.14 | **Implemented (baseline)** — All in one local SQLite file `db.sqlite3` (git-ignored) on the workstation; `ActivityLog` rows also in the same DB; no object storage; logs not shipped elsewhere. | Document storage; move DB to a managed service with backups at deployment. Owner: *(TBD)*. Due: at deployment |
| F4 | Is sensitive/confidential information protected in transit and at rest where appropriate? | Encryption evidence | A.8.24 | **Not Implemented (transit) / Partial (rest)** — At rest: SQLite file protected only by OS file permissions (no application-level/DB encryption). In transit: HTTP only (localhost); no TLS. Passwords hashed (PBKDF2). | Enforce HTTPS/TLS in transit; consider encrypted storage/managed DB for at-rest protection. Owner: *(TBD)*. Due: pre-deployment |
| F5 | Are retention periods defined? | Retention schedule | A.5.33, A.5.34 | **Not Implemented** — Data retained indefinitely; no retention schedule for predictions, case notes, messages, activity logs, or accounts. | Define and document retention periods (school-year based). Owner: *(TBD)*. Due: pre-deployment |
| F6 | Are secure deletion/disposal procedures implemented? | Deletion procedure/evidence | A.8.10 | **Partial** - No secure-disposal procedure (SQLite pages not securely wiped). Sensitive admin deletions of `Consent`, `ActivityLog`, and `RiskPrediction` now require double confirmation (acknowledgement checkbox + typed `DELETE`) before the standard admin delete; other deletes remain ad-hoc. | Document secure disposal for student data and retired DBs, and extend typed confirmation to remaining sensitive models. Owner: *(TBD)*. Due: pre-deployment |
| F7 | Are third-party processors and international transfers identified and assessed? | DPA/vendor assessment | A.5.19, A.5.23, A.5.34 | **Planned** — No third-party data processors; no external services or international transfers (fully offline stack; dependencies are open-source libraries only, no data flow to vendors). | Re-evaluate if any cloud/email/CDN service is introduced. Owner: *(TBD)*. Due: at deployment |

---

## G. API, INTEGRATIONS & THIRD PARTIES

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| G1 | Does the application expose or consume APIs? Identify API hosts/endpoints at a high level. | API inventory/architecture | A.5.9, A.8.20 | **Implemented** — Internal REST API (DRF) under `/api/v1/`: `students/`, `students/<pk>/`, `predictions/`, `school-summary/`, `score/` (POST scoring). Host: `localhost:8000` only; not exposed externally. All endpoints require authentication + staff role (ADMIN/TEACHER/GUIDANCE). | Attach API inventory to architecture doc; re-verify exposure at deployment. Owner: *(TBD)*. Due: at deployment |
| G2 | What external services/integrations receive or provide application data? | Integration inventory/data-flow | A.5.14, A.5.19 | **Planned** — No external integrations; ML runs locally (scikit-learn); no email/SMS/push provider configured (in-app notifications only). | Re-assess if email/SMS/push is added. Owner: *(TBD)*. Due: at deployment |
| G3 | Are API credentials/tokens securely stored and rotated where required? | Secret-management evidence | A.8.24 | **Implemented** — No API keys/tokens exist (session-based API). The previous finding — DRF `BasicAuthentication` sending credentials with every API request — has been **remediated**: `DEFAULT_AUTHENTICATION_CLASSES` is now `['rest_framework.authentication.SessionAuthentication']` only (enforced by test). | No further action unless token auth is introduced. Owner: *(TBD)*. Due: *(TBD)* |
| G4 | Are third-party integrations reviewed for security, privacy, and necessity? | Vendor/integration assessment | A.5.19, A.5.20, A.5.23 | **Planned** — No third-party integrations. | Re-assess at deployment. Owner: *(TBD)*. Due: at deployment |
| G5 | Are unnecessary APIs, integrations, or public endpoints disabled/removed? | Exposure/configuration review | A.8.9, A.8.20 | **Implemented (application layer)** — No public **API** endpoints (API requires auth + staff role); the only new anonymous account-creation endpoint is the intentional low-privilege `/register/` page (STUDENT/PARENT only); `/login/` and `/password_reset/` remain the other anonymous POST routes. Django debug pages are disabled when `DEBUG=False`. **Rate limiting is now configured**: DRF `DEFAULT_THROTTLE_CLASSES` = `AnonRateThrottle` + `UserRateThrottle` with env-tunable rates (`RISE_API_ANON_RATE` default 60/min, `RISE_API_USER_RATE` default 600/min) protecting every API endpoint including the costly `score/` endpoint; anonymous login **and registration** POSTs are throttled per-IP by `LoginRateLimitMiddleware` (10 attempts / 5 min, tested; spoofed `X-Forwarded-For` ignored unless `RISE_TRUSTED_PROXY_IPS` is explicitly configured). Admin `/admin/` remains routed although the app primarily uses a custom UI. | Confirm whether `/admin/` is needed and restrict it at deployment; configure a shared cache for multi-worker rate limiting. Owner: *(TBD)*. Due: pre-deployment |

---

## H. LOGGING, MONITORING & INCIDENT RESPONSE

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| H1 | What application events are logged, including authentication, administrative actions, errors, and security events? | Logging inventory/configuration | A.8.15 | **Implemented (application layer)** — Custom `ActivityLog` records business/administrative actions: student/grade/attribute create/update, interventions, escalations, case notes, meetings, messages, consent events, settings changes, model retraining, user management — each with user, action, details, timestamp; ADMIN-only `/activity/` view. **Authentication events are now logged** to the `rise.auth` logger via Django signals: `login.success` (user, role, IP), `login.failed` (username/email identifier, IP), `login.logout` (user, IP). A Django `LOGGING` config writes `django` and `rise.auth` loggers to `logs/rise.log` (and console). | Ship logs to a protected/syslog store and add error-level alerting (H4). Owner: *(TBD)*. Due: pre-deployment |
| H2 | Where are logs stored and how long retained? | Log retention configuration | A.8.15 | **Partial (storage) / Not Implemented (retention)** — `ActivityLog` rows stored in app DB (same single file); authentication/error events now written to `logs/rise.log` (`git`-ignored) via the Django `LOGGING` config; no retention period defined for either store. | Define log retention (e.g., 90–180 days) and protect the log store. Owner: *(TBD)*. Due: pre-deployment |
| H3 | Who can access or modify logs? | Log access/RBAC | A.8.15, A.8.2 | **Partial** — `ActivityLog` UI restricted to ADMIN (tested: non-admin gets 403); model accessible in Django admin to admins. **Gap:** log rows are application-writable (no tamper-evidence), and DB-level access = workstation OS user (can alter logs). | Move logs to append-only/protected store; restrict OS/DB access. Owner: *(TBD)*. Due: pre-deployment |
| H4 | Are security alerts monitored and escalated? | Monitoring/alert workflow | A.8.16 | **Not Implemented** — No monitoring or alerting (no alerting on failed logins, no uptime/security alerts). | Define at least basic monitoring + alert contacts at deployment. Owner: *(TBD)*. Due: at deployment |
| H5 | Does the application have an incident response/escalation procedure? | IR procedure/contact matrix | A.5.24, A.5.25 | **Not Implemented** — No documented IR/escalation procedure. | Draft lightweight IR procedure + contact matrix. Owner: *(TBD)*. Due: pre-deployment |
| H6 | Can relevant evidence be preserved after an incident? | Evidence preservation procedure | A.5.28 | **Not Implemented** — No preservation procedure (logs/db live on one workstation; overwrite risk). | Document evidence preservation (snapshot DB + logs). Owner: *(TBD)*. Due: pre-deployment |

---

## I. BACKUP, RECOVERY & AVAILABILITY

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| I1 | Is application/database data backed up? How frequently? | Backup policy/job logs | A.8.13 | **Implemented (tooling) / Partial (schedule)** — A management command `python manage.py backup_db [--output DIR]` now performs a verified backup: it copies the SQLite database using SQLite's online backup API, runs `PRAGMA integrity_check` on the copy, and writes a `.manifest.txt` (source, timestamp, integrity result, byte size) alongside the `.sqlite3` file. Backups default to `backup/` (git-ignored). **Remaining:** wire the command to a scheduler with log capture. | Schedule the backup command (daily) and record job logs. Owner: *(TBD)*. Due: pre-deployment |
| I2 | Where are backups stored and who can access them? | Backup architecture/access list | A.8.13 | **Not Implemented** — No backup architecture; any manual copies sit on the same workstation (single failure domain). | Store backups off-device (separate location) with restricted access. Owner: *(TBD)*. Due: pre-deployment |
| I3 | Are backups protected against unauthorized alteration/deletion? | Access/immutability controls | A.8.13 | **Partial (tooling)** — `backup_db` verifies each copy with `PRAGMA integrity_check` and refuses to keep a corrupt backup (deleting it and raising an error), and records a manifest for integrity tracking. Storage-level access control and off-device/immutable storage are still to be applied. | Store backups off-device with restricted access + retention. Owner: *(TBD)*. Due: pre-deployment |
| I4 | Has restoration been tested and documented? | Restore test report | A.8.13, A.5.30 | **Not Implemented** — No restore test performed/documented. | Perform and document a restore test. Owner: *(TBD)*. Due: pre-deployment |
| I5 | Are RTO/RPO or equivalent recovery requirements defined? | BIA/DR documentation | A.5.30 | **Not Implemented** — No RTO/RPO defined. | Define RTO/RPO with school stakeholders. Owner: *(TBD)*. Due: pre-deployment |
| I6 | Is there a recovery procedure for hosting, domain, application, database, or authentication outage? | DR/recovery procedure | A.5.29, A.5.30 | **Not Implemented** — No DR/recovery procedure. | Draft recovery runbook at deployment. Owner: *(TBD)*. Due: at deployment |

---

## J. CHANGE, VULNERABILITY & SECURITY REVIEW

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| J1 | Are application changes formally authorized and tracked? | Change records/approvals | A.8.32 | **Partial** — Tracked in local git with descriptive conventional commits (traceable history); tests gate commits. **Gap:** no formal authorization/approval step (single developer), no remote history copy. | Add approval step (reviewer sign-off) + push to remote. Owner: *(TBD)*. Due: pre-deployment |
| J2 | Are vulnerabilities prioritized, assigned, remediated, and verified? | Vulnerability tracker | A.8.8 | **Not Implemented** — No vulnerability tracking process. | Create simple remediation tracker (this questionnaire's findings = initial backlog). Owner: *(TBD)*. Due: pre-deployment |
| J3 | Are critical security updates applied within defined timeframes? | Patch records/SLA | A.8.8 | **Not Implemented** — No patch SLA (framework currently current: Django 6.0.2 / DRF 3.18.1). | Define patch SLA (e.g., critical ≤ 7 days). Owner: *(TBD)*. Due: pre-deployment |
| J4 | Are periodic application security reviews performed? | Review reports/action plans | A.8.8, A.8.29 | **Not Implemented (periodic)** — This assessment is the first security review; no recurring schedule. | Schedule periodic (quarterly/semester) reviews. Owner: *(TBD)*. Due: pre-deployment |
| J5 | Are VAPT/security-testing findings tracked to closure? | Remediation evidence | A.8.8, A.8.29 | **Not Implemented** — No VAPT findings exist yet; no tracking. | Track VAPT findings to closure when performed. Owner: *(TBD)*. Due: pre-deployment |

---

## K. EVIDENCE & ASSESSMENT RECORD

| ID | Assessment Question | Evidence / Record Requested | ISO/IEC 27001 | Response / Status | Finding / Action / Owner / Due Date |
|---|---|---|---|---|---|
| K1 | Is current application ownership and technical responsibility documented? | Asset register/RACI | A.5.2, A.5.9 | **Partial** — README/PROGRESS describe the system and developer activity; no formal ownership/RACI record. | Add owner fields to asset register. Owner: *(TBD)*. Due: pre-deployment |
| K2 | Is the application included in the YOUR CAPSTONE asset inventory and risk assessment? | Asset/risk register | A.5.9, 6.1.2 | **Not Implemented** — Not yet in any formal asset/risk register. | Register RISE in asset inventory + risk assessment. Owner: *(TBD)*. Due: pre-deployment |
| K3 | Is the application covered by applicable YOUR CAPSTONE policies/procedures? | Policy mapping | A.5.1 | **Not Implemented (evidence pending)** — Policies not yet mapped to this application. | Map applicable policies (access control, password, data handling, incident). Owner: *(TBD)*. Due: pre-deployment |
| K4 | Are weaknesses assigned an owner and target completion date? | Corrective action plan | 10.1 | **Implemented (this document)** — Findings below carry owner (TBD) + due-date fields; consolidate into corrective action plan. | Assign concrete owners/dates at review meeting. Owner: *(TBD)*. Due: review meeting |

---

## APPLICATION-SPECIFIC TECHNICAL INVENTORY

| Component | Details to Record | Answer |
|---|---|---|
| Frontend / Web | | Django 6.0.2 server-rendered templates (`templates/`), vanilla HTML/CSS/JS (`static/css/app.css`, no frameworks/CDN — fully offline); Chart rendering via inline SVG/canvas-free markup |
| Backend / API | | Django 6.0.2 monolith + Django REST Framework 3.18.1 (`/api/v1/`); WSGI (`rise.wsgi`); ML: scikit-learn + joblib + numpy/pandas (offline predictor, `analytics/ml/`) |
| Database | | SQLite 3 — single file `db.sqlite3` (git-ignored), local workstation |
| Authentication | | Django session auth; custom `accounts.User` (roles ADMIN/TEACHER/GUIDANCE/PARENT/STUDENT); PBKDF2 password hashing; 4 password validators; no MFA; self-service password reset (`/password_reset/`); API = session auth only (Basic removed) |
| Storage | | Local filesystem only (no object storage); static files served from `static/`; logs in `logs/rise.log`; backups in `backup/` |
| DNS / CDN / WAF | | None bound yet; assessor-provided intent: **Cloudflare** (1.1.1.1). No CDN/WAF configured |
| Email / Notifications | | Console email backend by default (SMTP via `RISE_EMAIL_*` env vars); in-app notification system (`Notification` model + context processor) |
| External Integrations | | None (offline ML; no third-party APIs, no analytics/tracking scripts) |
| Repository / CI-CD | | Local `git` repo, branch `master`, **no remote origin**; no CI/CD; manual test runs (`python manage.py test`, 184 tests) |
| Monitoring / Logging | | `ActivityLog` DB table (ADMIN-only UI) + `logs/rise.log` auth/error logging (`rise.auth` logger); no uptime/security monitoring, no alerting |
| Backup / DR | | `manage.py backup_db` verified SQLite backup + manifest (no scheduler yet); no RTO/RPO; no DR plan |

---

## MINIMUM EVIDENCE PACKAGE

| # | Evidence item | Status | Note |
|---|---|---|---|
| 1 | Architecture/data-flow diagram | **Evidence Pending** | To be drawn (A4) |
| 2 | Production URL/FQDN and DNS/hosting information | **Planned (pre-deployment)** | No FQDN/hosting yet |
| 3 | Cloud/hosting ownership and administrator list (no credentials) | **Planned (pre-deployment)** | — |
| 4 | MFA evidence for privileged access | **Not Implemented** | No MFA (B3, E2, C3) |
| 5 | Application user/role matrix and access review | **Partial** | Role matrix derivable from code/tests; no access review (E4, E6) |
| 6 | Repository ownership/access and change/deployment evidence | **Partial** | Local git history; no remote/deploy records (D1, D2, J1) |
| 7 | Backend/API and database identification | **Implemented** | This document (inventory above; A4, G1, F3) |
| 8 | Data classification and retention information | **Not Implemented** | No classification/retention (F2, F5) |
| 9 | Backup configuration and latest restore test | **Partial** | Verified `backup_db` command (integrity-checked copy + manifest); scheduled job and restore test pending (I1, I4) |
| 10 | Logging/monitoring configuration and incident procedure | **Partial** | ActivityLog + `logs/rise.log` auth/error logging; no IR/monitoring (H1, H4, H5) |
| 11 | Vulnerability/VAPT results and remediation status, where authorized | **Not Implemented** | No VAPT yet (D6, J5) |
| 12 | Third-party integration/vendor and data-processing information | **Planned** | No third parties (F7, G2, G4) |

---

## APPLICATION ASSESSMENT SUMMARY

| Field | Value |
|---|---|
| **Overall assessment** | Pre-deployment baseline: application-level controls (RBAC, CSRF, ORM, validation, activity logging, tests) are largely in place; organization-level security operations (MFA, TLS, backup, retention, monitoring, IR, VAPT) are absent because the system has not yet been deployed. Overall status: **Partial** — not ready for production hosting. |
| **Application criticality** | Medium — student personal data (minors) and confidential case notes; supports early-intervention decisions; not a financial/safety-critical system |
| **Key strengths** | Role-based least-privilege access enforced server-side with negative tests; CSRF/XSS/SQLi mitigations via Django framework defaults; secrets externalized to environment variables with `.env` git-ignored and **fail-fast when `DEBUG` is off**; password reset + email-or-username sign-in + session hardening (HttpOnly, 12h sliding, SameSite); **session-only API auth** (Basic removed) with **DRF throttling** and per-IP login/registration rate limiting (XFF spoofing blocked); **auth events logged** to `logs/rise.log`; **verified SQLite backup command**; security headers (`X-Frame-Options`, nosniff, referrer policy) and opt-in HTTPS/HSTS; offline architecture (no third-party data flows); full activity trail of administrative actions; 184-test automated suite gating commits; current framework versions |
| **Major security/privacy gaps** | No MFA anywhere; no HTTPS/TLS terminated yet (code ready via `RISE_FORCE_HTTPS`); no scheduled backups/off-device storage or restore test; no data classification/retention/disposal; no IR/monitoring/alerting; no VAPT; no remote repository/PR review/CI; no dependency/secret scanning; no log retention; no approval/identity verification for self-registered STUDENT/PARENT accounts; MFA, hosting/DNS ownership still undocumented |
| **Critical corrective actions** | 1) Terminate TLS + set `RISE_FORCE_HTTPS=1` and complete web-server config review (C2, C5) · 2) MFA for hosting/DNS/admin (B3, C3, E2) · 3) Schedule `manage.py backup_db` off-device + perform/document restore test (I1–I4) · 4) Configure real SMTP + data classification + retention schedule (E7, F2, F5) · 5) Auth/error logging to protected store + IR procedure + alerting (H1, H4, H5) · 6) Remote repository with review + dependency/secret scanning (D1–D4) · 7) VAPT before production (D6) |
| **Risk owner** | *(TBD — to be assigned at review meeting)* |
| **Target completion date** | *(TBD — recommend: all pre-deployment actions complete before any internet exposure)* |
| **Assessor** | *(TBD)* |
| **YOUR CAPSTONE IT representative** | *(TBD)* |
| **Date** | 2026-10-19 |

---

> **Important:** This application-level questionnaire does not replace the YOUR CAPSTONE-wide ISMS assessment, risk assessment, Statement of Applicability, internal audit, or authorized VAPT. ISO/IEC 27001:2022 references are mapping aids; final applicability should be confirmed against YOUR CAPSTONE's approved ISMS scope, risk assessment, SoA, and documented controls.
