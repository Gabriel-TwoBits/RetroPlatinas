from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext
from django.views.decorators.http import require_POST, require_safe

from apps.core import htmx
from apps.games.models import Game
from apps.set_requests.requesting import (
    most_requested,
    request_context,
    request_set,
    requestable,
)

CONTROL_FRAGMENT = "#set-request"


def _answer(request, game):
    """HTMX swaps in the re-rendered control; a plain form post returns to the game page."""
    if htmx.is_htmx(request):
        return render(
            request,
            "set-requests/partials/request-control.html",
            {"set_request": request_context(game, request.user)},
        )
    else:
        return redirect(f"{game.get_absolute_url()}{CONTROL_FRAGMENT}")


@htmx.login_required(CONTROL_FRAGMENT)
@require_POST
def request_game_set(request, game_id):
    game = get_object_or_404(Game.objects.core(), pk=game_id)
    if not requestable(game):
        return HttpResponseBadRequest(gettext("This game already has a set."))
    elif not request_set(request.user, game):
        return HttpResponseBadRequest(gettext("You have no set requests left."))
    else:
        return _answer(request, game)


@htmx.login_required(CONTROL_FRAGMENT)
@require_POST
def withdraw_set_request(request, game_id):
    game = get_object_or_404(Game.objects.core(), pk=game_id)
    request.user.set_requests.filter(game=game).delete()
    return _answer(request, game)


@require_safe
def most_requested_games(request):
    return render(request, "set-requests/most-requested.html", {"games": most_requested()})
