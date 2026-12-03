"""A game's badges page: uploads matched to achievements, reviewed, then confirmed."""

import io
from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.achievements.badges import (
    REFUSED_AMBIGUOUS,
    REFUSED_DUPLICATE,
    REFUSED_INVALID,
    REFUSED_NO_MATCH,
    REFUSED_NOT_ALLOWED,
)
from apps.achievements.models import PLACEHOLDER_BADGE_NAME, Achievement, AchievementRevision, Badge
from apps.games.models import SET_TYPE_BONUS, Console, Game
from apps.images.rendering import BADGE_SIZE_PX

User = get_user_model()

PLAYSTATION_RA_ID = 12
PASSWORD = "pw-secret-123"
UNKNOWN_BADGE_NAME = "99999"
POINTS = 5


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    cache.clear()


def _user(username, is_staff=False):
    return User.objects.create_user(username=username, password=PASSWORD, is_staff=is_staff)


@pytest.fixture
def author(db):
    return _user("author")


@pytest.fixture
def other(db):
    return _user("other")


@pytest.fixture
def staff(db):
    return _user("staff", is_staff=True)


@pytest.fixture
def game(db):
    console = Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")
    return Game.objects.create(title="Crash Bandicoot", console=console)


@pytest.fixture
def bonus(game):
    return Game.objects.create(
        title="Crash Bandicoot [Subset - Bonus]",
        console=game.console,
        parent_game=game,
        set_type=SET_TYPE_BONUS,
        set_title="Bonus",
    )


def _achievement(game, author, title):
    return Achievement.objects.create(
        game=game,
        author=author,
        title=title,
        description="Do it.",
        points=POINTS,
        mem_addr="0xH0001=1",
    )


def _png(name, color="red"):
    buffer = io.BytesIO()
    Image.new("RGB", (BADGE_SIZE_PX, BADGE_SIZE_PX), color).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def _page_url(game):
    return reverse("game_badges", args=[game.pk])


def _confirm_url(game):
    return reverse("game_badges_confirm", args=[game.pk])


def _login(client, user):
    client.login(username=user.username, password=PASSWORD)


def _stage(client, game, data):
    return client.post(_page_url(game), data, HTTP_ACCEPT_LANGUAGE="en")


def _refused(response):
    return {refusal.filename: refusal.code for refusal in response.context["refusals"]}


def _staged(response):
    return {item["achievement"].pk: item["badge_name"] for item in response.context["staged"]}


def _confirm(client, game, staged):
    data = {f"badge-{achievement_id}": name for achievement_id, name in staged.items()}
    return client.post(_confirm_url(game), data, HTTP_ACCEPT_LANGUAGE="en")


def test_the_page_needs_a_login(client, game):
    response = client.get(_page_url(game))

    assert response.status_code == HTTPStatus.FOUND
    assert reverse("login") in response["Location"]


def test_the_page_lists_the_core_set_then_its_subsets_with_a_field_only_where_editable(
    client, game, bonus, author, other
):
    beach = _achievement(game, author, "Beach")
    others = _achievement(game, other, "Gate")
    diet = _achievement(bonus, author, "Beach Diet")
    _login(client, author)

    response = client.get(_page_url(game))

    rows = response.context["rows"]
    assert [row["achievement"].pk for row in rows] == [beach.pk, others.pk, diet.pk]
    assert [row["editable"] for row in rows] == [True, False, True]
    assert f'name="badge-{beach.pk}"'.encode() in response.content
    assert f'name="badge-{others.pk}"'.encode() not in response.content


def test_a_subset_page_redirects_to_its_core_game(client, game, bonus, author):
    _login(client, author)

    response = client.get(_page_url(bonus))

    assert response.status_code == HTTPStatus.FOUND
    assert response["Location"] == _page_url(game)


def test_files_match_by_title_or_id_and_nothing_changes_before_the_confirmation(
    client, game, bonus, author
):
    beach = _achievement(game, author, "Beach")
    diet = _achievement(bonus, author, "Heart of the Bonus")
    _login(client, author)

    response = _stage(
        client, game, {"files": [_png("heart-of-the-bonus.png"), _png(f"{beach.pk}.png")]}
    )

    assert response.status_code == HTTPStatus.OK
    assert set(_staged(response)) == {beach.pk, diet.pk}
    assert Badge.objects.count() == len(_staged(response))
    beach.refresh_from_db()
    assert beach.badge_name == PLACEHOLDER_BADGE_NAME


