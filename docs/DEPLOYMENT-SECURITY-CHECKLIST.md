# RISE — Deployment Security Checklist

Handoff note for the **pre-deployment** items in
[`SECURITY-ASSESSMENT-QUESTIONNAIRE.md`](SECURITY-ASSESSMENT-QUESTIONNAIRE.md).

Everything here is a control that **cannot be finished in code alone** — it needs
a server, a domain, a policy, or a person responsible. Use this as the working
list when RISE moves from the local demo to a real deployment. After each item
is done, update the matching row in the questionnaire.

> Keep this file in sync with the questionnaire: when an item here is completed,
> change its status in the questionnaire and delete/re-word the item here.

---

## How to read this

- **Why not now?** — the blocker that makes it pre-deployment work.
- **Do this** — the concrete action.
- **Re-check** — which questionnaire rows to update once done.

---

## 1. Hosting, domain & TLS

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Terminate TLS | Dev server is HTTP-only | Provision a certificate (TLS 1.2+, target 1.3) behind a reverse proxy on the production host | C2 |
| Force HTTPS in the app | Needs a real server first | Set `RISE_FORCE_HTTPS=1` in production env — enables `SECURE_SSL_REDIRECT`, secure cookies, HSTS (1 year) | C2 |
| Bind a domain | No domain provisioned | Point the Cloudflare DNS record at the host; attach the DNS export as evidence | C1, C3 |
| Protect the DNS account | Account not yet created/handed over | Enable MFA on the Cloudflare admin account; document who owns it | C3, B3 |
| Choose hosting & owner account | Not hosted; single local workstation | Select the host, create the production account/project, and record who owns it | B1, B2 |
| Separate environments | Only dev/demo exists today | Stand up distinct production vs staging/test resources so they never share a database or credentials | A3, B6 |
| Restrict `ALLOWED_HOSTS` | Currently localhost only | Set `RISE_ALLOWED_HOSTS` to the real hostnames (no `*`) | C5 |
| Web-server config review | No web server yet | Review the proxy/server config against the Django deployment checklist (paths, headers, timeouts, static files) | C5 |
| Review obsolete endpoints | Nothing to review yet | Once live, periodically review DNS records, certificates and exposed endpoints; remove what is unused | C4 |

---

## 2. Secrets & configuration

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Real production secret | Dev uses a DEBUG-only fallback | Generate `RISE_SECRET_KEY` and store it in the host's secret manager / env — the app already **fails fast** if it is missing while `RISE_DEBUG=0` | D4 |
| Turn off debug | `RISE_DEBUG` defaults to on | Set `RISE_DEBUG=0` in production | C5, D4 |
| SMTP for password reset | Dev uses the console backend | Set `RISE_EMAIL_BACKEND` to the SMTP backend and fill `RISE_EMAIL_HOST*` / `RISE_FROM_EMAIL` | E7, G2 |
| Secret scanning | No CI yet | Add `gitleaks` (or equivalent) to the pipeline | D4 |

---

## 3. Accounts, access & MFA

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| MFA for privileged accounts | No hosting/DNS/admin accounts to protect yet | Enable MFA on hosting, DNS, and any ADMIN-level login | B3, C3, E2 |
| Privileged account inventory | No formal register | List every ADMIN / superuser / hosting-admin account and who holds it; no shared logins | E5 |
| Access review schedule | No process | Define a recurring review (e.g. per semester) with a simple checklist | E6 |
| Account lifecycle procedure | No written procedure | Document joiner/mover/leaver steps (create, change role, disable, delete) | E3 |
| Verify self-registered accounts | `/register/` has no approval or identity check | Verify student LRN / guardian relationship before allowing access to real records; document who approves | E3 |
| Trusted proxy allowlist | `X-Forwarded-For` is ignored by default | If deployed behind a proxy, set `RISE_TRUSTED_PROXY_IPS` to the proxy IP(s); otherwise leave unset so client IPs cannot be spoofed | E3, G5 |
| Shared rate-limit cache | Default `LocMemCache` is per-process | Configure a shared Django cache (e.g. Redis) so login/register limits apply across all workers | G5 |
| Deploy permissions | No pipeline | Define who can deploy/modify production and document it | B4 |
| Deployment authorization log | No deployment records | Keep a deploy log / checklist; authorise and record each production change | B5 |

---

## 4. Repository, CI & dependencies

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Remote repository | Local-only git, no origin | Push to an access-controlled remote; document collaborators | D1 |
| Peer review | Single developer | Require a PR review (classmate/supervisor) before merge | D2, J1 |
| Dependency pinning | Some libs unpinned | Pin all `requirements.txt` entries | D3 |
| Dependency scanning | No scanner | Add `pip-audit` (or Dependabot) to the workflow | D3, J3 |
| Patch SLA | No timeframe defined | Define a patch SLA (e.g. critical ≤ 7 days) | J3 |
| Vulnerability tracker | None exists | Start a tracker — this checklist plus questionnaire findings are the seed backlog | J2, J5 |
| Periodic security review | None scheduled | Schedule quarterly/semester reviews of this questionnaire | J4 |

