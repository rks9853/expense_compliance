from django.contrib import admin

from amendments.models import Amendment


@admin.register(Amendment)
class AmendmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'original_claim', 'amendment_claim', 'controller', 'created_at', 'finalized_at')
    list_filter = ('created_at', 'finalized_at')
    search_fields = ('id', 'original_claim__id', 'amendment_claim__id', 'controller__username')
