# CBMC's own tests

- tree: `/home/scott/cbmc-repro/cbmc-paper-v2` at `aeb2ee99804834d8a7116e55b884bbc5de8533ac`
- cbmc: 6.11.0 (paper-v2), sha256 24080933cbaa8429d9ca88d691e8016f50432e3758b13a2af0886596f8c49073
- host: 16 CPUs, JOBS=16, 2026-12-24T13:04:48-05:00
- stages: unit core targeted differential; EXHAUSTIVE=1

| stage | result | tests | failed | time |
|---|---|---|---|---|
| unit (default suite) | pass | All tests passed (17755857 assertions in 692 test cases)  | - | 42 s |
| unit [dyadic] | pass | All tests passed (15040465 assertions in 18 test cases)  | - | 23 s |
| unit [dyadic_lazy_comm] | pass | All tests passed (418 assertions in 2 test cases)  | - | 1 s |
| unit [fmul_symmetry] | pass | All tests passed (2045 assertions in 1 test case)  | - | 4 s |
| unit [polynorm] | pass | All tests passed (2329 assertions in 10 test cases)  | - | 8 s |
| unit [polynorm_shifts] | pass | All tests passed (2113 assertions in 3 test cases)  | - | 5 s |
| unit [dyadic_lsb] | pass | All tests passed (2631630 assertions in 4 test cases)  | - | 2 s |
| unit [float_class_lemmas] | pass | All tests passed (6166 assertions in 3 test cases)  | - | 0 s |
| unit [.fmul_symmetry_exhaustive] | FAIL | test cases: 1 | 1 failed  | - | 0 s |
| regression/cbmc CORE | pass | 1421 found | 0 | 128 s |
| targeted feature directories (32) | pass | 121 found | 0 | 34 s |
| differential S-eager (--share-float-ops --share-commutative) | pass | 57 directories, 75 tests | 0 | 18 s |
| differential S-refine (--refine-arithmetic --refine-congruence --refine-int-point --max-node-refinement 24 --refine-trivial-bypass --refine-topo-taint) | pass | 57 directories, 75 tests | 0 | 13 s |
| differential S-dyadic (--refine-dyadic) | pass | 57 directories, 75 tests | 0 | 15 s |
| differential S-dyadic-share (--refine-dyadic --share-float-ops --share-commutative) | pass | 57 directories, 75 tests | 0 | 15 s |

### unit [.fmul_symmetry_exhaustive] failed (tail of /home/scott/cbmc_examples/test/cbmc/bench/runs/paper-v2/logs/cbmc-tests/unit-__fmul_symmetry_exhaustive_.log)

```
Filters: [.fmul_symmetry_exhaustive]

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
unit is a Catch v2.13.6 host application.
Run with -? for options

-------------------------------------------------------------------------------
binary16 multiplier circuit is symmetric, all pairs
-------------------------------------------------------------------------------
/home/scott/cbmc-repro/cbmc-paper-v2/unit/solvers/floatbv/fmul_symmetry.cpp:793
...............................................................................

/home/scott/cbmc-repro/cbmc-paper-v2/unit/solvers/floatbv/fmul_symmetry.cpp:798: FAILED:
  REQUIRE( env != nullptr )
with expansion:
  {null string} != nullptr

===============================================================================
test cases: 1 | 1 failed
assertions: 1 | 1 failed
```

### targeted directories

```
basis_experiments dyadic_refinement Float-div-subnormal Float-div-subnormal-const Float-no-simp9 Float-overflow-round-to-away refine-arith-symbolic-rounding refine-congruence-float-crosswise refine-congruence-float-crosswise-mutant refine-congruence-int-crosswise refine-congruence-int-crosswise-mutant refine-congruence-invalid-rounding-mode refine-congruence-shared-invalid-rounding-mode refine-congruence-sharing refine-congruence-sharing-mutant refine-congruence-valid-rounding-mode refine-int-point refine-int-point-mutant refine-topo-taint refine-topo-taint-mutant refine-trivial-bypass refine-trivial-bypass-mutant share-commutative-float share-commutative-integer share-commutative-off share-float-ops-different-ops share-float-ops-division share-float-ops-float-arith share-float-ops-integer share-float-ops-rounding-mode share-float-ops-typecast smt2-fpa-struct-float-member
```

Logs: `/home/scott/cbmc_examples/test/cbmc/bench/runs/paper-v2/logs/cbmc-tests`. Overall: FAIL (1 stage(s)).
