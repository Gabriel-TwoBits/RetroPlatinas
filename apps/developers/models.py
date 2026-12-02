from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

MESSAGE_MAX_CHARS = 2000
STATUS_MAX_CHARS = 16


class DeveloperApplication(models.Model):
    """A player asking staff for the developer role, which lets them claim games."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="developer_applications",
        verbose_name=_("user"),
    )
    message = models.TextField(max_length=MESSAGE_MAX_CHARS, verbose_name=_("message"))
    status = models.CharField(
        max_length=STATUS_MAX_CHARS,
        choices=Status,
        default=Status.PENDING,
        verbose_name=_("status"),
    )
    created_at = models.DateTimeField(
        default=timezone.now, editable=False, verbose_name=_("created at")
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reviewed by"),
    )
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name=_("reviewed at"))

    class Meta:
        verbose_name = _("developer application")
        verbose_name_plural = _("developer applications")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="pending"),
                name="developer_application_one_pending",
            )
        ]

    def __str__(self):
        return f"{self.user} — {self.get_status_display()}"
