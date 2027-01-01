#!/bin/sh
# Usage: ./install.sh /path/to/qiming [prefix]; default ~/.local/bin/qiming.
set -eu
test "$#" -ge 1 && test "$#" -le 2 || { echo 'Usage: install.sh BINARY [PREFIX]' >&2; exit 2; }
src=$1
prefix=${2:-"$HOME/.local"}
case "$prefix" in /*) ;; *) echo 'Use an absolute prefix.' >&2; exit 2 ;; esac
test -f "$src" && test -x "$src" || { echo 'Executable not found.' >&2; exit 1; }
version=$("$src" --version)
case "$version" in qiming-native\ *) ;; *) echo 'Not a Qiming native executable.' >&2; exit 1 ;; esac
mkdir -p "$prefix/bin"
stage=$(mktemp "$prefix/bin/.qiming.XXXXXXXX")
trap 'rm -f "$stage"' EXIT HUP INT TERM
install -m 755 "$src" "$stage"
mv -f "$stage" "$prefix/bin/qiming"
printf '%s\n%s\n' "$version" "$prefix/bin/qiming"
