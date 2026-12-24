# CBMC tests on the superset build

- tree: `/home/scott/cbmc-bench/superset` at `7d3572008674d0d66e0fd6db959dcc77efb644b5`
- cbmc: 6.11.0 (paper-v1/upstream-superset-final)
- host: 4 CPUs, JOBS=3, 2026-12-24T10:04:57-05:00
- stages: core targeted differential; EXHAUSTIVE=0

| stage | result | tests | failed | time |
|---|---|---|---|---|
| regression/cbmc CORE | pass | 1381 found | 0 | 275 s |
| targeted feature directories (31) | pass | 81 found | 0 | 79 s |
| differential S-eager (--share-float-ops --share-commutative) | pass | 57 directories, 75 tests | 0 | 37 s |
| differential S-refine (--refine-arithmetic --refine-congruence --refine-int-point --max-node-refinement 24 --refine-trivial-bypass --refine-topo-taint) | pass | 57 directories, 75 tests | 0 | 27 s |
| differential S-dyadic (--refine-dyadic) | pass | 57 directories, 75 tests | 0 | 32 s |
| differential S-dyadic-share (--refine-dyadic --share-float-ops --share-commutative) | pass | 57 directories, 75 tests | 0 | 31 s |

### targeted directories

```
dyadic_refinement Float-div-subnormal Float-div-subnormal-const Float-no-simp9 Float-overflow-round-to-away refine-arith-symbolic-rounding refine-congruence-float-crosswise refine-congruence-float-crosswise-mutant refine-congruence-int-crosswise refine-congruence-int-crosswise-mutant refine-congruence-invalid-rounding-mode refine-congruence-shared-invalid-rounding-mode refine-congruence-sharing refine-congruence-sharing-mutant refine-congruence-valid-rounding-mode refine-int-point refine-int-point-mutant refine-topo-taint refine-topo-taint-mutant refine-trivial-bypass refine-trivial-bypass-mutant share-commutative-float share-commutative-integer share-commutative-off share-float-ops-different-ops share-float-ops-division share-float-ops-float-arith share-float-ops-integer share-float-ops-rounding-mode share-float-ops-typecast smt2-fpa-struct-float-member
```

Logs (local only, not in git): `logs-regression/`. Overall: PASS.
