"""Failed password logins, counted per username and client address in the cache."""

from datetime import timedelta

from django.core.cache import cache

from apps.core.cache import count_in_window

LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
LOGIN_FAILURES_KEY = "accounts:login-failures:{username}:{address}"


def _key(request, username):
    # TRADEOFF: keyed by username and address, so nobody can lock a player out from elsewhere,
    # but every address gets its own budget; add a per-username cap if guessing spreads out.
    # Behind a proxy, apps.core.middleware.ClientAddressMiddleware puts the client's address here.
    address = request.META.get("REMOTE_ADDR", "") if request is not None else ""
    return LOGIN_FAILURES_KEY.format(username=username.lower(), address=address)


def login_locked(request, username):
    """Whether `username` failed LOGIN_FAILURE_LIMIT times from this address within the window."""
    return cache.get(_key(request, username), 0) >= LOGIN_FAILURE_LIMIT


def record_login_failure(request, username):
    count_in_window(_key(request, username), LOGIN_FAILURE_WINDOW)


def clear_login_failures(request, username):
    cache.delete(_key(request, username))
