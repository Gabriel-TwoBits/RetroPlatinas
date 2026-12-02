import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import NON_FIELD_ERRORS
from django.test import RequestFactory

from apps.accounts.throttling import LOGIN_FAILURE_LIMIT

User = get_user_model()
PASSWORD = "correct-pw-123"
OTHER_ADDRESS = "203.0.113.7"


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
