from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.accounts.deletion import deleted_username
from apps.accounts.models import Friendship
from apps.achievements.models import Achievement, UserUnlock
from apps.claims.models import CLAIM_DURATION, GameClaim
from apps.comments.models import Comment
from apps.developers.models import DeveloperApplication
from apps.games.models import Console, Game, PlayerGame
from apps.leaderboards.models import Leaderboard, LeaderboardEntry
from apps.notifications.emit import notify_unlock
from apps.notifications.models import Notification
from apps.set_requests.models import SetRequest
from apps.tickets.models import Ticket

User = get_user_model()
PASSWORD = "pw-secret-123"
PLAYSTATION_RA_ID = 12
LEADERBOARD_SCORE = 1234


@pytest.fixture
def world(db):
    """alice played, commented, followed, and unlocked and reported bob's achievement; bob
    follows alice."""
    alice = User.objects.create_user(
        username="alice", email="alice@example.com", password=PASSWORD, bio="hi"
    )
    bob = User.objects.create_user(username="bob", password=PASSWORD)
    console = Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")
    game = Game.objects.create(title="Crash Bandicoot", console=console)
    bobs = Achievement.objects.create(
        game=game, author=bob, title="Bob's", description="d", points=5, mem_addr="0xH1=1"
    )
    alices = Achievement.objects.create(
        game=game, author=alice, title="Alice's", description="d", points=5, mem_addr="0xH1=1"
    )
    UserUnlock.objects.create(user=alice, achievement=bobs, hardcore=False)
    notify_unlock(bobs, alice)
    board = Leaderboard.objects.create(game=game, title="Fast", mem_addr="0xH1=1", author=alice)
    LeaderboardEntry.objects.create(leaderboard=board, user=alice, score=LEADERBOARD_SCORE)
    Comment.objects.create(author=alice, game=game, content="Nice")
    Ticket.objects.create(
        achievement=bobs, reporter=alice, kind=Ticket.Kind.WRONG_TIME, emulator="e", description="d"
    )
    PlayerGame.objects.create(user=alice, game=game)
    SetRequest.objects.create(user=alice, game=game)
    DeveloperApplication.objects.create(user=alice, message="hi")
    GameClaim.objects.create(game=game, user=alice, expires_at=timezone.now() + CLAIM_DURATION)
    Friendship.objects.create(user=alice, friend=bob)
    Friendship.objects.create(user=bob, friend=alice)
    return alice, bob, alices, board


def delete(client, password=PASSWORD):
    client.login(username="alice", password=PASSWORD)
    return client.post("/users/alice/delete/", {"password": password})


def test_deleting_wipes_the_account_and_logs_out(client, world):
    alice = world[0]

    response = delete(client)

    assert response.url == "/"
    assert "_auth_user_id" not in client.session
    alice.refresh_from_db()
    assert alice.username == deleted_username(alice.pk)
    assert (alice.email, alice.bio, alice.is_active) == ("", "", False)
    assert not alice.has_usable_password()


def test_deleting_removes_play_data_comments_tickets_and_follows(client, world):
    alice = world[0]

    delete(client)

    assert not UserUnlock.objects.filter(user=alice).exists()
    assert not LeaderboardEntry.objects.filter(user=alice).exists()
    assert not Comment.objects.filter(author=alice).exists()
    assert not Ticket.objects.filter(reporter=alice).exists()
    assert not SetRequest.objects.filter(user=alice).exists()
    assert not DeveloperApplication.objects.filter(user=alice).exists()
    assert not GameClaim.objects.filter(user=alice).exists()
    assert not PlayerGame.objects.filter(user=alice).exists()
    assert not Friendship.objects.exists()


def test_what_the_player_made_stays_under_the_placeholder_name(client, world):
    alice, _bob, alices, board = world

    delete(client)

    alices.refresh_from_db()
    board.refresh_from_db()
    assert alices.author.username == deleted_username(alice.pk)
    assert board.author_id == alice.pk


def test_other_players_notifications_no_longer_name_the_player(client, world):
    alice, bob = world[0], world[1]

    delete(client)

    notification = Notification.objects.get(user=bob)
    assert notification.params["actor"] == deleted_username(alice.pk)


def test_a_wrong_password_deletes_nothing(client, world):
    response = delete(client, password="wrong")

    assert response.status_code == HTTPStatus.OK
    assert User.objects.filter(username="alice", is_active=True).exists()


def test_only_the_owner_deletes_an_account(client, world):
    client.login(username="bob", password=PASSWORD)

    response = client.post("/users/alice/delete/", {"password": PASSWORD})

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert User.objects.filter(username="alice").exists()


def test_the_deleted_name_cannot_be_taken_at_sign_up(client, db):
    response = client.post(
        "/register/",
        {
            "username": "Deleted-User-1",
            "email": "x@example.com",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
            "accept_terms": "on",
        },
    )

    assert response.context["form"].has_error("username")
    assert not User.objects.filter(email="x@example.com").exists()


def test_sign_up_requires_accepting_the_terms(client, db):
    response = client.post(
        "/register/",
        {
            "username": "carol",
            "email": "carol@example.com",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
        },
    )

    assert response.context["form"].has_error("accept_terms", "required")
