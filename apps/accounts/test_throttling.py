from datetime import timedelta

import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import NON_FIELD_ERRORS, PermissionDenied
from django.test import RequestFactory
from django.utils import timezone

from apps.accounts.throttling import (
    LOGIN_FAILURE_LIMIT,
    NETWORK_LOGIN_FAILURE_LIMIT,
    USERNAME_LOGIN_FAILURE_LIMIT,
)

User = get_user_model()
PASSWORD = "correct-pw-123"
OTHER_ADDRESS = "203.0.113.7"
IPV6_ADDRESS = "2001:db8:0:1::1"
SAME_IPV6_NETWORK_ADDRESS = "2001:db8:0:1::ffff"


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", password=PASSWORD)


def fail_logins(client, username="alice", times=LOGIN_FAILURE_LIMIT):
    for _ in range(times):
        client.post("/login/", {"username": username, "password": "wrong"})


def test_a_locked_login_refuses_even_the_right_password_and_says_why(client, alice):
    fail_logins(client)

    response = client.post("/login/", {"username": "alice", "password": PASSWORD})

    assert response.status_code == 200
    assert "_auth_user_id" not in client.session
    assert response.context["form"].has_error(NON_FIELD_ERRORS, "throttled")


def test_failures_under_the_limit_still_let_the_right_password_in(client, alice):
    fail_logins(client, times=LOGIN_FAILURE_LIMIT - 1)

    response = client.post("/login/", {"username": "alice", "password": PASSWORD})

    assert response.status_code == 302


def test_a_successful_login_clears_the_failures(client, alice):
    fail_logins(client, times=LOGIN_FAILURE_LIMIT - 1)
    client.post("/login/", {"username": "alice", "password": PASSWORD})
    client.post("/logout/")

    fail_logins(client, times=LOGIN_FAILURE_LIMIT - 1)
    response = client.post("/login/", {"username": "alice", "password": PASSWORD})

    assert response.status_code == 302


def test_the_lock_is_per_address_so_nobody_locks_a_player_out_from_elsewhere(client, alice):
    fail_logins(client)
    request = RequestFactory().post("/login/", REMOTE_ADDR=OTHER_ADDRESS)

    assert authenticate(request, username="alice", password=PASSWORD) == alice


def test_the_lock_ignores_the_username_case(client, alice):
    fail_logins(client, username="ALICE")

    response = client.post("/login/", {"username": "alice", "password": PASSWORD})

    assert "_auth_user_id" not in client.session
    assert response.context["form"].has_error(NON_FIELD_ERRORS, "throttled")


def _login(username, password, address):
    request = RequestFactory().post("/login/", REMOTE_ADDR=address)
    try:
        return authenticate(request, username=username, password=password)
    except PermissionDenied:
        return None


def test_failures_across_many_usernames_lock_the_network(alice):
    for attempt in range(NETWORK_LOGIN_FAILURE_LIMIT):
        _login(f"guess-{attempt}", "wrong", OTHER_ADDRESS)

    assert _login("alice", PASSWORD, OTHER_ADDRESS) is None


def test_an_ipv6_client_counts_as_its_whole_slash_64(alice):
    for _ in range(LOGIN_FAILURE_LIMIT):
        _login("alice", "wrong", IPV6_ADDRESS)

    assert _login("alice", PASSWORD, SAME_IPV6_NETWORK_ADDRESS) is None


def test_failures_from_many_networks_lock_the_username_until_a_new_password(alice):
    for attempt in range(USERNAME_LOGIN_FAILURE_LIMIT):
        _login("alice", "wrong", f"198.51.100.{attempt}")

    locked = _login("alice", PASSWORD, OTHER_ADDRESS)
    alice.set_password(PASSWORD)
    alice.save()

    assert locked is None
    assert _login("alice", PASSWORD, OTHER_ADDRESS) == alice


def test_a_new_password_ends_the_emulator_sign_in(alice):
    alice.api_token = "a" * 64
    alice.api_token_expires_at = timezone.now() + timedelta(days=1)
    alice.save()

    alice.set_password("another-pw-456")
    alice.save()
    alice.refresh_from_db()

    assert (alice.api_token, alice.api_token_expires_at) == (None, None)


def test_wrong_passwords_in_the_password_change_form_lock_it(client, alice):
    client.force_login(alice)
    for _ in range(LOGIN_FAILURE_LIMIT):
        client.post(
            "/password_change/",
            {"old_password": "wrong", "new_password1": "n3w-pw-789", "new_password2": "n3w-pw-789"},
        )

    response = client.post(
        "/password_change/",
        {"old_password": PASSWORD, "new_password1": "n3w-pw-789", "new_password2": "n3w-pw-789"},
    )

    assert response.context["form"].has_error("old_password", "throttled")
    alice.refresh_from_db()
    assert alice.check_password(PASSWORD)


def test_wrong_passwords_in_the_delete_account_form_lock_it(client, alice):
    client.force_login(alice)
    for _ in range(LOGIN_FAILURE_LIMIT):
        client.post("/users/alice/delete/", {"password": "wrong"})

    response = client.post("/users/alice/delete/", {"password": PASSWORD})

    assert response.context["form"].has_error("password", "throttled")
    assert User.objects.get(pk=alice.pk).is_active
