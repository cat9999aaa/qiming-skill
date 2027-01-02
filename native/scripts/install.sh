#!/bin/sh
# Developer package: explicit local executable or the last verified rollback.
set -eu
test "$#" -ge 1 && test "$#" -le 2 || { echo 'Usage: install.sh BINARY|--rollback [PREFIX]' >&2; exit 2; }
QIMING_PREFIX=${2:-"$HOME/.local"}
export QIMING_PREFIX
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if test "$1" = --rollback; then exec sh "$here/install-release.sh" --rollback; fi
exec sh "$here/install-release.sh" --local-binary "$1"
