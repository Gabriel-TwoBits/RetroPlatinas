from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from apps.developers.models import DeveloperApplication
from apps.developers.review import review


@admin.register(DeveloperApplication)
class DeveloperApplicationAdmin(admin.ModelAdmin):
    """Staff approve or reject with the actions, which grant the role and tell the applicant."""

    list_display = ("created_at", "user", "status", "reviewed_by", "reviewed_at")
    list_filter = ("status",)
    search_fields = ("user__username", "message")
    list_select_related = ("user", "reviewed_by")
    date_hierarchy = "created_at"
    readonly_fields = ("user", "message", "status", "created_at", "reviewed_by", "reviewed_at")
    actions = ("approve", "reject")

    def has_add_permission(self, request):
        return False

    @admin.action(description=_("Approve selected applications"), permissions=("change",))
    def approve(self, request, queryset):
        count = review(queryset, DeveloperApplication.Status.APPROVED, request.user)
        message = ngettext(
            "%(count)d application approved.", "%(count)d applications approved.", count
        )
        self.message_user(request, message % {"count": count})

    @admin.action(description=_("Reject selected applications"), permissions=("change",))
    def reject(self, request, queryset):
        count = review(queryset, DeveloperApplication.Status.REJECTED, request.user)
        message = ngettext(
            "%(count)d application rejected.", "%(count)d applications rejected.", count
        )
        self.message_user(request, message % {"count": count})
