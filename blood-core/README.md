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
