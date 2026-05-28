# audit/views.py

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from claims.models import Claim

from audit.models import AuditLog

from amendments.models import Amendment

from claims.history_models import ClaimStatusHistory
from claims.comments_models import ReviewerComment

from users.models import UserRole


class ClaimAuditTrailAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, claim_id):

        # =========================
        # FETCH CLAIM
        # =========================

        try:
            claim = Claim.objects.get(id=claim_id)

        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        # =========================
        # ACCESS VALIDATION
        # =========================

        if (
            request.user.role == UserRole.EMPLOYEE
            and claim.employee != request.user
        ):
            return Response(
                {
                    'error': (
                        'You cannot access '
                        'other employee claims'
                    )
                },
                status=403
            )

        # =========================
        # AUDIT LOGS
        # =========================

        audit_logs = AuditLog.objects.filter(
            claim=claim
        ).order_by('timestamp')

        audit_response = []

        for log in audit_logs:

            audit_response.append({

                'audit_id': str(log.id),

                'action': log.action,

                'actor': log.actor.username,

                'actor_role': log.actor.role,

                'timestamp': log.timestamp,

                'old_value': log.old_value,

                'new_value': log.new_value,

                'metadata': log.metadata
            })

        return Response(
            {
                'claim_id': str(claim.id),
                'audit_trail': audit_response
            },
            status=200
        )


# =========================================
# FULL CLAIM HISTORY
# =========================================

class ClaimHistoryAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, claim_id):

        try:
            claim = Claim.objects.get(id=claim_id)

        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        # =========================
        # ACCESS VALIDATION
        # =========================

        if (
            request.user.role == UserRole.EMPLOYEE
            and claim.employee != request.user
        ):
            return Response(
                {
                    'error': (
                        'You cannot access '
                        'other employee claims'
                    )
                },
                status=403
            )

        timeline = []

        # =========================
        # STATUS HISTORY
        # =========================

        status_history = ClaimStatusHistory.objects.filter(
            claim=claim
        )

        for history in status_history:

            timeline.append({

                'type': 'STATUS_CHANGE',

                'timestamp': history.changed_at,

                'data': {
                    'old_status': history.old_status,
                    'new_status': history.new_status,
                    'changed_by': (
                        history.changed_by.username
                    ),
                    'reason': history.reason
                }
            })

        # =========================
        # REVIEWER COMMENTS
        # =========================

        comments = ReviewerComment.objects.filter(
            claim=claim
        )

        for comment in comments:

            timeline.append({

                'type': 'COMMENT',

                'timestamp': comment.created_at,

                'data': {
                    'reviewer': (
                        comment.reviewer.username
                    ),
                    'comment': comment.comment_text
                }
            })

        # =========================
        # AMENDMENTS
        # =========================

        amendments = Amendment.objects.filter(
            original_claim=claim
        )

        for amendment in amendments:

            timeline.append({

                'type': 'AMENDMENT',

                'timestamp': amendment.created_at,

                'data': {
                    'amendment_id': (
                        str(amendment.id)
                    ),

                    'controller': (
                        amendment.controller.username
                    ),

                    'reason': amendment.reason,

                    'amendment_claim_id': (
                        str(
                            amendment.amendment_claim.id
                        )
                    ),

                    'corrected_amount': (
                        amendment.amendment_claim.amount
                    )
                }
            })

        # =========================
        # AUDIT LOGS
        # =========================

        audit_logs = AuditLog.objects.filter(
            claim=claim
        )

        for log in audit_logs:

            timeline.append({

                'type': 'AUDIT',

                'timestamp': log.timestamp,

                'data': {
                    'action': log.action,
                    'actor': log.actor.username,
                    'old_value': log.old_value,
                    'new_value': log.new_value
                }
            })

        # =========================
        # SORT TIMELINE
        # =========================

        timeline = sorted(
            timeline,
            key=lambda x: x['timestamp']
        )

        return Response(
            {
                'claim_id': str(claim.id),
                'timeline': timeline
            },
            status=200
        )