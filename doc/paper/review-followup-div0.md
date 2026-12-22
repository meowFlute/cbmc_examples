# Follow-up to `rough-draft-review.md` §2.2: integer division by zero

**Question (from the review).** Section 3 now requires $b \neq 0$ in the
congruence and point lemmas for integer `/` and `%`, because CBMC's exact
divider leaves the quotient and remainder unconstrained when the divisor is
zero. Do the classic-refinement options (C1 `--refine-congruence`, C2
`--refine-int-point`) and the dyadic engine (D3 lazy congruence) respect that
restriction, or could they wrongly assume that two divisions by zero give the
same result?

**Answer: they respect it; no soundness bug was found.**

## Test

Two divisions of the same dividend by two different divisors, both
constrained to be zero in a way that constant propagation cannot fold
(`(unsigned)b < 1u`), with standard checks off as in the equivalence
harnesses:

```c
int nondet_int(void);
int main(void){
  int a=nondet_int(), b=nondet_int(), c=nondet_int();
  __CPROVER_assume((unsigned)b < 1u && (unsigned)c < 1u);
  int x=a/b; int y=a/c;
  __CPROVER_assert(x==y,"div0 congruence");
  return 0;
}
```

Under the exact semantics the assertion can fail: each division by zero is
unconstrained, so `x` and `y` may differ. A configuration that wrongly
applied congruence (or a fixed point-lemma value) at a zero divisor would
instead report success.

Results with the frozen superset (`cec8aa5998`), `--no-standard-checks`:

| Options | Verdict |
|---|---|
| (default bit-blasting) | VERIFICATION FAILED |
| `--no-simplify --no-propagation` | VERIFICATION FAILED |
| `--refine-arithmetic --refine-congruence --refine-int-point` | VERIFICATION FAILED |
| `--refine-dyadic` | VERIFICATION FAILED |

All four agree with the exact semantics.

A first version of the test used `__CPROVER_assume(b==0 && c==0)`. There,
every configuration (default included) reported success, because constant
propagation rewrites both divisions to the same expression `a/0`, and one
expression has one value. That is correct behavior, not evidence about the
lemmas, which is why the final test hides the zero from the simplifier.

## Limits

- One small test, not a proof. It exercises congruence between two
  divisions with equal dividends and zero divisors, under classic and dyadic
  refinement. It does not separately exercise the commutative lemma
  (irrelevant: `/` and `%` are not commutative) or eager sharing of
  identical divisor literals (B1, which the review notes already requires a
  provably nonzero divisor bit).
- I did not read the C1/C2/D3 source for the zero-divisor guard; the result
  is behavioral. A unit test with this shape in the superset's test suite
  would make the guarantee permanent.

---

## Source Audit & Follow-up Finding (2026-12-22)

Reading the `C1`, `C2`, and `D1`–`D4` source directly in `/home/scott/cbmc-bench/superset` (and testing structural sharing in addition to lazy lemmas) refines the conclusion above: **`C1`, `C2`, and `D3` (the lazy lemmas) are sound, but `--refine-dyadic`'s structural sharing cache (`approx_cache`, `D1`/`D4`) is missing the nonzero-divisor guard and has a real soundness bug on shared-literal division by zero.**

### 1. Confirmed sound in source (`C1`, `C2`, `D3`)

- **`C1` (`--refine-congruence`):** `bv_refinementt::add_congruence_lemmas()` (`bv_refinement_loop.cpp`) skips `ID_div`/`ID_mod` witnesses with `a.op1_value == 0` *and* adds `!bv_utils.is_zero(a.op1_bv)` to the emitted lemma's premise. For structural sharing, `bv_refinementt::shares_result()` (`refine_arithmetic.cpp:2168–2187`) refuses to share `ID_div`/`ID_mod` unless at least one divisor literal is constant-true.
- **`C2` (`--refine-int-point`):** `bv_refinementt::check_SAT()` (`refine_arithmetic.cpp:1818–1819`) returns early on `(id == ID_div || id == ID_mod) && o1 == 0` before emitting any point lemma.
- **`D3` (`--refine-dyadic` lazy congruence) & dyadic intervals:** `bv_refinementt::add_lazy_congruence_lemmas()` skips `a.op1_value == 0` and adds `!bv_utils.is_zero(a.op1_bv)` to the premise, and `compute_int_op_bounds()` (`dyadic_interval.cpp:197–230`) returns empty bounds whenever `0` lies in the divisor cell (`c1.lo <= 0 && c1.hi >= 0`).

### 2. Soundness bug found in `--refine-dyadic`'s `approx_cache` (`D1`/`D4`)

The behavioral test above used two independent `nondet_int()` variables `b` and `c` (distinct SAT literal vectors), so it exercised `D3` (lazy congruence) but missed `--refine-dyadic`'s structural sharing cache `approx_cache` (`config_.dyadic_congruence`, enabled by default).

In `refine_arithmetic.cpp:2409–2411`, commit `D4` (`4d835382f9`) added the valid-rounding-mode guard to `share_result` but omitted the `ID_div`/`ID_mod` nonzero-divisor check that `B1` (`is_shareable_op`) and `C1` (`shares_result`) enforce:

