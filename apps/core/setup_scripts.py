"""The scripts that point a player's emulator at this site, linked from the getting started
guide.

Each script is rendered for the request: this site's address and the messages in the reader's
language are filled in, quoted for the script's shell, so the downloaded file is complete and
readable as is.
"""

import shlex
from dataclasses import dataclass

from django.http import HttpResponse
from django.template.loader import render_to_string

# PowerShell 5.1, the one Windows ships, reads a script without a byte order mark as the system's
# ANSI code page, which garbles accented messages.
UTF8_BOM = "﻿"
SH_CONTENT_TYPE = "text/x-shellscript; charset=utf-8"
PS1_CONTENT_TYPE = "text/plain; charset=utf-8"


@dataclass(frozen=True)
class SetupScript:
    template: str
    filename: str
    content_type: str
    quote: object
    prefix: str = ""


def powershell_quote(text):
    """`text` as a PowerShell single-quoted literal, where only `'` is special."""
    return "'" + text.replace("'", "''") + "'"


def shell_script(template, filename):
    return SetupScript(template, filename, SH_CONTENT_TYPE, shlex.quote)


def powershell_script(template, filename):
    return SetupScript(template, filename, PS1_CONTENT_TYPE, powershell_quote, UTF8_BOM)


def server_url(request):
    """The address an emulator needs as its achievements server: this site's origin, scheme
    included (DuckStation falls back to http without one), no trailing slash."""
    return request.build_absolute_uri("/").rstrip("/")


def script_response(request, script, messages, **context):
    """`script` rendered for the request, as a download: `messages` maps each name to its text,
    which the template gets quoted, beside the quoted `server_url` and `context` as is."""
    body = script.prefix + render_to_string(
        script.template,
        {
            "server_url": script.quote(server_url(request)),
            "messages": {key: script.quote(text) for key, text in messages.items()},
            **context,
        },
    )
    response = HttpResponse(body, content_type=script.content_type)
    response["Content-Disposition"] = f'attachment; filename="{script.filename}"'
    return response
