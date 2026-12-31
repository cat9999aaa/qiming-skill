# Qiming Blood core (early parity candidate)

Pin official Blood v0.0.28. First port: typed rule disposition, with date and active-state input. No private project data. The Python implementation is the reference and continues to own the real workspace until feature parity and real project comparison are demonstrated.

Verified on Linux x86_64: official archive SHA-256 verified, compiler --version reported 0.0.28. Four VM and four native cases passed with Clang 19.1.7; check passed and lint reported zero findings. The native CLI checks Gregorian calendar dates at the boundary (zero expiry means absent; an inactive record skips expiry validation). The Python standard-library black-box oracle reproduced 36 of 72 invalid or boundary cases on the earlier binary, and all 72 cases pass on the updated native binary. Native inference or application performance has not been measured. This is not a full port, and the rule normalization/registry, transaction and recovery interfaces remain to be implemented.

`cd blood-core; blood check; blood test --engine vm; blood lint`

For actual native launch, install the official compiler and Clang >=16, then run `blood build --release -o qiming-rule`. Run `python3 check_date_boundary.py ./qiming-rule` to verify the date boundary on the resulting native executable. Compare equivalent operations against existing Python and real, private project worktrees. Do not publish their sources in this public repo.

The native `classify-values` subcommand accepts canonical JSON strings for **one pre-grouped (scope, key)**. It sorts and compares exact values, returning `none`, `conflict`, `redundant` or `both`. Run `python3 check_group_values.py ./qiming-rule` to compare against the actual Python audit. This is not yet a native JSON registry, scope/key grouping, evidence audit or transaction engine. No performance or real-project race claim is made.
