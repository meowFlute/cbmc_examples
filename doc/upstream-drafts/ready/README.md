# Ready to file

Paste-ready text for `diffblue/cbmc`. In each file the first line is the title and everything after the `---` is the body. Number 1 was filed on 2026-12-23 as issue [#9868](https://github.com/diffblue/cbmc/issues/9868) and PR [#9869](https://github.com/diffblue/cbmc/pull/9869); the others have not been filed. The parent directory keeps the original drafts with internal notes.

| Order | Issue text | PR text | Branch in `~/cbmc` (local only) |
|---|---|---|---|
| 1 | [1-issue-refine-rounding-mode.md](1-issue-refine-rounding-mode.md) (old 05 and 06) | [1-pr-refine-rounding-mode.md](1-pr-refine-rounding-mode.md) | `fix/refine-arithmetic-rounding-mode` (2 commits) |
| 2 | [2-issue-float-div-subnormal.md](2-issue-float-div-subnormal.md) (old 04) | [2-pr-float-div-subnormal.md](2-pr-float-div-subnormal.md) | `fix/ieee-float-div-subnormal` |
| 3 | [3-issue-run-signal.md](3-issue-run-signal.md) (old 03) | [3-pr-run-signal.md](3-pr-run-signal.md), only if the maintainers want it before #9732 | `fix/run-child-signal` |
| 4 | [4-issue-accelerate-crash.md](4-issue-accelerate-crash.md) (old 02) | none, no fix | none |

Not filed: old 01 (`ROUND_TO_AWAY` overflow), already covered upstream by #8984, #9755 and #9757; and the SMT2 float-in-struct fix, covered by #9665.

In the PR texts, replace `#ISSUE` with the number GitHub gives the issue.
