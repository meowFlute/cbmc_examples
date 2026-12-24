Fix ieee_floatt::operator/= for subnormal dividends

---

Fixes #ISSUE.

`ieee_floatt::operator/=` did not normalize a subnormal dividend and dropped the remainder of the integer division, so the quotient could reach `align()` with too few bits and be rounded incorrectly. This affected constant folding and `--refine-arithmetic`.

The change does what `float_utilst::div` already does: normalize the dividend's fraction, scale it so that the quotient has a guard and a round bit, and record a non-zero remainder in the sticky bit.

New tests:
- `Float-div-subnormal-const`: constant folding, for `float`, `double` and two `__CPROVER_floatbv` formats;
- `Float-div-subnormal/test_refine_arithmetic.desc`;
- a unit test comparing `operator/=` with the host FPU on 20,000 random `float` pairs, half of them with a zero or subnormal dividend.

The patch was written with the help of an AI assistant (Claude), as noted in the commit trailer.

- [x] Each commit message has a non-empty body, explaining why the change was made.
- [x] Methods or procedures I have added are documented, following the guidelines provided in CODING_STANDARD.md. (none added)
- [x] The feature or user visible behaviour I have added or modified has been documented in the User Guide in doc/cprover-manual/ (bug fix, no new behaviour)
- [x] Regression or unit tests are included, or existing tests cover the modified code (in this case I have detailed which ones those are in the commit message).
- [x] My commit message includes data points confirming performance improvements (if claimed). (none claimed)
- [x] My PR is restricted to a single feature or bugfix.
- [x] White-space or formatting changes outside the feature-related changed lines are in commits of their own.
