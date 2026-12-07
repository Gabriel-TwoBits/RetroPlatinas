#!/usr/bin/env bash
# Builds a libretro core from a pinned upstream commit into the cache and prints its path.
# Usage: build-core.sh <pcsx_rearmed|snes9x>
#
# A plan replays frame-exactly only on the core it was searched on, and the libretro buildbot
# serves only each core's latest nightly, so every core the plans use is built from its commit:
# pcsx_rearmed "r26 ff81ed1" (every Crash plan), snes9x "f79edac".
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"
cores_dir="${repo_root}/.cache/achievement-harness/cores"
build_jobs=4

core="${1:-}"
case "${core}" in
    pcsx_rearmed)
        commit="ff81ed17a15241d2f3730cdd7585b38e172532ca"
        tarball_sha256="23e0006435e66503e1b862daaf8a47cb6bee120f4ca82482c08ec129668a35c5"
        # Relative to the unpacked source: where to run make, with which makefile.
        make_dir="."
        makefile="Makefile.libretro"
        ;;
    snes9x)
        commit="f79edacc82d318420d463403b02bd7f4c2582566"
        tarball_sha256="eead7147caed7a4fd09d7f5bf37fedc5afae9fe96d1d376982a39d2d9becc706"
        make_dir="libretro"
        makefile="Makefile"
        ;;
    *)
        echo "usage: build-core.sh <pcsx_rearmed|snes9x>" >&2
        exit 2
        ;;
esac
short_commit="${commit:0:7}"
tarball_url="https://codeload.github.com/libretro/${core}/tar.gz/${commit}"
out="${cores_dir}/${core}-${short_commit}_libretro.so"

if [[ -f "${out}" ]]; then
    echo "${out}"
    exit 0
else
    :
fi

mkdir -p "${cores_dir}"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

curl -sSfL -o "${work}/source.tar.gz" "${tarball_url}"
echo "${tarball_sha256}  ${work}/source.tar.gz" | sha256sum --check --quiet
tar -xzf "${work}/source.tar.gz" -C "${work}"
build_dir="${work}/${core}-${commit}/${make_dir}"
# The tarball has no .git: the version the core reports (e.g. "r26 <commit>") is passed in.
make -C "${build_dir}" -f "${makefile}" -j"${build_jobs}" \
    GIT_VERSION="\" ${short_commit}\"" > "${work}/build.log" 2>&1 || {
    tail -n 40 "${work}/build.log" >&2
    exit 1
}
# A unique name in the cores directory: containers have their own PID namespaces, so `$$` may
# collide between two first uses at once.
partial="$(mktemp -p "${cores_dir}" "${core}-${short_commit}.XXXXXX")"
cp "${build_dir}/${core}_libretro.so" "${partial}"
mv "${partial}" "${out}"
echo "${out}"
