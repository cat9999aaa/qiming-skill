#!/bin/sh
# Published alongside the binary as the release asset "install.sh".
# Default: latest stable official repository release, installed into ~/.local/bin.
set -eu
case "$(uname -s)/$(uname -m)" in Linux/x86_64) :;; *) echo 'No verified binary for this OS/architecture. Linux x86_64 (glibc) is the currently tested target.' >&2; exit 2;; esac
glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || { echo 'This Linux build requires glibc 2.36 or newer.' >&2; exit 2; }
# Compare numeric components; lexical comparison would mistake 2.9 for a new version.
if ! printf '%s\n' "$glibc" | awk '$1=="glibc" && $2 ~ /^[0-9]+\.[0-9]+(\.[0-9]+)?$/ {split($2,v,"."); if(v[1]+0>2 || (v[1]+0==2 && v[2]+0>=36)) ok=1} END {exit !ok}'; then
    printf 'Unsupported C library (%s). This release requires glibc 2.36 or newer; no system libraries were changed.\n' "$glibc" >&2
    exit 2
fi
prefix=${QIMING_PREFIX:-"$HOME/.local"}
case "$prefix" in /*) :;; *) echo 'QIMING_PREFIX must be an absolute path.' >&2; exit 2;; esac
name=qiming-linux-x86_64
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT HUP INT TERM
if test "$#" -eq 2 && test "$1" = '--local-assets'; then
    cp "$2/$name" "$2/$name.sha256" "$2/qiming-NOTICES.txt" "$2/qiming-NOTICES.txt.sha256" "$d/"
elif test "$#" -eq 0; then
    base='https://github.com/cat9999aaa/qiming-skill/releases/latest/download'
    if test -n "${QIMING_RELEASE_TAG:-}"; then
        case "$QIMING_RELEASE_TAG" in *[!a-zA-Z0-9._-]*|.|..) echo 'Invalid release tag.' >&2; exit 2;; esac
        base="https://github.com/cat9999aaa/qiming-skill/releases/download/$QIMING_RELEASE_TAG"
    fi
    for f in "$name" "$name.sha256" qiming-NOTICES.txt qiming-NOTICES.txt.sha256; do curl -fsSL --proto '=https' --proto-redir '=https' "$base/$f" -o "$d/$f"; done
else
    echo 'Usage: install.sh [--local-assets DIR]' >&2; exit 2
fi
for asset in "$name" qiming-NOTICES.txt; do
    expected=$(awk -v n="$asset" 'NR==1 && NF==2 && $2==n && length($1)==64 && $1 !~ /[^0-9a-f]/ {s=$1} END {if (NR!=1 || !s) exit 1; print s}' "$d/$asset.sha256")
    observed=$(sha256sum "$d/$asset" | cut -d' ' -f1)
    test "$observed" = "$expected" || { echo 'Checksum mismatch; nothing installed.' >&2; exit 1; }
done
chmod 755 "$d/$name"
version=$("$d/$name" --version)
case "$version" in qiming-native\ *) :;; *) echo 'Unexpected executable; nothing installed.' >&2; exit 1;; esac
mkdir -p "$prefix/bin" "$prefix/share/qiming"
stage=$(mktemp "$prefix/bin/.qiming.XXXXXXXX")
trap 'rm -f "$stage"; rm -rf "$d"' EXIT HUP INT TERM
docs=$(mktemp "$prefix/share/qiming/.notices.XXXXXXXX")
trap 'rm -f "$stage" "$docs"; rm -rf "$d"' EXIT HUP INT TERM
install -m 644 "$d/qiming-NOTICES.txt" "$docs"
mv -f "$docs" "$prefix/share/qiming/NOTICES.txt"
install -m 755 "$d/$name" "$stage"
mv -f "$stage" "$prefix/bin/qiming"
printf '%s\nInstalled: %s\nTry: %s --help\n' "$version" "$prefix/bin/qiming" "$prefix/bin/qiming"
