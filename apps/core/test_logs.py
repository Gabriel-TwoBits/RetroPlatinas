import logging
import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from apps.accounts.throttling import LOGIN_FAILURE_LIMIT
from apps.anticheat.detection import flag
from apps.anticheat.models import SuspiciousActivity
from apps.core.logs import LOGGED_VALUE_MAX_LENGTH, log_value
from apps.developers.models import DeveloperApplication
from apps.developers.review import apply, review

User = get_user_model()
PASSWORD = "correct-pw-123"
NEW_PASSWORD = "new-pw-secret-456"
EMAIL = "alice@example.com"
TOKEN = "tok-9f3a7c"
FORGED_LINE = "x\n2026-12-03 INFO retroplatinas.access method=POST path=/admin/ user=admin"
RESET_LINK = re.compile(r"https?://[^/\s]+(/reset/[^/\s]+/([^/\s]+)/)")


@pytest.fixture(autouse=True)
def logs(caplog):
    with caplog.at_level(logging.INFO, logger="retroplatinas"):
        yield caplog


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email=EMAIL, password=PASSWORD)


def lines(caplog, channel):
    return [record for record in caplog.records if record.name == f"retroplatinas.{channel}"]


def events(caplog, event):
    return [
        record
        for record in lines(caplog, "security")
        if record.getMessage().startswith(f"event={event} ")
    ]


@pytest.mark.parametrize(
    ("value", "logged"),
    [
        ("alice", "alice"),
        (None, "-"),
        ("", '""'),
        ("Mozilla/5.0 (X11)", '"Mozilla/5.0 (X11)"'),
        ('a"b', '"a\\"b"'),
        ("a=b", '"a=b"'),
        ("x\ny", "x\\ny"),
        ("José", "José"),
    ],
)
def test_a_value_is_one_field(value, logged):
    assert log_value(value) == logged


def test_a_long_value_is_cut():
    assert log_value("u" * (LOGGED_VALUE_MAX_LENGTH * 2)) == "u" * LOGGED_VALUE_MAX_LENGTH


# --- access log ---


@pytest.mark.django_db
def test_every_request_gets_one_access_line(client, logs):
    client.get("/", HTTP_USER_AGENT="Mozilla/5.0 (X11)")

    [line] = [record.getMessage() for record in lines(logs, "access")]
    assert line.startswith("method=GET path=/ status=200 ms=")
    assert 'ip=127.0.0.1 user=- ua="Mozilla/5.0 (X11)"' in line


def test_the_access_line_names_the_signed_in_user(client, alice, logs):
    client.force_login(alice)

    client.get("/")

    [line] = [record.getMessage() for record in lines(logs, "access")]
    assert " user=alice " in line


@pytest.mark.django_db
def test_the_emulator_line_names_the_action_and_user_but_no_secret(client, logs):
    client.post("/dorequest.php", {"r": "login2", "u": "alice", "p": PASSWORD, "t": TOKEN})

    [line] = [record.getMessage() for record in lines(logs, "access")]
    assert "path=/dorequest.php status=200" in line
    assert " r=login2 u=alice " in line
    assert not any(
        PASSWORD in record.getMessage() or TOKEN in record.getMessage() for record in logs.records
    )


@pytest.mark.django_db
def test_a_forged_line_break_stays_on_its_line(client, logs):
    client.post("/dorequest.php", {"r": FORGED_LINE})

    [line] = [record.getMessage() for record in lines(logs, "access")]
    assert "\n" not in line
    assert "\\n" in line


def test_an_emailed_link_is_logged_without_its_token(client, alice, logs):
    client.post("/password_reset/", {"email": EMAIL})
    path, token = RESET_LINK.search(mail.outbox[0].body).groups()

    client.get(path)

    logged = [record.getMessage() for record in lines(logs, "access")]
    assert any("path=/reset/" in line and "/<token>/ status=302" in line for line in logged)
    assert not any(token in record.getMessage() for record in logs.records)


