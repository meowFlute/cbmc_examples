run(): report children killed by a signal

---

Fixes #ISSUE.

On POSIX, `run()` returned `WEXITSTATUS(status)` even for a child killed by a signal, which in practice is 0. A preprocessor or external solver killed by the OOM killer or a timeout was treated as having succeeded, and CBMC could verify a truncated program.

`run()` now returns 128 plus the signal number in that case, as shells do. Callers need no change: the value is non-zero and non-negative.

The new unit test runs a shell that kills itself with `SIGKILL`.

The patch was written with the help of an AI assistant (Claude), as noted in the commit trailer.

- [x] Each commit message has a non-empty body, explaining why the change was made.
- [x] Methods or procedures I have added are documented, following the guidelines provided in CODING_STANDARD.md. (none added)
- [x] The feature or user visible behaviour I have added or modified has been documented in the User Guide in doc/cprover-manual/ (bug fix, no new behaviour)
- [x] Regression or unit tests are included, or existing tests cover the modified code (in this case I have detailed which ones those are in the commit message).
- [x] My commit message includes data points confirming performance improvements (if claimed). (none claimed)
- [x] My PR is restricted to a single feature or bugfix.
- [x] White-space or formatting changes outside the feature-related changed lines are in commits of their own.
