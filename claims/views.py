from decimal import Decimal, InvalidOperation

from django.contrib.auth import authenticate
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from amendments.models import Amendment
from audit.models import AuditLog
from claims.comments_models import ReviewerComment
from claims.history_models import ClaimStatusHistory
from claims.models import Claim, ClaimStatus
from claims.serializers import ClaimSerializer
from claims.serializers import (
    AmendmentCreateSerializer,
    ClaimCreateSerializer,
    ClaimUpdateSerializer,
    CommentSerializer,
    EvidenceReuseFlagSerializer,
    EvidenceUploadSerializer,
    LoginRequestSerializer,
    LoginResponseSerializer,
    ReviewDecisionSerializer,
)
from evidence.models import Evidence, EvidenceReuseFlag
from users.models import UserRole


EDITABLE_STATUSES = [ClaimStatus.DRAFT, ClaimStatus.CHANGES_REQUESTED]
REVIEWABLE_STATUSES = [ClaimStatus.SUBMITTED, ClaimStatus.RESUBMITTED]


def _error(message, http_status, **extra):
    payload = {'error': message}
    payload.update(extra)
    return Response(payload, status=http_status)


def _can_view_claim(user, claim):
    if user.role == UserRole.EMPLOYEE:
        return claim.employee_id == user.id
    return user.role in [UserRole.REVIEWER, UserRole.CONTROLLER]


def _claim_payload(claim):
    return ClaimSerializer(claim).data


def _status_history(claim, old_status, new_status, actor, reason=None):
    return ClaimStatusHistory.objects.create(
        claim=claim,
        old_status=old_status,
        new_status=new_status,
        changed_by=actor,
        reason=reason
    )


def _audit(claim, actor, action, old_value=None, new_value=None, metadata=None):
    return AuditLog.objects.create(
        claim=claim,
        actor=actor,
        action=action,
        old_value=old_value,
        new_value=new_value,
        metadata=metadata
    )


def _active_evidence(claim):
    return Evidence.objects.filter(claim=claim, is_removed=False)


def _missing_evidence(claim):
    evidence = _active_evidence(claim)
    missing = []

    if not evidence.exists():
        missing.append('at_least_one_evidence_file')

    if claim.amount > Decimal('100.00'):
        has_receipt_or_invoice = evidence.filter(
            mime_type__in=[
                'application/pdf',
                'image/jpeg',
                'image/png'
            ]
        ).exists() or evidence.filter(file_name__icontains='receipt').exists()
        has_receipt_or_invoice = (
            has_receipt_or_invoice
            or evidence.filter(file_name__icontains='invoice').exists()
        )
        if not has_receipt_or_invoice:
            missing.append('receipt_or_invoice_for_amount_over_100')

    purpose = (claim.purpose or '').lower()
    if 'travel' in purpose:
        has_travel_receipt = evidence.filter(
            file_name__icontains='receipt'
        ).exists() or evidence.filter(mime_type__startswith='image/').exists()
        if not has_travel_receipt:
            missing.append('travel_receipt')

    if 'meal' in purpose:
        has_invoice = evidence.filter(file_name__icontains='invoice').exists()
        if not has_invoice:
            missing.append('meal_invoice')

    return missing


@extend_schema(
    summary='Health check',
    responses={200: OpenApiTypes.OBJECT},
    auth=[],
)
@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    return Response({'status': 'ok'}, status=status.HTTP_200_OK)


@extend_schema(
    summary='Login and receive JWT tokens',
    request=LoginRequestSerializer,
    responses={200: LoginResponseSerializer, 401: OpenApiResponse(description='Invalid credentials')},
    auth=[],
)
@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    username = request.data.get('username')
    password = request.data.get('password')
    user = authenticate(username=username, password=password)

    if not user:
        return _error('Invalid credentials', status.HTTP_401_UNAUTHORIZED)

    refresh = RefreshToken.for_user(user)
    return Response({
        'refresh': str(refresh),
        'access': str(refresh.access_token),
        'user': {
            'id': str(user.id),
            'username': user.username,
            'email': user.email,
            'role': user.role
        }
    })