@pytest.mark.django_db
def test_the_health_check_and_images_stay_out_of_the_access_log(client, logs):
    client.get("/health/")
    client.get("/UserPic/alice.png")

    assert lines(logs, "access") == []


@pytest.mark.django_db
def test_a_body_refused_by_the_view_is_still_logged(client, settings, logs):
    settings.DATA_UPLOAD_MAX_NUMBER_FIELDS = 1

    response = client.post("/dorequest.php", {"r": "login2", "u": "alice", "p": PASSWORD})

    [line] = [record.getMessage() for record in lines(logs, "access")]
    assert f"status={response.status_code}" in line
    assert " r=- u=- " in line


# --- security events ---


def test_site_logins_are_logged(client, alice, logs):
    client.post("/login/", {"username": "alice", "password": "wrong"})
    client.post("/login/", {"username": "alice", "password": PASSWORD})

    [failed] = events(logs, "login_failed")
    [succeeded] = events(logs, "login_succeeded")
    assert failed.levelno == logging.WARNING
    assert failed.getMessage() == "event=login_failed ip=127.0.0.1 path=/login/ user=alice"
    assert succeeded.getMessage().endswith("path=/login/ user=alice")


def test_a_locked_login_is_logged(client, alice, logs):
    for _ in range(LOGIN_FAILURE_LIMIT + 1):
        client.post("/login/", {"username": "alice", "password": "wrong"})

    assert len(events(logs, "login_failed")) == LOGIN_FAILURE_LIMIT
    [locked] = events(logs, "login_locked")
    assert locked.levelno == logging.WARNING


def test_an_emulator_login_is_logged_with_its_endpoint(client, alice, logs):
    client.post("/dorequest.php", {"r": "login2", "u": "alice", "p": "wrong"})

    [failed] = events(logs, "login_failed")
    assert "path=/dorequest.php user=alice" in failed.getMessage()


def test_a_wrong_token_is_logged(client, alice, logs):
    client.post("/dorequest.php", {"r": "achievementsets", "u": "alice", "t": TOKEN, "m": "x"})

    [rejected] = events(logs, "api_token_rejected")
    assert rejected.getMessage().endswith("user=alice")


def test_a_password_reset_is_logged_without_the_email(client, alice, logs):
    client.post("/password_reset/", {"email": EMAIL})
    path, _token = RESET_LINK.search(mail.outbox[0].body).groups()
    form_url = client.get(path).url
    client.post(form_url, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})

    assert events(logs, "password_reset_requested")[0].getMessage().endswith("user=alice")
    assert events(logs, "password_reset_completed")[0].getMessage().endswith("user=alice")
    assert not any(EMAIL in record.getMessage() for record in logs.records)


def test_a_password_change_is_logged(client, alice, logs):
    client.force_login(alice)

    client.post(
        "/password_change/",
        {
            "old_password": PASSWORD,
            "new_password1": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
    )

    [changed] = events(logs, "password_changed")
    assert changed.getMessage().endswith("user=alice")


def test_a_deleted_account_is_logged_by_its_old_name(client, alice, logs):
    client.force_login(alice)

    client.post("/users/alice/delete/", {"password": PASSWORD})

    [deleted] = events(logs, "account_deleted")
    assert deleted.getMessage().endswith("user=alice")


def test_an_anticheat_flag_is_logged(alice, logs):
    flag(alice, SuspiciousActivity.Kind.UNLOCK_BURST, game_id=7)

    [flagged] = events(logs, "anticheat_flagged")
    assert flagged.levelno == logging.WARNING
    assert "user=alice kind=unlock_burst" in flagged.getMessage()
    assert flagged.getMessage().endswith("game_id=7")


def test_a_developer_role_grant_is_logged(alice, logs):
    staff = User.objects.create_user(username="staff", password=PASSWORD, is_staff=True)
    apply(alice, "hi")

    review(DeveloperApplication.objects.all(), DeveloperApplication.Status.APPROVED, staff)

    [granted] = events(logs, "developer_role_granted")
    assert granted.getMessage() == "event=developer_role_granted user=alice by=staff"
