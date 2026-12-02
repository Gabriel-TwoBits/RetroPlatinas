"""Account deletion: the person's data goes, what they built for others stays, unattributed."""

from django.db import transaction
from django.db.models import Q

from apps.accounts.models import Friendship
from apps.anticheat.models import SuspiciousActivity
from apps.leaderboards.models import LeaderboardEntry
from apps.notifications.models import Notification

# Sign-up refuses this prefix, so no player can hold a name a deletion will need.
DELETED_USERNAME_PREFIX = "deleted-user-"


def deleted_username(user_id):
    return f"{DELETED_USERNAME_PREFIX}{user_id}"


@transaction.atomic
def anonymize(user):
    """Deletes `user`'s play data, comments, follows and notifications and wipes the account,
    which stays inactive under a placeholder name so the achievements, code notes and
    leaderboards it authored keep an author."""
    old_username = user.username
    new_username = deleted_username(user.pk)
    user.unlocks.all().delete()
    LeaderboardEntry.objects.filter(user=user).delete()
    user.comments.all().delete()
    user.tickets.all().delete()
    user.played_games.all().delete()
    user.set_preferences.all().delete()
    user.set_requests.all().delete()
    user.developer_applications.all().delete()
    user.claims.all().delete()
    user.claim_collaborations.all().delete()
    user.notifications.all().delete()
    SuspiciousActivity.objects.filter(user=user).delete()
    Friendship.objects.filter(Q(user=user) | Q(friend=user)).delete()
    # Other players' notifications name the player who commented or unlocked.
    named = list(Notification.objects.filter(params__actor=old_username))
    for notification in named:
        notification.params["actor"] = new_username
    Notification.objects.bulk_update(named, ["params"])

    user.username = new_username
    user.email = ""
    user.first_name = ""
    user.last_name = ""
    user.bio = ""
    user.set_unusable_password()
    user.api_token = None
    user.api_token_expires_at = None
    user.softcore_points = 0
    user.hardcore_points = 0
    user.is_active = False
    user.is_staff = False
    user.is_superuser = False
    user.is_developer = False
    user.last_login = None
    user.save()
    user.groups.clear()
    user.user_permissions.clear()