def test_a_row_field_names_its_achievement_whatever_the_file_is_called(client, game, author):
    beach = _achievement(game, author, "Beach")
    _login(client, author)

    response = _stage(client, game, {f"badge-{beach.pk}": _png("anything.png")})

    assert set(_staged(response)) == {beach.pk}


def test_the_confirmation_points_every_achievement_at_its_new_badge(client, game, bonus, author):
    beach = _achievement(game, author, "Beach")
    diet = _achievement(bonus, author, "Beach Diet")
    _login(client, author)
    staged = _staged(_stage(client, game, {"files": [_png("beach.png"), _png("beach-diet.png")]}))

    response = _confirm(client, game, staged)

    assert response.status_code == HTTPStatus.FOUND
    assert response["Location"] == _page_url(game)
    beach.refresh_from_db()
    diet.refresh_from_db()
    assert {beach.pk: beach.badge_name, diet.pk: diet.badge_name} == staged
    assert AchievementRevision.objects.filter(achievement=beach, editor=author).exists()


@pytest.mark.parametrize(
    ("files", "refused"),
    [
        ([_png("nothing-like-this.png")], {"nothing-like-this.png": REFUSED_NO_MATCH}),
        ([_png("beach.png"), _png("BEACH.png")], {"BEACH.png": REFUSED_DUPLICATE}),
        (
            [SimpleUploadedFile("beach.png", b"not an image", content_type="image/png")],
            {"beach.png": REFUSED_INVALID},
        ),
    ],
)
def test_unmatched_duplicate_and_invalid_files_are_left_out(client, game, author, files, refused):
    _achievement(game, author, "Beach")
    _login(client, author)

    response = _stage(client, game, {"files": files})

    assert _refused(response) == refused


def test_a_title_two_achievements_share_needs_the_id(client, game, author):
    _achievement(game, author, "Beach")
    _achievement(game, author, "Beach")
    _login(client, author)

    response = _stage(client, game, {"files": [_png("beach.png")]})

    assert _refused(response) == {"beach.png": REFUSED_AMBIGUOUS}
    assert not Badge.objects.exists()


def test_another_authors_achievement_is_refused_but_staff_may_change_it(
    client, game, author, other, staff
):
    beach = _achievement(game, other, "Beach")
    _login(client, author)

    refused = _stage(client, game, {"files": [_png("beach.png")]})
    _login(client, staff)
    accepted = _stage(client, game, {"files": [_png("beach.png")]})

    assert _refused(refused) == {"beach.png": REFUSED_NOT_ALLOWED}
    assert set(_staged(accepted)) == {beach.pk}


def test_the_confirmation_skips_another_users_badge_and_another_games_achievement(
    client, game, author, other
):
    beach = _achievement(game, author, "Beach")
    elsewhere = _achievement(
        Game.objects.create(title="Spyro", console=game.console), author, "Sunny Beach"
    )
    foreign = Badge.objects.create(image=_png("foreign.png"), uploaded_by=other)
    _login(client, author)
    own = _staged(
        _stage(client, Game.objects.get(pk=elsewhere.game_id), {"files": [_png("sunny-beach.png")]})
    )

    _confirm(client, game, {beach.pk: foreign.name, **own})

    beach.refresh_from_db()
    elsewhere.refresh_from_db()
    assert beach.badge_name == PLACEHOLDER_BADGE_NAME
    assert elsewhere.badge_name == PLACEHOLDER_BADGE_NAME


def test_the_confirmation_ignores_an_unknown_badge_and_a_malformed_field(client, game, author):
    beach = _achievement(game, author, "Beach")
    _login(client, author)

    response = client.post(
        _confirm_url(game), {f"badge-{beach.pk}": UNKNOWN_BADGE_NAME, "badge-x": "00001"}
    )

    assert response.status_code == HTTPStatus.FOUND
    beach.refresh_from_db()
    assert beach.badge_name == PLACEHOLDER_BADGE_NAME


def test_a_post_with_no_accepted_file_stays_on_the_page(client, game, author):
    _achievement(game, author, "Beach")
    _login(client, author)

    response = _stage(client, game, {})

    assert response.status_code == HTTPStatus.OK
    assert response.templates[0].name == "achievements/badges.html"


def test_the_game_page_links_the_badges_page_only_for_whoever_can_change_one(
    client, game, author, other
):
    _achievement(game, author, "Beach")
    link = _page_url(game).encode()

    _login(client, author)
    shown = client.get(reverse("game_detail", args=[game.pk])).content
    _login(client, other)
    hidden = client.get(reverse("game_detail", args=[game.pk])).content

    assert link in shown
    assert link not in hidden
