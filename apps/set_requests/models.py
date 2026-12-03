from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.achievements.models import Achievement
from apps.games.models import Game

# Every player may hold this many pending requests, plus one per `POINTS_PER_EXTRA_SET_REQUEST`.
BASE_SET_REQUESTS = 1
POINTS_PER_EXTRA_SET_REQUEST = 2500


def without_official_set(games):
    """The games of `games` whose set has no official achievement yet."""
    return games.exclude(achievements__status=Achievement.STATUS_OFFICIAL)


def set_request_allowance(user):
    """How many pending requests `user` may hold. Softcore points already count every hardcore
    unlock, whose softcore twin is recorded with it."""
    return BASE_SET_REQUESTS + user.softcore_points // POINTS_PER_EXTRA_SET_REQUEST


class SetRequestQuerySet(models.QuerySet):
    def pending(self):
        """The requests for games still without an official set; the others no longer count."""
        return self.exclude(game__achievements__status=Achievement.STATUS_OFFICIAL)


class SetRequest(models.Model):
    """A player asking for a set to be made for a core game that has none."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="set_requests",
        verbose_name=_("user"),
    )
    game = models.ForeignKey(
        Game,
        on_delete=models.CASCADE,
        related_name="set_requests",
        limit_choices_to={"set_type__isnull": True},
        verbose_name=_("game"),
    )
    created_at = models.DateTimeField(
        default=timezone.now, editable=False, verbose_name=_("created at")
    )

    objects = SetRequestQuerySet.as_manager()

    class Meta:
        verbose_name = _("set request")
        verbose_name_plural = _("set requests")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "game"], name="set_request_once_per_game")
        ]

    def __str__(self):
        return f"{self.user} — {self.game}"
