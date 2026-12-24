# CBMC's own tests on the final commit

`run_superset_cbmc_tests.sh` on `7d35720086` (tag `paper-v1/upstream-superset-final`), 2026-12-24, on the 2-core laptop (i5-5250U), MiniSat build, incremental rebuild of an existing build tree. All stages pass.

- [unit.md](unit.md): unit tests, 673 test cases.
- [regression.md](regression.md): core suite (1381 tests), feature directories (81) and the four differential modes (75 tests each).

The two stages ran at the same time (`JOBS=1` and `JOBS=3`), so their times are not comparable with other runs. The counts are two higher than on the frozen branch ([../paper-v1/superset-cbmc-tests.md](../paper-v1/superset-cbmc-tests.md)) because `47639f8d83` and `7d35720086` add one regression test each.
