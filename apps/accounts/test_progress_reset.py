"""Resetting progress from the account settings: one achievement or one set, both modes, points
recounted, everything else kept."""

from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.achievements.models import Achievement, UserUnlock
from apps.achievements.scoring import recalculate_player_points
from apps.games.models import SET_TYPE_BONUS, Console, Game, PlayerGame
from apps.leaderboards.models import Leaderboard, LeaderboardEntry

User = get_user_model()

PASSWORD = "pw-secret-123"
PLAYSTATION_RA_ID = 12
FIRST_POINTS = 10
SECOND_POINTS = 5
BONUS_POINTS = 25
LEADERBOARD_SCORE = 1234
LIST_PATH = "/users/alice/reset-progress/"
CONFIRM_PATH = "/users/alice/reset-progress/confirm/"


def _achievement(game, author, title, points):
    return Achievement.objects.create(
        game=game,
        author=author,
        title=title,
        description=title,
        points=points,
        mem_addr="0xH0001=1",
        status=Achievement.STATUS_OFFICIAL,
    )


def _unlock(user, achievement, hardcore=True):
    """Records an unlock as `handle_awardachievement` does: hardcore writes the softcore twin."""
    modes = (False, True) if hardcore else (False,)
    for mode in modes:
        UserUnlock.objects.create(user=user, achievement=achievement, hardcore=mode)


def _points_of(player):
    player.refresh_from_db()
    return player.softcore_points, player.hardcore_points


class World:
    """alice unlocked Crash's two core achievements and its bonus one, holds a leaderboard entry
    and a play record; bob unlocked the first core achievement too."""

    def __init__(self):
        author = User.objects.create_user(username="ra-import", is_active=False)
        self.alice = User.objects.create_user(username="alice", password=PASSWORD)
        self.bob = User.objects.create_user(username="bob", password=PASSWORD)
        console = Console.objects.create(
            ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1"
        )
        self.core = Game.objects.create(title="Crash Bandicoot", console=console)
        self.bonus = Game.objects.create(
            title="Crash Bandicoot [Subset - Bonus]",
            console=console,
            parent_game=self.core,
            set_type=SET_TYPE_BONUS,
            set_title="Bonus",
        )
        self.first = _achievement(self.core, author, "First", FIRST_POINTS)
        self.second = _achievement(self.core, author, "Second", SECOND_POINTS)
        self.bonus_one = _achievement(self.bonus, author, "Bonus one", BONUS_POINTS)
        _unlock(self.alice, self.first)
        _unlock(self.alice, self.second, hardcore=False)
        _unlock(self.alice, self.bonus_one)
        _unlock(self.bob, self.first)
        with transaction.atomic():
            recalculate_player_points([self.alice.pk, self.bob.pk])
        board = Leaderboard.objects.create(
            game=self.core, title="Fast", mem_addr="0xH1=1", author=author
        )
        LeaderboardEntry.objects.create(leaderboard=board, user=self.alice, score=LEADERBOARD_SCORE)
        PlayerGame.objects.create(user=self.alice, game=self.core)


@pytest.fixture
def world(db):
    return World()


@pytest.fixture
def alice_client(client, world):
    client.login(username="alice", password=PASSWORD)
    return client


def _get(client, path, **params):
    return client.get(path, params, HTTP_ACCEPT_LANGUAGE="en")


@pytest.mark.django_db
def test_the_settings_link_the_reset_page(alice_client):
    body = _get(alice_client, "/users/alice/edit/").content.decode()

    assert f'href="{LIST_PATH}"' in body
    assert "Reset the progress of an achievement or a set" in body


@pytest.mark.django_db
def test_the_game_select_offers_each_set_with_unlocks(alice_client, world):
    response = _get(alice_client, LIST_PATH)

    assert response.status_code == HTTPStatus.OK
    assert response.context["form"].fields["game"].choices == [
        ("", "Choose a game"),
        (world.core.pk, "Crash Bandicoot (PS1)"),
        (world.bonus.pk, "Crash Bandicoot (PS1) · Bonus subset"),
    ]
    body = response.content.decode()
    assert '<select name="game"' in body
    assert 'name="achievement"' not in body


@pytest.mark.django_db
def test_choosing_a_game_offers_its_achievements_or_the_whole_set(alice_client, world):
    response = _get(alice_client, LIST_PATH, game=world.core.pk)

    assert response.context["chosen_set"] == world.core
    assert response.context["form"].fields["achievement"].choices == [
        ("", "All achievements (whole set)"),
        (world.first.pk, "First"),
        (world.second.pk, "Second"),
    ]
    body = response.content.decode()
    assert f'action="{CONFIRM_PATH}"' in body
    assert f'<input type="hidden" name="game" value="{world.core.pk}">' in body


@pytest.mark.django_db
@pytest.mark.parametrize("game", ["", "nope", 0])
def test_an_unknown_game_offers_no_achievement_select(alice_client, world, game):
    response = _get(alice_client, LIST_PATH, game=game)

    assert response.status_code == HTTPStatus.OK
    assert response.context["chosen_set"] is None
    assert 'name="achievement"' not in response.content.decode()


