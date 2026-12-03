from datetime import timedelta
from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.achievements.models import Achievement
from apps.achievements.revisions import can_revert
from apps.claims.claiming import may_build
from apps.claims.models import CLAIM_DURATION, ClaimCollaboration, GameClaim
from apps.games.models import SET_TYPE_BONUS, Console, Game
from apps.notifications.display import message
from apps.notifications.models import Notification

User = get_user_model()
PASSWORD = "pw-secret-123"
PLAYSTATION_RA_ID = 12


def _user(username, is_developer=False, is_staff=False):
    return User.objects.create_user(
        username=username, password=PASSWORD, is_developer=is_developer, is_staff=is_staff
    )


@pytest.fixture
def dev(db):
    return _user("dev", is_developer=True)


@pytest.fixture
def other_dev(db):
    return _user("other-dev", is_developer=True)


@pytest.fixture
def staff(db):
    return _user("staff", is_staff=True)


@pytest.fixture
def console(db):
    return Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")


@pytest.fixture
def game(console):
    return Game.objects.create(title="Spyro the Dragon", console=console)


def _login(client, user):
    client.login(username=user.username, password=PASSWORD)


def _claim(client, user, game):
    _login(client, user)
    return client.post(f"/games/{game.pk}/claim/")


def _claimed(game, user, expires_in=CLAIM_DURATION):
    return GameClaim.objects.create(game=game, user=user, expires_at=timezone.now() + expires_in)


def test_a_developer_claims_a_game_for_three_months(client, dev, game):
    _claim(client, dev, game)

    claim = GameClaim.objects.get()
    assert claim.user == dev
    assert claim.expires_at - claim.created_at == pytest.approx(CLAIM_DURATION, abs=timedelta(1))


def test_a_player_who_is_not_a_developer_cannot_claim(client, game):
    _claim(client, _user("player"), game)

    assert not GameClaim.objects.exists()


def test_one_claim_per_game(client, dev, other_dev, game):
    _claimed(game, dev)

    _claim(client, other_dev, game)

    assert GameClaim.objects.get().user == dev


def test_a_developer_holds_one_claim_at_a_time(client, dev, console, game):
    _claimed(game, dev)
    second = Game.objects.create(title="Ape Escape", console=console)

    _claim(client, dev, second)

    assert not GameClaim.objects.filter(game=second).exists()


def test_staff_hold_any_number_of_claims(client, staff, console, game):
    _claimed(game, staff)
    second = Game.objects.create(title="Ape Escape", console=console)

    _claim(client, staff, second)

    assert GameClaim.objects.filter(game=second, user=staff).exists()


def test_a_lapsed_claim_frees_the_game_and_its_developer(client, dev, other_dev, console, game):
    _claimed(game, dev, expires_in=-timedelta(days=1))
    second = Game.objects.create(title="Ape Escape", console=console)

    _claim(client, other_dev, game)
    _claim(client, dev, second)

    assert GameClaim.objects.active().get(game=game).user == other_dev
    assert GameClaim.objects.active().filter(game=second, user=dev).exists()


def test_the_developer_renews_and_releases(client, dev, game):
    claim = _claimed(game, dev, expires_in=timedelta(days=1))
    _login(client, dev)

    client.post(f"/claims/{claim.pk}/renew/")
    claim.refresh_from_db()
    assert claim.expires_at > timezone.now() + CLAIM_DURATION - timedelta(days=1)

    client.post(f"/claims/{claim.pk}/release/")
    assert not GameClaim.objects.active().exists()


def test_another_developer_cannot_release_a_claim(client, dev, other_dev, game):
    claim = _claimed(game, dev)
    _login(client, other_dev)

    client.post(f"/claims/{claim.pk}/release/")

    assert GameClaim.objects.active().get() == claim


def test_a_claim_reserves_building_the_game_and_its_subsets(dev, other_dev, staff, console, game):
    _claimed(game, dev)
    subset = Game.objects.create(
        title="Spyro [Subset - Bonus]",
        console=console,
        parent_game=game,
        set_type=SET_TYPE_BONUS,
        set_title="Bonus",
    )

    assert may_build(dev, subset)
    assert may_build(staff, subset)
    assert not may_build(other_dev, game)
    assert not may_build(other_dev, subset)


def test_without_a_claim_developers_and_staff_build_and_players_do_not(game, dev, staff):
    assert may_build(dev, game)
    assert may_build(staff, game)
    assert not may_build(_user("player"), game)


