#!/bin/sh
# Development/release verification only. The shipped CLI has no Python dependency.
set -eu
test "$#" -eq 1 || { echo 'Usage: verify-native.sh /path/to/qiming' >&2; exit 2; }
binary=$(realpath "$1")
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$root"
python=${QIMING_TEST_PYTHON:-python3}
ref=$root/skills/qiming/scripts/qiming.py
"$python" -c 'import pytest, yaml'
"$root/native/tests/smoke.sh" "$binary"
sh native/tests/onboard-fixture.sh "$binary"
"$python" native/tests/workspace_parity.py "$binary" "$ref"
"$python" native/tests/onboard_interop.py "$binary"
"$python" native/tests/onboard_binding_interop.py "$binary"
"$python" native/tests/onboard_upgrade_interop.py "$binary"
"$python" native/tests/worklog_parity.py "$binary" "$ref"
"$python" native/tests/lifecycle_parity.py "$binary" "$ref"
"$python" native/tests/transactions_parity.py "$binary" "$ref"
"$python" native/tests/portability_parity.py "$binary"
"$python" native/tests/locks_parity.py "$binary" "$ref"
"$python" native/tests/reforge_parity.py "$binary" --unified
"$python" native/tests/refine_parity.py "$binary"
(cd native && "${BLOOD_BIN:-blood}" --db "${QIMING_BUILD_DIR:-$root/native/build}/store" test)
"$python" -m pytest -q
