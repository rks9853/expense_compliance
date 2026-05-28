from rest_framework import serializers
from claims.models import Claim


class ClaimSerializer(serializers.ModelSerializer):
    class Meta:
        model = Claim
        fields = '__all__'
        read_only_fields = ['employee', 'status']


class LoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class LoginResponseSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    access = serializers.CharField()
    user = serializers.DictField()


class ClaimCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=10, decimal_places=2)
    description = serializers.CharField()
    purpose = serializers.CharField()


class ClaimUpdateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    description = serializers.CharField(required=False)
    purpose = serializers.CharField(required=False)


class ReviewDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=['APPROVED', 'CHANGES_REQUESTED', 'REJECTED'])
    remarks = serializers.CharField(required=False, allow_blank=True)


class CommentSerializer(serializers.Serializer):
    comment = serializers.CharField()


class AmendmentCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=10, decimal_places=2)
    reason = serializers.CharField()
    description = serializers.CharField(required=False)
    purpose = serializers.CharField(required=False)


class EvidenceUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class EvidenceReuseFlagSerializer(serializers.Serializer):
    evidence_id = serializers.UUIDField()
    secondary_claim_id = serializers.UUIDField()
    is_legitimate = serializers.BooleanField(required=False)
    reviewer_notes = serializers.CharField(required=False, allow_blank=True)
