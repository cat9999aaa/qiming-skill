# Qiming Blood core (early parity candidate)

Pin official Blood v0.0.28. First port: typed rule disposition, with date and active-state input. No private project data. The Python implementation is the reference and continues to own the real workspace until feature parity and real project comparison are demonstrated.

Verified on Linux x86_64: official archive SHA-256 verified, compiler --version reported 0.0.28. Four VM and four native cases passed with Clang 19.1.7; check passed and lint reported zero findings. The native CLI checks Gregorian calendar dates at the boundary (zero expiry means absent; an inactive record skips expiry validation). The Python standard-library black-box oracle reproduced 36 of 72 invalid or boundary cases on the earlier binary, and all 72 cases pass on the updated native binary. Native inference or application performance has not been measured. This is not a full port, and the rule normalization/registry, transaction and recovery interfaces remain to be implemented.

`cd blood-core; blood check; blood test --engine vm; blood lint`

For actual native launch, install the official compiler and Clang >=16, then run `blood build --release -o qiming-rule`. Run `python3 check_date_boundary.py ./qiming-rule` to verify the date boundary on the resulting native executable. Compare equivalent operations against existing Python and real, private project worktrees. Do not publish their sources in this public repo.

The native `classify-values` subcommand accepts canonical JSON strings for **one pre-grouped (scope, key)**. It sorts and compares exact values, returning `none`, `conflict`, `redundant` or `both`. Run `python3 check_group_values.py ./qiming-rule` to compare against the actual Python audit. This is not yet a native JSON registry, scope/key grouping, evidence audit or transaction engine. No performance or real-project race claim is made.

The new native `audit-groups` subcommand accepts a JSON array of normalized rows (`id`, `scope`, `key`, `value` as a canonical JSON **string**, `included` as a boolean). Pass one JSON argument or pipe the JSON via stdin. It validates unique IDs, including excluded rows, and rejects empty/whitespace-only ID, scope and key while preserving the original spelling. Blood itself groups exact `(scope, key)` pairs in their first appearance order, keeping original member ID order and returning `conflicting_keys` and `redundant_keys` as JSON. `included` still comes from the reference lifecycle filter; this is not a raw registry parser or a replacement for the Python engine. It does not canonicalize arbitrary values, audit evidence, or update workspace files.

Run `python3 check_scope_groups.py ./qiming-rule` against the actual Python `audit_constraints` oracle. The checks include noncontiguous groups, ambiguous delimiters, Unicode, differing JSON value types, inactive/expired rows, repeated IDs, whitespace edge cases, bad normalized input and a 2,000-row stdin input. Linux native result: all 114 cases passed; the native suite has 10 passing cases. The earlier executable rejected all 40 valid grouping cases in the initial 47-case suite; the initial new implementation still disagreed on two Unicode whitespace-only cases before parity was fixed. The large input is a correctness test, not a benchmark. Real project/agent race results and full native compatibility remain unmeasured.

The native `audit-lifecycle <as_of>` subcommand now consumes the raw JSON registry on stdin. It validates each record and unique ID (including inactive records), recognizes Python-compatible calendar and ISO week-date spellings, filters inactive and expired temporary rules, and returns `included_ids`, `expired_temporary`, `review_hard` and `missing_evidence` in source order. Evidence uses JSON truthiness; non-string inactive status values are ignored as in the reference. Registry JSON must be valid standard JSON. The raw values are not yet canonicalized or passed to `audit-groups` by Blood, and this command does not audit startup/convention text, mutate files, or perform transactions.

Run `python3 check_raw_lifecycle.py ./qiming-rule` to compare actual Python audit output. The Linux native oracle exercises 871 cases, including year boundaries, compact and ISO week forms, invalid schema, evidence values, duplicate JSON keys and malformed input. This is behavioral evidence, not a performance benchmark; full parity, cross-platform native builds and real project/model races remain open.

The separate `audit-registry <as_of>` subcommand combines native raw-registry
validation/lifecycle and native grouping. It consumes a raw standard-JSON
registry on stdin and returns the five registry findings from the Python audit
(`expired_temporary`, `review_hard`, `missing_evidence`, `conflicting_keys`,
`redundant_keys`). Grouping uses a length-delimited, type-tagged internal
fingerprint: decoded object keys are sorted and last-wins, array order matters,
integral lexemes retain arbitrary precision (except integral -0 = 0), and
floating values are compared in binary64 with signed zero retained. It does not
render the Python JSON canonical string or expose the fingerprint. This is
registry parity for supported standard JSON, not startup/conventions parsing,
transaction/recovery logic, or the full Python audit envelope.

