{% autoescape off %}#!/bin/sh
# Points RetroArch's achievements at RetroPlatinas, or, with --undo, back at RetroAchievements.
#
# What it does, and nothing else:
#   1. Finds RetroArch's retroarch.cfg (or uses the path given as an argument).
#   2. Stops if RetroArch is open, since RetroArch would overwrite the change when it closes.
#   3. Copies retroarch.cfg, and retroarch-keychain.cfg beside it when there is one, to
#      <file>.retroplatinas-backup-<date>.
#   4. In retroarch.cfg, sets cheevos_custom_host to this site and cheevos_enable to "true"
#      (with --undo, empties cheevos_custom_host). In both files, empties the saved login
#      (cheevos_username, cheevos_password, cheevos_token): RetroArch sends that token to whatever
#      server cheevos_custom_host names, and one account's token means nothing to the other
#      server.
#   5. Offers to open RetroArch.
#
# Usage: sh retroplatinas-retroarch.sh [--undo] [path/to/retroarch.cfg]
set -eu

SERVER_URL={{ server_url }}
LOGIN_KEYS='{{ login_keys }}'
# RetroArch keeps the login here, beside retroarch.cfg, from the release after 1.22.
KEYCHAIN_NAME=retroarch-keychain.cfg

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
config=''
for argument in "$@"; do
    case "$argument" in
        --undo) undo=1 ;;
        *) config=$argument ;;
    esac
done

system=$(uname -s)
case "$system" in
    Linux | Darwin) ;;
    *) fail "$MSG_UNSUPPORTED" ;;
esac

# RetroArch's own order on macOS and Linux, then where the Flatpak and the Snap keep theirs.
# Prints the first that exists, or nothing.
find_config() {
    if [ "$system" = Darwin ]; then
        set -- "$HOME/Library/Application Support/RetroArch/config/retroarch.cfg"
    else
        case "${XDG_CONFIG_HOME:-}" in
            /*) set -- "$XDG_CONFIG_HOME/retroarch/retroarch.cfg" ;;
            *) set -- "$HOME/.config/retroarch/retroarch.cfg" ;;
        esac
        set -- "$@" \
            "$HOME/.retroarch.cfg" \
            "$HOME/.var/app/org.libretro.RetroArch/config/retroarch/retroarch.cfg" \
            "$HOME/snap/retroarch/current/.config/retroarch/retroarch.cfg"
    fi
    for candidate in "$@"; do
        if [ -f "$candidate" ]; then
            say "$candidate"
            return 0
        else
            :
        fi
    done
    # None exists: nothing printed.
    return 0
}

retroarch_running() {
    if command -v pgrep >/dev/null 2>&1; then
        pgrep -i -x retroarch >/dev/null 2>&1
    else
        # Nothing to ask; the backup still keeps the previous settings.
        return 1
    fi
}

backup_of() {
    stamp=$(date +%Y%m%d-%H%M%S)
    backup="$1.retroplatinas-backup-$stamp"
    # Two runs in the same second must not overwrite the first backup.
    copy=1
    while [ -e "$backup" ]; do
        copy=$((copy + 1))
        backup="$1.retroplatinas-backup-$stamp-$copy"
    done
    cp -p "$1" "$backup"
    say "$MSG_BACKUP $backup"
}

# Empties the login keys the file holds. With main=1 (retroarch.cfg) also sets the host and turns
# achievements on, adding those lines at the end when the file has none.
edit_file() {
    edited="$1.retroplatinas-new"
    awk -v main="$2" -v undo="$undo" -v host="$SERVER_URL" -v login="$LOGIN_KEYS" '
        BEGIN {
            count = split(login, keys, " ")
            for (i = 1; i <= count; i++) emptied[keys[i]] = 1
            if (main && undo) {
                order[++wanted] = "cheevos_custom_host"
                value["cheevos_custom_host"] = ""
            } else if (main) {
                order[++wanted] = "cheevos_custom_host"
                value["cheevos_custom_host"] = host
                order[++wanted] = "cheevos_enable"
                value["cheevos_enable"] = "true"
            } else {
                # The keychain: only its login is emptied.
                wanted = 0
            }
        }
        {
            key = $0
            sub(/=.*/, "", key)
            gsub(/^[ \t]+|[ \t]+$/, "", key)
            if (index($0, "=") == 0) {
                print
            } else if (key in value) {
                print key " = \"" value[key] "\""
                written[key] = 1
            } else if (key in emptied) {
                print key " = \"\""
            } else {
                print
            }
        }
        END {
            for (i = 1; i <= wanted; i++) {
                if (order[i] in written) {
                    continue
                } else {
                    print order[i] " = \"" value[order[i]] "\""
                }
            }
        }
    ' "$1" >"$edited"
    mv "$edited" "$1"
}

if [ -z "$config" ]; then
    config=$(find_config)
else
    :
fi
[ -n "$config" ] && [ -f "$config" ] || fail "$MSG_NOT_FOUND"
if retroarch_running; then
    fail "$MSG_RUNNING"
else
    :
fi
say "$MSG_USING $config"
keychain="$(dirname "$config")/$KEYCHAIN_NAME"

backup_of "$config"
edit_file "$config" 1
if [ -f "$keychain" ]; then
    backup_of "$keychain"
    edit_file "$keychain" 0
else
    :
fi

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
        open -a RetroArch
    elif [ "$answer" = "$MSG_YES" ] && command -v retroarch >/dev/null 2>&1; then
        nohup retroarch >/dev/null 2>&1 &
    elif [ "$answer" = "$MSG_YES" ] && command -v flatpak >/dev/null 2>&1 &&
        flatpak info org.libretro.RetroArch >/dev/null 2>&1; then
        nohup flatpak run org.libretro.RetroArch >/dev/null 2>&1 &
    elif [ "$answer" = "$MSG_YES" ]; then
        say "$MSG_OPEN_YOURSELF"
    else
        :
    fi
else
    :
fi
{% endautoescape %}
