from django.contrib import admin

from apps.tickets.models import Ticket


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("pk", "created_at", "achievement", "reporter", "kind", "state")
    list_filter = ("state", "kind", "hardcore")
    search_fields = ("achievement__title", "reporter__username", "description")
    list_select_related = ("achievement__game", "reporter")
    date_hierarchy = "created_at"
    readonly_fields = ("achievement", "reporter", "created_at", "resolved_by", "resolved_at")
