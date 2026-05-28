# Expense Compliance API

Base URL: `http://127.0.0.1:8000/`

All endpoints except `GET /health/` and `POST /login/` require `Authorization: Bearer <access_token>`.

Interactive documentation:

- Swagger UI: `GET /api/docs/`
- OpenAPI schema: `GET /api/schema/`
- ReDoc: `GET /api/redoc/`

## Auth

- `POST /login/`
  - Body: `{ "username": "employee", "password": "pass" }`
  - Returns JWT refresh/access tokens and the user role.

## Users And Roles

- `GET /roles/`
  - Public endpoint listing supported roles:
    - `EMPLOYEE`: Company staff member
    - `REVIEWER`: Finance verification team
    - `CONTROLLER`: Finance admin/compliance officer

- `GET /users/?role=EMPLOYEE`
  - Controller only.
  - Lists users, optionally filtered by role.

- `POST /users/`
  - Controller only.
  - Body:
    `{ "username": "employee1", "email": "employee1@example.com", "password": "secret123", "role": "EMPLOYEE" }`
  - Creates a user and writes `USER_CREATED` audit log.

- `GET /users/{user_id}/`
  - Controllers can view any user. Other users can view only themselves.

## Claims

- `GET /claims/?status=SUBMITTED,RESUBMITTED`
  - Employees see only their own claims.
  - Reviewers default to reviewable claims if no status filter is supplied.
  - Controllers can see all claims.

- `POST /claims/`
  - Employee only.
  - Body: `{ "amount": "150.00", "description": "Client travel", "purpose": "travel reimbursement" }`
  - Creates a `DRAFT` claim and writes `CLAIM_CREATED`.

- `GET /claims/{claim_id}/`
  - Returns one claim if the caller can view it.

- `PATCH /claims/{claim_id}/`
  - Employee owner only, only in `DRAFT` or `CHANGES_REQUESTED`.
  - Body can include `amount`, `description`, `purpose`.
  - Writes `CLAIM_EDITED`.

- `POST /claims/{claim_id}/submit/`
  - Employee owner only.
  - `DRAFT -> SUBMITTED`; `CHANGES_REQUESTED -> RESUBMITTED`.
  - Requires at least one active evidence file.
  - Idempotent for already `SUBMITTED` or `RESUBMITTED`.

- `POST /claims/{claim_id}/review/`
  - Reviewer only.
  - Body: `{ "decision": "APPROVED", "remarks": "Looks good." }`
  - Decision must be `APPROVED`, `CHANGES_REQUESTED`, or `REJECTED`.
  - Only `SUBMITTED` and `RESUBMITTED` are reviewable.
  - Approval returns `409` with `missing_evidence` when evidence is insufficient.

- `POST /claims/{claim_id}/comment/`
  - Reviewer only.
  - Body: `{ "comment": "Please verify the vendor name." }`

- `POST /claims/{claim_id}/finalize/`
  - Controller only.
  - Manual finalization: `APPROVED -> FINALIZED`.

- `POST /claims/{claim_id}/amend/`
  - Controller only, only for `FINALIZED` claims.
  - Body: `{ "amount": "160.00", "reason": "Corrected amount" }`
  - Creates a shadow finalized claim and an amendment link. The original claim is unchanged.

- `GET /claims/{claim_id}/amendments/`
  - Lists amendment records for the claim.

## Evidence

- `POST /claims/{claim_id}/evidence/`
  - Employee owner only, only in `DRAFT` or `CHANGES_REQUESTED`.
  - Multipart body with `file`.
  - Computes SHA-256 `content_hash`, writes `EVIDENCE_ATTACHED`, and reports duplicate hashes.

- `GET /claims/{claim_id}/evidence/`
  - Lists evidence metadata, including reuse information and removed markers.

- `GET /claims/{claim_id}/evidence/{evidence_id}/`
  - Downloads an active evidence file.

- `DELETE /claims/{claim_id}/evidence/{evidence_id}/`
  - Employee owner only, only in `DRAFT` or `CHANGES_REQUESTED`.
  - Marks evidence as removed instead of deleting the database row.

- `GET /evidence/{evidence_id}/reuse/`
  - Shows other active claims using the same evidence hash.

- `POST /claims/{claim_id}/flag-evidence-reuse/`
  - Reviewer only.
  - Body:
    `{ "evidence_id": "...", "secondary_claim_id": "...", "is_legitimate": true, "reviewer_notes": "Group event receipt." }`

## Audit And History

- `GET /claims/{claim_id}/audit/`
  - Chronological immutable audit log for the claim.

- `GET /claims/{claim_id}/history/`
  - Combined timeline of status changes, comments, amendments, and audit entries.

## Health

- `GET /health/`
  - Returns `{ "status": "ok" }`.
