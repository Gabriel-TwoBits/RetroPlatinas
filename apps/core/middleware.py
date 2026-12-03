"""Request plumbing that has to run before anything reads the request."""

import ipaddress

from django.conf import settings


class ClientAddressMiddleware:
    """Puts the client's address in REMOTE_ADDR when a proxy names it in `CLIENT_IP_HEADER`.

    Login throttling and the API log key on REMOTE_ADDR, which behind a proxy is the proxy's own
    address: every player would share one budget of failed logins.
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
