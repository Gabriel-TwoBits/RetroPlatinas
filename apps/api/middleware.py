import logging

logger = logging.getLogger("apps.api")

# Longer client values are cut, so one request cannot flood the log.
LOGGED_VALUE_MAX_LENGTH = 64


def _loggable(value):
    """`value` as one log field: control characters (a forged line break) escaped, and cut."""
    return value[:LOGGED_VALUE_MAX_LENGTH].encode("unicode_escape").decode("ascii")


class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != "/dorequest.php":
            return self.get_response(request)

        action = _loggable(request.POST.get("r", ""))
        username = _loggable(request.POST.get("u", ""))
        ip = request.META.get("REMOTE_ADDR", "")

        response = self.get_response(request)

        logger.info(
            "api request r=%s u=%s ip=%s status=%s",
            action,
            username,
            ip,
            response.status_code,
        )
        return response
