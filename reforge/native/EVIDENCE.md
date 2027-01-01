# Build and observation evidence

- Compiler: Blood 0.0.28 (#de7e0ab5), Debian clang 19.1.7 (3+b1), Linux x86-64.
- `blood check`: ok. `blood build -o reforge`: ok. `blood test`: 4 executed, 4 passed, 0 failed, 0 refused. `blood lint`: 0 findings.
- `python verify.py ./reforge`: independent Python oracle 77/77. With the local real project receipt path additionally supplied (not distributed), verified observed old/new state check results; both 5/5 actual valid outcomes; median 9563966 ns vs 8599972 ns; native result `candidate`.
- `python use_observed.py`: `candidate`. Calls `host_adapter.compare` on the anonymized normalized observations in `observed_sample.json`, which constitute historical local measurements, neither a new experiment nor a held-out model race. The receipt sample case identity is an anonymized label for the same workload, not a cryptographic dataset attestation. An actual multi-model deployment must obtain comparable case identity from its trusted judge. No production or host configuration changed.
- Initial comparator measurement before localized help: per-case reward function source: 164 bytes. The CLI intentionally includes validation and a multi-model comparison, 2520 bytes source; binary 276808 bytes for the verified platform.
- No model was called in the native implementation run; no Astra claim.

- Localized help update: rebuilt with Blood 0.0.28, check passed, 0 lint findings, 4 cached native test results unchanged, independent oracle rerun 77/77; CLI tested for four locales. Business result schema is unchanged.
