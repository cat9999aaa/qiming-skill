# Qiming Blood core (early parity candidate)

Pin official Blood v0.0.28. First port: typed rule disposition, with date and active-state input. No private project data. The Python implementation is the reference and continues to own the real workspace until feature parity and real project comparison are demonstrated.

Verified on Linux x86_64: official archive SHA-256 verified, compiler --version reported 0.0.28. Four VM cases passed, check passed, lint zero findings. Native compiler not yet available because this environment lacks Clang 16+; native performance has not been measured. This is not a full port, and the rule normalization/registry, transaction and recovery interfaces remain to be implemented.

`cd blood-core; blood check; blood test --engine vm; blood lint`

For actual native launch, install the official compiler and Clang >=16, then run `blood build`. Compare equivalent operations against existing Python and real, private project worktrees. Do not publish their sources in this public repo.
