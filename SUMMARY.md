# One-Page Submission Summary

## What I Built

A Django REST Framework backend for an enterprise expense compliance workflow using function-based views. It supports employee claim creation/editing/submission, evidence upload and hash-based reuse detection, reviewer approval/change-request/rejection decisions, immutable reviewer comments, controller manual finalization, controller-created amendments, and full audit/history timelines.

The project is organized into apps for users, claims, evidence, audit, and amendments. Claims use a strict state machine, and every state-changing endpoint writes status history and audit records inside a single transaction.

## Compliance Choices

- Finalization policy: manual controller finalization through `POST /claims/{id}/finalize/`.
- Concurrency: row-level locking with `select_for_update()` inside `transaction.atomic()`.
- Audit safety: append-only audit model at application/admin level, with production guidance for database `UPDATE`/`DELETE` denial.
- Evidence: evidence rows are immutable; removal marks evidence inactive rather than deleting records.
- Amendments: finalized claims are never directly modified. Amendments create shadow claims and link back to the original.

## What I Would Improve With More Time

- Move to PostgreSQL and add database triggers/permissions for audit and evidence immutability.
- Add OpenAPI schema customization and richer serializer-level validation.
- Add more concurrency tests using multiple database connections.
- Add object storage for evidence files and malware/content validation.
- Add a dedicated audit hash chain to detect out-of-band database tampering.

## Assumptions

- Controllers can create amendments without a separate amendment review workflow.
- Reviewers can comment independently of status decisions.
- Evidence reuse is a review flag, not an automatic rejection.
- Local SQLite is acceptable for assignment setup; production should use PostgreSQL.
