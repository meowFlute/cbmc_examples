run() returns 0 for a child killed by a signal, so a killed preprocessor or solver goes unnoticed

---

On POSIX, both `waitpid` paths of `run()` in `src/util/run.cpp` end with `return WEXITSTATUS(status);` without checking how the child ended. For a child killed by a signal (the OOM killer, a timeout, `abort()`), that value is 0 in practice, so callers see success.

**Example: CBMC verifies a truncated program.** If the preprocessor is killed after writing part of its output, CBMC carries on with that part. This is a constructed case, where a fake `gcc` stops exactly between two declarations; a random cut would more likely give a parse error.

```sh
cat > prog.c <<'EOF'
void check(int x);
int main() { int x; check(x); return 0; }
int cut_here;
void check(int x) { __CPROVER_assert(x != 0, "x is non-zero"); }
EOF
mkdir fakegcc
cat > fakegcc/gcc <<'EOF'
#!/bin/sh
case "$*" in
  *prog.c*) /usr/bin/gcc "$@" | sed '/cut_here/,$d'; kill -KILL $$ ;;
  *) exec /usr/bin/gcc "$@" ;;
esac
EOF
chmod +x fakegcc/gcc
cbmc prog.c --no-standard-checks                           # VERIFICATION FAILED (correct)
PATH=$PWD/fakegcc:$PATH cbmc prog.c --no-standard-checks   # VERIFICATION SUCCESSFUL, no warning
```

If the fake `gcc` ends with `exit 1` instead, CBMC reports "GCC preprocessing failed", as it should.

I first saw this with an external SMT2 solver that aborted when it ran out of memory: CBMC printed `VERIFICATION ERROR` with no reason. #8378 improves the reporting of failed solvers, but it relies on the exit code from `run()`, which is 0 here.

Reproduced on develop (099ef6a7e7).

**Suggested fix:** return `128 + WTERMSIG(status)` when `WIFSIGNALED(status)`, as shells do. That is non-zero for callers that compare with 0, and non-negative for those that test `>= 0`.

#9732 rewrites this part of `run()` and keeps `return WEXITSTATUS(status);`. I have a small patch with a unit test. Would you prefer it as a separate PR now, or after #9732?
