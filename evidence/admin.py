from django.contrib import admin

from evidence.models import Evidence, EvidenceReuseFlag


@admin.register(Evidence)
class EvidenceAdmin(admin.ModelAdmin):
    list_display = ('id', 'claim', 'file_name', 'content_hash', 'uploaded_by', 'is_removed', 'uploaded_at')
    list_filter = ('is_removed', 'uploaded_at', 'mime_type')
    search_fields = ('id', 'claim__id', 'file_name', 'content_hash')
    readonly_fields = ('content_hash', 'uploaded_at', 'removed_at')


@admin.register(EvidenceReuseFlag)
class EvidenceReuseFlagAdmin(admin.ModelAdmin):
    list_display = ('id', 'evidence', 'primary_claim', 'secondary_claim', 'flagged_by', 'resolved')
    list_filter = ('resolved', 'is_legitimate', 'flagged_at')
