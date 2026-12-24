goto-instrument --accelerate: invariant violation "keys for use in dense_integer_mapt must be unique"

---

`goto-instrument --accelerate` aborts on a simple counting loop:

```c
#include <assert.h>
#include <stdint.h>
void harness(void)
{
  uint32_t phase = 0U, t = 0U;
  while(phase <= 32768U)
  {
    phase = phase + 52U;
    t++;
  }
  assert(t <= 631U);
}
```

```
$ goto-cc --function harness -o a.goto loop.c
$ goto-instrument --accelerate a.goto b.goto
Invariant check failed
File: ../src/util/dense_integer_map.h function: setup_for_keys
Condition: seen_keys.insert(integer_key).second
Reason: keys for use in dense_integer_mapt must be unique
```

Reproduced on develop (099ef6a7e7) and with the 6.6.0 Ubuntu package. I don't have a fix.
