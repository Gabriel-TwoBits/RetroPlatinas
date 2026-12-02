from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.achievements.models import Achievement

# A ticket describes one problem; these bound its text fields.
DESCRIPTION_MAX_CHARS = 2000
EMULATOR_MAX_CHARS = 64
CHOICE_MAX_CHARS = 32


class TicketQuerySet(models.QuerySet):
    def open_first(self):
        is_closed = models.Case(
            models.When(state=Ticket.State.OPEN, then=models.Value(False)),
            default=models.Value(True),
        )
        return self.order_by(is_closed, "-created_at", "-pk")


class Ticket(models.Model):
    """A player's report that an achievement is broken, which its author or staff resolve."""

    class Kind(models.TextChoices):
        DID_NOT_TRIGGER = "did_not_trigger", _("Did not trigger")
        WRONG_TIME = "wrong_time", _("Triggered at the wrong time")

    class State(models.TextChoices):
        OPEN = "open", _("Open")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed without a fix")

    achievement = models.ForeignKey(
        Achievement,
        on_delete=models.CASCADE,
        related_name="tickets",
        verbose_name=_("achievement"),
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tickets",
        verbose_name=_("reporter"),
    )
    kind = models.CharField(max_length=CHOICE_MAX_CHARS, choices=Kind, verbose_name=_("problem"))
    hardcore = models.BooleanField(default=False, verbose_name=_("hardcore"))
    emulator = models.CharField(max_length=EMULATOR_MAX_CHARS, verbose_name=_("emulator"))
    description = models.TextField(max_length=DESCRIPTION_MAX_CHARS, verbose_name=_("description"))
    state = models.CharField(
        max_length=CHOICE_MAX_CHARS,
        choices=State,
        default=State.OPEN,
        verbose_name=_("state"),
    )
    created_at = models.DateTimeField(
        default=timezone.now, editable=False, verbose_name=_("created at")
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("resolved by"),
    )
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name=_("resolved at"))

    objects = TicketQuerySet.as_manager()

    class Meta:
        verbose_name = _("ticket")
        verbose_name_plural = _("tickets")
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"#{self.pk} {self.achievement}"

    def get_absolute_url(self):
        return reverse("ticket_detail", args=[self.pk])
