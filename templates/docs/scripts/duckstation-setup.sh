{% autoescape off %}#!/bin/sh
# Points DuckStation's achievements at RetroPlatinas, or, with --undo, back at RetroAchievements.
#
# What it does, and nothing else:
#   1. Finds DuckStation's settings.ini (or uses the path given as an argument).
#   2. Stops if DuckStation is open, since DuckStation would overwrite the change.
#   3. Copies settings.ini to settings.ini.retroplatinas-backup-<date> beside it.
#   4. In the [Cheevos] section, sets "Host = <this site>" (or, with --undo, removes Host) and
#      removes the saved login (Username, Token, AvatarURL, LoginTimestamp): DuckStation sends
#      that token to whatever server Host names, and one account's token means nothing to the
#      other server.
#   5. Offers to open DuckStation.
#
# Usage: sh retroplatinas-duckstation.sh [--undo] [path/to/settings.ini]
set -eu

SERVER_URL={{ server_url }}
REMOVED_KEYS='Host {{ login_keys }}'
# How deep under the home folder to look for a DuckStation AppImage.
APPIMAGE_SEARCH_DEPTH=3

MSG_UNSUPPORTED={{ messages.unsupported }}
MSG_NOT_FOUND={{ messages.not_found }}
MSG_RUNNING={{ messages.running }}
MSG_USING={{ messages.using }}
MSG_BACKUP={{ messages.backup }}
MSG_DONE={{ messages.done }}
MSG_UNDONE={{ messages.undone }}
MSG_OPEN_PROMPT={{ messages.open_prompt }}
MSG_YES={{ messages.yes }}
MSG_OPEN_YOURSELF={{ messages.open_yourself }}

say() {
    printf '%s\n' "$1"
}

fail() {
    say "$1" >&2
    exit 1
}

undo=0
settings=''
for argument in "$@"; do
    case "$argument" in
        --undo) undo=1 ;;
        *) settings=$argument ;;
    esac
done

system=$(uname -s)
case "$system" in
    Linux | Darwin) ;;
    *) fail "$MSG_UNSUPPORTED" ;;
esac

# The DuckStation AppImage under the home folder, if there is one.
find_appimage() {
    if [ "$system" = Linux ] && command -v find >/dev/null 2>&1; then
        find "$HOME" -maxdepth "$APPIMAGE_SEARCH_DEPTH" -type f -iname '*duckstation*.appimage' \
            2>/dev/null | head -n 1
    else
        :
    fi
}

# DuckStation's own order: a settings.ini or portable.txt beside the program makes it portable;
# otherwise $XDG_CONFIG_HOME/duckstation when that is an absolute path, else
# ~/.local/share/duckstation on Linux, and ~/Library/Application Support/DuckStation on macOS.
find_settings() {
    appimage=$(find_appimage)
    if [ -n "$appimage" ]; then
        beside=$(dirname "$appimage")
    else
        beside=''
    fi
    if [ -n "$beside" ] && { [ -f "$beside/settings.ini" ] || [ -f "$beside/portable.txt" ]; }; then
        say "$beside/settings.ini"
    elif [ "$system" = Darwin ]; then
        say "$HOME/Library/Application Support/DuckStation/settings.ini"
    else
        case "${XDG_CONFIG_HOME:-}" in
            /*) say "$XDG_CONFIG_HOME/duckstation/settings.ini" ;;
            *) say "$HOME/.local/share/duckstation/settings.ini" ;;
        esac
    fi
}

duckstation_running() {
    if command -v pgrep >/dev/null 2>&1; then
        pgrep -i -x 'duckstation(-qt)?' >/dev/null 2>&1
    else
        # Nothing to ask; the backup still keeps the previous settings.
        return 1
    fi
}

if [ -z "$settings" ]; then
    settings=$(find_settings)
else
    :
fi
[ -f "$settings" ] || fail "$MSG_NOT_FOUND"
if duckstation_running; then
    fail "$MSG_RUNNING"
else
    :
fi
say "$MSG_USING $settings"

stamp=$(date +%Y%m%d-%H%M%S)
backup="$settings.retroplatinas-backup-$stamp"
# Two runs in the same second must not overwrite the first backup.
copy=1
while [ -e "$backup" ]; do
    copy=$((copy + 1))
    backup="$settings.retroplatinas-backup-$stamp-$copy"
done
cp -p "$settings" "$backup"
say "$MSG_BACKUP $backup"

# Rewrites [Cheevos] without Host and the login, then adds the new Host at the end of the
# section, or a new [Cheevos] section when the file has none.
edited="$settings.retroplatinas-new"
awk -v host="$SERVER_URL" -v undo="$undo" -v removed="$REMOVED_KEYS" '
    BEGIN {
        count = split(removed, keys, " ")
        for (i = 1; i <= count; i++) drop[keys[i]] = 1
    }
    function add_host() {
        if (!undo && !added) {
            print "Host = " host
            added = 1
        }
    }
    # Blank lines in [Cheevos] wait for the next key, so Host lands before the gap between
    # sections.
    function flush_blanks() {
        printf "%s", held
        held = ""
    }
    /^[ \t]*\[/ {
        if (in_cheevos) add_host()
        flush_blanks()
        section = $0
        gsub(/^[ \t]*\[|\][ \t\r]*$/, "", section)
        in_cheevos = (section == "Cheevos")
        if (in_cheevos) found = 1
        print
        next
    }
    in_cheevos && /^[ \t\r]*$/ {
        held = held $0 "\n"
        next
    }
    in_cheevos {
        key = $0
        sub(/=.*/, "", key)
        gsub(/^[ \t]+|[ \t\r]+$/, "", key)
        if (key in drop) next
        flush_blanks()
    }
    { print }
    END {
        if (in_cheevos) add_host()
        flush_blanks()
        if (!found && !undo) {
            print ""
            print "[Cheevos]"
            add_host()
        }
    }
' "$settings" >"$edited"
mv "$edited" "$settings"

if [ "$undo" -eq 1 ]; then
    say "$MSG_UNDONE"
else
    say "$MSG_DONE"
fi

# Asks only when someone is at the terminal to answer.
if [ -t 0 ]; then
    printf '%s ' "$MSG_OPEN_PROMPT"
    read -r answer || answer=''
    answer=$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')
    if [ "$answer" = "$MSG_YES" ] && [ "$system" = Darwin ]; then
        open -a DuckStation
    elif [ "$answer" = "$MSG_YES" ] && [ -n "$(find_appimage)" ]; then
        nohup "$(find_appimage)" >/dev/null 2>&1 &
    elif [ "$answer" = "$MSG_YES" ]; then
        say "$MSG_OPEN_YOURSELF"
    else
        :
    fi
else
    :
fi
{% endautoescape %}