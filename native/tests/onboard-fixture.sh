#!/bin/sh
set -eu
bin=$(realpath "$1")
base=$(mktemp -d)
trap 'rm -rf -- "$base"' EXIT
mkdir "$base/project" "$base/outside" "$base/foreign"
r=$base/project
echo 'user owns this text' > "$r/AGENTS.md"
"$bin" init --root "$r" --dry-run --preset dev > "$base/preview"
test ! -e "$r/.qiming"
"$bin" init --root "$r" --goal '交付首版' --preset dev --hosts codex > "$base/first"
"$bin" init --root "$r" --goal 'do-not-replace' > "$base/again"
jq -e '.status=="ok" and (.result.already_initialized==true) and (.changed==[])' "$base/again"
grep -q 'user owns this text' "$r/AGENTS.md"
jq -e '.name=="交付首版"' "$r/.qiming/work/w-0001.json"
jq -e '.state=="ready"' "$r/.qiming/workspace.json"
jq -e '.collections.incidents.root=="project"' "$r/.qiming/profile.json"
test -e "$r/.agents/skills/qiming-user/SKILL.md"
test ! -e "$r/.qiming/qiming-user/scripts/qiming.py"
ln -s "$base/outside" "$base/foreign/.qiming"
if "$bin" init --root "$base/foreign"; then exit 1; fi
test -z "$(ls -A "$base/outside")"
