from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from apps.accounts.models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        "username",
        "email",
        "softcore_points",
        "hardcore_points",
        "is_staff",
        "email_verified",
        "date_joined",
    )
    list_filter = (*DjangoUserAdmin.list_filter, "email_verified")
    fieldsets = DjangoUserAdmin.fieldsets + (
        (
            "RetroPlatinas",
            {
                "fields": (
                    "email_verified",
                    "bio",
                    "softcore_points",
                    "hardcore_points",
                    "api_token",
                    "api_token_expires_at",
                )
            },
        ),
    )
