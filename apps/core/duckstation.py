"""The scripts that point a player's DuckStation at this site (see apps.core.setup_scripts)."""

from django.http import Http404
from django.utils.translation import gettext as _

from apps.core.setup_scripts import (
    powershell_script,
    script_response,
    server_url,
    shell_script,
)

# The keys DuckStation keeps a login in, under [Cheevos]: the token it sends to whatever Host is
# set, so they go whenever the Host changes.
LOGIN_KEYS = ("Username", "Token", "AvatarURL", "LoginTimestamp")


SCRIPTS = {
    "sh": shell_script("docs/scripts/duckstation-setup.sh", "retroplatinas-duckstation.sh"),
    "ps1": powershell_script("docs/scripts/duckstation-setup.ps1", "retroplatinas-duckstation.ps1"),
}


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
        return script_response(
            request,
            script,
            _messages(server_url(request)),
            login_keys=" ".join(LOGIN_KEYS),
        )
