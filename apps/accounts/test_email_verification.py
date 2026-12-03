import re
from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import NON_FIELD_ERRORS

from apps.accounts.throttling import EMAILS_PER_RECIPIENT_LIMIT

User = get_user_model()
PASSWORD = "very-strong-pw-1"
VERIFY_LINK = re.compile(r"https?://[^/\s]+(/verify-email/[^/\s]+/[^/\s]+/)")
SIGN_UP = {
    "accept_terms": "on",
    "username": "alice",
    "email": "alice@example.com",
    "password1": PASSWORD,
    "password2": PASSWORD,
}


@pytest.fixture
def signed_up(client, db):
    client.post("/register/", SIGN_UP)
    return User.objects.get(username="alice")


def verify_path(index=0):
    return VERIFY_LINK.search(mail.outbox[index].body).group(1)


def test_sign_up_mails_a_confirmation_link_to_the_new_address(signed_up):
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["alice@example.com"]
    assert verify_path()


def test_an_unconfirmed_account_cannot_log_in_and_is_told_why(client, signed_up):
    response = client.post("/login/", {"username": "alice", "password": PASSWORD})

    assert "_auth_user_id" not in client.session
    assert response.context["form"].has_error(NON_FIELD_ERRORS, "unverified")


def test_a_wrong_password_on_an_unconfirmed_account_reveals_nothing(client, signed_up):
    response = client.post("/login/", {"username": "alice", "password": "wrong"})

    assert response.context["form"].has_error(NON_FIELD_ERRORS, "invalid_login")


def test_the_emulator_login_of_an_unconfirmed_account_says_why(client, signed_up):
    response = client.post("/dorequest.php", {"r": "login2", "u": "alice", "p": PASSWORD})

    assert response.json()["Error"] == "Confirm your email on the site before logging in."
    assert response.json()["Code"] == "invalid_credentials"


def test_the_link_confirms_the_account_and_leaves_the_login_to_its_owner(client, signed_up):
    response = client.get(verify_path())

    assert response.url == "/login/"
    signed_up.refresh_from_db()
    assert signed_up.email_verified
    assert "_auth_user_id" not in client.session


def test_the_link_works_once(client, signed_up):
    path = verify_path()
    client.get(path)
    client.post("/logout/")

    response = client.get(path)

    assert response.status_code == HTTPStatus.OK
    assert "_auth_user_id" not in client.session
    assert response.templates[0].name == "accounts/verify-email-invalid.html"


def test_a_tampered_link_confirms_nothing(client, signed_up):
    response = client.get("/verify-email/MQ/not-a-token/")

    signed_up.refresh_from_db()
    assert not signed_up.email_verified
    assert response.templates[0].name == "accounts/verify-email-invalid.html"


def test_resending_mails_a_new_link_that_works(client, signed_up):
    response = client.post("/verify-email/resend/", {"email": "ALICE@example.com"})

    assert response.url == "/verify-email/sent/"
    client.get(verify_path(index=1))
    signed_up.refresh_from_db()
    assert signed_up.email_verified


def test_resending_to_an_unknown_or_confirmed_email_mails_nothing(client, db):
    User.objects.create_user(username="bob", email="bob@example.com", password=PASSWORD)

    for email in ("nobody@example.com", "bob@example.com"):
        response = client.post("/verify-email/resend/", {"email": email})
        assert response.url == "/verify-email/sent/"

    assert mail.outbox == []


def test_accounts_made_outside_sign_up_need_no_confirmation(client, db):
    User.objects.create_user(username="bob", password=PASSWORD)

    assert client.login(username="bob", password=PASSWORD)


def test_resending_stops_past_the_limit_for_one_address(client, signed_up):
    for _ in range(EMAILS_PER_RECIPIENT_LIMIT):
        client.post("/verify-email/resend/", {"email": "alice@example.com"})

    response = client.post("/verify-email/resend/", {"email": "alice@example.com"})

    assert response.status_code == HTTPStatus.OK
    # The sign-up's own email counts too.
    assert len(mail.outbox) == EMAILS_PER_RECIPIENT_LIMIT


def test_a_password_reset_past_the_limit_sends_nothing_and_says_nothing(client, db):
    User.objects.create_user(username="bob", email="bob@example.com", password=PASSWORD)
    for _ in range(EMAILS_PER_RECIPIENT_LIMIT):
        client.post("/password_reset/", {"email": "bob@example.com"})

    response = client.post("/password_reset/", {"email": "bob@example.com"})

    assert response.url == "/password_reset/done/"
    assert len(mail.outbox) == EMAILS_PER_RECIPIENT_LIMIT
