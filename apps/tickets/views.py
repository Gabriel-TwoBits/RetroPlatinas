from http import HTTPStatus

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.achievements.editing import can_edit
from apps.achievements.models import Achievement
from apps.notifications.emit import notify_ticket, notify_ticket_closed
from apps.tickets.forms import TicketForm, TicketStateForm
from apps.tickets.models import Ticket
from apps.tickets.reporting import can_report


@login_required
@require_http_methods(["GET", "POST"])
def new_ticket(request, game_id, achievement_id):
    achievement = get_object_or_404(
        Achievement.objects.select_related("game__parent_game", "author"),
        pk=achievement_id,
        game_id=game_id,
    )
    context = {"achievement": achievement, "game": achievement.game}
    form = TicketForm(request.POST or None)
    if not can_report(request.user, achievement):
        return render(request, "tickets/not-played.html", context, status=HTTPStatus.FORBIDDEN)
    elif form.is_valid():
        with transaction.atomic():
            ticket = form.save(commit=False)
            ticket.achievement = achievement
            ticket.reporter = request.user
            ticket.save()
            notify_ticket(ticket)
        return redirect(ticket)
    else:
        return render(request, "tickets/new.html", {**context, "form": form})


def _ticket(ticket_id):
    return get_object_or_404(
        Ticket.objects.select_related(
            "achievement__game__parent_game", "achievement__author", "reporter", "resolved_by"
        ),
        pk=ticket_id,
    )


@require_safe
def ticket_detail(request, ticket_id):
    ticket = _ticket(ticket_id)
    context = {
        "ticket": ticket,
        "achievement": ticket.achievement,
        "game": ticket.achievement.game,
        "manageable": can_edit(request.user, ticket.achievement.author_id),
        "states": Ticket.State,
    }
    return render(request, "tickets/detail.html", context)


@login_required
@require_POST
def set_ticket_state(request, ticket_id):
    """Its achievement's author or staff resolve, close or reopen a ticket; the reporter hears
    when it leaves the open state."""
    ticket = _ticket(ticket_id)
    form = TicketStateForm(request.POST)
    if not can_edit(request.user, ticket.achievement.author_id):
        raise PermissionDenied("Only the achievement's author or staff manage its tickets.")
    elif not form.is_valid():
        return HttpResponseBadRequest(gettext("Unknown ticket state"))
    else:
        _change_state(ticket, form.cleaned_data["state"], request.user)
        return redirect(ticket)


def _change_state(ticket, new_state, user):
    if new_state == ticket.state:
        pass  # Nothing changes: a repeated submit.
    elif new_state == Ticket.State.OPEN:
        ticket.state = new_state
        ticket.resolved_by = None
        ticket.resolved_at = None
        ticket.save(update_fields=["state", "resolved_by", "resolved_at"])
    else:
        with transaction.atomic():
            ticket.state = new_state
            ticket.resolved_by = user
            ticket.resolved_at = timezone.now()
            ticket.save(update_fields=["state", "resolved_by", "resolved_at"])
            notify_ticket_closed(ticket, user)
