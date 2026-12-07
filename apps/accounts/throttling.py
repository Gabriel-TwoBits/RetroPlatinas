"""Failed password logins, counted in the cache per username and client network, per client
network alone, and per username alone."""

import ipaddress
import logging
from datetime import timedelta

from django.core.cache import cache

from apps.core.cache import count_in_window
from apps.core.logs import security_event

LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
LOGIN_FAILURES_KEY = "accounts:login-failures:{username}:{network}"

# Guessing across many usernames from one network: each failure costs a full password hash.
NETWORK_LOGIN_FAILURE_LIMIT = 20
NETWORK_LOGIN_FAILURES_KEY = "accounts:login-failures-network:{network}"

# Guessing one username from many networks.
# TRADEOFF: whoever keeps failing can hold an account's password logins shut for the window;
# a new password reopens them (see clear_username_failures). Per-account second factor if abused.
USERNAME_LOGIN_FAILURE_LIMIT = 50
USERNAME_LOGIN_FAILURE_WINDOW = timedelta(hours=1)
USERNAME_LOGIN_FAILURES_KEY = "accounts:login-failures-username:{username}"

# One IPv6 client holds a whole /64, so it counts as a single network.
IPV6_CLIENT_PREFIX_LENGTH = 64


def client_network(request):
    """The client's address, or its /64 for IPv6. Behind a proxy,
    apps.core.middleware.ClientAddressMiddleware puts the client's address in REMOTE_ADDR."""
    address = request.META.get("REMOTE_ADDR", "") if request is not None else ""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{parsed}/{IPV6_CLIENT_PREFIX_LENGTH}", strict=False))
    else:
        return str(parsed)


def _keys(request, username):
    network = client_network(request)
    username = username.lower()
    return (
        (
            LOGIN_FAILURES_KEY.format(username=username, network=network),
            LOGIN_FAILURE_LIMIT,
            LOGIN_FAILURE_WINDOW,
        ),
        (
            NETWORK_LOGIN_FAILURES_KEY.format(network=network),
            NETWORK_LOGIN_FAILURE_LIMIT,
            LOGIN_FAILURE_WINDOW,
        ),
        (
            USERNAME_LOGIN_FAILURES_KEY.format(username=username),
            USERNAME_LOGIN_FAILURE_LIMIT,
            USERNAME_LOGIN_FAILURE_WINDOW,
        ),
    )


def login_locked(request, username):
    """Whether any of the three counters for this login reached its limit within its window."""
    keys = _keys(request, username)
    counts = cache.get_many([key for key, _limit, _window in keys])
    return any(counts.get(key, 0) >= limit for key, limit, _window in keys)


def record_login_failure(request, username):
    for key, _limit, window in _keys(request, username):
        count_in_window(key, window)


def clear_login_failures(request, username):
    """A successful login clears its username's count from this network; the network's and the
    username's own counts run out with their windows."""
    key, _limit, _window = _keys(request, username)[0]
    cache.delete(key)


def clear_username_failures(username):
    """A new password ends a lockout that guesses from elsewhere put on the username."""
    cache.delete(USERNAME_LOGIN_FAILURES_KEY.format(username=username.lower()))


# Emails sent on request (sign-up, verification, password reset), so nobody floods an inbox or
# spends the provider's quota.
EMAILS_PER_NETWORK_LIMIT = 10
EMAILS_PER_RECIPIENT_LIMIT = 3
EMAIL_WINDOW = timedelta(hours=1)
EMAILS_PER_NETWORK_KEY = "accounts:emails-network:{network}"
EMAILS_PER_RECIPIENT_KEY = "accounts:emails-recipient:{email}"


def email_allowed(request, email):
    """Counts one requested email to `email` from this client; whether it is within the limits."""
    sent_from_network = count_in_window(
        EMAILS_PER_NETWORK_KEY.format(network=client_network(request)), EMAIL_WINDOW
    )
    sent_to_recipient = count_in_window(
        EMAILS_PER_RECIPIENT_KEY.format(email=email.lower()), EMAIL_WINDOW
    )
    allowed = (
        sent_from_network <= EMAILS_PER_NETWORK_LIMIT
        and sent_to_recipient <= EMAILS_PER_RECIPIENT_LIMIT
    )
    if not allowed:
        security_event("email_throttled", request, level=logging.WARNING)
    else:
        pass  # Within the limits: the caller sends it.
    return allowed


def password_check_locked(request, user, password):
    """`(locked, right)` for a password typed into a signed-in form, counted with the logins: a
    stolen session must not become a way around the login throttle."""
    username = user.get_username()
    if login_locked(request, username):
        security_event("login_locked", request, level=logging.WARNING, user=username)
        return True, False
    elif user.check_password(password):
        return False, True
    else:
        record_login_failure(request, username)
        security_event("password_check_failed", request, level=logging.WARNING, user=username)
        return False, False