@extend_schema(
    methods=['GET'],
    summary='List claims',
    parameters=[
        OpenApiParameter(
            name='status',
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            description='Comma-separated statuses, for example SUBMITTED,RESUBMITTED.'
        )
    ],
    responses={200: ClaimSerializer(many=True)},
)
@extend_schema(
    methods=['POST'],
    summary='Create a draft claim',
    request=ClaimCreateSerializer,
    responses={201: ClaimSerializer, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT},
)
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def claims_collection(request):
    if request.method == 'GET':
        statuses = request.query_params.get('status')
        queryset = Claim.objects.select_related('employee').all()

        if request.user.role == UserRole.EMPLOYEE:
            queryset = queryset.filter(employee=request.user)

        if statuses:
            queryset = queryset.filter(status__in=[
                value.strip() for value in statuses.split(',') if value.strip()
            ])
        elif request.user.role == UserRole.REVIEWER:
            queryset = queryset.filter(status__in=REVIEWABLE_STATUSES)

        return Response(ClaimSerializer(queryset.order_by('-created_at'), many=True).data)

    if request.user.role != UserRole.EMPLOYEE:
        return _error('Only employees can create claims', status.HTTP_403_FORBIDDEN)

    serializer = ClaimSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        claim = serializer.save(employee=request.user, status=ClaimStatus.DRAFT)
        _audit(
            claim,
            request.user,
            'CLAIM_CREATED',
            None,
            {
                'claim_id': str(claim.id),
                'status': ClaimStatus.DRAFT,
                'amount': str(claim.amount),
                'description': claim.description,
                'purpose': claim.purpose
            }
        )

    return Response(_claim_payload(claim), status=status.HTTP_201_CREATED)


