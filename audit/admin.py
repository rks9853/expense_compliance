from django.contrib import admin

from audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'claim', 'actor', 'action', 'timestamp')
    list_filter = ('action', 'timestamp')
    search_fields = ('id', 'claim__id', 'actor__username', 'action')
    readonly_fields = ('claim', 'actor', 'action', 'old_value', 'new_value', 'metadata', 'timestamp')

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
