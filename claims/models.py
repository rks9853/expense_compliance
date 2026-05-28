import uuid
from django.db import models
from users.models import User


class ClaimStatus(models.TextChoices):
    DRAFT = 'DRAFT', 'Draft'
    SUBMITTED = 'SUBMITTED', 'Submitted'
    CHANGES_REQUESTED = 'CHANGES_REQUESTED', 'Changes Requested'
    RESUBMITTED = 'RESUBMITTED', 'Resubmitted'
    APPROVED = 'APPROVED', 'Approved'
    FINALIZED = 'FINALIZED', 'Finalized'
    REJECTED = 'REJECTED', 'Rejected'


class Claim(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    employee = models.ForeignKey(User, on_delete=models.CASCADE)

    status = models.CharField(
        max_length=30,
        choices=ClaimStatus.choices,
        default=ClaimStatus.DRAFT
    )

    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.TextField()
    purpose = models.TextField()

    version = models.IntegerField(default=1)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    finalized_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'{self.id} - {self.status}'

    class Meta:
        indexes = [
            models.Index(fields=['employee', 'status']),
            models.Index(fields=['status']),
        ]


# Imported so Django includes these model modules when building the app registry.
from claims.history_models import ClaimStatusHistory  # noqa: E402,F401
from claims.comments_models import ReviewerComment  # noqa: E402,F401
