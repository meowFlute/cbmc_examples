ieee_floatt::operator/= rounds incorrectly when the dividend is subnormal

---

Constant folding gives the wrong result for some divisions with a subnormal dividend:

```c
#include <assert.h>

int main()
{
  const float r = 0x1p-149f / 0x1.8p-126f; // 0x1.5555...p-24
  assert(r == 0x1.555556p-24f);            // correctly rounded, to nearest even
  return 0;
}
```

`cbmc main.c` reports `VERIFICATION FAILED`: the division is folded to `0x1.555554p-24f`, one ULP too low. With non-constant operands the bit-level divider gives the correct value.

`--refine-arithmetic` is affected too, because it checks the solver's model using `ieee_floatt`. It reports false counterexamples on the existing test:

```
$ cd regression/cbmc/Float-div-subnormal
$ cbmc main.c                        # VERIFICATION SUCCESSFUL
$ cbmc main.c --refine-arithmetic    # VERIFICATION FAILED (3 of 9 assertions)
```

Reproduced on develop (099ef6a7e7).

**Cause.** `ieee_floatt::operator/=` in `src/util/ieee_float.cpp` does not normalize the dividend's fraction and drops the remainder of the integer division (the sticky bit). A subnormal dividend with k leading zeros gives a quotient with k fewer bits, so `align()` can run out of guard and round bits. The bit-level dividers were fixed for the same case in 91a9ec3f1b and b80a2f8862; `ieee_floatt` was not changed then.

I have a fix with tests and will open a PR.