def test_the_editor_refuses_a_new_achievement_on_a_claimed_game(client, dev, other_dev, game):
    _claimed(game, dev)
    _login(client, other_dev)

    response = client.get(f"/games/{game.pk}/achievements/new/")

    assert response.status_code == HTTPStatus.FORBIDDEN


def _achievement(game, author, status=Achievement.STATUS_UNOFFICIAL):
    return Achievement.objects.create(
        game=game,
        author=author,
        title="Gem",
        description="d",
        points=5,
        mem_addr="0xH0001=1",
        status=status,
    )


def test_an_author_cannot_make_official_on_a_game_claimed_by_another(client, dev, other_dev, game):
    achievement = _achievement(game, other_dev)
    _claimed(game, dev)
    _login(client, other_dev)

    response = client.post(
        f"/games/{game.pk}/achievements/{achievement.pk}/edit/",
        {
            "title": "Gem",
            "description": "d",
            "points": 5,
            "type": "",
            "mem_addr": "0xH0001=1",
            "status": Achievement.STATUS_OFFICIAL,
        },
    )

    assert response.context["form"].has_error("status", "claimed")
    achievement.refresh_from_db()
    assert achievement.status == Achievement.STATUS_UNOFFICIAL


def test_reverting_to_official_needs_the_claim(dev, other_dev, game):
    achievement = _achievement(game, other_dev, status=Achievement.STATUS_OFFICIAL)
    achievement.status = Achievement.STATUS_UNOFFICIAL
    achievement.save(editor=other_dev)
    official_revision = achievement.revisions.order_by("pk").first()
    _claimed(game, dev)

    assert not can_revert(other_dev, achievement, official_revision)


def test_a_collaboration_needs_the_developer_and_staff(client, dev, other_dev, staff, game):
    claim = _claimed(game, dev)
    _login(client, other_dev)
    client.post(f"/claims/{claim.pk}/collaborate/")
    collaboration = ClaimCollaboration.objects.get()
    assert set(
        Notification.objects.filter(kind=Notification.KIND_COLLAB_REQUEST).values_list(
            "user__username", flat=True
        )
    ) == {"dev", "staff"}

    _login(client, dev)
    client.post(f"/collaborations/{collaboration.pk}/accept/")
    collaboration.refresh_from_db()
    assert collaboration.status == ClaimCollaboration.Status.PENDING
    assert not may_build(other_dev, game)

    _login(client, staff)
    client.post(f"/collaborations/{collaboration.pk}/accept/")
    collaboration.refresh_from_db()
    assert collaboration.status == ClaimCollaboration.Status.ACCEPTED
    assert may_build(other_dev, game)
    decided = Notification.objects.get(user=other_dev)
    assert decided.params["state"] == ClaimCollaboration.Status.ACCEPTED


def test_a_rejected_collaborator_is_told_and_may_ask_again(client, dev, other_dev, game):
    claim = _claimed(game, dev)
    collaboration = ClaimCollaboration.objects.create(claim=claim, user=other_dev)
    _login(client, dev)

    client.post(f"/collaborations/{collaboration.pk}/reject/")

    collaboration.refresh_from_db()
    assert collaboration.status == ClaimCollaboration.Status.REJECTED
    assert Notification.objects.get(user=other_dev).params["state"] == "rejected"
    _login(client, other_dev)
    client.post(f"/claims/{claim.pk}/collaborate/")
    assert claim.collaborations.filter(status=ClaimCollaboration.Status.PENDING).exists()


def test_only_the_developer_or_staff_accept(client, dev, other_dev, game):
    claim = _claimed(game, dev)
    collaboration = ClaimCollaboration.objects.create(claim=claim, user=other_dev)
    _login(client, other_dev)

    client.post(f"/collaborations/{collaboration.pk}/accept/")

    collaboration.refresh_from_db()
    assert collaboration.owner_accepted_at is None


def test_the_game_page_shows_the_claim(client, dev, game):
    _claimed(game, dev)

    page = client.get(game.get_absolute_url()).content.decode()

    assert 'id="claim"' in page
    assert "/users/dev/" in page


@pytest.mark.parametrize(
    "state", [ClaimCollaboration.Status.ACCEPTED, ClaimCollaboration.Status.REJECTED]
)
def test_every_collaboration_decision_has_a_message(dev, state):
    notification = Notification(
        user=dev, kind=Notification.KIND_COLLAB_DECIDED, params={"state": state, "game": "Spyro"}
    )

    assert "Spyro" in message(notification)
