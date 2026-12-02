from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model

from apps.developers.models import DeveloperApplication
from apps.developers.review import apply, review
from apps.notifications.display import message
from apps.notifications.models import Notification

User = get_user_model()
PASSWORD = "pw-secret-123"
APPLY_URL = "/developers/apply/"
ADMIN_URL = "/admin/developers/developerapplication/"


@pytest.fixture
def player(db):
    return User.objects.create_user(username="player", password=PASSWORD)


@pytest.fixture
def staff(db):
    return User.objects.create_user(
        username="staff", password=PASSWORD, is_staff=True, is_superuser=True
    )


def _send(client, text="I mapped Spyro's gem counters."):
    client.login(username="player", password=PASSWORD)
    return client.post(APPLY_URL, {"message": text})


def test_a_player_applies_and_staff_hear_of_it(client, player, staff):
    response = _send(client)

    assert response.url == APPLY_URL
    application = DeveloperApplication.objects.get()
    assert (application.user, application.status) == (player, DeveloperApplication.Status.PENDING)
    notification = Notification.objects.get(user=staff)
    assert notification.kind == Notification.KIND_NEW_APPLICATION
    assert str(application.pk) in notification.target_url


def test_one_application_awaits_review_at_a_time(client, player):
    _send(client)
    _send(client)

    assert DeveloperApplication.objects.count() == 1
    assert not apply(player, "again")


def test_approving_grants_the_role_and_tells_the_applicant(player, staff):
    apply(player, "hi")

    reviewed = review(
        DeveloperApplication.objects.all(), DeveloperApplication.Status.APPROVED, staff
    )

    player.refresh_from_db()
    assert (reviewed, player.is_developer) == (1, True)
    notification = Notification.objects.get(user=player)
    assert notification.params["state"] == DeveloperApplication.Status.APPROVED


def test_a_rejected_player_may_apply_again(client, player, staff):
    apply(player, "hi")
    review(DeveloperApplication.objects.all(), DeveloperApplication.Status.REJECTED, staff)

    _send(client)

    player.refresh_from_db()
    assert not player.is_developer
    assert DeveloperApplication.objects.filter(status="pending").count() == 1


def test_reviewing_skips_what_was_already_reviewed(player, staff):
    apply(player, "hi")
    applications = DeveloperApplication.objects.all()
    review(applications, DeveloperApplication.Status.REJECTED, staff)

    reviewed = review(applications, DeveloperApplication.Status.APPROVED, staff)

    player.refresh_from_db()
    assert (reviewed, player.is_developer) == (0, False)


def test_a_developer_sees_no_form(client, player):
    player.is_developer = True
    player.save(update_fields=["is_developer"])

    _send(client)

    assert not DeveloperApplication.objects.exists()


def test_the_admin_actions_review(client, player, staff):
    apply(player, "hi")
    application = DeveloperApplication.objects.get()
    client.login(username="staff", password=PASSWORD)

    response = client.post(ADMIN_URL, {"action": "approve", "_selected_action": [application.pk]})

    assert response.status_code == HTTPStatus.FOUND
    player.refresh_from_db()
    assert player.is_developer


@pytest.mark.parametrize(
    "state", [DeveloperApplication.Status.APPROVED, DeveloperApplication.Status.REJECTED]
)
def test_every_review_has_a_message(player, state):
    notification = Notification(
        user=player, kind=Notification.KIND_APPLICATION, params={"state": state}
    )

    assert message(notification)


def test_the_page_asks_visitors_to_log_in(client, db):
    response = client.get(APPLY_URL)

    assert response.status_code == HTTPStatus.FOUND
    assert "/login/" in response.url
