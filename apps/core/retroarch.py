"""The scripts that point a player's RetroArch at this site (see apps.core.setup_scripts)."""

from django.http import Http404
from django.utils.translation import gettext as _

from apps.core.setup_scripts import (
    powershell_script,
    script_response,
    server_url,
    shell_script,
)

# The keys RetroArch keeps a login in: in retroarch.cfg up to 1.22, in retroarch-keychain.cfg
# beside it from the next release. The token goes to whatever cheevos_custom_host names, so they
# are emptied whenever the host changes.
LOGIN_KEYS = ("cheevos_username", "cheevos_password", "cheevos_token")

SCRIPTS = {
    "sh": shell_script("docs/scripts/retroarch-setup.sh", "retroplatinas-retroarch.sh"),
    "ps1": powershell_script("docs/scripts/retroarch-setup.ps1", "retroplatinas-retroarch.ps1"),
}


def _messages(url):
    """What the scripts print, in the active language."""
    return {
        "unsupported": _("This script runs on Linux and macOS. On Windows, use the .ps1 one."),
        "not_found": _(
            "RetroArch's retroarch.cfg was not found. Open RetroArch once so it creates it, "
            "then close it and run this script again. Or pass the path to retroarch.cfg as an "
            "argument."
        ),
        "running": _(
            "RetroArch is open. Close it and run this script again, because it rewrites "
            "retroarch.cfg when it closes."
        ),
        "using": _("Settings file:"),
        "backup": _("Backup of the previous settings:"),
        "done": _(
            "Done! RetroArch now uses %(url)s. Open it, go to Settings → Achievements and "
            "fill in your RetroPlatinas username and password."
        )
        % {"url": url},
        "undone": _(
            "Done! RetroArch is back on RetroAchievements. Open it, go to Settings → "
            "Achievements and fill in your RetroAchievements username and password."
        ),
        "open_prompt": _("Open RetroArch now? [y/N]"),
        "yes": _("y"),
        "open_yourself": _("Open RetroArch yourself when you want to play."),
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
