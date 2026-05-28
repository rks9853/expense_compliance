import uuid
from django.db import models
from users.models import User
from claims.models import Claim


class Amendment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    original_claim = models.ForeignKey(
        Claim,
        related_name='original_claim',
        on_delete=models.CASCADE
    )

    amendment_claim = models.ForeignKey(
        Claim,
        related_name='amendment_claim',
        on_delete=models.CASCADE
    )

    controller = models.ForeignKey(User, on_delete=models.CASCADE)

    reason = models.TextField()

    created_at = models.DateTimeField(auto_now_add=True)

    finalized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['created_at']
