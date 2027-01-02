#!/bin/sh
# Linux build host; package the tested executable, installer and notices only.
set -eu
test "$#" -eq 3 || { echo 'Usage: package-linux.sh BINARY BLOOD_INSTALL_DIR OUTPUT_DIR' >&2; exit 2; }
case "$(uname -sm)" in 'Linux x86_64') ;; *) echo 'Only the Linux x86_64 artifact has been tested.' >&2; exit 2;; esac
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
exe=$1
compiler=$2
out=$3
"$root/native/tests/smoke.sh" "$exe"
if ! file "$exe" | grep -q 'ELF 64-bit.*x86-64'; then echo 'Not a Linux x86_64 ELF.' >&2; exit 2; fi
mkdir -p "$out"
out=$(CDPATH= cd -- "$out" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT HUP INT TERM
name=qiming-native-dev-linux-x86_64
mkdir -p "$d/$name/licenses"
install -m 755 "$exe" "$d/$name/qiming"
install -m 755 "$root/native/scripts/install.sh" "$root/native/scripts/install-release.sh" "$d/$name/"
cp "$root/native/README.md" "$d/$name/README.md"
cp "$root/LICENSE" "$d/$name/licenses/Qiming-MIT.txt"
cp "$root/reforge/LICENSE" "$d/$name/licenses/Reforge-MIT.txt"
for f in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do cp "$compiler/$f" "$d/$name/licenses/Blood-$f"; done
(cd "$d/$name" && sha256sum qiming install.sh install-release.sh README.md licenses/* > SHA256SUMS)
(cd "$d" && tar --sort=name --owner=0 --group=0 --numeric-owner --mtime='UTC 1970-01-01' -cf - "$name") | gzip -n > "$out/$name.tar.gz"
(cd "$out" && sha256sum "$name.tar.gz" > "$name.tar.gz.sha256" && cat "$name.tar.gz.sha256")