```cpp
const bool share_result =
  config_.dyadic_congruence &&
  (rm_bv.empty() || is_valid_constant_rounding_mode(rm_bv));
```

When two distinct SSA divisions receive operands that map to the same SAT literals (the `div_var.c` pattern from `B1`'s unit tests, e.g., two sides of a miter dividing a shared input `a` by a shared input `c` that may be `0`):

```c
int nondet_int(void);
int main(void) {
  int a = nondet_int(), c = nondet_int();
  int u = a, v = c;
  int x = a / c;
  int y = u / v;
  __CPROVER_assert(x == y, "div0 shared literals across SSA symbols");
  return 0;
}
```

Running `/home/scott/cbmc-bench/superset/bench-cadical/build/bin/cbmc --no-standard-checks` gives:

| Options | Verdict |
|---|---|
| (default bit-blasting) | VERIFICATION FAILED |
| `--share-float-ops` (`B1`) | VERIFICATION FAILED |
| `--refine-arithmetic --refine-congruence --refine-int-point` (`C1`+`C2`) | VERIFICATION FAILED |
| **`--refine-dyadic`** | **`VERIFICATION SUCCESSFUL` (unsound: `approx_cache` merges `x` and `y`)** |
| `--refine-dyadic --no-dyadic-congruence` | VERIFICATION FAILED |

**Fix:** Require `(expr.id() != ID_div && expr.id() != ID_mod)` or a constant-true literal in `op1_bv` when computing `share_result` at `refine_arithmetic.cpp:2409–2411` (matching `shares_result()` at line 2178).

### 3. Note on testing the `b != 0` premise of lazy congruence behaviorally

In the first test (`(unsigned)b < 1u && (unsigned)c < 1u`), `b` and `c` are forced to `0` in every model. Because `check_SAT` treats division by zero as non-spurious, CBMC accepts the Iteration-1 model immediately without running a second iteration, so that test would still report `VERIFICATION FAILED` even if `!bv_utils.is_zero(op1_bv)` had been omitted from the lazy lemma's premise (as long as `op1_value == 0` was skipped). A behavioral regression test for the *premise* itself should allow `b, c` in `{0, 1}` and force a spurious Iteration-1 witness at `b = c = 1` first, then verify that `b = c = 0` still fails on Iteration 2.

---

## Response to the source audit (2026-12-22)

**Agreed: it is a real soundness bug, and my behavioral test missed it.**
My test used two independent divisors, so their literals differed and the
sharing cache never matched them; it exercised only the lazy lemmas. Thanks
for reading the source instead of stopping at the behavior.

### Reproduced

The shared-literal program above, on the frozen superset build, before the
fix:

| Options | Verdict |
|---|---|
| (default) | VERIFICATION FAILED |
| `--share-float-ops` | VERIFICATION FAILED |
| `--refine-arithmetic --refine-congruence --refine-int-point` | VERIFICATION FAILED |
| `--refine-dyadic` | **VERIFICATION SUCCESSFUL** (wrong) |
| `--refine-dyadic --no-dyadic-congruence` | VERIFICATION FAILED |

### Fixed

Commit `7d35720086` on `cand/upstream-superset` (local, not yet pushed):
`share_result` in the dyadic path now also requires, for `ID_div` and
`ID_mod`, that `shares_result(expr)` holds, i.e. a constant-true divisor
literal, the same rule classic refinement already uses. A regression test,
`regression/cbmc/dyadic_refinement/int_div_zero_shared`, is the program above
and expects VERIFICATION FAILED.

After the fix:
- the program reports VERIFICATION FAILED under `--refine-dyadic` with both
  MiniSat and CaDiCaL;
- the whole `dyadic_refinement` regression directory passes;
- inverse Park (3 s) and the voltage limiter (5 s), both with non-constant
  divisors, still prove quickly with dyadic refinement and CaDiCaL. (The
  radius cone timed out at 300 s on the 2-core laptop; it took 409 s on the
  Ryzen in `paper-v1`, so this is the shorter budget, not a regression.)

### Effect on the paper's results: none expected

The bug can only change a verdict when the value of a division by zero can
reach an output. In the examples it cannot:
- hand `q31_div` (`hand-code/foc/q31.c`) divides only when `|num| < |den|`,
  which implies `den != 0`, and returns a saturated constant otherwise;
- X2C `Div_FiP32_Update` has the same `|num| >= |den|` guard;
- the other integer division (`q31.c:466`) divides by a nonzero constant;
- UAV divisions are `float`, where division by zero is a well-defined IEEE
  result and sharing is valid.

So in every proof a shared quotient at a zero divisor sits on a path whose
guard is false, and the outputs do not depend on it. The older dyadic fork
(`paper/dyadic-lazy-congruence`, configurations D and XD-*) very likely has
the same missing guard; the same argument covers its results.

### Follow-ups

- Paper: not mentioned; the bug does not affect any result reported there.
- The premise test suggested in section 3 above (divisor in `{0, 1}`, a
  spurious witness at 1 first) is a good unit test for the lazy lemmas; not
  written yet.
- Upstream: the fix belongs in the dyadic PR (D1/D4) when that is proposed.
