--refine-arithmetic: handle a non-constant rounding mode

---

Fixes #ISSUE.

`bv_refinementt::check_SAT` read the rounding mode of a floating-point operation from the current model and then treated it as a constant. With a non-deterministic rounding mode, `--refine-arithmetic` could report `VERIFICATION SUCCESSFUL` for a program that has a counterexample.

**Commit 1 (soundness)**
- adds the rounding mode operand to the premise of the point lemma;
- builds the exact circuit from the rounding mode operand rather than the model's value;
- goes straight to the exact circuit if the model's rounding mode is not a valid one.

`fma` is not affected, because `bv_refinementt` does not override `convert_floatbv_fma`.

**Commit 2 (crash)** simplifies the value `get()` returns for the rounding mode. If it is still not a constant, the exact circuit is used. Before, `Float-no-simp9` with `--refine-arithmetic` failed the precondition of `to_constant_expr`.

New tests: `refine-arith-symbolic-rounding` (default and `--refine-arithmetic`) and `Float-no-simp9/test_refine_arithmetic.desc`. The `--refine-arithmetic` variants fail without the change.

The patch was written with the help of an AI assistant (Claude), as noted in the commit trailers.

- [x] Each commit message has a non-empty body, explaining why the change was made.
- [x] Methods or procedures I have added are documented, following the guidelines provided in CODING_STANDARD.md. (none added)
- [x] The feature or user visible behaviour I have added or modified has been documented in the User Guide in doc/cprover-manual/ (bug fix, no new behaviour)
- [x] Regression or unit tests are included, or existing tests cover the modified code (in this case I have detailed which ones those are in the commit message).
- [x] My commit message includes data points confirming performance improvements (if claimed). (none claimed)
- [x] My PR is restricted to a single feature or bugfix.
- [x] White-space or formatting changes outside the feature-related changed lines are in commits of their own.
