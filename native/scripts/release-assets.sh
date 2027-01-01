#!/bin/sh
# Produce standalone GitHub Release assets, but never publish or create a tag here.
set -eu
test "$#" -eq 2 || { echo 'Usage: release-assets.sh BINARY OUTPUT_DIR' >&2; exit 2; }
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
exe=$(realpath "$1")
mkdir -p "$2"
out=$(CDPATH= cd -- "$2" && pwd)
"$root/native/tests/smoke.sh" "$exe"
file "$exe" | grep -q 'ELF 64-bit.*x86-64' || { echo 'Wrong architecture.' >&2; exit 2; }
install -m 755 "$exe" "$out/qiming-linux-x86_64"
install -m 755 "$root/native/scripts/install-release.sh" "$out/install.sh"
(cd "$out" && sha256sum qiming-linux-x86_64 > qiming-linux-x86_64.sha256 && sha256sum install.sh > install.sh.sha256)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT HUP INT TERM
QIMING_PREFIX="$tmp/prefix" sh "$out/install.sh" --local-assets "$out"
env -i HOME="$tmp" PATH=/nonexistent "$tmp/prefix/bin/qiming" --lang en --help >/dev/null
cp "$out/qiming-linux-x86_64" "$out/qiming-linux-x86_64.sha256" "$tmp"
printf X >> "$tmp/qiming-linux-x86_64"
if QIMING_PREFIX="$tmp/no-install" sh "$out/install.sh" --local-assets "$tmp"; then echo 'Accepted wrong binary.' >&2; exit 1; fi
test ! -e "$tmp/no-install/bin/qiming"
echo 'PASS: release assets install verified locally; corrupt asset refused.'
