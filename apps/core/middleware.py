"""Request plumbing that has to run before anything reads the request."""

import ipaddress
import time

from django.conf import settings
from django.core.exceptions import SuspiciousOperation

from apps.core.logs import access_logger, client_ip, log_fields

# Left out of the access log: the container's health check, every 30 seconds, and the images
# that pages and the emulator load by the dozen.
UNLOGGED_URL_NAMES = frozenset({"health", "badge", "badge-locked", "game-icon", "user-pic"})
# The emulator's endpoints, whose action (`r`) and claimed user (`u`) come in the POST body.
EMULATOR_PATHS = frozenset({"/dorequest.php", "/doupload.php"})
MILLISECONDS_PER_SECOND = 1000
# Stands in for the secret of an emailed link in a logged path.
MASKED_TOKEN = "<token>"


class ClientAddressMiddleware:
    """Puts the client's address in REMOTE_ADDR when a proxy names it in `CLIENT_IP_HEADER`.

    Login throttling and the access log key on REMOTE_ADDR, which behind a proxy is the proxy's
    own address: every player would share one budget of failed logins.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        header = getattr(settings, "CLIENT_IP_HEADER", None)
        if header is None:
            return self.get_response(request)
        else:
            address = request.META.get(header, "").strip()
            try:
                ipaddress.ip_address(address)
            except ValueError:
                # Missing or malformed: REMOTE_ADDR keeps the proxy's address.
                pass
            else:
                request.META["REMOTE_ADDR"] = address
            return self.get_response(request)


def _logged_path(request):
    """The path, with the token of an emailed link (password reset, email confirmation) masked:
    whoever reads the log must not be able to follow the link."""
    match = request.resolver_match
    token = match.kwargs.get("token") if match is not None else None
    if token:
        return request.path.replace(token, MASKED_TOKEN)
    else:
        return request.path


def _signed_in_username(request):
    # No `user` when a middleware above authentication answered first.
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return user.get_username()
    else:
        return None


def _posted(request, name):
    """A POST field, read after the view: a body the view refused as too large or with too many
    fields would raise again here."""
    try:
        return request.POST.get(name)
    except SuspiciousOperation:
        return None


class AccessLogMiddleware:
    """One `retroplatinas.access` line per request: who asked what, and how it went."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.monotonic()
        response = self.get_response(request)
        match = request.resolver_match
        if match is not None and match.url_name in UNLOGGED_URL_NAMES:
            return response
        else:
            fields = {
                "method": request.method,
                "path": _logged_path(request),
                "status": response.status_code,
                "ms": round((time.monotonic() - started) * MILLISECONDS_PER_SECOND),
                "ip": client_ip(request),
                "user": _signed_in_username(request),
            }
            if request.path in EMULATOR_PATHS:
                fields["r"] = _posted(request, "r")
                fields["u"] = _posted(request, "u")
            else:
                pass  # The site's own requests carry no emulator fields.
            fields["ua"] = request.META.get("HTTP_USER_AGENT")
            access_logger.info(log_fields(**fields))
            return response
