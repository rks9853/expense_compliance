from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from users.models import User


@admin.register(User)
class ComplianceUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Compliance', {'fields': ('role',)}),
    )
    list_display = ('username', 'email', 'role', 'is_staff', 'is_active')
