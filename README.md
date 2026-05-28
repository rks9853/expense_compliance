# Enterprise Expense Compliance Workflow

Django REST Framework backend for a corporate expense-claim approval workflow. The API is implemented with function-based views and covers employee submission, reviewer decisions, controller finalization, evidence tracking, evidence reuse flags, immutable audit logs, and amendments.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Create users in Django admin and set their `role` to `EMPLOYEE`, `REVIEWER`, or `CONTROLLER`.
You can also create users through `POST /users/` as a Finance Controller. Supported roles are available at `GET /roles/`:

- `EMPLOYEE`: Company staff member
- `REVIEWER`: Finance verification team
- `CONTROLLER`: Finance admin/compliance officer

Run tests:

```bash
python manage.py test
```

API details are documented in [API.md](API.md). Django admin is available at `/admin/`.
Interactive Swagger documentation is available at `/api/docs/`, the OpenAPI schema at `/api/schema/`, and ReDoc at `/api/redoc/`.

## Finalization Policy

This project uses Option A: manual finalization. A Finance Controller must explicitly call `POST /claims/{id}/finalize/` for an `APPROVED` claim.

Reasoning: manual finalization gives finance controllers clear intent and gives auditors a named actor, timestamp, old status, and new status for every lock event. The trade-off is operational delay if controllers do not act promptly.

## Architectural Constraints

### Append-Only Audit Log

Every meaningful action writes to `audit.AuditLog`: create, edit, submit, evidence attach/remove marker, review, comment, finalize, amendment, and evidence reuse flag.

Application-level enforcement:

- `AuditLog.save()` rejects updates to an existing row.
- `AuditLog.delete()` always raises an error.
- Django admin disables audit-log change and delete permissions.
- Review comments also reject deletes because reviewer remarks are part of the compliance record.

Database-level enforcement:

- `audit/migrations/0003_postgres_append_only_trigger.py` installs PostgreSQL triggers that reject `UPDATE` and `DELETE` on `audit_auditlog`.
- SQLite local development no-ops that trigger migration because SQLite is used here for easy assignment setup and does not support the same role/trigger operational model cleanly with Django test flushing.
- For production, also grant application users `INSERT`/`SELECT` only on `audit_auditlog`.

Example: if someone loads an audit row and changes `action` to `TAMPERED`, saving raises `RuntimeError`.

### Concurrency Safety

State-changing endpoints use `transaction.atomic()` plus `select_for_update()` on the claim row. This serializes concurrent writes to the same claim.

Example: if two reviewers try to review the same submitted claim, the first transaction updates the status. The second transaction re-reads the locked row and receives `409 Conflict` because the claim is no longer reviewable.

Trade-off: row locks are simple and deterministic, but high-volume systems may prefer optimistic locking with client retry behavior. The model still includes a `version` field and increments it on state changes.

### Transactional Atomicity

Each state transition is wrapped in one database transaction. Claim status updates, status-history inserts, reviewer comments, amendment records, and audit-log rows are committed together or rolled back together.

Example: reviewer approval updates `claims_claim`, inserts `claims_claimstatushistory`, inserts `claims_reviewercomment`, and inserts `audit_auditlog` in the same transaction. If audit insertion fails, the claim remains in its original state.

### Idempotency

`POST /claims/{id}/submit/` is idempotent for claims already in `SUBMITTED` or `RESUBMITTED`; it returns the current claim without creating duplicate status changes. Evidence removal is also idempotent after the evidence is already marked removed.

Other decision endpoints are intentionally not idempotent because decisions and amendments are auditable business events and duplicate calls could create misleading records.

## Evidence Rules

- A claim cannot be submitted without at least one active evidence file.
- A claim over `100.00` requires receipt or invoice-style evidence. PDF/JPEG/PNG evidence is accepted, or a filename containing `receipt` or `invoice`.
- Travel purposes require receipt-like evidence.
- Meal purposes require invoice-like evidence.
- Evidence has a SHA-256 content hash for duplicate detection and tamper checks.
- Evidence is not physically deleted. `DELETE /claims/{id}/evidence/{evidence_id}/` marks the row removed and writes an audit event.
- `evidence/migrations/0003_postgres_append_only_trigger.py` installs a PostgreSQL delete-prevention trigger for evidence rows.
- Evidence reuse is flagged for reviewer assessment, not automatically blocked.

## Assumptions

- Amendments are controller-created and immediately finalized as shadow claims.
- Employees may create multiple claims concurrently.
- Reviewers may add comments after a review decision.
- SQLite is used for local assignment setup. PostgreSQL is recommended for production because it supports stronger lock behavior, trigger enforcement, and table-level privileges.

## Known Limitations

- File storage uses Django local media storage.
- No background jobs are required because finalization is manual.
- PostgreSQL trigger migrations are included for production immutability enforcement; local SQLite keeps those migrations as no-ops to avoid breaking Django's test database cleanup.
