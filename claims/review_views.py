# claims/review_views.py

from django.db import transaction
from django.db.models import Count
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from claims.models import Claim, ClaimStatus
from claims.history_models import ClaimStatusHistory
from claims.comments_models import ReviewerComment

from audit.models import AuditLog

from evidence.models import Evidence

from users.models import UserRole


class ReviewClaimAPIView(APIView):

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, claim_id):

        # Role validation
        if request.user.role != UserRole.REVIEWER:
            return Response(
                {'error': 'Only reviewers can review claims'},
                status=403
            )

        # Lock row for concurrency safety
        try:
            claim = Claim.objects.select_for_update().get(id=claim_id)
        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        decision = request.data.get('decision')
        remarks = request.data.get('remarks')

        allowed_decisions = [
            ClaimStatus.APPROVED,
            ClaimStatus.CHANGES_REQUESTED,
            ClaimStatus.REJECTED
        ]

        if decision not in allowed_decisions:
            return Response(
                {'error': 'Invalid decision'},
                status=400
            )

        # Validate current state
        if claim.status not in [
            ClaimStatus.SUBMITTED,
            ClaimStatus.RESUBMITTED
        ]:
            return Response(
                {'error': 'Claim is not reviewable'},
                status=409
            )

        # =========================
        # EVIDENCE VALIDATION
        # =========================

        evidence_qs = Evidence.objects.filter(claim=claim)

        evidence_count = evidence_qs.count()

        if evidence_count == 0:
            return Response(
                {
                    'error': 'Claim has no evidence attached'
                },
                status=409
            )

        # Example rule:
        # Claims > 100 require PDF receipt/invoice

        if float(claim.amount) > 100:

            has_required_receipt = evidence_qs.filter(
                mime_type__icontains='pdf'
            ).exists()

            if not has_required_receipt:
                return Response(
                    {
                        'error': (
                            'Claims above 100 require '
                            'receipt or invoice PDF'
                        )
                    },
                    status=409
                )

        # =========================
        # EVIDENCE REUSE DETECTION
        # =========================

        reused_hashes = []

        for evidence in evidence_qs:

            duplicate_count = Evidence.objects.filter(
                content_hash=evidence.content_hash
            ).exclude(
                claim=claim
            ).count()

            if duplicate_count > 0:
                reused_hashes.append({
                    'evidence_id': str(evidence.id),
                    'content_hash': evidence.content_hash
                })

        old_status = claim.status

        # =========================
        # UPDATE CLAIM
        # =========================

        claim.status = decision
        claim.version += 1
        claim.save()

        # =========================
        # REVIEWER COMMENT
        # =========================

        ReviewerComment.objects.create(
            claim=claim,
            reviewer=request.user,
            comment_text=remarks
        )

        # =========================
        # STATUS HISTORY
        # =========================

        ClaimStatusHistory.objects.create(
            claim=claim,
            old_status=old_status,
            new_status=decision,
            changed_by=request.user,
            reason=remarks
        )

        # =========================
        # AUDIT LOG
        # =========================

        AuditLog.objects.create(
            claim=claim,
            actor=request.user,
            action='CLAIM_REVIEWED',
            old_value={
                'status': old_status
            },
            new_value={
                'status': decision,
                'remarks': remarks,
                'evidence_checked': True,
                'reused_evidence_found': len(reused_hashes) > 0
            },
            metadata={
                'reused_hashes': reused_hashes
            }
        )

        return Response(
            {
                'message': 'Claim reviewed successfully',
                'claim_id': str(claim.id),
                'old_status': old_status,
                'new_status': decision,
                'evidence_reuse_detected': (
                    len(reused_hashes) > 0
                ),
                'reused_evidence': reused_hashes
            },
            status=200
        )