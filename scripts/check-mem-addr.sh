#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
vendor="${repo_root}/vendor/rcheevos"
checker_source="${repo_root}/scripts/check-mem-addr.c"
binary="${repo_root}/.cache/check-mem-addr"

# Containers that share .cache can start together: each builds into a file of its own and renames
# it over the binary, so none executes or overwrites a half-written one ("Text file busy").
if [[ "${CHECK_MEM_ADDR_REBUILD:-0}" == 1 || ! -x "${binary}" || "${checker_source}" -nt "${binary}" ]]; then
    mkdir -p "$(dirname "${binary}")"
    partial="$(mktemp "${binary}.XXXXXX")"
    trap 'rm -f "${partial}"' EXIT
    cc -O0 -o "${partial}" \
        "${checker_source}" \
        "${vendor}"/src/rcheevos/*.c \
        "${vendor}"/src/rhash/md5.c \
        "${vendor}"/src/rc_util.c \
        "${vendor}"/src/rc_compat.c \
        "${vendor}"/src/rc_version.c \
        -I"${vendor}/include" -I"${vendor}/src" -I"${vendor}/src/rcheevos" \
        -lm
    chmod a+rx "${partial}"
    mv -f "${partial}" "${binary}"
else
    : # the binary is current
fi

exec "${binary}" "$@"
