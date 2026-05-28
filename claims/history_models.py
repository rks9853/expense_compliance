import uuid
from django.db import models
from users.models import User
from claims.models import Claim


class ClaimStatusHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE)

    old_status = models.CharField(max_length=50)
    new_status = models.CharField(max_length=50)

    changed_by = models.ForeignKey(User, on_delete=models.CASCADE)

    reason = models.TextField(null=True, blank=True)

    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['changed_at']
