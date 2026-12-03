"""Achievement and leaderboard text in English and Brazilian Portuguese on the site, and the
language an account keeps for the emulator."""

from http import HTTPStatus
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from django.utils import translation

from apps.achievements.models import Achievement, AchievementRevision
from apps.core.translations import PT_BR, localized, write_text
from apps.games.models import Console, Game
from apps.leaderboards.models import Leaderboard
from apps.notifications.emit import notify_ticket_closed
from apps.notifications.models import Notification
from apps.tickets.models import Ticket

User = get_user_model()

PLAYSTATION_RA_ID = 12
PASSWORD = "pw-secret-123"
POINTS = 5
ENGLISH = "en"
TITLE = "Shoreline Sparkle"
TITLE_PT_BR = "Brilho à Beira-Mar"
DESCRIPTION = "Break every box."
DESCRIPTION_PT_BR = "Quebre todas as caixas."


@pytest.fixture(autouse=True)
def fresh_cache():
    cache.clear()


def _user(username, language=PT_BR, is_staff=False):
    return User.objects.create_user(
        username=username, password=PASSWORD, language=language, is_staff=is_staff
    )


@pytest.fixture
def author(db):
    return _user("author")


@pytest.fixture
def game(db):
    console = Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")
    return Game.objects.create(title="Crash Bandicoot", console=console)


@pytest.fixture
def achievement(game, author):
    return Achievement.objects.create(
        game=game,
        author=author,
        title=TITLE,
        description=DESCRIPTION,
        title_pt_br=TITLE_PT_BR,
        description_pt_br=DESCRIPTION_PT_BR,
        points=POINTS,
        mem_addr="0xH0001=1",
        status=Achievement.STATUS_OFFICIAL,
    )


def _text(title="Beach", title_pt_br=""):
    return SimpleNamespace(title=title, title_pt_br=title_pt_br)


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        (_text(title_pt_br="Praia"), PT_BR, "Praia"),
        (_text(title_pt_br="Praia"), ENGLISH, "Beach"),
        (_text(), PT_BR, "Beach"),
        (_text(title_pt_br="Praia"), None, "Beach"),
    ],
)
def test_localized_reads_the_translation_only_for_a_portuguese_reader_who_has_one(
    text, language, expected
):
    assert localized(text, "title", language) == expected


@pytest.mark.parametrize(
    ("text", "written_field"),
    [(_text(title_pt_br="Praia"), "title_pt_br"), (_text(), "title")],
)
def test_write_text_edits_the_field_the_reader_was_served(text, written_field):
    write_text(text, "title", "Edited", PT_BR)

    assert getattr(text, written_field) == "Edited"


def test_display_text_follows_the_active_language(achievement):
    with translation.override(PT_BR):
        portuguese = (achievement.display_title, achievement.display_description)
    with translation.override(ENGLISH):
        english = (achievement.display_title, achievement.display_description)

    assert portuguese == (TITLE_PT_BR, DESCRIPTION_PT_BR)
    assert english == (TITLE, DESCRIPTION)


@pytest.mark.parametrize(
    ("language", "shown", "hidden"), [(PT_BR, TITLE_PT_BR, TITLE), (ENGLISH, TITLE, TITLE_PT_BR)]
)
def test_the_game_page_shows_the_achievement_in_the_page_language(
    client, game, achievement, language, shown, hidden
):
    content = client.get(
        reverse("game_detail", args=[game.pk]), HTTP_ACCEPT_LANGUAGE=language
    ).content.decode()

    assert shown in content
    assert hidden not in content


def test_the_leaderboard_page_shows_its_translation(client, game, author):
    leaderboard = Leaderboard.objects.create(
        game=game,
        author=author,
        title="Fastest Clear",
        title_pt_br="Conclusão Mais Rápida",
        mem_addr="STA:0=1::CAN:0=1::SUB:0=1::VAL:0",
    )

    content = client.get(
        reverse("leaderboard_detail", args=[game.pk, leaderboard.pk]), HTTP_ACCEPT_LANGUAGE=PT_BR
    ).content.decode()

    assert "Conclusão Mais Rápida" in content


@pytest.mark.parametrize("language", [ENGLISH, PT_BR])
def test_switching_the_site_language_keeps_it_on_the_account(client, author, language):
    client.login(username=author.username, password=PASSWORD)

    response = client.post(reverse("set_language"), {"language": language, "next": "/"})

    author.refresh_from_db()
    assert response.status_code == HTTPStatus.FOUND
    assert author.language == language


def test_switching_the_language_signed_out_or_to_an_unknown_one_keeps_the_account_as_it_was(
    client, author
):
    signed_out = client.post(reverse("set_language"), {"language": ENGLISH, "next": "/"})
    client.login(username=author.username, password=PASSWORD)
    client.post(reverse("set_language"), {"language": "xx", "next": "/"})

    author.refresh_from_db()
    assert signed_out.status_code == HTTPStatus.FOUND
    assert author.language == PT_BR


def test_a_new_account_starts_in_the_language_it_signed_up_in(client, db):
    client.post(
        reverse("register"),
        {
            "accept_terms": "on",
            "username": "alice",
            "email": "alice@example.com",
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
        HTTP_ACCEPT_LANGUAGE=ENGLISH,
    )

    assert User.objects.get(username="alice").language == ENGLISH


def test_the_editor_saves_the_translation_and_its_history_records_it(client, achievement, author):
    client.login(username=author.username, password=PASSWORD)

    client.post(
        reverse("achievement_edit", args=[achievement.game_id, achievement.pk]),
        {
            "title": TITLE,
            "description": DESCRIPTION,
            "title_pt_br": "Brilho na Praia",
            "description_pt_br": DESCRIPTION_PT_BR,
            "points": POINTS,
            "type": achievement.type,
            "mem_addr": achievement.mem_addr,
            "status": achievement.status,
        },
    )

    achievement.refresh_from_db()
    assert achievement.title_pt_br == "Brilho na Praia"
    assert AchievementRevision.objects.filter(
        achievement=achievement, title_pt_br="Brilho na Praia", editor=author
    ).exists()


def test_a_notification_names_the_achievement_in_its_recipients_language(achievement, author):
    reporter = _user("reporter", language=ENGLISH)
    ticket = Ticket.objects.create(
        achievement=achievement,
        reporter=reporter,
        kind=Ticket.Kind.DID_NOT_TRIGGER,
        emulator="DuckStation",
        description="It never fires.",
    )

    notify_ticket_closed(ticket, author)

    assert Notification.objects.get(user=reporter).params["achievement"] == TITLE


def test_a_status_change_notifies_the_author_in_their_language(achievement):
    staff = _user("staff", is_staff=True)

    achievement.status = Achievement.STATUS_UNOFFICIAL
    achievement.save(editor=staff)

    assert Notification.objects.get(user=achievement.author).params["achievement"] == TITLE_PT_BR
