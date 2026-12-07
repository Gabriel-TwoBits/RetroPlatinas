"""What the bell's menu and the notifications page show: each notification's message, rendered in
the reader's language from its kind and parameters."""

from django.utils.translation import gettext

from apps.achievements.models import Achievement
from apps.claims.models import ClaimCollaboration
from apps.developers.models import DeveloperApplication
from apps.notifications.models import Notification
from apps.tickets.models import Ticket

# The bell's menu lists the latest notifications; the page lists them all.
MENU_NOTIFICATIONS_SHOWN = 10
NOTIFICATIONS_PER_PAGE = 50
POLL_SECONDS = 60


def _status_template(notification, in_subset):
    params = notification.params
    if params["new_status"] == Achievement.STATUS_OFFICIAL and in_subset:
        return gettext("Your achievement “%(achievement)s” in the %(set)s subset is now official.")
    elif params["new_status"] == Achievement.STATUS_OFFICIAL:
        return gettext("Your achievement “%(achievement)s” is now official.")
    elif params["new_status"] == Achievement.STATUS_UNOFFICIAL and in_subset:
        return gettext(
            "Your achievement “%(achievement)s” in the %(set)s subset is back in testing."
        )
    elif params["new_status"] == Achievement.STATUS_UNOFFICIAL:
        return gettext("Your achievement “%(achievement)s” is back in testing.")
    else:
        raise ValueError(
            f"Notification {notification.pk} has unknown status {params['new_status']!r}"
        )


def _ticket_closed_template(notification, in_subset):
    params = notification.params
    if params["state"] == Ticket.State.RESOLVED and in_subset:
        return gettext("%(actor)s resolved your ticket on “%(achievement)s” in the %(set)s subset.")
    elif params["state"] == Ticket.State.RESOLVED:
        return gettext("%(actor)s resolved your ticket on “%(achievement)s”.")
    elif params["state"] == Ticket.State.CLOSED and in_subset:
        return gettext(
            "%(actor)s closed your ticket on “%(achievement)s” in the %(set)s subset without a fix."
        )
    elif params["state"] == Ticket.State.CLOSED:
        return gettext("%(actor)s closed your ticket on “%(achievement)s” without a fix.")
    else:
        raise ValueError(f"Notification {notification.pk} has unknown state {params['state']!r}")


def _application_template(notification):
    state = notification.params["state"]
    if state == DeveloperApplication.Status.APPROVED:
        return gettext("Your developer application was approved. You are now a developer.")
    elif state == DeveloperApplication.Status.REJECTED:
        return gettext("Your developer application was not approved.")
    else:
        raise ValueError(f"Notification {notification.pk} has unknown state {state!r}")


def _collaboration_template(notification):
    state = notification.params["state"]
    if state == ClaimCollaboration.Status.ACCEPTED:
        return gettext("You now collaborate on the claim of “%(game)s”.")
    elif state == ClaimCollaboration.Status.REJECTED:
        return gettext("Your request to collaborate on the claim of “%(game)s” was not accepted.")
    else:
        raise ValueError(f"Notification {notification.pk} has unknown state {state!r}")


def _template(notification):
    """The message's translated template; an achievement of a subset carries the subset's
    title under `set`."""
    in_subset = "set" in notification.params
    if notification.kind == Notification.KIND_COMMENT and in_subset:
        return gettext(
            "%(actor)s commented on your achievement “%(achievement)s” in the %(set)s subset."
        )
    elif notification.kind == Notification.KIND_COMMENT:
        return gettext("%(actor)s commented on your achievement “%(achievement)s”.")
    elif notification.kind == Notification.KIND_UNLOCK and in_subset:
        return gettext(
            "%(actor)s unlocked your achievement “%(achievement)s” in the %(set)s subset."
        )
    elif notification.kind == Notification.KIND_UNLOCK:
        return gettext("%(actor)s unlocked your achievement “%(achievement)s”.")
    elif notification.kind == Notification.KIND_STATUS:
        return _status_template(notification, in_subset)
    elif notification.kind == Notification.KIND_TICKET and in_subset:
        return gettext(
            "%(actor)s reported a problem with your achievement “%(achievement)s” in the "
            "%(set)s subset."
        )
    elif notification.kind == Notification.KIND_TICKET:
        return gettext("%(actor)s reported a problem with your achievement “%(achievement)s”.")
    elif notification.kind == Notification.KIND_TICKET_CLOSED:
        return _ticket_closed_template(notification, in_subset)
    elif notification.kind == Notification.KIND_APPLICATION:
        return _application_template(notification)
    elif notification.kind == Notification.KIND_NEW_APPLICATION:
        return gettext("%(actor)s applied to be a developer.")
    elif notification.kind == Notification.KIND_COLLAB_REQUEST:
        return gettext("%(actor)s asked to collaborate on the claim of “%(game)s”.")
    elif notification.kind == Notification.KIND_COLLAB_DECIDED:
        return _collaboration_template(notification)
    else:
        raise ValueError(f"Notification {notification.pk} has unknown kind {notification.kind!r}")


def message(notification):
    return _template(notification) % notification.params


def rows(notifications):
    return [
        {"notification": notification, "message": message(notification)}
        for notification in notifications
    ]


def menu_rows(user):
    """`user`'s latest notifications, newest first."""
    return rows(user.notifications.all()[:MENU_NOTIFICATIONS_SHOWN])
