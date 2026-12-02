from datetime import timedelta

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.games.models import Game

# A claim lapses this long after it was made or last renewed: three months.
CLAIM_DURATION = timedelta(days=90)
# Claims a developer may own at once; staff are not limited.
MAX_OPEN_CLAIMS = 1
STATUS_MAX_CHARS = 16


class GameClaimQuerySet(models.QuerySet):
    def open(self):
        """Neither released nor checked as lapsed; `active` also drops the lapsed ones."""
        return self.filter(released_at__isnull=True)

    def active(self):
        return self.open().filter(expires_at__gt=timezone.now())


class GameClaim(models.Model):
    """A developer's announcement that they are building a core game's sets. While it is active,
    only they, their accepted collaborators and staff create or make official the game's
    achievements."""

    game = models.ForeignKey(
        Game,
        on_delete=models.CASCADE,
        related_name="claims",
        limit_choices_to={"set_type__isnull": True},
        verbose_name=_("game"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="claims",
        verbose_name=_("developer"),
    )
    created_at = models.DateTimeField(
        default=timezone.now, editable=False, verbose_name=_("created at")
    )
    expires_at = models.DateTimeField(verbose_name=_("expires at"))
    released_at = models.DateTimeField(null=True, blank=True, verbose_name=_("released at"))

    objects = GameClaimQuerySet.as_manager()

    class Meta:
        verbose_name = _("game claim")
        verbose_name_plural = _("game claims")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["game"],
                condition=models.Q(released_at__isnull=True),
                name="claim_one_open_per_game",
            )
        ]

    def __str__(self):
        return f"{self.game} — {self.user}"

    def get_absolute_url(self):
        return f"{reverse('game_detail', args=[self.game_id])}#claim"


class ClaimCollaboration(models.Model):
    """Another developer joining a claim; it counts once both the claim's owner and staff
    accepted it."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        ACCEPTED = "accepted", _("Accepted")
        REJECTED = "rejected", _("Rejected")

    claim = models.ForeignKey(
        GameClaim,
        on_delete=models.CASCADE,
        related_name="collaborations",
        verbose_name=_("claim"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="claim_collaborations",
        verbose_name=_("developer"),
    )
    status = models.CharField(
        max_length=STATUS_MAX_CHARS,
        choices=Status,
        default=Status.PENDING,
        verbose_name=_("status"),
    )
    created_at = models.DateTimeField(
        default=timezone.now, editable=False, verbose_name=_("created at")
    )
    owner_accepted_at = models.DateTimeField(
        null=True, blank=True, verbose_name=_("accepted by the owner at")
    )
    staff_accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("accepted by staff member"),
    )
    staff_accepted_at = models.DateTimeField(
        null=True, blank=True, verbose_name=_("accepted by staff at")
    )

    class Meta:
        verbose_name = _("claim collaboration")
        verbose_name_plural = _("claim collaborations")
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["claim", "user"],
                condition=~models.Q(status="rejected"),
                name="claim_collaboration_once",
            )
        ]

    def __str__(self):
        return f"{self.claim} + {self.user}"
