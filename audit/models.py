import uuid
from django.db import models
from users.models import User
from claims.models import Claim


class AuditAction(models.TextChoices):
    CLAIM_CREATED = 'CLAIM_CREATED'
    CLAIM_EDITED = 'CLAIM_EDITED'
    CLAIM_SUBMITTED = 'CLAIM_SUBMITTED'
    CLAIM_REVIEWED = 'CLAIM_REVIEWED'
    CLAIM_FINALIZED = 'CLAIM_FINALIZED'
    AMENDMENT_CREATED = 'AMENDMENT_CREATED'
    EVIDENCE_ATTACHED = 'EVIDENCE_ATTACHED'
    EVIDENCE_REMOVED = 'EVIDENCE_REMOVED'
    EVIDENCE_REUSE_FLAGGED = 'EVIDENCE_REUSE_FLAGGED'
    COMMENT_ADDED = 'COMMENT_ADDED'
    USER_CREATED = 'USER_CREATED'


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    claim = models.ForeignKey(
        Claim,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    actor = models.ForeignKey(User, on_delete=models.CASCADE)

    action = models.CharField(max_length=100)

    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)

    metadata = models.JSONField(null=True, blank=True)

    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def save(self, *args, **kwargs):
        if self.pk and AuditLog.objects.filter(pk=self.pk).exists():
            raise RuntimeError('Audit logs are append-only and cannot be updated.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError('Audit logs are append-only and cannot be deleted.')
