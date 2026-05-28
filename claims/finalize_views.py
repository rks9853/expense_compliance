# claims/finalize_views.py

from django.db import transaction
from django.utils import timezone

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from claims.models import Claim, ClaimStatus
from claims.history_models import ClaimStatusHistory

from audit.models import AuditLog

from users.models import UserRole


class FinalizeClaimAPIView(APIView):

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, claim_id):

        # =========================
        # ROLE VALIDATION
        # =========================

        if request.user.role != UserRole.CONTROLLER:
            return Response(
                {
                    'error': (
                        'Only Finance Controller '
                        'can finalize claims'
                    )
                },
                status=403
            )

        # =========================
        # CONCURRENCY SAFETY
        # =========================

        try:
            claim = Claim.objects.select_for_update().get(id=claim_id)

        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        # =========================
        # VALID STATE CHECK
        # =========================

        if claim.status != ClaimStatus.APPROVED:
            return Response(
                {
                    'error': (
                        'Only APPROVED claims '
                        'can be finalized'
                    )
                },
                status=409
            )

        old_status = claim.status

        # =========================
        # FINALIZE CLAIM
        # =========================

        claim.status = ClaimStatus.FINALIZED
        claim.finalized_at = timezone.now()

        claim.version += 1

        claim.save()

        # =========================
        # STATUS HISTORY
        # =========================

        ClaimStatusHistory.objects.create(
            claim=claim,
            old_status=old_status,
            new_status=ClaimStatus.FINALIZED,
            changed_by=request.user,
            reason='Claim finalized by controller'
        )

        # =========================
        # AUDIT LOG
        # =========================

        AuditLog.objects.create(
            claim=claim,
            actor=request.user,
            action='CLAIM_FINALIZED',
            old_value={
                'status': old_status
            },
            new_value={
                'status': ClaimStatus.FINALIZED,
                'finalized_at': str(claim.finalized_at)
            },
            metadata={
                'controller_id': str(request.user.id)
            }
        )

        # =========================
        # RESPONSE
        # =========================

        return Response(
            {
                'message': 'Claim finalized successfully',
                'claim_id': str(claim.id),
                'status': claim.status,
                'finalized_at': claim.finalized_at
            },
            status=200
        )