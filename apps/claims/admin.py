from django.contrib import admin
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from apps.claims.models import ClaimCollaboration, GameClaim


class ClaimCollaborationInline(admin.TabularInline):
    model = ClaimCollaboration
    extra = 0
    fields = ("user", "status", "owner_accepted_at", "staff_accepted_by", "staff_accepted_at")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(GameClaim)
class GameClaimAdmin(admin.ModelAdmin):
    """Staff release a claim here; collaborations are accepted on the game page."""

    list_display = ("game", "user", "created_at", "expires_at", "released_at")
    list_filter = ("released_at",)
    search_fields = ("game__title", "user__username")
    list_select_related = ("game", "user")
    readonly_fields = ("game", "user", "created_at", "expires_at", "released_at")
    inlines = (ClaimCollaborationInline,)
    actions = ("release",)

    def has_add_permission(self, request):
        return False

    @admin.action(description=_("Release selected claims"), permissions=("change",))
    def release(self, request, queryset):
        count = queryset.filter(released_at__isnull=True).update(released_at=timezone.now())
        message = ngettext("%(count)d claim released.", "%(count)d claims released.", count)
        self.message_user(request, message % {"count": count})