---

## 5. Backup & recovery

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Schedule backups | Command exists, no scheduler | Schedule `python manage.py backup_db` (e.g. daily) and capture job logs | I1 |
| Off-device storage | Backups default to local `backup/` | Send backups to a separate location; restrict access | I2 |
| Backup integrity | Tooling only | Keep the manifest files; monitor `integrity_check` results | I3 |
| Restore test | No backup to restore yet | Perform and **document** a restore from a backup into a scratch DB | I4 |
| RTO/RPO | Not defined | Agree recovery targets with school stakeholders | I5 |
| DR runbook | None | Write a short recovery procedure (hosting, domain, DB, auth outage) | I6 |

---

## 6. Logging, monitoring & incident response

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Log store protection | Logs live beside the app | Ship `logs/rise.log` + `ActivityLog` to a protected/syslog store | H2, H3 |
| Log retention policy | Not defined | Define retention (e.g. 90–180 days) and apply it | H2 |
| Monitoring & alerting | None | Alert on failed-login spikes, uptime, and 5xx errors | H4 |
| Incident response procedure | None | Draft a lightweight IR/escalation procedure with a contact matrix | H5 |
| Evidence preservation | None | Document how to snapshot the DB and logs after an incident | H6 |

---

## 7. Data, privacy & compliance

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Data classification | None | Classify data (at least Public / Internal / Confidential) and record it | F2 |
| Data inventory & flows | Derivable from models, not written | Write the formal data inventory + data-flow diagram | F1, A4 |
| Retention schedule | Data kept indefinitely | Define school-year-based retention for records, notes, messages, logs, accounts | F5 |
| Secure disposal | None | Document secure deletion for student data and retired DBs | F6 |
| Encryption at rest | SQLite has no built-in encryption | Consider an encrypted volume / managed DB for at-rest protection | F4 |
| Vendor assessment | No cloud selected | Evaluate the chosen host/vendor (security, privacy, contract) before committing | B7, G4 |
| Third-party data flows | Fully offline today | If any external service (email/SMS/analytics/CDN) is added, re-assess processors and any cross-border transfers | F7, G2 |

---

## 8. Assessment & governance records

| Item | Why not now? | Do this | Re-check |
|---|---|---|---|
| Asset register / RACI | Not created | Register RISE with a business owner and technical owner | A2, K1 |
| Risk assessment entry | Not done | Add RISE to the school/programme risk assessment | K2 |
| Policy mapping | Not mapped | Map applicable policies (access control, password, data handling, IR) | K3 |
| VAPT | No production scope | Perform authorised vulnerability assessment / pen testing before go-live | D6, J5 |
| Secure-coding checklist | Convention only | Write a short secure-coding checklist and run a static analyser (ruff/bandit) | D5 |

---

## Environment variables quick reference

| Variable | Purpose | Production value |
|---|---|---|
| `RISE_DEBUG` | Toggles debug mode | `0` |
| `RISE_SECRET_KEY` | Django secret key | *(generated, stored in secret manager)* |
| `RISE_ALLOWED_HOSTS` | Host allow-list | real hostnames, not `*` |
| `RISE_FORCE_HTTPS` | Enable HTTPS/HSTS/cookie flags | `1` |
| `RISE_HSTS_SECONDS` | HSTS max-age | `31536000` (default) |
| `RISE_SESSION_AGE` | Session lifetime (seconds) | `43200` (default, 12h) |
| `RISE_API_ANON_RATE` | Anonymous API rate | `60/min` (default) |
| `RISE_API_USER_RATE` | Authenticated API rate | `600/min` (default) |
| `RISE_EMAIL_BACKEND` | Password-reset email backend | SMTP backend for production |
| `RISE_EMAIL_HOST` / `RISE_EMAIL_PORT` | SMTP host/port | per mail provider |
| `RISE_EMAIL_HOST_USER` / `RISE_EMAIL_HOST_PASSWORD` | SMTP credentials | via secret manager |
| `RISE_FROM_EMAIL` | Reset email sender | school no-reply address |
| `RISE_LOG_LEVEL` | Django log level | `INFO` |

See [`.env.example`](../.env.example) for the development defaults.

---

## Already handled in code (no deployment action needed)

These were closed in the security-hardening commit and are enforced by tests:

- Secret-key fail-fast when `RISE_DEBUG=0` and no key is set (D4)
- Session-only API auth — `BasicAuthentication` removed (E1, G3)
- DRF anon/user throttling on every API endpoint (G5)
- Per-IP login rate limiting (G5)
- Password-reset flow + login link (E7)
- Login success/failure/logout audit logging (H1)
- Verified SQLite backup command with integrity check + manifest (I1, I3)
- Security headers: `X-Frame-Options=DENY`, nosniff, referrer policy (C5)
- Session hardening: HttpOnly, 12h sliding expiry, SameSite (E7)
