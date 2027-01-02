#!/bin/sh
# Produce standalone GitHub Release assets, but never publish or create a tag here.
set -eu
test "$#" -eq 3 || { echo 'Usage: release-assets.sh BINARY OUTPUT_DIR BLOOD_INSTALL_DIR' >&2; exit 2; }
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
exe=$(realpath "$1")
mkdir -p "$2"
out=$(CDPATH= cd -- "$2" && pwd)
"$root/native/tests/smoke.sh" "$exe"
"$root/native/scripts/check-linux-abi.sh" "$exe"
file "$exe" | grep -q 'ELF 64-bit.*x86-64' || { echo 'Wrong architecture.' >&2; exit 2; }
install -m 755 "$exe" "$out/qiming-linux-x86_64"
install -m 755 "$root/native/scripts/install-release.sh" "$out/install.sh"
(cd "$out" && sha256sum qiming-linux-x86_64 > qiming-linux-x86_64.sha256 && sha256sum install.sh > install.sh.sha256)
{
    for f in "$root/LICENSE" "$root/reforge/LICENSE"; do
        printf '%s\n' "=== ${f#"$root/"} ==="; cat "$f"; printf '\n'
    done
    for f in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
        printf '%s\n' "=== Blood: $f ==="; cat "$3/$f"; printf '\n'
    done
} > "$out/qiming-NOTICES.txt"
(cd "$out" && sha256sum qiming-NOTICES.txt > qiming-NOTICES.txt.sha256)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT HUP INT TERM
QIMING_PREFIX="$tmp/prefix" sh "$out/install.sh" --local-assets "$out"
env -i HOME="$tmp" PATH=/nonexistent "$tmp/prefix/bin/qiming" --lang en --help >/dev/null
test -s "$tmp/prefix/share/qiming/NOTICES.txt"
test -x "$tmp/prefix/share/qiming/install.sh"
cmp "$out/install.sh" "$tmp/prefix/share/qiming/install.sh"
cmp "$out/qiming-NOTICES.txt" "$tmp/prefix/share/qiming/NOTICES.txt"
cp "$out/qiming-linux-x86_64" "$out/qiming-linux-x86_64.sha256" "$out/qiming-NOTICES.txt" "$out/qiming-NOTICES.txt.sha256" "$out/install.sh" "$out/install.sh.sha256" "$tmp"
printf X >> "$tmp/qiming-linux-x86_64"
if QIMING_PREFIX="$tmp/no-install" sh "$out/install.sh" --local-assets "$tmp"; then echo 'Accepted wrong binary.' >&2; exit 1; fi
test ! -e "$tmp/no-install/bin/qiming"
# A too-old glibc must fail before downloading assets or creating the prefix.
mkdir "$tmp/fake-bin"
printf '#!/bin/sh\nprintf "%%s\\n" "$QIMING_TEST_LIBC"\n' > "$tmp/fake-bin/getconf"
chmod 755 "$tmp/fake-bin/getconf"
for old in "glibc 2.9" "glibc 2.35" "unknown"; do
    if QIMING_TEST_LIBC="$old" PATH="$tmp/fake-bin:$PATH" QIMING_PREFIX="$tmp/unsupported" sh "$out/install.sh" --local-assets "$out" >"$tmp/unsupported.log" 2>&1; then echo "Accepted unsupported platform: $old" >&2; exit 1; fi
    grep -q 'requires glibc 2.36 or newer' "$tmp/unsupported.log"
    test ! -e "$tmp/unsupported"
done
echo 'PASS: release assets install verified locally; corrupt asset and unsupported libc refused.'