@extend_schema(
    methods=['GET'],
    summary='Retrieve a claim',
    responses={200: ClaimSerializer, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@extend_schema(
    methods=['PATCH'],
    summary='Edit a draft or changes-requested claim',
    request=ClaimUpdateSerializer,
    responses={200: ClaimSerializer, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def claim_detail(request, claim_id):
    try:
        claim = Claim.objects.get(id=claim_id)
    except Claim.DoesNotExist:
        return _error('Claim not found', status.HTTP_404_NOT_FOUND)

    if not _can_view_claim(request.user, claim):
        return _error('You cannot access this claim', status.HTTP_403_FORBIDDEN)

    if request.method == 'GET':
        return Response(_claim_payload(claim))

    if request.user.role != UserRole.EMPLOYEE or claim.employee_id != request.user.id:
        return _error('Only the claim owner can edit this claim', status.HTTP_403_FORBIDDEN)

    with transaction.atomic():
        claim = Claim.objects.select_for_update().get(id=claim_id)
        if claim.status not in EDITABLE_STATUSES:
            return _error(
                'Claim can only be edited in DRAFT or CHANGES_REQUESTED',
                status.HTTP_409_CONFLICT
            )

        allowed = {'amount', 'description', 'purpose'}
        changes = {key: request.data[key] for key in allowed if key in request.data}
        if not changes:
            return _error('No editable fields supplied', status.HTTP_400_BAD_REQUEST)

        old_value = {key: str(getattr(claim, key)) for key in changes}
        serializer = ClaimSerializer(claim, data=changes, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        claim = serializer.save(version=claim.version + 1)
        new_value = {key: str(getattr(claim, key)) for key in changes}
        _audit(claim, request.user, 'CLAIM_EDITED', old_value, new_value)

    return Response(_claim_payload(claim))


@extend_schema(
    summary='Submit or resubmit a claim',
    request=None,
    responses={200: ClaimSerializer, 201: ClaimSerializer, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_claim(request, claim_id):
    if request.user.role != UserRole.EMPLOYEE:
        return _error('Only employees can submit claims', status.HTTP_403_FORBIDDEN)

    with transaction.atomic():
        try:
            claim = Claim.objects.select_for_update().get(id=claim_id)
        except Claim.DoesNotExist:
            return _error('Claim not found', status.HTTP_404_NOT_FOUND)

        if claim.employee_id != request.user.id:
            return _error('Only the claim owner can submit this claim', status.HTTP_403_FORBIDDEN)

        if claim.status in [ClaimStatus.SUBMITTED, ClaimStatus.RESUBMITTED]:
            return Response(_claim_payload(claim), status=status.HTTP_200_OK)

        if claim.status == ClaimStatus.DRAFT:
            new_status = ClaimStatus.SUBMITTED
        elif claim.status == ClaimStatus.CHANGES_REQUESTED:
            new_status = ClaimStatus.RESUBMITTED
        else:
            return _error(
                'Claim can only be submitted from DRAFT or CHANGES_REQUESTED',
                status.HTTP_409_CONFLICT
            )

        missing = _missing_evidence(claim)
        if 'at_least_one_evidence_file' in missing:
            return _error(
                'Claim cannot be submitted without evidence',
                status.HTTP_409_CONFLICT,
                missing_evidence=missing
            )

        old_status = claim.status
        claim.status = new_status
        claim.version += 1
        claim.save(update_fields=['status', 'version', 'updated_at'])
        _status_history(claim, old_status, new_status, request.user, 'Submitted by employee')
        _audit(
            claim,
            request.user,
            'CLAIM_SUBMITTED',
            {'status': old_status},
            {'status': new_status}
        )

    return Response(_claim_payload(claim), status=status.HTTP_201_CREATED)


@extend_schema(
    summary='Review a submitted claim',
    request=ReviewDecisionSerializer,
    responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def review_claim(request, claim_id):
    if request.user.role != UserRole.REVIEWER:
        return _error('Only reviewers can review claims', status.HTTP_403_FORBIDDEN)

    decision = request.data.get('decision')
    remarks = request.data.get('remarks', '')
    allowed = [ClaimStatus.APPROVED, ClaimStatus.CHANGES_REQUESTED, ClaimStatus.REJECTED]

    if decision not in allowed:
        return _error('Decision must be APPROVED, CHANGES_REQUESTED, or REJECTED', status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        try:
            claim = Claim.objects.select_for_update().get(id=claim_id)
        except Claim.DoesNotExist:
            return _error('Claim not found', status.HTTP_404_NOT_FOUND)

        if claim.status not in REVIEWABLE_STATUSES:
            return _error('Claim is not reviewable', status.HTTP_409_CONFLICT)

        missing = _missing_evidence(claim)
        if decision == ClaimStatus.APPROVED and missing:
            return _error(
                'Claim cannot be approved without sufficient evidence',
                status.HTTP_409_CONFLICT,
                missing_evidence=missing
            )

        reused = []
        for evidence in _active_evidence(claim):
            duplicates = Evidence.objects.filter(
                content_hash=evidence.content_hash,
                is_removed=False
            ).exclude(claim=claim)
            if duplicates.exists():
                reused.append({
                    'evidence_id': str(evidence.id),
                    'content_hash': evidence.content_hash,
                    'other_claims': [str(item.claim_id) for item in duplicates]
                })

        old_status = claim.status
        claim.status = decision
        claim.version += 1
        claim.save(update_fields=['status', 'version', 'updated_at'])
        ReviewerComment.objects.create(claim=claim, reviewer=request.user, comment_text=remarks)
        _status_history(claim, old_status, decision, request.user, remarks)
        _audit(
            claim,
            request.user,
            'CLAIM_REVIEWED',
            {'status': old_status, 'evidence_checked': False},
            {
                'status': decision,
                'remarks': remarks,
                'evidence_checked': True,
                'sufficiency_assessment': 'Complete' if not missing else 'Incomplete'
            },
            {'reused_evidence': reused}
        )

    return Response({
        'claim': _claim_payload(claim),
        'evidence_reuse_detected': bool(reused),
        'reused_evidence': reused
    })


@extend_schema(
    summary='Add reviewer comment',
    request=CommentSerializer,
    responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_comment(request, claim_id):
    if request.user.role != UserRole.REVIEWER:
        return _error('Only reviewers can comment on claims', status.HTTP_403_FORBIDDEN)

    comment_text = request.data.get('comment')
    if not comment_text:
        return _error('comment is required', status.HTTP_400_BAD_REQUEST)

    try:
        claim = Claim.objects.get(id=claim_id)
    except Claim.DoesNotExist:
        return _error('Claim not found', status.HTTP_404_NOT_FOUND)

    with transaction.atomic():
        comment = ReviewerComment.objects.create(
            claim=claim,
            reviewer=request.user,
            comment_text=comment_text
        )
        _audit(
            claim,
            request.user,
            'COMMENT_ADDED',
            None,
            {'comment_id': str(comment.id), 'comment': comment_text}
        )

    return Response({'comment_id': str(comment.id)}, status=status.HTTP_201_CREATED)


@extend_schema(
    summary='Finalize an approved claim',
    request=None,
    responses={200: ClaimSerializer, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def finalize_claim(request, claim_id):
    if request.user.role != UserRole.CONTROLLER:
        return _error('Only Finance Controllers can finalize claims', status.HTTP_403_FORBIDDEN)

    with transaction.atomic():
        try:
            claim = Claim.objects.select_for_update().get(id=claim_id)
        except Claim.DoesNotExist:
            return _error('Claim not found', status.HTTP_404_NOT_FOUND)

        if claim.status != ClaimStatus.APPROVED:
            return _error('Only APPROVED claims can be finalized', status.HTTP_409_CONFLICT)

        finalized_at = timezone.now()
        old_status = claim.status
        claim.status = ClaimStatus.FINALIZED
        claim.finalized_at = finalized_at
        claim.version += 1
        claim.save(update_fields=['status', 'finalized_at', 'version', 'updated_at'])
        _status_history(claim, old_status, ClaimStatus.FINALIZED, request.user, 'Manual controller finalization')
        _audit(
            claim,
            request.user,
            'CLAIM_FINALIZED',
            {'status': old_status},
            {'status': ClaimStatus.FINALIZED, 'finalized_at': finalized_at.isoformat()}
        )

    return Response(_claim_payload(claim))


@extend_schema(
    summary='Create an amendment for a finalized claim',
    request=AmendmentCreateSerializer,
    responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_amendment(request, claim_id):
    if request.user.role != UserRole.CONTROLLER:
        return _error('Only Finance Controllers can create amendments', status.HTTP_403_FORBIDDEN)

    amount = request.data.get('amount')
    reason = request.data.get('reason')
    description = request.data.get('description')
    purpose = request.data.get('purpose')

    if amount is None or not reason:
        return _error('amount and reason are required', status.HTTP_400_BAD_REQUEST)

    try:
        corrected_amount = Decimal(str(amount))
    except (InvalidOperation, TypeError):
        return _error('amount must be a valid decimal', status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        try:
            original = Claim.objects.select_for_update().get(id=claim_id)
        except Claim.DoesNotExist:
            return _error('Claim not found', status.HTTP_404_NOT_FOUND)

        if original.status != ClaimStatus.FINALIZED:
            return _error('Only FINALIZED claims can be amended', status.HTTP_409_CONFLICT)

        amendment_claim = Claim.objects.create(
            employee=original.employee,
            status=ClaimStatus.FINALIZED,
            amount=corrected_amount,
            description=description or original.description,
            purpose=purpose or original.purpose,
            finalized_at=timezone.now()
        )
        amendment = Amendment.objects.create(
            original_claim=original,
            amendment_claim=amendment_claim,
            controller=request.user,
            reason=reason,
            finalized_at=timezone.now()
        )
        _status_history(
            amendment_claim,
            'AMENDMENT_CREATED',
            ClaimStatus.FINALIZED,
            request.user,
            reason
        )
        _audit(
            original,
            request.user,
            'AMENDMENT_CREATED',
            {'original_claim_id': str(original.id), 'amount': str(original.amount)},
            {
                'amendment_id': str(amendment.id),
                'amendment_claim_id': str(amendment_claim.id),
                'corrected_amount': str(corrected_amount),
                'reason': reason
            }
        )

    return Response({
        'amendment_id': str(amendment.id),
        'original_claim_id': str(original.id),
        'amendment_claim_id': str(amendment_claim.id),
        'corrected_amount': str(corrected_amount),
        'reason': reason
    }, status=status.HTTP_201_CREATED)


@extend_schema(
    summary='List claim amendments',
    responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_amendments(request, claim_id):
    claim = get_object_or_404(Claim, id=claim_id)
    if not _can_view_claim(request.user, claim):
        return _error('You cannot access this claim', status.HTTP_403_FORBIDDEN)

    amendments = Amendment.objects.filter(original_claim=claim).select_related('amendment_claim', 'controller')
    return Response([{
        'id': str(item.id),
        'amendment_claim_id': str(item.amendment_claim_id),
        'controller': item.controller.username,
        'reason': item.reason,
        'corrected_amount': str(item.amendment_claim.amount),
        'created_at': item.created_at,
        'finalized_at': item.finalized_at
    } for item in amendments])


@extend_schema(
    methods=['GET'],
    summary='List claim evidence',
    operation_id='claims_evidence_list',
    responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@extend_schema(
    methods=['POST'],
    summary='Upload evidence',
    request=EvidenceUploadSerializer,
    responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST', 'GET'])
@parser_classes([MultiPartParser, FormParser])
@permission_classes([IsAuthenticated])
def claim_evidence(request, claim_id):
    try:
        claim = Claim.objects.get(id=claim_id)
    except Claim.DoesNotExist:
        return _error('Claim not found', status.HTTP_404_NOT_FOUND)

    if not _can_view_claim(request.user, claim):
        return _error('You cannot access this claim', status.HTTP_403_FORBIDDEN)

    if request.method == 'GET':
        evidence_rows = Evidence.objects.filter(claim=claim)
        return Response([_evidence_payload(item, claim) for item in evidence_rows])

    if request.user.role != UserRole.EMPLOYEE or claim.employee_id != request.user.id:
        return _error('Only the claim owner can upload evidence', status.HTTP_403_FORBIDDEN)

    uploaded_file = request.FILES.get('file')
    if not uploaded_file:
        return _error('No file uploaded', status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        claim = Claim.objects.select_for_update().get(id=claim_id)
        if claim.status not in EDITABLE_STATUSES:
            return _error(
                'Evidence upload allowed only in DRAFT or CHANGES_REQUESTED',
                status.HTTP_409_CONFLICT
            )

        old_count = _active_evidence(claim).count()
        evidence = Evidence.objects.create(
            claim=claim,
            file=uploaded_file,
            file_name=uploaded_file.name,
            file_size=uploaded_file.size,
            mime_type=getattr(uploaded_file, 'content_type', '') or 'application/octet-stream',
            uploaded_by=request.user
        )
        duplicates = Evidence.objects.filter(
            content_hash=evidence.content_hash,
            is_removed=False
        ).exclude(claim=claim)
        _audit(
            claim,
            request.user,
            'EVIDENCE_ATTACHED',
            {'evidence_count': old_count},
            {
                'evidence_count': old_count + 1,
                'new_evidence_id': str(evidence.id),
                'file_name': evidence.file_name,
                'content_hash': evidence.content_hash
            },
            {
                'reused_evidence_detected': duplicates.exists(),
                'duplicate_claim_ids': [str(row.claim_id) for row in duplicates]
            }
        )

    return Response(_evidence_payload(evidence, claim), status=status.HTTP_201_CREATED)


def _evidence_payload(evidence, claim):
    duplicate_claim_ids = Evidence.objects.filter(
        content_hash=evidence.content_hash,
        is_removed=False
    ).exclude(claim=claim).values_list('claim_id', flat=True)
    flags = EvidenceReuseFlag.objects.filter(evidence=evidence)
    return {
        'evidence_id': str(evidence.id),
        'file_name': evidence.file_name,
        'file_size': evidence.file_size,
        'mime_type': evidence.mime_type,
        'uploaded_at': evidence.uploaded_at,
        'uploaded_by': evidence.uploaded_by.username,
        'content_hash': evidence.content_hash,
        'is_removed': evidence.is_removed,
        'reused_elsewhere': bool(duplicate_claim_ids),
        'used_in_other_claims': [str(item) for item in duplicate_claim_ids],
        'reuse_flags': [str(item.id) for item in flags]
    }


@extend_schema(
    methods=['GET'],
    summary='Download evidence file',
    operation_id='claims_evidence_download',
    responses={200: OpenApiTypes.BINARY, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@extend_schema(
    methods=['DELETE'],
    summary='Remove evidence from active claim package',
    responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['GET', 'DELETE'])
@permission_classes([IsAuthenticated])
def evidence_detail(request, claim_id, evidence_id):
    try:
        claim = Claim.objects.get(id=claim_id)
        evidence = Evidence.objects.get(id=evidence_id, claim=claim)
    except Claim.DoesNotExist:
        return _error('Claim not found', status.HTTP_404_NOT_FOUND)
    except Evidence.DoesNotExist:
        return _error('Evidence not found', status.HTTP_404_NOT_FOUND)

    if not _can_view_claim(request.user, claim):
        return _error('You cannot access this claim', status.HTTP_403_FORBIDDEN)

    if request.method == 'GET':
        if evidence.is_removed:
            return _error('Evidence has been removed from the active claim package', status.HTTP_404_NOT_FOUND)
        return FileResponse(evidence.file.open('rb'), as_attachment=True, filename=evidence.file_name)

    if request.user.role != UserRole.EMPLOYEE or claim.employee_id != request.user.id:
        return _error('Only the claim owner can remove evidence', status.HTTP_403_FORBIDDEN)

    with transaction.atomic():
        claim = Claim.objects.select_for_update().get(id=claim_id)
        evidence = Evidence.objects.select_for_update().get(id=evidence_id, claim=claim)
        if claim.status not in EDITABLE_STATUSES:
            return _error('Evidence cannot be removed after submission', status.HTTP_409_CONFLICT)
        if evidence.is_removed:
            return Response({'message': 'Evidence already removed'}, status=status.HTTP_200_OK)

        old_count = _active_evidence(claim).count()
        evidence.mark_removed(request.user)
        _audit(
            claim,
            request.user,
            'EVIDENCE_REMOVED',
            {'evidence_count': old_count, 'evidence_id': str(evidence.id)},
            {'evidence_count': old_count - 1, 'evidence_id': str(evidence.id)}
        )

    return Response({'message': 'Evidence removed from active claim package'})


@extend_schema(
    summary='Check evidence reuse',
    responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def evidence_reuse(request, evidence_id):
    try:
        evidence = Evidence.objects.select_related('claim').get(id=evidence_id)
    except Evidence.DoesNotExist:
        return _error('Evidence not found', status.HTTP_404_NOT_FOUND)

    if not _can_view_claim(request.user, evidence.claim):
        return _error('You cannot access this evidence', status.HTTP_403_FORBIDDEN)

    matches = Evidence.objects.filter(
        content_hash=evidence.content_hash,
        is_removed=False
    ).select_related('claim').order_by('uploaded_at')
    primary = matches.first()
    flags = EvidenceReuseFlag.objects.filter(evidence=evidence)

    return Response({
        'primary_claim': str(primary.claim_id) if primary else None,
        'other_claims': [str(item.claim_id) for item in matches.exclude(id=evidence.id)],
        'flagged': flags.exists(),
        'flags': [{
            'id': str(flag.id),
            'secondary_claim_id': str(flag.secondary_claim_id),
            'reviewer_notes': flag.reviewer_notes,
            'resolved': flag.resolved,
            'resolution_notes': flag.resolution_notes,
            'is_legitimate': flag.is_legitimate
        } for flag in flags]
    })


@extend_schema(
    summary='Flag evidence reuse',
    request=EvidenceReuseFlagSerializer,
    responses={201: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def flag_evidence_reuse(request, claim_id):
    if request.user.role != UserRole.REVIEWER:
        return _error('Only reviewers can flag evidence reuse', status.HTTP_403_FORBIDDEN)

    evidence_id = request.data.get('evidence_id')
    secondary_claim_id = request.data.get('secondary_claim_id')
    reviewer_notes = request.data.get('reviewer_notes', '')
    is_legitimate = request.data.get('is_legitimate')

    with transaction.atomic():
        try:
            primary_claim = Claim.objects.get(id=claim_id)
            evidence = Evidence.objects.get(id=evidence_id, claim=primary_claim)
            secondary_claim = Claim.objects.get(id=secondary_claim_id)
        except Claim.DoesNotExist:
            return _error('Claim not found', status.HTTP_404_NOT_FOUND)
        except Evidence.DoesNotExist:
            return _error('Evidence not found on primary claim', status.HTTP_404_NOT_FOUND)

        duplicate_exists = Evidence.objects.filter(
            claim=secondary_claim,
            content_hash=evidence.content_hash,
            is_removed=False
        ).exists()
        if not duplicate_exists:
            return _error('Secondary claim does not reuse this evidence content hash', status.HTTP_409_CONFLICT)

        flag, created = EvidenceReuseFlag.objects.get_or_create(
            evidence=evidence,
            secondary_claim=secondary_claim,
            defaults={
                'primary_claim': primary_claim,
                'flagged_by': request.user,
                'reviewer_notes': reviewer_notes,
                'resolved': True,
                'resolution_notes': reviewer_notes,
                'is_legitimate': is_legitimate
            }
        )
        if not created:
            return _error('Evidence reuse was already flagged for this claim', status.HTTP_409_CONFLICT)

        used_in_claims = [str(row.claim_id) for row in Evidence.objects.filter(
            content_hash=evidence.content_hash,
            is_removed=False
        )]
        _audit(
            primary_claim,
            request.user,
            'EVIDENCE_REUSE_FLAGGED',
            {'evidence_id': str(evidence.id), 'used_in_claims': [str(primary_claim.id)]},
            {
                'evidence_id': str(evidence.id),
                'used_in_claims': used_in_claims,
                'flagged': True,
                'reviewer_notes': reviewer_notes,
                'is_legitimate': is_legitimate
            }
        )

    return Response({'flag_id': str(flag.id)}, status=status.HTTP_201_CREATED)


@extend_schema(
    summary='Get claim audit trail',
    responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def claim_audit(request, claim_id):
    claim = get_object_or_404(Claim, id=claim_id)
    if not _can_view_claim(request.user, claim):
        return _error('You cannot access this claim', status.HTTP_403_FORBIDDEN)

    logs = AuditLog.objects.filter(claim=claim).select_related('actor')
    return Response({
        'claim_id': str(claim.id),
        'audit_trail': [{
            'audit_id': str(log.id),
            'action': log.action,
            'actor': log.actor.username,
            'actor_role': log.actor.role,
            'timestamp': log.timestamp,
            'old_value': log.old_value,
            'new_value': log.new_value,
            'metadata': log.metadata
        } for log in logs]
    })


@extend_schema(
    summary='Get full claim history',
    responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def claim_history(request, claim_id):
    claim = get_object_or_404(Claim, id=claim_id)
    if not _can_view_claim(request.user, claim):
        return _error('You cannot access this claim', status.HTTP_403_FORBIDDEN)

    timeline = []
    for item in ClaimStatusHistory.objects.filter(claim=claim).select_related('changed_by'):
        timeline.append({
            'type': 'STATUS_CHANGE',
            'timestamp': item.changed_at,
            'data': {
                'old_status': item.old_status,
                'new_status': item.new_status,
                'changed_by': item.changed_by.username,
                'reason': item.reason
            }
        })
    for item in ReviewerComment.objects.filter(claim=claim).select_related('reviewer'):
        timeline.append({
            'type': 'COMMENT',
            'timestamp': item.created_at,
            'data': {'reviewer': item.reviewer.username, 'comment': item.comment_text}
        })
    for item in Amendment.objects.filter(original_claim=claim).select_related('controller', 'amendment_claim'):
        timeline.append({
            'type': 'AMENDMENT',
            'timestamp': item.created_at,
            'data': {
                'amendment_id': str(item.id),
                'controller': item.controller.username,
                'reason': item.reason,
                'amendment_claim_id': str(item.amendment_claim_id),
                'corrected_amount': str(item.amendment_claim.amount)
            }
        })
    for item in AuditLog.objects.filter(claim=claim).select_related('actor'):
        timeline.append({
            'type': 'AUDIT',
            'timestamp': item.timestamp,
            'data': {
                'action': item.action,
                'actor': item.actor.username,
                'old_value': item.old_value,
                'new_value': item.new_value
            }
        })

    timeline.sort(key=lambda row: row['timestamp'])
    return Response({'claim_id': str(claim.id), 'timeline': timeline})