@pytest.mark.django_db
def test_the_page_without_unlocks_says_so_in_brazilian_portuguese(client, world):
    client.login(username="bob", password=PASSWORD)
    UserUnlock.objects.filter(user=world.bob).delete()

    body = client.get("/users/bob/reset-progress/", HTTP_ACCEPT_LANGUAGE="pt-br").content.decode()

    assert "Resetar progresso" in body
    assert "Nenhuma conquista desbloqueada ainda" in body
    assert '<select name="game"' not in body


@pytest.mark.django_db
def test_the_selects_read_in_brazilian_portuguese(alice_client, world):
    body = alice_client.get(
        LIST_PATH, {"game": world.bonus.pk}, HTTP_ACCEPT_LANGUAGE="pt-br"
    ).content.decode()

    assert "Escolha um jogo" in body
    assert "Todas as conquistas (set inteiro)" in body
    assert "Crash Bandicoot (PS1) · Subset Bonus" in body


@pytest.mark.django_db
@pytest.mark.parametrize("path", [LIST_PATH, CONFIRM_PATH])
def test_only_the_owner_reaches_the_reset_pages(client, world, path):
    client.login(username="bob", password=PASSWORD)

    response = client.get(path, {"game": world.core.pk})

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
def test_the_reset_pages_need_a_login(client, world):
    response = client.get(LIST_PATH)

    assert response.status_code == HTTPStatus.FOUND
    assert response.url.startswith("/login/")


@pytest.mark.django_db
def test_confirming_a_set_counts_its_achievements_and_deletes_nothing(alice_client, world):
    response = _get(alice_client, CONFIRM_PATH, game=world.core.pk, achievement="")

    assert response.status_code == HTTPStatus.OK
    body = response.content.decode()
    assert "your unlocks of 2 achievements in Crash Bandicoot" in body
    assert 'name="achievement"' not in body
    assert UserUnlock.objects.filter(user=world.alice).count() == 5


@pytest.mark.django_db
def test_confirming_a_subset_names_it(alice_client, world):
    body = _get(alice_client, CONFIRM_PATH, game=world.bonus.pk).content.decode()

    assert "your unlock of 1 achievement in the Bonus subset of Crash Bandicoot" in body


@pytest.mark.django_db
def test_confirming_an_achievement_names_it(alice_client, world):
    body = _get(
        alice_client, CONFIRM_PATH, game=world.core.pk, achievement=world.first.pk
    ).content.decode()

    assert "your unlock of “First”" in body
    assert f'name="achievement" value="{world.first.pk}"' in body
    assert f'href="{LIST_PATH}?game={world.core.pk}"' in body


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [
        {},
        {"achievement": "first"},
        {"game": "nope"},
        {"game": 0},
        {"game": "core", "achievement": "nope"},
        {"game": "core", "achievement": "bonus_one"},
    ],
)
def test_a_reset_naming_nothing_of_the_players_404s(alice_client, world, params):
    names = {"core": world.core.pk, "first": world.first.pk, "bonus_one": world.bonus_one.pk}
    resolved = {key: names.get(value, value) for key, value in params.items()}

    assert _get(alice_client, CONFIRM_PATH, **resolved).status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_a_set_the_player_never_unlocked_in_404s(client, world):
    client.login(username="bob", password=PASSWORD)

    response = client.get("/users/bob/reset-progress/confirm/", {"game": world.bonus.pk})

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_resetting_an_achievement_deletes_both_modes_and_recounts(alice_client, world):
    response = alice_client.post(
        CONFIRM_PATH, {"game": world.core.pk, "achievement": world.first.pk}
    )

    assert response.status_code == HTTPStatus.FOUND
    assert response.url == LIST_PATH
    assert not UserUnlock.objects.filter(user=world.alice, achievement=world.first).exists()
    assert _points_of(world.alice) == (SECOND_POINTS + BONUS_POINTS, BONUS_POINTS)
    assert UserUnlock.objects.filter(user=world.bob, achievement=world.first).count() == 2
    assert _points_of(world.bob) == (FIRST_POINTS, FIRST_POINTS)


@pytest.mark.django_db
def test_resetting_a_core_set_keeps_its_subsets_leaderboards_and_play_record(alice_client, world):
    alice_client.post(CONFIRM_PATH, {"game": world.core.pk})

    remaining = UserUnlock.objects.filter(user=world.alice)
    assert set(remaining.values_list("achievement", flat=True)) == {world.bonus_one.pk}
    assert _points_of(world.alice) == (BONUS_POINTS, BONUS_POINTS)
    assert LeaderboardEntry.objects.filter(user=world.alice).exists()
    assert PlayerGame.objects.filter(user=world.alice, game=world.core).exists()


@pytest.mark.django_db
def test_a_reset_says_it_worked_and_the_set_leaves_the_select(alice_client, world):
    response = alice_client.post(
        CONFIRM_PATH, {"game": world.bonus.pk}, follow=True, HTTP_ACCEPT_LANGUAGE="en"
    )

    assert "Your progress was reset." in response.content.decode()
    choices = response.context["form"].fields["game"].choices
    assert [pk for pk, _label in choices] == ["", world.core.pk]


@pytest.mark.django_db
def test_another_player_cannot_reset_someone_elses_progress(client, world):
    client.login(username="bob", password=PASSWORD)

    response = client.post(CONFIRM_PATH, {"game": world.core.pk, "achievement": world.first.pk})

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert UserUnlock.objects.filter(user=world.alice).count() == 5
