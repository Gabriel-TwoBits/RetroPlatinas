"""The site's log channels. Each line is one event, its fields `key=value` pairs:

- `retroplatinas.access`: one line per request (apps.core.middleware.AccessLogMiddleware).
- `retroplatinas.security`: sign-ins, password and account changes, refused emulator tokens,
  developer role grants and anti-cheat flags (`security_event`).
"""

import logging

access_logger = logging.getLogger("retroplatinas.access")
security_logger = logging.getLogger("retroplatinas.security")

# Longer client values are cut, so one request cannot flood the log.
LOGGED_VALUE_MAX_LENGTH = 128
# A value holding one of these, or empty, is quoted: it would otherwise blur the pairs.
QUOTED_CHARACTERS = frozenset(' "=')
# A field with no value at all.
NO_VALUE = "-"


def _escaped(character):
    if character.isprintable():
        return character
    else:
        return character.encode("unicode_escape").decode("ascii")


def log_value(value):
    """`value` as one field: cut, control characters (a forged line break) escaped, and quoted
    when it is empty or holds a space, a quote or `=`."""
    if value is None:
        return NO_VALUE
    else:
        text = "".join(_escaped(character) for character in str(value)[:LOGGED_VALUE_MAX_LENGTH])
        if text == "" or not QUOTED_CHARACTERS.isdisjoint(text):
            return '"' + text.replace('"', '\\"') + '"'
        else:
            return text


def log_fields(**fields):
    return " ".join(f"{key}={log_value(value)}" for key, value in fields.items())


def client_ip(request):
    """Behind a proxy, apps.core.middleware.ClientAddressMiddleware has put the client's address
    in REMOTE_ADDR."""
    return request.META.get("REMOTE_ADDR")


def security_event(event, request=None, *, level=logging.INFO, **fields):
    """Logs `event` on the security channel, with the client's address and the path it asked
    for (the site, the admin or the emulator's endpoint) when there is a request.

    Never pass a password, a token or an email address: the log keeps who and when, not secrets
    nor contact data.
    """
    if request is None:
        security_logger.log(level, log_fields(event=event, **fields))
    else:
        security_logger.log(
            level, log_fields(event=event, ip=client_ip(request), path=request.path, **fields)
        )
