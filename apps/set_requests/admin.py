from django.contrib import admin

from apps.set_requests.models import SetRequest


@admin.register(SetRequest)
class SetRequestAdmin(admin.ModelAdmin):
    list_display = ("created_at", "game", "user")
    search_fields = ("game__title", "user__username")
    list_select_related = ("game", "user")
    date_hierarchy = "created_at"
    readonly_fields = ("user", "game", "created_at")

    def has_add_permission(self, request):
        return False
