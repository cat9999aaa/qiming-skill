#!/bin/sh
# Build the portable native executable from this checkout; never run an external installer.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
builddir=${QIMING_BUILD_DIR:-"$root/native/build"}
mkdir -p "$builddir"
builddir=$(CDPATH= cd -- "$builddir" && pwd)
cd "$root/native"
BLOOD_CPU=${BLOOD_CPU:-generic}
BLOOD_TOOLCHAIN_AUTO=0
export BLOOD_CPU BLOOD_TOOLCHAIN_AUTO
blood=${BLOOD_BIN:-blood}
"$blood" --db "$builddir/store" check
"$blood" --db "$builddir/store" build qiming_native.main --release -o "$builddir/qiming"
"$builddir/qiming" --version
