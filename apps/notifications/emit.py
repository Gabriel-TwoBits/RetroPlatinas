"""Creates the notifications an achievement's author, a ticket's reporter, a developer applicant,
a claim's developer and collaborators, and staff receive. Nobody is notified of what they did
themselves, and an inactive account, which cannot log in to read them, is notified of nothing.

Imports nothing from the achievements app, which calls into it while recording revisions.
"""

from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.urls import reverse

from apps.core.translations import localized
from apps.notifications.models import Notification

COMMENTS_FRAGMENT = "#comments"


@dataclass(frozen=True)
class StatusChange:
    achievement_id: int
    game_id: int
    author_id: int
    author_is_active: bool
    title: str
    old_status: str
    new_status: str
    # The subset's title, empty for an achievement of a core set.
    set_title: str


def _achievement_url(game_id, achievement_id):
    return reverse("achievement_detail", args=[game_id, achievement_id])


def _achievement_params(title, set_title):
    """The achievement's title and, for a subset's, the subset's title under `set`."""
    if set_title:
        return {"achievement": title, "set": set_title}
    else:
        return {"achievement": title}


def subset_title(set_type, set_title):
    """The title a notification names a set by: a subset's, none for a core set, which may keep
    a `set_title` from when it was a subset."""
    if set_type is None:
        return ""
    else:
        return set_title


def _set_title(game):
    return subset_title(game.set_type, game.set_title)


def notify_comment(comment):
    """Tells the achievement's author about `comment`; a comment on a game notifies nobody."""
    achievement = comment.achievement
    if achievement is None:
        # Games have no author to notify.
        return None
    elif achievement.author_id == comment.author_id:
        return None
    elif not achievement.author.is_active:
        return None
    else:
        return Notification.objects.create(
            user_id=achievement.author_id,
            kind=Notification.KIND_COMMENT,
            params={
                "actor": comment.author.username,
                **_achievement_params(
                    localized(achievement, "title", achievement.author.language),
                    _set_title(achievement.game),
                ),
            },
            target_url=_achievement_url(achievement.game_id, achievement.pk) + COMMENTS_FRAGMENT,
        )


def notify_unlock(achievement, player):
    """Tells the achievement's author that `player` unlocked it. One insert from values the award
    already holds (its query joins the author and the game), so the award path makes no extra
    read."""
    if achievement.author_id == player.pk:
        return None
    elif not achievement.author.is_active:
        return None
    else:
        return Notification.objects.create(
            user_id=achievement.author_id,
            kind=Notification.KIND_UNLOCK,
            params={
                "actor": player.username,
                **_achievement_params(
                    localized(achievement, "title", achievement.author.language),
                    _set_title(achievement.game),
                ),
            },
            target_url=_achievement_url(achievement.game_id, achievement.pk),
        )


def notify_status_changes(changes, editor):
    """Tells each author that `editor` (`None` when unknown) changed their achievement's status."""
    Notification.objects.bulk_create(
        [
            Notification(
                user_id=change.author_id,
                kind=Notification.KIND_STATUS,
                params={
                    **_achievement_params(change.title, change.set_title),
                    "old_status": change.old_status,
                    "new_status": change.new_status,
                },
                target_url=_achievement_url(change.game_id, change.achievement_id),
            )
            for change in changes
            if change.author_is_active and (editor is None or editor.pk != change.author_id)
        ]
    )


def notify_ticket(ticket):
    """Tells the achievement's author that `ticket` was opened on it."""
    achievement = ticket.achievement
    if achievement.author_id == ticket.reporter_id:
        return None
    elif not achievement.author.is_active:
        return None
    else:
        return Notification.objects.create(
            user_id=achievement.author_id,
            kind=Notification.KIND_TICKET,
            params={
                "actor": ticket.reporter.username,
                **_achievement_params(
                    localized(achievement, "title", achievement.author.language),
                    _set_title(achievement.game),
                ),
            },
            target_url=reverse("ticket_detail", args=[ticket.pk]),
        )


def notify_ticket_closed(ticket, resolver):
    """Tells `ticket`'s reporter that `resolver` resolved it or closed it without a fix."""
    achievement = ticket.achievement
    if ticket.reporter_id == resolver.pk:
        return None
    elif not ticket.reporter.is_active:
        return None
    else:
        return Notification.objects.create(
            user_id=ticket.reporter_id,
            kind=Notification.KIND_TICKET_CLOSED,
            params={
                "actor": resolver.username,
                "state": ticket.state,
                **_achievement_params(
                    localized(achievement, "title", ticket.reporter.language),
                    _set_title(achievement.game),
                ),
            },
            target_url=reverse("ticket_detail", args=[ticket.pk]),
        )


def notify_new_application(application):
    """Tells every active staff member but the applicant that `application` awaits review."""
    staff = (
        get_user_model()
        .objects.filter(is_staff=True, is_active=True)
        .exclude(pk=application.user_id)
    )
    Notification.objects.bulk_create(
        [
            Notification(
                user=member,
                kind=Notification.KIND_NEW_APPLICATION,
                params={"actor": application.user.username},
                target_url=reverse(
                    "admin:developers_developerapplication_change", args=[application.pk]
                ),
            )
            for member in staff
        ]
    )


def notify_application_reviewed(applications):
    """Tells each applicant whether staff approved or rejected their application."""
    Notification.objects.bulk_create(
        [
            Notification(
                user_id=application.user_id,
                kind=Notification.KIND_APPLICATION,
                params={"state": application.status},
                target_url=reverse("developer_apply"),
            )
            for application in applications
            if application.user.is_active
        ]
    )


def notify_collaboration_request(collaboration):
    """Tells the claim's owner and every active staff member that `collaboration` awaits their
    acceptance; the requester is not told of their own request."""
    claim = collaboration.claim
    reviewers = (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(pk=claim.user_id) | Q(is_staff=True))
    )
    Notification.objects.bulk_create(
        [
            Notification(
                user=reviewer,
                kind=Notification.KIND_COLLAB_REQUEST,
                params={"actor": collaboration.user.username, "game": claim.game.title},
                target_url=claim.get_absolute_url(),
            )
            for reviewer in reviewers.exclude(pk=collaboration.user_id)
        ]
    )


def notify_collaboration_decided(collaboration):
    """Tells the requester that `collaboration` was accepted by both, or rejected."""
    if not collaboration.user.is_active:
        return None
    else:
        claim = collaboration.claim
        return Notification.objects.create(
            user_id=collaboration.user_id,
            kind=Notification.KIND_COLLAB_DECIDED,
            params={"state": collaboration.status, "game": claim.game.title},
            target_url=claim.get_absolute_url(),
        )
