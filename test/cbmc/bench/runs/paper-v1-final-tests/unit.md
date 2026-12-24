# CBMC tests on the superset build

- tree: `/home/scott/cbmc-bench/superset` at `7d3572008674d0d66e0fd6db959dcc77efb644b5`
- cbmc: 6.11.0 (paper-v1/upstream-superset-final)
- host: 4 CPUs, JOBS=1, 2026-12-24T09:59:07-05:00
- stages: unit; EXHAUSTIVE=0

| stage | result | tests | failed | time |
|---|---|---|---|---|
| unit (default suite) | pass | All tests passed (15115720 assertions in 673 test cases)  | - | 68 s |
| unit [dyadic] | pass | All tests passed (15040459 assertions in 17 test cases)  | - | 50 s |
| unit [dyadic_lazy_comm] | pass | All tests passed (418 assertions in 2 test cases)  | - | 3 s |
| unit [fmul_symmetry] | pass | All tests passed (2045 assertions in 1 test case)  | - | 10 s |

Logs (local only, not in git): `logs-unit/`. Overall: PASS.
