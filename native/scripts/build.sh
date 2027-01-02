#!/bin/sh
# Build the portable native executable from this checkout; never run an external installer.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
builddir=${QIMING_BUILD_DIR:-"$root/native/build"}
mkdir -p "$builddir"
builddir=$(CDPATH= cd -- "$builddir" && pwd)
cd "$root/native"
# No interpreter is needed to verify the generated Blood declarations.
version=$(awk 'NR!=1 {exit 1} {sub(/\r$/,""); print}' VERSION)
num='(0|[1-9][0-9]*)'
id='[0-9A-Za-z-]+'
printf '%s\n' "$version" | LC_ALL=C grep -Eq "^$num\\.$num\\.$num(-$id(\\.$id)*)?(\\+$id(\\.$id)*)?$" ||
    { echo 'Invalid native/VERSION' >&2; exit 1; }
case "${version%%+*}" in
    *-*) pre=${version%%+*}; pre=${pre#*-}
         if printf '%s\n' "$pre" | grep -Eq '(^|[.])0[0-9]+([.]|$)'; then echo 'Invalid prerelease' >&2; exit 1; fi;;
esac
pkg=$(awk '/^    version:/ {sub(/\r$/,"");print}' package.blood)
main=$(awk '/^pub fn native_version\(/ {sub(/\r$/,"");print}' src/main.blood)
if test "$pkg" != "    version: \"$version\"" || test "$main" != "pub fn native_version() -> str { \"$version\" }"; then
    echo 'Version drift. Refresh the Blood declarations with native/tools/sync_version.py.' >&2
    exit 1
fi
BLOOD_CPU=${BLOOD_CPU:-generic}
BLOOD_TOOLCHAIN_AUTO=0
export BLOOD_CPU BLOOD_TOOLCHAIN_AUTO
blood=${BLOOD_BIN:-blood}
"$blood" --db "$builddir/store" check
"$blood" --db "$builddir/store" build qiming_native.main --release --opt z -o "$builddir/qiming"
banner=$("$builddir/qiming" --version)
test "$banner" = "qiming-native $version" || { echo 'Unexpected executable version' >&2; exit 1; }
printf '%s\n' "$banner"
