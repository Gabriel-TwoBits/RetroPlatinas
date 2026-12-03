"""Who may build a game's sets, and the claim's life: claim, renew, release, and the
collaborations its owner and staff accept."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.claims.models import CLAIM_DURATION, MAX_OPEN_CLAIMS, ClaimCollaboration, GameClaim
from apps.games.models import Game
from apps.notifications.emit import notify_collaboration_decided, notify_collaboration_request

REFUSED_NOT_DEVELOPER = "not_developer"
REFUSED_ALREADY_CLAIMED = "already_claimed"
REFUSED_CLAIM_LIMIT = "claim_limit"
REFUSED_NOT_ACTIVE = "not_active"
REFUSED_NOT_ALLOWED = "not_allowed"
REFUSED_ALREADY_ASKED = "already_asked"


class ClaimRefused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def active_claim(game):
    """The active claim on `game`'s core game, which covers its subsets too."""
    return (
        GameClaim.objects.active().filter(game_id=game.core_game.pk).select_related("user").first()
    )


def accepted_collaborators(claim):
    return [
        collaboration.user
        for collaboration in claim.collaborations.filter(
            status=ClaimCollaboration.Status.ACCEPTED
        ).select_related("user")
    ]


def build_refusal(user, game):
    """Why `user` may not create achievements in `game`'s sets or make them official, else `None`.

    Only approved developers and staff build; while a claim is active, only its owner, accepted
    collaborators and staff.
    """
    if not user.is_authenticated:
        return REFUSED_NOT_DEVELOPER
    elif user.is_staff:
        return None
    elif not user.is_developer:
        return REFUSED_NOT_DEVELOPER
    else:
        claim = active_claim(game)
        if claim is None or claim.user_id == user.pk:
            return None
        elif claim.collaborations.filter(
            user=user, status=ClaimCollaboration.Status.ACCEPTED
        ).exists():
            return None
        else:
            return REFUSED_ALREADY_CLAIMED


def may_build(user, game):
    return build_refusal(user, game) is None


def may_claim(user):
    return user.is_authenticated and (user.is_developer or user.is_staff)


def manages(user, claim):
    """The claim's owner and staff renew, release and accept collaborators."""
    return user.is_authenticated and (user.is_staff or claim.user_id == user.pk)


def _close_lapsed(claims):
    """Records the lapsed open claims of `claims` as released when they lapsed."""
    claims.open().filter(expires_at__lte=timezone.now()).update(released_at=F("expires_at"))


@transaction.atomic
def claim_game(user, game):
    if may_claim(user):
        return _claim_free_game(user, game)
    else:
        raise ClaimRefused(REFUSED_NOT_DEVELOPER)


def _claim_free_game(user, game):
    # The game's and the user's rows are locked: two claims cannot both take the game, nor a
    # developer's last free claim.
    list(Game.objects.select_for_update().filter(pk=game.pk).values_list("pk"))
    list(get_user_model().objects.select_for_update().filter(pk=user.pk).values_list("pk"))
    _close_lapsed(GameClaim.objects.filter(game=game))
    _close_lapsed(user.claims.all())
    if GameClaim.objects.open().filter(game=game).exists():
        raise ClaimRefused(REFUSED_ALREADY_CLAIMED)
    elif not user.is_staff and user.claims.open().count() >= MAX_OPEN_CLAIMS:
        raise ClaimRefused(REFUSED_CLAIM_LIMIT)
    else:
        return GameClaim.objects.create(
            game=game, user=user, expires_at=timezone.now() + CLAIM_DURATION
        )


def _managed_active(claim, user):
    if not manages(user, claim):
        raise ClaimRefused(REFUSED_NOT_ALLOWED)
    elif claim.released_at is not None or claim.expires_at <= timezone.now():
        raise ClaimRefused(REFUSED_NOT_ACTIVE)
    else:
        return claim


def renew(claim, user):
    """Another `CLAIM_DURATION` from now."""
    _managed_active(claim, user)
    claim.expires_at = timezone.now() + CLAIM_DURATION
    claim.save(update_fields=["expires_at"])


def release(claim, user):
    _managed_active(claim, user)
    claim.released_at = timezone.now()
    claim.save(update_fields=["released_at"])


def ask_to_collaborate(claim, user):
    if not may_claim(user):
        raise ClaimRefused(REFUSED_NOT_DEVELOPER)
    elif claim.user_id == user.pk:
        raise ClaimRefused(REFUSED_NOT_ALLOWED)
    elif claim.released_at is not None or claim.expires_at <= timezone.now():
        raise ClaimRefused(REFUSED_NOT_ACTIVE)
    else:
        try:
            with transaction.atomic():
                collaboration = ClaimCollaboration.objects.create(claim=claim, user=user)
                notify_collaboration_request(collaboration)
        except IntegrityError as error:
            # One pending or accepted collaboration per developer and claim.
            raise ClaimRefused(REFUSED_ALREADY_ASKED) from error
        else:
            return collaboration


@transaction.atomic
def accept(collaboration, user):
    """Records `user`'s acceptance as the claim's owner, as staff, or both; the collaboration
    counts once both accepted."""
    claim = collaboration.claim
    if collaboration.status != ClaimCollaboration.Status.PENDING:
        raise ClaimRefused(REFUSED_NOT_ACTIVE)
    elif not manages(user, claim):
        raise ClaimRefused(REFUSED_NOT_ALLOWED)
    else:
        now = timezone.now()
        if claim.user_id == user.pk:
            collaboration.owner_accepted_at = now
        else:
            pass  # Staff accepting someone else's claim.
        if user.is_staff:
            collaboration.staff_accepted_by = user
            collaboration.staff_accepted_at = now
        else:
            pass  # The owner, who is not staff.
        if collaboration.owner_accepted_at and collaboration.staff_accepted_at:
            collaboration.status = ClaimCollaboration.Status.ACCEPTED
            notify_collaboration_decided(collaboration)
        else:
            pass  # The other acceptance is still due.
        collaboration.save()


@transaction.atomic
def reject(collaboration, user):
    if collaboration.status != ClaimCollaboration.Status.PENDING:
        raise ClaimRefused(REFUSED_NOT_ACTIVE)
    elif not manages(user, collaboration.claim):
        raise ClaimRefused(REFUSED_NOT_ALLOWED)
    else:
        collaboration.status = ClaimCollaboration.Status.REJECTED
        collaboration.save(update_fields=["status"])
        notify_collaboration_decided(collaboration)
