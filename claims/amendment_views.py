# claims/amendment_views.py

from django.db import transaction
from django.utils import timezone

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from claims.models import Claim, ClaimStatus
from claims.history_models import ClaimStatusHistory

from amendments.models import Amendment

from audit.models import AuditLog

from users.models import UserRole


class CreateAmendmentAPIView(APIView):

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
                        'can create amendments'
                    )
                },
                status=403
            )

        # =========================
        # LOCK CLAIM
        # =========================

        try:
            original_claim = Claim.objects.select_for_update().get(
                id=claim_id
            )

        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        # =========================
        # VALIDATION
        # =========================

        if original_claim.status != ClaimStatus.FINALIZED:
            return Response(
                {
                    'error': (
                        'Only FINALIZED claims '
                        'can be amended'
                    )
                },
                status=409
            )

        corrected_amount = request.data.get('amount')
        reason = request.data.get('reason')

        if not corrected_amount:
            return Response(
                {'error': 'Corrected amount is required'},
                status=400
            )

        if not reason:
            return Response(
                {'error': 'Reason is required'},
                status=400
            )

        # =========================
        # CREATE SHADOW CLAIM
        # =========================

        amendment_claim = Claim.objects.create(
            employee=original_claim.employee,

            status=ClaimStatus.FINALIZED,

            amount=corrected_amount,

            description=original_claim.description,

            purpose=original_claim.purpose,

            finalized_at=timezone.now()
        )

        # =========================
        # CREATE AMENDMENT RECORD
        # =========================

        amendment = Amendment.objects.create(
            original_claim=original_claim,
            amendment_claim=amendment_claim,
            controller=request.user,
            reason=reason,
            finalized_at=timezone.now()
        )

        # =========================
        # STATUS HISTORY
        # =========================

        ClaimStatusHistory.objects.create(
            claim=amendment_claim,
            old_status='AMENDMENT_CREATED',
            new_status=ClaimStatus.FINALIZED,
            changed_by=request.user,
            reason=reason
        )

        # =========================
        # AUDIT LOG
        # =========================

        AuditLog.objects.create(
            claim=original_claim,
            actor=request.user,
            action='AMENDMENT_CREATED',

            old_value={
                'original_claim_amount': str(
                    original_claim.amount
                )
            },

            new_value={
                'amended_amount': str(corrected_amount),
                'amendment_claim_id': str(
                    amendment_claim.id
                ),
                'reason': reason
            },

            metadata={
                'original_claim_id': str(
                    original_claim.id
                ),
                'controller_id': str(
                    request.user.id
                )
            }
        )

        # =========================
        # RESPONSE
        # =========================

        return Response(
            {
                'message': (
                    'Amendment created successfully'
                ),

                'amendment_id': str(amendment.id),

                'original_claim_id': str(
                    original_claim.id
                ),

                'amendment_claim_id': str(
                    amendment_claim.id
                ),

                'corrected_amount': corrected_amount,

                'reason': reason
            },
            status=201
        )