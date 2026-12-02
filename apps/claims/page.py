"""The claim block of a core game's page."""

from apps.claims.claiming import accepted_collaborators, active_claim, manages, may_claim
from apps.claims.models import ClaimCollaboration


def _may_ask(viewer, claim):
    if not may_claim(viewer) or claim.user_id == viewer.pk:
        return False
    else:
        return (
            not claim.collaborations.filter(user=viewer)
            .exclude(status=ClaimCollaboration.Status.REJECTED)
            .exists()
        )


def claim_context(game, viewer):
    claim = active_claim(game)
    if claim is None:
        return {"game": game, "claim": None, "may_claim": may_claim(viewer)}
    else:
        managed = manages(viewer, claim)
        pending = claim.collaborations.filter(status=ClaimCollaboration.Status.PENDING)
        return {
            "game": game,
            "claim": claim,
            "collaborators": accepted_collaborators(claim),
            "manages": managed,
            "pending": list(pending.select_related("user")) if managed else [],
            "may_ask": _may_ask(viewer, claim),
            "asked": viewer.is_authenticated and pending.filter(user_id=viewer.pk).exists(),
        }
