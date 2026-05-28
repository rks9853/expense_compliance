import uuid
from django.db import models
from users.models import User
from claims.models import Claim


class ReviewerComment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE)

    reviewer = models.ForeignKey(User, on_delete=models.CASCADE)

    comment_text = models.TextField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def delete(self, *args, **kwargs):
        raise RuntimeError('Reviewer comments are append-only and cannot be deleted.')
