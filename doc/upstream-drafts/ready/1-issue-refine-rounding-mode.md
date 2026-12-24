--refine-arithmetic is unsound when the rounding mode is not constant

---

`--refine-arithmetic` can report `VERIFICATION SUCCESSFUL` for a program that has a counterexample, if the floating-point rounding mode is not a constant.

```c
int main(void)
{
  int rm;
  __CPROVER_assume(rm == 0 || rm == 3); // to nearest (even) or toward zero
  __CPROVER_rounding_mode = rm;
  float x, y;
  __CPROVER_assume(x == 0x1.001p0f && y == 0x1.001002p0f);
  float r = x * y; // nearest: 0x1.002004p0, toward zero: 0x1.002002p0
  __CPROVER_assert(r == 0x1.002004p0f, "one rounding mode only");
  return 0;
}
```

| Command | Result |
|---|---|
| `cbmc main.c` | `VERIFICATION FAILED` (correct) |
| `cbmc main.c --refine-arithmetic` | `VERIFICATION SUCCESSFUL` (wrong) |

Reproduced on develop (099ef6a7e7), 6.11.0 and 6.6.0.

**Cause.** `bv_refinementt::check_SAT` in `src/solvers/refinement/refine_arithmetic.cpp` reads the rounding mode from the current model and then treats it as fixed:

1. The point lemma "op0 = o0 and op1 = o1 implies result = o0 op o1" does not mention the rounding mode, so it constrains the result for every rounding mode.
2. When refinement gives up on an operation, it builds the exact circuit for the model's rounding mode instead of using the rounding mode operand.

**Related crash.** The same code calls `to_constant_expr` on the value of the rounding mode. With `--no-simplify` that value need not be a constant, and an invariant fails:

```
$ cd regression/cbmc/Float-no-simp9
$ cbmc --floatbv --no-simplify --refine-arithmetic main.c
Invariant check failed
File: ../src/util/std_expr.h function: to_constant_expr
Condition: expr.is_constant()
Reason: Precondition
```

I have a fix for both with regression tests and will open a PR.
