from django.contrib import admin

from claims.comments_models import ReviewerComment
from claims.history_models import ClaimStatusHistory
from claims.models import Claim


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ('id', 'employee', 'status', 'amount', 'version', 'created_at', 'finalized_at')
    list_filter = ('status', 'created_at')
    search_fields = ('id', 'employee__username', 'description', 'purpose')


@admin.register(ClaimStatusHistory)
class ClaimStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('claim', 'old_status', 'new_status', 'changed_by', 'changed_at')
    list_filter = ('new_status', 'changed_at')


@admin.register(ReviewerComment)
class ReviewerCommentAdmin(admin.ModelAdmin):
    list_display = ('claim', 'reviewer', 'created_at')
    readonly_fields = ('claim', 'reviewer', 'comment_text', 'created_at')
