from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from apps.claims import claiming
from apps.claims.models import ClaimCollaboration, GameClaim
from apps.games.models import Game

REFUSAL_MESSAGES = {
    claiming.REFUSED_NOT_DEVELOPER: _("Only developers can claim games. Apply to be one first."),
    claiming.REFUSED_ALREADY_CLAIMED: _("Someone else claimed this game first."),
    claiming.REFUSED_CLAIM_LIMIT: _(
        "You already have a claim. Release it, or let it lapse, before claiming another game."
    ),
    claiming.REFUSED_NOT_ACTIVE: _("That claim or request is no longer open."),
    claiming.REFUSED_NOT_ALLOWED: _("Only the claim's developer and staff can do that."),
    claiming.REFUSED_ALREADY_ASKED: _("You already asked to collaborate on this claim."),
}


def _run(request, action, *args):
    """Runs a claim action, telling the viewer why one was refused."""
    try:
        action(*args)
    except claiming.ClaimRefused as refusal:
        messages.error(request, REFUSAL_MESSAGES[refusal.code])
    else:
        pass  # The page shows the new state.


@login_required
@require_POST
def claim_game(request, game_id):
    game = get_object_or_404(Game.objects.core(), pk=game_id)
    _run(request, claiming.claim_game, request.user, game)
    return redirect(f"{game.get_absolute_url()}#claim")


def _claim(claim_id):
    return get_object_or_404(GameClaim.objects.select_related("game", "user"), pk=claim_id)


@login_required
@require_POST
def renew_claim(request, claim_id):
    claim = _claim(claim_id)
    _run(request, claiming.renew, claim, request.user)
    return redirect(claim.get_absolute_url())


@login_required
@require_POST
def release_claim(request, claim_id):
    claim = _claim(claim_id)
    _run(request, claiming.release, claim, request.user)
    return redirect(claim.get_absolute_url())


@login_required
@require_POST
def ask_to_collaborate(request, claim_id):
    claim = _claim(claim_id)
    _run(request, claiming.ask_to_collaborate, claim, request.user)
    return redirect(claim.get_absolute_url())


def _collaboration(collaboration_id):
    return get_object_or_404(
        ClaimCollaboration.objects.select_related("claim__game", "claim__user", "user"),
        pk=collaboration_id,
    )


@login_required
@require_POST
def accept_collaboration(request, collaboration_id):
    collaboration = _collaboration(collaboration_id)
    _run(request, claiming.accept, collaboration, request.user)
    return redirect(collaboration.claim.get_absolute_url())


@login_required
@require_POST
def reject_collaboration(request, collaboration_id):
    collaboration = _collaboration(collaboration_id)
    _run(request, claiming.reject, collaboration, request.user)
    return redirect(collaboration.claim.get_absolute_url())
