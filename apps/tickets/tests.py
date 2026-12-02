from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model

from apps.achievements.models import Achievement
from apps.games.models import SET_TYPE_BONUS, Console, Game, PlayerGame
from apps.notifications.display import message
from apps.notifications.models import Notification
from apps.tickets.models import Ticket

User = get_user_model()
PASSWORD = "pw-secret-123"
PLAYSTATION_RA_ID = 12
REPORT = {
    "kind": Ticket.Kind.DID_NOT_TRIGGER,
    "hardcore": "on",
    "emulator": "DuckStation",
    "description": "Took the gem, nothing popped.",
}


def _user(username, is_staff=False):
    return User.objects.create_user(username=username, password=PASSWORD, is_staff=is_staff)


@pytest.fixture
def author(db):
    return _user("author")


@pytest.fixture
def player(db):
    return _user("player")


@pytest.fixture
def game(db):
    console = Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")
    return Game.objects.create(title="Crash Bandicoot", console=console)


@pytest.fixture
def achievement(game, author):
    return Achievement.objects.create(
        game=game, author=author, title="Beach", description="d", points=5, mem_addr="0xH1=1"
    )


@pytest.fixture
def played(player, game):
    return PlayerGame.objects.create(user=player, game=game)


def _new_url(achievement):
    return f"/games/{achievement.game_id}/achievements/{achievement.pk}/tickets/new/"


def _report(client, achievement, user):
    client.login(username=user.username, password=PASSWORD)
    return client.post(_new_url(achievement), REPORT)


def _ticket(achievement, reporter, state=Ticket.State.OPEN):
    return Ticket.objects.create(
        achievement=achievement,
        reporter=reporter,
        kind=Ticket.Kind.WRONG_TIME,
        emulator="DuckStation",
        description="d",
        state=state,
    )


def test_a_player_of_the_game_opens_a_ticket(client, player, achievement, played):
    response = _report(client, achievement, player)

    ticket = Ticket.objects.get()
    assert response.url == ticket.get_absolute_url()
    assert (ticket.reporter, ticket.hardcore, ticket.state) == (player, True, Ticket.State.OPEN)


def test_opening_a_ticket_notifies_the_achievement_author(
    client, author, player, achievement, played
):
    _report(client, achievement, player)

    notification = Notification.objects.get(user=author)
    assert notification.kind == Notification.KIND_TICKET
    assert notification.target_url == Ticket.objects.get().get_absolute_url()


def test_who_never_played_the_game_cannot_open_a_ticket(client, player, achievement):
    response = _report(client, achievement, player)

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert not Ticket.objects.exists()


def test_a_subset_ticket_needs_a_session_of_the_core_game(client, player, game, author, played):
    subset = Game.objects.create(
        title="Crash Bandicoot [Subset - Gems]",
        console=game.console,
        parent_game=game,
        set_type=SET_TYPE_BONUS,
        set_title="Gems",
    )
    gem = Achievement.objects.create(
        game=subset, author=author, title="Gem", description="d", points=5, mem_addr="0xH1=1"
    )

    _report(client, gem, player)

    assert Ticket.objects.filter(achievement=gem).exists()


def test_tickets_are_public(client, player, achievement):
    ticket = _ticket(achievement, player)

    detail = client.get(ticket.get_absolute_url())
    page = client.get(f"/games/{achievement.game_id}/achievements/{achievement.pk}/")

    assert detail.status_code == HTTPStatus.OK
    assert ticket.get_absolute_url() in page.content.decode()


def test_the_author_resolves_a_ticket_and_the_reporter_hears(client, author, player, achievement):
    ticket = _ticket(achievement, player)
    client.login(username="author", password=PASSWORD)

    client.post(f"/tickets/{ticket.pk}/state/", {"state": Ticket.State.RESOLVED})

    ticket.refresh_from_db()
    assert (ticket.state, ticket.resolved_by) == (Ticket.State.RESOLVED, author)
    notification = Notification.objects.get(user=player)
    assert notification.kind == Notification.KIND_TICKET_CLOSED
    assert notification.params["state"] == Ticket.State.RESOLVED


def test_staff_close_a_ticket_and_reopening_clears_who_closed_it(client, player, achievement):
    _user("staff", is_staff=True)
    ticket = _ticket(achievement, player)
    client.login(username="staff", password=PASSWORD)

    client.post(f"/tickets/{ticket.pk}/state/", {"state": Ticket.State.CLOSED})
    client.post(f"/tickets/{ticket.pk}/state/", {"state": Ticket.State.OPEN})

    ticket.refresh_from_db()
    assert (ticket.state, ticket.resolved_by, ticket.resolved_at) == (Ticket.State.OPEN, None, None)


def test_only_the_author_or_staff_change_a_ticket(client, player, achievement):
    ticket = _ticket(achievement, player)
    client.login(username="player", password=PASSWORD)

    response = client.post(f"/tickets/{ticket.pk}/state/", {"state": Ticket.State.RESOLVED})

    assert response.status_code == HTTPStatus.FORBIDDEN
    ticket.refresh_from_db()
    assert ticket.state == Ticket.State.OPEN


def test_an_unknown_state_is_refused(client, player, achievement):
    ticket = _ticket(achievement, player)
    client.login(username="author", password=PASSWORD)

    response = client.post(f"/tickets/{ticket.pk}/state/", {"state": "deleted"})

    assert response.status_code == HTTPStatus.BAD_REQUEST


def test_open_tickets_come_first(player, achievement):
    resolved = _ticket(achievement, player, state=Ticket.State.RESOLVED)
    opened = _ticket(achievement, player)
    closed = _ticket(achievement, player, state=Ticket.State.CLOSED)

    assert list(Ticket.objects.open_first()) == [opened, closed, resolved]


@pytest.mark.parametrize("state", [Ticket.State.RESOLVED, Ticket.State.CLOSED])
def test_every_closing_state_has_a_message(player, achievement, state):
    notification = Notification(
        user=player,
        kind=Notification.KIND_TICKET_CLOSED,
        params={"actor": "author", "achievement": "Beach", "state": state},
    )

    assert "Beach" in message(notification)
