import uuid
import hashlib
from django.db import models
from django.utils import timezone
from users.models import User
from claims.models import Claim


class Evidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE)

    file = models.FileField(upload_to='evidence/')

    file_name = models.CharField(max_length=255)
    file_size = models.IntegerField()

    content_hash = models.CharField(max_length=255)

    mime_type = models.CharField(max_length=100)

    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)

    uploaded_at = models.DateTimeField(auto_now_add=True)

    is_removed = models.BooleanField(default=False)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        User,
        related_name='removed_evidence',
        null=True,
        blank=True,
        on_delete=models.PROTECT
    )

    def save(self, *args, **kwargs):
        if self.file and not self.content_hash:
            self.file_name = self.file.name
            self.file_size = self.file.size

            sha256 = hashlib.sha256()

            for chunk in self.file.chunks():
                sha256.update(chunk)

            self.content_hash = sha256.hexdigest()
            self.file.seek(0)

        super().save(*args, **kwargs)

    def mark_removed(self, user):
        self.is_removed = True
        self.removed_at = timezone.now()
        self.removed_by = user
        self.save(update_fields=['is_removed', 'removed_at', 'removed_by'])

    def delete(self, *args, **kwargs):
        raise RuntimeError('Evidence is immutable; mark it removed instead.')

    class Meta:
        indexes = [
            models.Index(fields=['claim', 'is_removed']),
            models.Index(fields=['content_hash']),
        ]


class EvidenceReuseFlag(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evidence = models.ForeignKey(Evidence, on_delete=models.CASCADE)
    primary_claim = models.ForeignKey(
        Claim,
        related_name='primary_reuse_flags',
        on_delete=models.CASCADE
    )
    secondary_claim = models.ForeignKey(
        Claim,
        related_name='secondary_reuse_flags',
        on_delete=models.CASCADE
    )
    flagged_by = models.ForeignKey(User, on_delete=models.CASCADE)
    flagged_at = models.DateTimeField(auto_now_add=True)
    reviewer_notes = models.TextField(null=True, blank=True)
    resolved = models.BooleanField(default=False)
    resolution_notes = models.TextField(null=True, blank=True)
    is_legitimate = models.BooleanField(null=True, blank=True)

    class Meta:
        ordering = ['flagged_at']
        constraints = [
            models.UniqueConstraint(
                fields=['evidence', 'secondary_claim'],
                name='unique_evidence_secondary_claim_flag'
            )
        ]
