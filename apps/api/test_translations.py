"""The text the emulator receives in the account's language, and where RAIntegration's edits of
that text land."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone

from apps.achievements.models import PLACEHOLDER_BADGE_NAME, Achievement
from apps.api.editor import achievement_upload_checksum, leaderboard_upload_checksum
from apps.api.handlers import ACHIEVEMENT_FLAGS_CORE, API_TOKEN_LIFETIME
from apps.core.translations import PT_BR
from apps.games.models import Console, Game
from apps.leaderboards.models import Leaderboard

User = get_user_model()

PLAYSTATION_RA_ID = 12
ENGLISH = "en"
TOKEN = "tok"
POINTS = 5
TRIGGER = "0xH0001=1"
TITLE = "Fastest Clear"
TITLE_PT_BR = "Conclusão Mais Rápida"
DESCRIPTION = "Clear it fast."
DESCRIPTION_PT_BR = "Conclua rápido."
LEADERBOARD_SECTIONS = {"s": "0xH0001=1", "b": "0xH0002=1", "c": "0xH0003=1", "l": "M:0xH0004"}
LEADERBOARD_FORMAT = "FRAMES"


@pytest.fixture(autouse=True)
def fresh_cache():
    cache.clear()


@pytest.fixture
def player(db):
    user = User.objects.create_user(username="player", password="pw", language=PT_BR)
    user.api_token = TOKEN
    user.api_token_expires_at = timezone.now() + API_TOKEN_LIFETIME
    user.save(update_fields=["api_token", "api_token_expires_at"])
    return user


@pytest.fixture
def game(db):
    console = Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")
    return Game.objects.create(title="Crash Bandicoot", console=console)


def _achievement(game, author, **translation):
    return Achievement.objects.create(
        game=game,
        author=author,
        title=TITLE,
        description=DESCRIPTION,
        points=POINTS,
        mem_addr=TRIGGER,
        status=Achievement.STATUS_OFFICIAL,
        **translation,
    )


def _leaderboard(game, author, **translation):
    return Leaderboard.objects.create(
        game=game,
        author=author,
        title=TITLE,
        description=DESCRIPTION,
        mem_addr="STA:0xH0001=1::CAN:0xH0003=1::SUB:0xH0002=1::VAL:M:0xH0004",
        format=LEADERBOARD_FORMAT,
        **translation,
    )


TRANSLATED = {"title_pt_br": TITLE_PT_BR, "description_pt_br": DESCRIPTION_PT_BR}


def _post(client, **params):
    return client.post("/dorequest.php", params).json()


def _patch(client, user, game):
    return _post(client, r="patch", u=user.username, t=TOKEN, g=game.pk)["PatchData"]


@pytest.mark.parametrize(
    ("language", "expected"),
    [(PT_BR, (TITLE_PT_BR, DESCRIPTION_PT_BR)), (ENGLISH, (TITLE, DESCRIPTION))],
)
def test_patch_serves_the_achievements_and_leaderboards_in_the_accounts_language(
    client, player, game, language, expected
):
    _achievement(game, player, **TRANSLATED)
    _leaderboard(game, player, **TRANSLATED)
    player.language = language
    player.save(update_fields=["language"])

    patch = _patch(client, player, game)

    achievement, leaderboard = patch["Achievements"][0], patch["Leaderboards"][0]
    assert (achievement["Title"], achievement["Description"]) == expected
    assert (leaderboard["Title"], leaderboard["Description"]) == expected


def test_a_portuguese_reader_gets_the_english_text_where_none_was_translated(client, player, game):
    _achievement(game, player)

    achievement = _patch(client, player, game)["Achievements"][0]

    assert (achievement["Title"], achievement["Description"]) == (TITLE, DESCRIPTION)


def test_achievementsets_serves_the_accounts_language(client, player, game):
    _achievement(game, player, **TRANSLATED)

    data = _post(client, r="achievementsets", u=player.username, t=TOKEN, g=game.pk)

    assert data["Sets"][0]["Achievements"][0]["Title"] == TITLE_PT_BR


@pytest.mark.parametrize(("reader", "expected"), [("player", TITLE_PT_BR), ("", TITLE)])
def test_lbinfo_serves_the_language_of_the_account_u_names(client, player, game, reader, expected):
    leaderboard = _leaderboard(game, player, **TRANSLATED)

    data = _post(client, r="lbinfo", i=leaderboard.pk, u=reader)

    assert data["LeaderboardData"]["LBTitle"] == expected


def _upload_achievement(client, user, achievement, title, description):
    return _post(
        client,
        r="uploadachievement",
        u=user.username,
        t=TOKEN,
        a=achievement.pk,
        g=achievement.game_id,
        n=title,
        d=description,
        m=TRIGGER,
        z=POINTS,
        f=ACHIEVEMENT_FLAGS_CORE,
        b=PLACEHOLDER_BADGE_NAME,
        h=achievement_upload_checksum(user.username, achievement.pk, TRIGGER, POINTS),
    )


def test_an_upload_from_a_portuguese_reader_edits_the_translation_it_was_served(
    client, player, game
):
    achievement = _achievement(game, player, **TRANSLATED)

    _upload_achievement(client, player, achievement, "Conclusão Relâmpago", DESCRIPTION_PT_BR)

    achievement.refresh_from_db()
    assert (achievement.title, achievement.title_pt_br) == (TITLE, "Conclusão Relâmpago")


def test_an_upload_from_a_portuguese_reader_edits_the_english_text_where_none_was_translated(
    client, player, game
):
    achievement = _achievement(game, player)

    _upload_achievement(client, player, achievement, "Fastest Run", DESCRIPTION)

    achievement.refresh_from_db()
    assert (achievement.title, achievement.title_pt_br) == ("Fastest Run", "")


def test_a_leaderboard_upload_from_a_portuguese_reader_edits_the_translation(client, player, game):
    leaderboard = _leaderboard(game, player, **TRANSLATED)

    _post(
        client,
        r="uploadleaderboard",
        u=player.username,
        t=TOKEN,
        i=leaderboard.pk,
        g=game.pk,
        n="Conclusão Relâmpago",
        d=DESCRIPTION_PT_BR,
        w=1,
        f=LEADERBOARD_FORMAT,
        h=leaderboard_upload_checksum(
            player.username, leaderboard.pk, *LEADERBOARD_SECTIONS.values(), LEADERBOARD_FORMAT
        ),
        **LEADERBOARD_SECTIONS,
    )

    leaderboard.refresh_from_db()
    assert (leaderboard.title, leaderboard.title_pt_br) == (TITLE, "Conclusão Relâmpago")
