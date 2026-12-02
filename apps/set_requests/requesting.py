"""What a player sees of a game's set requests, and the request itself."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count

from apps.games.models import Game
from apps.set_requests.models import SetRequest, set_request_allowance, without_official_set

# The most requested page lists this many games.
MOST_REQUESTED_SHOWN = 100

ACTION_REQUEST = "request"
ACTION_WITHDRAW = "withdraw"
ACTION_LOGIN = "login"
ACTION_FULL = "full"


def requestable(game):
    """Only a core game whose set has no official achievement takes requests."""
    return without_official_set(Game.objects.core().filter(pk=game.pk)).exists()


def remaining_requests(user):
    return set_request_allowance(user) - user.set_requests.pending().count()


def _action(requested, remaining):
    if requested:
        return ACTION_WITHDRAW
    elif remaining > 0:
        return ACTION_REQUEST
    else:
        return ACTION_FULL


def request_context(game, viewer):
    """The request control of `game`'s page; `None` once the game has an official set."""
    if not requestable(game):
        return None
    elif viewer.is_authenticated:
        requested = viewer.set_requests.filter(game=game).exists()
        remaining = remaining_requests(viewer)
        return {
            "game": game,
            "request_count": game.set_requests.count(),
            "action": _action(requested, remaining),
            "remaining": remaining,
            "allowance": set_request_allowance(viewer),
        }
    else:
        return {
            "game": game,
            "request_count": game.set_requests.count(),
            "action": ACTION_LOGIN,
        }


@transaction.atomic
def request_set(user, game):
    """Records `user`'s request for `game` if it still fits their allowance; returns whether it
    did. The user's row is locked so two concurrent requests cannot both take the last one."""
    list(get_user_model().objects.select_for_update().filter(pk=user.pk).values_list("pk"))
    if user.set_requests.filter(game=game).exists():
        return True
    elif remaining_requests(user) <= 0:
        return False
    else:
        SetRequest.objects.create(user=user, game=game)
        return True


def most_requested():
    """The core games still without an official set, most requested first."""
    return (
        without_official_set(Game.objects.core())
        .annotate(request_count=Count("set_requests", distinct=True))
        .filter(request_count__gt=0)
        .select_related("console")
        .order_by("-request_count", "title", "pk")[:MOST_REQUESTED_SHOWN]
    )
