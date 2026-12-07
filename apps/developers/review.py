from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.logs import security_event
from apps.developers.models import DeveloperApplication
from apps.notifications.emit import notify_application_reviewed, notify_new_application


def latest_application(user):
    return user.developer_applications.first()


def apply(user, message):
    """Files `user`'s application unless one is already pending; returns whether it did."""
    try:
        with transaction.atomic():
            application = DeveloperApplication.objects.create(user=user, message=message)
            notify_new_application(application)
    except IntegrityError:
        # The constraint allows one pending application per user: a double submit.
        return False
    else:
        return True


@transaction.atomic
def review(applications, status, reviewer):
    """Approves or rejects the pending ones of `applications`, granting the developer role on
    approval, and tells each applicant; returns how many it reviewed."""
    pending = list(
        applications.filter(status=DeveloperApplication.Status.PENDING)
        .select_related("user")
        # Only the applications: the admin's queryset joins the nullable `reviewed_by`.
        .select_for_update(of=("self",))
    )
    now = timezone.now()
    for application in pending:
        application.status = status
        application.reviewed_by = reviewer
        application.reviewed_at = now
    DeveloperApplication.objects.bulk_update(pending, ["status", "reviewed_by", "reviewed_at"])
    if status == DeveloperApplication.Status.APPROVED:
        get_user_model().objects.filter(
            pk__in=[application.user_id for application in pending]
        ).update(is_developer=True)
        for application in pending:
            security_event(
                "developer_role_granted",
                user=application.user.get_username(),
                by=reviewer.get_username(),
            )
    else:
        pass  # A rejection takes no role away: staff revoke one on the user.
    notify_application_reviewed(pending)
    return len(pending)
