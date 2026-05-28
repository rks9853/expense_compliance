# evidence/views.py

import hashlib

from django.db import transaction

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from claims.models import Claim, ClaimStatus

from evidence.models import Evidence

from audit.models import AuditLog

from users.models import UserRole


class UploadEvidenceAPIView(APIView):

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, claim_id):

        # =========================
        # FETCH CLAIM
        # =========================

        try:
            claim = Claim.objects.select_for_update().get(
                id=claim_id
            )

        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        # =========================
        # OWNER VALIDATION
        # =========================

        if claim.employee != request.user:
            return Response(
                {
                    'error': (
                        'You can upload evidence '
                        'only for your own claims'
                    )
                },
                status=403
            )

        # =========================
        # STATE VALIDATION
        # =========================

        if claim.status not in [
            ClaimStatus.DRAFT,
            ClaimStatus.CHANGES_REQUESTED
        ]:
            return Response(
                {
                    'error': (
                        'Evidence upload allowed only '
                        'in DRAFT or CHANGES_REQUESTED'
                    )
                },
                status=409
            )

        uploaded_file = request.FILES.get('file')

        if not uploaded_file:
            return Response(
                {'error': 'No file uploaded'},
                status=400
            )

        # =========================
        # HASH CALCULATION
        # =========================

        sha256 = hashlib.sha256()

        for chunk in uploaded_file.chunks():
            sha256.update(chunk)

        content_hash = sha256.hexdigest()

        # Reset file pointer
        uploaded_file.seek(0)

        # =========================
        # DUPLICATE DETECTION
        # =========================

        duplicate_claims = Evidence.objects.filter(
            content_hash=content_hash
        ).exclude(
            claim=claim
        )

        reused = duplicate_claims.exists()

        # =========================
        # SAVE EVIDENCE
        # =========================

        evidence = Evidence.objects.create(
            claim=claim,

            file=uploaded_file,

            file_name=uploaded_file.name,

            file_size=uploaded_file.size,

            mime_type=uploaded_file.content_type,

            content_hash=content_hash,

            uploaded_by=request.user
        )

        # =========================
        # AUDIT LOG
        # =========================

        AuditLog.objects.create(
            claim=claim,
            actor=request.user,
            action='EVIDENCE_ATTACHED',

            old_value={
                'evidence_count': (
                    Evidence.objects.filter(
                        claim=claim
                    ).count() - 1
                )
            },

            new_value={
                'evidence_count': (
                    Evidence.objects.filter(
                        claim=claim
                    ).count()
                ),

                'evidence_id': str(evidence.id),

                'file_name': evidence.file_name,

                'content_hash': content_hash
            },

            metadata={
                'reused_evidence_detected': reused,

                'duplicate_claim_ids': [
                    str(x.claim.id)
                    for x in duplicate_claims
                ]
            }
        )

        # =========================
        # RESPONSE
        # =========================

        return Response(
            {
                'message': (
                    'Evidence uploaded successfully'
                ),

                'evidence_id': str(evidence.id),

                'file_name': evidence.file_name,

                'mime_type': evidence.mime_type,

                'content_hash': evidence.content_hash,

                'duplicate_detected': reused,

                'used_in_other_claims': [
                    str(x.claim.id)
                    for x in duplicate_claims
                ]
            },
            status=201
        )


# =========================================
# GET ALL EVIDENCE
# =========================================

class GetClaimEvidenceAPIView(APIView):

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

        evidence_list = Evidence.objects.filter(
            claim=claim
        )

        response_data = []

        for evidence in evidence_list:

            reused = Evidence.objects.filter(
                content_hash=evidence.content_hash
            ).exclude(
                claim=claim
            ).exists()

            response_data.append({
                'evidence_id': str(evidence.id),

                'file_name': evidence.file_name,

                'file_size': evidence.file_size,

                'mime_type': evidence.mime_type,

                'uploaded_at': evidence.uploaded_at,

                'uploaded_by': evidence.uploaded_by.username,

                'content_hash': evidence.content_hash,

                'reused_elsewhere': reused
            })

        return Response(response_data, status=200)


# =========================================
# DELETE EVIDENCE
# =========================================

class DeleteEvidenceAPIView(APIView):

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def delete(
        self,
        request,
        claim_id,
        evidence_id
    ):

        try:
            claim = Claim.objects.select_for_update().get(
                id=claim_id
            )

        except Claim.DoesNotExist:
            return Response(
                {'error': 'Claim not found'},
                status=404
            )

        try:
            evidence = Evidence.objects.get(
                id=evidence_id,
                claim=claim
            )

        except Evidence.DoesNotExist:
            return Response(
                {'error': 'Evidence not found'},
                status=404
            )

        # =========================
        # OWNER VALIDATION
        # =========================

        if claim.employee != request.user:
            return Response(
                {
                    'error': (
                        'Only claim owner can '
                        'delete evidence'
                    )
                },
                status=403
            )

        # =========================
        # STATE VALIDATION
        # =========================

        if claim.status not in [
            ClaimStatus.DRAFT,
            ClaimStatus.CHANGES_REQUESTED
        ]:
            return Response(
                {
                    'error': (
                        'Evidence cannot be removed '
                        'after submission'
                    )
                },
                status=409
            )

        old_count = Evidence.objects.filter(
            claim=claim
        ).count()

        file_name = evidence.file_name

        evidence.delete()

        # =========================
        # AUDIT LOG
        # =========================

        AuditLog.objects.create(
            claim=claim,
            actor=request.user,
            action='EVIDENCE_REMOVED',

            old_value={
                'evidence_count': old_count
            },

            new_value={
                'evidence_count': old_count - 1,
                'removed_file_name': file_name
            }
        )

        return Response(
            {
                'message': (
                    'Evidence deleted successfully'
                )
            },
            status=200
        )