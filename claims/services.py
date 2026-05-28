from django.db import transaction
from claims.models import Claim, ClaimStatus
from claims.history_models import ClaimStatusHistory
from audit.models import AuditLog


@transaction.atomic
def submit_claim(claim, user):
    if claim.status not in [
        ClaimStatus.DRAFT,
        ClaimStatus.CHANGES_REQUESTED
    ]:
        raise Exception('Invalid state')

    old_status = claim.status

    claim.status = ClaimStatus.SUBMITTED
    claim.version += 1
    claim.save()

    ClaimStatusHistory.objects.create(
        claim=claim,
        old_status=old_status,
        new_status=ClaimStatus.SUBMITTED,
        changed_by=user
    )

    AuditLog.objects.create(
        claim=claim,
        actor=user,
        action='CLAIM_SUBMITTED',
        old_value={'status': old_status},
        new_value={'status': ClaimStatus.SUBMITTED}
    )