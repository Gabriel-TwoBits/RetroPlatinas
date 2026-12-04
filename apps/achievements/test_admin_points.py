"""The admin recounts players' points whenever it adds, moves or deletes their unlocks, directly or
along with the achievements and games that hold them."""

from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models.fields.files import FieldFile

from apps.achievements.models import Achievement, UserUnlock
from apps.achievements.scoring import recalculate_player_points
from apps.games.models import SET_TYPE_BONUS, Console, Game

User = get_user_model()

PLAYSTATION_RA_ID = 12
CORE_POINTS = 10
BONUS_POINTS = 25
UNLOCK_ADMIN_URL = "/admin/achievements/userunlock/"
ACHIEVEMENT_ADMIN_URL = "/admin/achievements/achievement/"
GAME_ADMIN_URL = "/admin/games/game/"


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


def _unlock(user, achievement):
    """A hardcore unlock and its softcore twin, as `handle_awardachievement` records them."""
    for hardcore in (False, True):
        UserUnlock.objects.create(user=user, achievement=achievement, hardcore=hardcore)
    with transaction.atomic():
        recalculate_player_points([user.pk])


def _points_of(player):
    player.refresh_from_db()
    return player.softcore_points, player.hardcore_points


class Crash:
    """Crash with one achievement in its core set and one in its bonus subset."""

    def __init__(self):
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
        author = User.objects.create_user(username="ra-import", is_active=False)
        self.core_one = _achievement(self.core, author, "Core one", CORE_POINTS)
        self.bonus_one = _achievement(self.bonus, author, "Bonus one", BONUS_POINTS)


@pytest.fixture
def crash(db):
    return Crash()


@pytest.fixture
def player(crash):
    """A player who unlocked both of Crash's achievements in hardcore."""
    player = User.objects.create_user(username="teste", password="pw-secret-123")
    _unlock(player, crash.core_one)
    _unlock(player, crash.bonus_one)
    assert _points_of(player) == (CORE_POINTS + BONUS_POINTS, CORE_POINTS + BONUS_POINTS)
    return player


def _form_data(form):
    """What a browser posts back for the bound or initial values of `form`, files left out."""
    data = {}
    for field in form:
        value = field.value()
        if value is None or value is False or isinstance(value, FieldFile):
            continue
        elif value is True:
            data[field.html_name] = "on"
        else:
            data[field.html_name] = value
    return data


@pytest.mark.django_db
def test_deleting_an_unlock_recounts_its_player(admin_client, crash, player):
    hardcore = UserUnlock.objects.get(user=player, achievement=crash.bonus_one, hardcore=True)

    response = admin_client.post(f"{UNLOCK_ADMIN_URL}{hardcore.pk}/delete/", {"post": "yes"})

    assert response.status_code == HTTPStatus.FOUND
    assert _points_of(player) == (CORE_POINTS + BONUS_POINTS, CORE_POINTS)


@pytest.mark.django_db
def test_deleting_selected_unlocks_recounts_their_players(admin_client, crash, player):
    bonus = UserUnlock.objects.filter(user=player, achievement=crash.bonus_one)

    admin_client.post(
        UNLOCK_ADMIN_URL,
        {
            "action": "delete_selected",
            "_selected_action": list(bonus.values_list("pk", flat=True)),
            "post": "yes",
        },
    )

    assert not bonus.exists()
    assert _points_of(player) == (CORE_POINTS, CORE_POINTS)


@pytest.mark.django_db
def test_adding_an_unlock_counts_its_points(admin_client, crash):
    newcomer = User.objects.create_user(username="novato", password="pw-secret-123")

    response = admin_client.post(
        f"{UNLOCK_ADMIN_URL}add/", {"user": newcomer.pk, "achievement": crash.core_one.pk}
    )

    assert response.status_code == HTTPStatus.FOUND
    assert _points_of(newcomer) == (CORE_POINTS, 0)


@pytest.mark.django_db
def test_moving_an_unlock_to_another_player_recounts_both(admin_client, crash, player):
    other = User.objects.create_user(username="outro", password="pw-secret-123")
    softcore = UserUnlock.objects.get(user=player, achievement=crash.bonus_one, hardcore=False)

    admin_client.post(
        f"{UNLOCK_ADMIN_URL}{softcore.pk}/change/",
        {"user": other.pk, "achievement": crash.bonus_one.pk},
    )

    assert _points_of(player) == (CORE_POINTS, CORE_POINTS + BONUS_POINTS)
    assert _points_of(other) == (BONUS_POINTS, 0)


@pytest.mark.django_db
def test_deleting_an_achievement_recounts_its_unlockers(admin_client, crash, player):
    admin_client.post(f"{ACHIEVEMENT_ADMIN_URL}{crash.core_one.pk}/delete/", {"post": "yes"})

    assert not Achievement.objects.filter(pk=crash.core_one.pk).exists()
    assert _points_of(player) == (BONUS_POINTS, BONUS_POINTS)


@pytest.mark.django_db
def test_deleting_a_core_game_recounts_the_unlockers_of_its_subsets_too(
    admin_client, crash, player
):
    admin_client.post(
        GAME_ADMIN_URL,
        {"action": "delete_selected", "_selected_action": [crash.core.pk], "post": "yes"},
    )

    assert not Game.objects.filter(pk__in=[crash.core.pk, crash.bonus.pk]).exists()
    assert _points_of(player) == (0, 0)


@pytest.mark.django_db
def test_deleting_a_subset_from_its_game_page_recounts_its_unlockers(admin_client, crash, player):
    change_url = f"{GAME_ADMIN_URL}{crash.core.pk}/change/"
    page = admin_client.get(change_url).context
    data = _form_data(page["adminform"].form)
    for inline in page["inline_admin_formsets"]:
        formset = inline.formset
        data.update(_form_data(formset.management_form))
        for form in formset.forms:
            data.update(_form_data(form))
            if formset.model is Game:
                data[form.add_prefix("DELETE")] = "on"

    response = admin_client.post(change_url, data)

    assert response.status_code == HTTPStatus.FOUND
    assert not Game.objects.filter(pk=crash.bonus.pk).exists()
    assert _points_of(player) == (CORE_POINTS, CORE_POINTS)
