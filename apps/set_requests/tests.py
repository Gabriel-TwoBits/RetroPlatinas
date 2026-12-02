from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model

from apps.achievements.models import Achievement
from apps.games.models import SET_TYPE_BONUS, Console, Game
from apps.set_requests.models import (
    BASE_SET_REQUESTS,
    POINTS_PER_EXTRA_SET_REQUEST,
    SetRequest,
    set_request_allowance,
)
from apps.set_requests.requesting import most_requested

User = get_user_model()
PASSWORD = "pw-secret-123"
PLAYSTATION_RA_ID = 12


@pytest.fixture
def player(db):
    return User.objects.create_user(username="player", password=PASSWORD)


@pytest.fixture
def playstation(db):
    return Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")


def _game(console, title):
    return Game.objects.create(title=title, console=console)


def _make_official(game):
    author = User.objects.create_user(username=f"author-{game.pk}", password=PASSWORD)
    Achievement.objects.create(
        game=game,
        author=author,
        title="First",
        description="d",
        points=5,
        mem_addr="0xH1=1",
        status=Achievement.STATUS_OFFICIAL,
    )


def _request(client, game):
    return client.post(f"/games/{game.pk}/request-set/")


@pytest.fixture
def logged_in(client, player):
    client.login(username="player", password=PASSWORD)
    return client


def test_a_player_requests_a_set_and_withdraws_it(logged_in, player, playstation):
    game = _game(playstation, "Spyro the Dragon")

    _request(logged_in, game)
    assert SetRequest.objects.filter(user=player, game=game).exists()

    logged_in.post(f"/games/{game.pk}/withdraw-set-request/")
    assert not SetRequest.objects.exists()


def test_requesting_twice_keeps_one_request(logged_in, playstation):
    game = _game(playstation, "Spyro the Dragon")

    _request(logged_in, game)
    _request(logged_in, game)

    assert SetRequest.objects.count() == 1


def test_a_game_with_an_official_set_takes_no_request(logged_in, playstation):
    game = _game(playstation, "Crash Bandicoot")
    _make_official(game)

    response = _request(logged_in, game)

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert not SetRequest.objects.exists()


def test_a_subset_takes_no_request(logged_in, playstation):
    core = _game(playstation, "Crash Bandicoot")
    subset = Game.objects.create(
        title="Crash Bandicoot [Subset - Bonus]",
        console=playstation,
        parent_game=core,
        set_type=SET_TYPE_BONUS,
        set_title="Bonus",
    )

    response = _request(logged_in, subset)

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_the_allowance_grows_with_points(player):
    assert set_request_allowance(player) == BASE_SET_REQUESTS

    player.softcore_points = POINTS_PER_EXTRA_SET_REQUEST
    assert set_request_allowance(player) == BASE_SET_REQUESTS + 1


def test_a_player_cannot_hold_more_requests_than_the_allowance(logged_in, player, playstation):
    games = [_game(playstation, f"Game {index}") for index in range(BASE_SET_REQUESTS + 1)]

    responses = [_request(logged_in, game) for game in games]

    assert player.set_requests.count() == BASE_SET_REQUESTS
    assert responses[-1].status_code == HTTPStatus.BAD_REQUEST


def test_a_request_stops_counting_once_the_game_gets_a_set(logged_in, player, playstation):
    games = [_game(playstation, f"Game {index}") for index in range(BASE_SET_REQUESTS + 1)]
    for game in games[:BASE_SET_REQUESTS]:
        _request(logged_in, game)

    _make_official(games[0])
    _request(logged_in, games[-1])

    assert player.set_requests.pending().count() == BASE_SET_REQUESTS


def test_the_game_page_shows_the_request_control_only_without_a_set(client, playstation):
    without = _game(playstation, "Spyro the Dragon")
    with_set = _game(playstation, "Crash Bandicoot")
    _make_official(with_set)

    assert 'id="set-request"' in client.get(without.get_absolute_url()).content.decode()
    assert 'id="set-request"' not in client.get(with_set.get_absolute_url()).content.decode()


def test_most_requested_lists_games_without_a_set_by_request_count(playstation):
    spyro = _game(playstation, "Spyro the Dragon")
    ape = _game(playstation, "Ape Escape")
    crash = _game(playstation, "Crash Bandicoot")
    _make_official(crash)
    for username in ["a", "b"]:
        user = User.objects.create_user(username=username, password=PASSWORD)
        SetRequest.objects.create(user=user, game=spyro)
        SetRequest.objects.create(user=user, game=crash)
    SetRequest.objects.create(user=User.objects.get(username="a"), game=ape)

    assert [(game, game.request_count) for game in most_requested()] == [(spyro, 2), (ape, 1)]


def test_the_most_requested_page_renders(client, db):
    assert client.get("/games/requested/").status_code == HTTPStatus.OK


def test_an_anonymous_request_goes_to_log_in(client, playstation):
    game = _game(playstation, "Spyro the Dragon")

    response = _request(client, game)

    assert response.status_code == HTTPStatus.FOUND
    assert "/login/" in response.url
    assert not SetRequest.objects.exists()