Run `python3 check_raw_registry.py ./qiming-rule` for actual Python-audit
equivalence: nested arrays/objects, mixed types, duplicate object keys,
numeric overflow and underflow, whitespace, lifecycle/order interactions and a
2,000-row registry. The original binary lacks the new command: 870 of 883
cases fail; the new native binary passes all 883 (including 500 seeded decimal
parsing comparisons). Larger correctness fixtures
are not performance benchmarks.

Raw CLI input policy (still a candidate, not the default workspace path):
`audit-registry` and `audit-lifecycle` now preserve the reference CPython JSON
integer conversion setting, rather than silently accepting a document the
reference rejects. It reads `PYTHONINTMAXSTRDIGITS` (default 4300, explicit 0
unlimited, positive values 640 through 2147483647); every integral numeral,
including inactive, ignored and overwritten duplicate-key fields, is checked.
Floating numerals are not counted against this setting. A caller which uses
Python's `-X int_max_str_digits` or `sys.set_int_max_str_digits` must explicitly
forward the effective value to the native process when checking parity.

The existing Blood JSON parser's 128-container budget remains unchanged.
Unpaired UTF-16 surrogate escapes now return a nonzero native result rather
than silently becoming U+FFFD and collapsing distinct constraints, keys or
IDs. Python can accept some input outside that native domain (including deeper
structures and lone surrogates). The Python workspace audit therefore remains
the authoritative fallback; a nonzero native result must never be interpreted
as a final clean audit or as a new business prohibition. Paired surrogate
escapes, valid Unicode and normal duplicate keys retain their existing semantics.

`python3 check_raw_registry_policy.py ./qiming-rule` exercises the reference
file-loading path, signed 4299–5000 digit integers versus floats, overwritten
fields, explicit/invalid reference process settings, duplicate keys, paired and
unpaired surrogate escapes, and the documented depth fallback. On Linux with
the verified v0.0.28 compiler, the preceding native executable fails 37/74
checks; the new native build passes 74/74. These are correctness checks, not
performance measurements or proof of complete Python/native equivalence.

The experimental native `audit-lines 15.0.0` subcommand accepts a JSON
array of ordered `{"name":"startup.md","text":"..."}` snapshots on stdin.
It returns only `exact_duplicates` location groups in first occurrence order,
matching the Python text check (not semantic analysis). The host still owns
source access, UTF-8 decoding, manifest/registry validation and source
fingerprints. Pass the actual Python `unicodedata.unidata_version`; only
15.0.0 is supported by this native candidate. Other Unicode versions or an
unsupported/error input must retain the Python route. The default Python
audit is unchanged. No filesystem writes or rule retirement are performed.

Run `python3 check_exact_lines.py ./qiming-rule` with Python Unicode 15.0.0.
The reference test uses the actual `audit_constraints` function and exercises
line endings, Unicode decimal digits and whitespace, literal-space prefixes,
fence state, ordering, seeded compositions and unsupported inputs. The older
binary rejected all 125 valid cases; the new native binary passed all 125
on Linux, plus all seven invalid/unsupported-input checks (132/132).
This is correctness evidence, not a performance benchmark.

Experimental `inspect-entry` reads one authorized instruction text snapshot
(`text`: string or null for absent), the host-rendered expected generated block
(`expected`: string), and ownership fingerprint (`saved_hash`: string or null).
It checks exact marker counts/order, CRLF normalization and SHA-256 of the
generated block only. It returns the entry-local status/reason used by Python
startup_status. It does not authorize paths or changes, inspect policy or
host shadowing, check the source summary's fingerprint, or replace the Python
transaction and binding layer; those checks and detailed errors remain with
the host. No input text or generated block is copied to the output.

Run `python3 check_entry_region.py ./qiming-rule`: actual Python startup_status
in a fresh isolated workspace rejects or accepts the same 19 entry cases, plus seven invalid/unsupported input checks (26/26).
Malformed/unsupported snapshots fail without a decision. Linux native
correctness tested; no whole-project latency claims.
