from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = (
        'username', 'email', 'role', 'national_id',
        'is_verified', 'is_active', 'is_staff', 'created_at',
    )
    list_filter = ('role', 'is_verified', 'is_active', 'is_staff')
    search_fields = ('username', 'email', 'national_id', 'phone_number')
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'last_login', 'date_joined')

    fieldsets = BaseUserAdmin.fieldsets + (
        ('RwandaVote profile', {
            'fields': (
                'role', 'national_id', 'phone_number',
                'date_of_birth', 'is_verified',
            ),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
        }),
    )

    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('RwandaVote profile', {
            'fields': (
                'email', 'role', 'national_id', 'phone_number',
                'date_of_birth', 'is_verified',
            ),
        }),
    )