"""The scripts that point a player's DuckStation at this site, linked from the getting started
guide.

Each script is rendered for the request: this site's address and the messages in the reader's
language are filled in, quoted for the script's shell, so the downloaded file is complete and
readable as is.
"""

import shlex
from dataclasses import dataclass

from django.http import Http404, HttpResponse
from django.template.loader import render_to_string
from django.utils.translation import gettext as _

# PowerShell 5.1, the one Windows ships, reads a script without a byte order mark as the system's
# ANSI code page, which garbles accented messages.
UTF8_BOM = "﻿"

# The keys DuckStation keeps a login in, under [Cheevos]: the token it sends to whatever Host is
# set, so they go whenever the Host changes.
LOGIN_KEYS = ("Username", "Token", "AvatarURL", "LoginTimestamp")


@dataclass(frozen=True)
class SetupScript:
    template: str
    filename: str
    content_type: str
    quote: object
    prefix: str = ""


def _powershell_quote(text):
    """`text` as a PowerShell single-quoted literal, where only `'` is special."""
    return "'" + text.replace("'", "''") + "'"


SCRIPTS = {
    "sh": SetupScript(
        "docs/scripts/duckstation-setup.sh",
        "retroplatinas-duckstation.sh",
        "text/x-shellscript; charset=utf-8",
        shlex.quote,
    ),
    "ps1": SetupScript(
        "docs/scripts/duckstation-setup.ps1",
        "retroplatinas-duckstation.ps1",
        "text/plain; charset=utf-8",
        _powershell_quote,
        UTF8_BOM,
    ),
}


def server_url(request):
    """The address DuckStation needs as its [Cheevos] Host: this site's origin, scheme included
    (DuckStation falls back to http without one), no trailing slash."""
    return request.build_absolute_uri("/").rstrip("/")


def _messages(url):
    """What the scripts print, in the active language."""
    return {
        "unsupported": _("This script runs on Linux and macOS. On Windows, use the .ps1 one."),
        "not_found": _(
            "DuckStation's settings.ini was not found. Open DuckStation once so it creates it, "
            "then close it and run this script again. Or pass the path to settings.ini as an "
            "argument."
        ),
        "running": _(
            "DuckStation is open. Close it and run this script again, because it rewrites "
            "settings.ini."
        ),
        "using": _("Settings file:"),
        "backup": _("Backup of the previous settings:"),
        "done": _(
            "Done! DuckStation now uses %(url)s. Open it, go to Settings → Achievements and "
            "log in with your RetroPlatinas username and password."
        )
        % {"url": url},
        "undone": _(
            "Done! DuckStation is back on RetroAchievements. Open it, go to Settings → "
            "Achievements and log in with your RetroAchievements account."
        ),
        "open_prompt": _("Open DuckStation now? [y/N]"),
        "yes": _("y"),
        "open_yourself": _("Open DuckStation yourself when you want to play."),
        "press_enter": _("Press Enter to close"),
    }


def setup_script_response(request, kind):
    script = SCRIPTS.get(kind)
    if script is None:
        raise Http404("Unknown setup script")
    else:
        url = server_url(request)
        context = {
            "server_url": script.quote(url),
            "login_keys": " ".join(LOGIN_KEYS),
            "messages": {key: script.quote(text) for key, text in _messages(url).items()},
        }
        body = script.prefix + render_to_string(script.template, context)
        response = HttpResponse(body, content_type=script.content_type)
        response["Content-Disposition"] = f'attachment; filename="{script.filename}"'
        return response
