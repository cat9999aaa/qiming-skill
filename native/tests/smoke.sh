#!/bin/sh
# Test the installed program with no Python, npm, Blood compiler, or shell on its PATH.
set -eu
test "$#" -eq 1 || { echo 'Usage: smoke.sh /absolute/path/to/qiming' >&2; exit 2; }
exe=$1
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
sh "$root/native/scripts/install.sh" "$exe" "$tmp/prefix" >/dev/null
run() { env -i HOME="$tmp" PATH=/nonexistent "$tmp/prefix/bin/qiming" "$@"; }
test "$(run --version)" = "qiming-native $(cat "$root/native/VERSION")"
for lang in zh-CN zh-TW en ja; do
    run --lang "$lang" --help > "$tmp/$lang" && grep -q 'qiming reforge compare' "$tmp/$lang"
    for cmd in init log version check-update rules; do run --lang="$lang" "$cmd" --help > "$tmp/cmd-$lang-$cmd"; grep -q "qiming $cmd" "$tmp/cmd-$lang-$cmd"; done
done
grep -q '既存プロジェクト' "$tmp/cmd-ja-init" && grep -q 'existing project' "$tmp/cmd-en-init" && grep -q '已有项目' "$tmp/cmd-zh-CN-init" && grep -q '現有專案' "$tmp/cmd-zh-TW-init"
grep -q '啟明' "$tmp/zh-TW" && grep -q '启明' "$tmp/zh-CN" && grep -q 'プロジェクト' "$tmp/ja" && grep -q 'project' "$tmp/en"
if run --lang xx --help >/dev/null 2>&1; then exit 1; fi
if run bogus >/dev/null 2>&1; then exit 1; fi
if printf '%s\n' 'bad json' | run rules audit-registry 2027-01-01 >/dev/null 2>&1; then exit 1; fi
printf '%s\n' '[{"id":"a","kind":"preference","scope":"test","key":"format","value":"json"},{"id":"b","kind":"preference","scope":"test","key":"format","value":"json"}]' | run rules audit-registry 2027-01-01 > "$tmp/result"
grep -q '"redundant_keys":\[{' "$tmp/result"
test "$(printf '%s\n' '[{"model":"A","baseline":{"cases":"k","passed":0,"total":1,"elapsed_ns":1},"candidate":{"cases":"k","passed":1,"total":1,"elapsed_ns":9}}]' | run reforge compare)" = candidate
test "$(printf '%s\n' '[{"model":"A","baseline":{"cases":"k","passed":1,"total":1,"elapsed_ns":9},"candidate":{"cases":"k","passed":0,"total":1,"elapsed_ns":1}}]' | run reforge compare)" = baseline
run reforge loop demo > "$tmp/learning"
grep -q '"promoted":true' "$tmp/learning"
grep -q '"load":"pinned"' "$tmp/learning"
run --lang ja reforge --help | grep -q '煉峰'
printf '%s\n' '{"protocol":"qiming.tool/1","request_id":"install","op":"version","args":{}}' | run --stdin > "$tmp/version"
grep -q '"request_id":"install","status":"ok"' "$tmp/version"
run reforge audit "$root/reforge/examples/events.jsonl" > "$tmp/observations"
grep -q '"duplicate_workflow_requests":1' "$tmp/observations"
printf 'PASS: native installation, four languages, invalid input, duplicate-rule detection, verified win and regression.\n'
