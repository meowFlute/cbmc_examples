# Reproducing the solver benchmarks

Everything needed to re-run the CBMC solver benchmarks of this repository on another Linux machine, and to compare
the results with the reference runs and with each other. One command checks the tools, builds the CBMC variants from
pinned commits, runs a suite and writes one JSON file:

```bash
git clone https://github.com/meowFlute/cbmc_examples.git && cd cbmc_examples
test/cbmc/bench/reproduce.py                 # suite 'quick': check, build what is missing, run, compare
```

**[RUNBOOK.md](RUNBOOK.md) is the step-by-step version for a new machine**: install, check, run the passes,
bring the results back, compare. The rest of this page says what the commands do, what they need, which suites
exist, how memory and parallelism are chosen, and where the results can differ from the reference runs.

## What was measured, and where it is

| Result set | File | How it was run | Suite |
|---|---|---|---|
| UAV table: 11 configurations x 14 proofs, MiniSat and CaDiCaL | [results.json](results.json), [results.md](results.md), findings in [README.md](README.md) | `run_bench.py`, 900 s, **3 runs at a time, 2200 MB each** | `uav`; `quick` and `smoke` are subsets |
| Solver-study experiments (prototype congruence for upstream, float-op sharing, SMT solvers, NaN-tolerant variant, hard FOC proofs, repeats, ...) | [experiments/](experiments/README.md) | `run_bench.py`, mostly 900 s, 2 at a time, 2000 MB each; each README has its exact command | `uav-refine`, `uav-smt`, `uav-nan-tolerant`, `foc-hard` |
| FOC proofs, stock cbmc + MiniSat | [foc_results_minisat.md](foc_results_minisat.md) | `foc_run.sh` (2 GB cgroup, 900 s); the exact cbmc binary is not recorded | `foc` (no reference to compare with) |

The UAV table and the experiments ran on one machine, described in [reference-machine.md](reference-machine.md):
Intel i5-5250U, 2 physical cores / 4 logical CPUs, 7.7 GiB RAM, Ubuntu 26.04, shared with a desktop session. The FOC
table says "4-core desktop", most likely the same machine. Each cell is a single run unless the experiment says
otherwise.

## Requirements

Linux on x86-64 (the scripts read `/proc/meminfo`, use `lscpu`, `setrlimit` and GNU time). `reproduce.py check
--suite <name>` lists exactly what a suite needs, with the versions found, and stops before doing anything if
something is missing; installing it is up to you.

| Needed for | Tools | Reference versions |
|---|---|---|
| every suite | git, make, gcc, GNU time (`/usr/bin/time`), python3 >= 3.8 | gcc 15.2.0, Python 3.14.4 |
| every suite: building the goto programs | **goto-cc from cbmc 6.6.0** (Ubuntu package `cbmc` 6.6.0-4ubuntu2), **litani** (`make goto` runs through it) | litani 1.29.0 |
| configuration A0 | `/usr/bin/cbmc` 6.6.0 (same package), or set `CBMC_SYSTEM` | |
| building cbmc | cmake, ninja, g++, bison, flex; ccache optional; network access (the first configure downloads MiniSat 2.2.1 and CaDiCaL 3.0.0) | cmake 4.2.3, ninja 1.13.2 |
| Bitwuzla (Bz, Bzb, Bzbn) | curl, m4, pkg-config, g++, ninja; [solvers/build_bitwuzla.sh](solvers/build_bitwuzla.sh) builds Bitwuzla 0.11.1 with pinned, checksummed GMP and MPFR | |
| other SMT configurations (optional: without the solver, its configurations are skipped and listed as skipped) | `z3` (Z3, Z3b), `cvc5` (Cv, Cvb), `mathsat` (Ms, Msa) on PATH | z3 4.13.3, cvc5 1.3.2, MathSAT 5.6.20 |

On Ubuntu or Debian most of it is `sudo apt install git make gcc g++ time python3 cmake ninja-build bison flex
ccache curl m4 pkg-config cbmc z3 cvc5`. litani comes as a `.deb` from
[aws-build-accumulator releases](https://github.com/awslabs/aws-build-accumulator/releases). MathSAT is a download
from [mathsat.fbk.eu](https://mathsat.fbk.eu/download.html) under its own licence.

goto-cc matters more than it looks: every configuration analyses the goto programs that goto-cc builds, so a
different goto-cc version gives every configuration a different formula. `check` warns when it is not 6.6.0.

Disk: about 0.2 GB per source tree and 0.2 GB per build, roughly 3 GB for all variants. Time: on the reference
machine, from a fresh clone, `reproduce.py --suite smoke --build-jobs 2` took 41 minutes ([experiments/results/repro-e2e](experiments/results/repro-e2e/README.md)), of which each of its two
cbmc builds took 20 minutes (ccache was installed and partly warm from earlier builds; a cold build may take
longer). The other variants are builds of similar size.

## Steps

```bash
test/cbmc/bench/reproduce.py suites                 # the suites, with run counts and time estimates
test/cbmc/bench/reproduce.py check --suite uav      # only the dependency check
test/cbmc/bench/reproduce.py plan                   # how many runs in parallel, and how much memory each
test/cbmc/bench/reproduce.py --suite uav            # check, build, run
test/cbmc/bench/reproduce.py --suite uav --tag lab-32c-128g --jobs 8 --mem-limit-mb 4000
```

1. **check.** See above.
2. **setup.** [build_variants.sh](build_variants.sh) clones the fork once into `--root` (default `~/cbmc-repro`),
   checks out each variant the suite needs as a git worktree at its pinned commit, builds it (CMake Release, Ninja,
   `WITH_JBMC=OFF`, MiniSat or MiniSat + CaDiCaL), and writes `<root>/bench-env.sh`. A tree that already exists
   must be at its pinned commit with no local changes; nothing is ever deleted. `--build-jobs N` sets `ninja -j`.
3. **run.** [run_bench.py](run_bench.py) once per part of the suite. Each run is the proof's own cbmc arguments
   (`make print-cbmc-args`) plus the configuration's flags, under a wall-clock timeout and an address-space limit
   (`ulimit -v`), measured by `/usr/bin/time`. `TMPDIR` is set to `<root>/tmp`, because SMT runs write large
   problem files and `/tmp` is often in RAM.
4. **results.** `test/cbmc/bench/runs/<tag>/`: `results.json`, `machine.md`, and the cbmc logs (git-ignored). The
   default tag names the CPU, cores, RAM and start time. Running again with the same `--tag` resumes: finished runs
   are kept, the rest are run.
5. **compare.** At the end, against the suite's reference results (below).

Binaries come from `--root` only, so a development tree at another commit is never used by mistake. Variables
`CBMC_FORK`, `CBMC_PATCHED`, `CBMC_REFCONG`, ..., `BITWUZLA` set in the shell override single binaries (recorded in
the results). On the reference machine itself, `--local-builds` uses the builds there.

## Reproducing the paper

Every number in the paper comes from one cbmc executable, built from the tag `paper-v2`. One command checks the tools,
builds that executable, runs CBMC's own tests on it, and then runs everything behind the paper's tables and text:

```bash
test/cbmc/bench/reproduce.py --suite paper-v2 --tag paper-v2-repro
```

In order:

1. CBMC's unit tests, core regression suite, feature tests and differential tests on that executable, with the
   exhaustive binary16 multiplier check (`cbmc-tests.md`). If a test fails, the suite stops here.
2. `model/code_metrics.py`: size and speed of the generated and the hand code (`code_metrics.json`). Sizes depend on the
   compiler version, and times on the machine.
3. All proofs, ablations and solver comparisons, the mutants of [mutants.json](mutants.json) (built from copies of the
   hand code, so nothing in the repository changes), and repeats of the headline runs.

The SHA-256 of the executable is stored with every run. The suite refuses to add results to a `--tag` whose runs came from
another executable. Running the same command again resumes.

The paper's own data is [runs/paper-v2](runs/paper-v2) (AMD Ryzen 7 5800X, about 31 hours); your run is compared with it at
the end. Its status is `incomplete` because eight Z3 runs (`z3-bv` on `uav_11` to `uav_16`, `z3-fp` on `uav_13` and
`uav_16`) end with `ERROR`: Z3 runs out of the 2000 MB each run gets. The paper counts them as not proved, so expect the
same status and the same eight cells.

Run `check --suite paper-v2` first: it lists the tools you must install yourself (the cbmc 6.6.0 package for its goto-cc,
cvc5, Z3, MathSAT, valgrind, numpy, scipy, avr-gcc, avr-libc and libsimavr-dev). Proofs that finish close to their limit
can change verdict on another machine; see "Where results can differ from the reference" below. The offline trace
mining (`experiments/results/x5-relation-mining`) is the only result in the paper that this command does not repeat.

The older suites below, with configurations such as `S-dyadic` or `Ruc-cad`, use several builds and belong to the older
result sets.

## Suites

| Suite | Runs | Configurations | Hours at `-j2`, from the reference timings |
|---|---|---|---|
| `smoke` | 3 | B, D | 0.02 |
| `quick` | 22 | A0, Au, B, B-cad, C2-cad, D, D-cad (proofs the reference finished in under 200 s) | 0.3 |
| `uav` | 154 | the committed UAV table | 11.4 |
| `uav-refine` | 70 | Ru, Ruc, Ruc-cad, Ap, Ax, Ap-cad, Ax-cad | 5.9 |
| `uav-smt` | 90 | Bzb, Bzbn, Cvb, Z3b, Bz, Cv, Ms, Msa, Z3 | 4.9 |
| `uav-nan-tolerant` | 70 | D, Ruc, Bzb, Bz, Cv, Ms, Z3 on the NaN-tolerant harnesses | 4.7 |
| `foc-hard` | 30 | A, Ap-cad, Ax-cad, D, Ruc on the 3 hard FOC proofs, abstracted and real arithmetic | 3.0 |
| `foc` | 46 | Au on every FOC proof | at most 5.8 (no reference timings) |
| `all` | 460 | all of the above except `smoke` and `quick` | about 36 |
| `superset` | 370 | S-default, S-eager-cad, S-refine(-cad), S-dyadic(-cad), S-bz on the clean upstream candidate stack: all UAV, the 10 hard UAV (NaN-tolerant), all FOC (UF), the 30 FOC cones with real arithmetic, the 3 hard FOC monoliths, Blinky; 900 s (Blinky 300 s) | at most 44 at 2 jobs (no reference timings; about 14 at 8 jobs) |
| `paper-ryzen-final` | 702 | `superset` plus the prototype and experiment ablations (XD-comm, XD-poly, XD-shift, XD-lsb, XD-class, Rucc, Rucci, Ruc-m24, Ruc-gap, with and without CaDiCaL) on the FOC cones and the 10 hard UAV proofs, plus the `open` cells of the real-arithmetic FOC cones and `uav_13_step_ekf` at 3600 s / 8000 MB; the one-shot run for the Ryzen 7 5800X | at most 122 at 2 jobs; about 34 on 8 cores / 32 GB |
| `paper-v2` | 1008 | **the paper**: one executable (tag `paper-v2`), plain configuration names (`sharing-cad`, `tuned-cad`, `dyadic`, ...) | at most 111; at most 32 on 8 cores / 32 GB |
| `paper` | 715 | exactly the runs behind the paper's tables and proof counts, collected from the published result sets, each with its original time and memory limit; compared with the paper's results at the end | about 67; roughly 19 on 8 cores / 32 GB |
| `open` | 39 | the cells no configuration settled in the reference runs (memory limit hit, or timeout everywhere), at 3600 s and up to 8000 MB per run | at most 39 at one run at a time |

`run_bench.py --list-configs` describes every configuration. The suites are defined in [suites.json](suites.json):
a suite has a timeout, optionally a memory target (`mem_target_mb`, default 2000) and parts; a part is a list of
configurations, a proof glob, and optionally its own timeout (`timeout_s`), its own memory target (`mem_target_mb`;
the jobs and limit for that part are then planned separately, e.g. fewer jobs with 8000 MB) and run_bench.py flags.
A suite with `includes` runs the parts of the listed suites first, then its own. `--timeout S` overrides every
part's timeout. `plan --suite <name>` lists the parts that have their own memory target.

Ctrl-C stops a run cleanly: the cbmc runs in progress are killed and not recorded, the finished ones are kept, and
the same command with the same `--tag` resumes.

## Parallel runs and memory

Each run gets an address-space limit. By default both the number of parallel runs and the limit are chosen from the
host:

- usable memory = total RAM minus a reserve (`--reserve-mb`, default 15 % of RAM, at least 1024 MB);
- `--mem-limit-mb auto` (default): the suite's memory target per run (2000 MB, as in the reference runs; 8000 MB for
  `open`), or less if the machine does not have that much;
- `--jobs auto` (default): as many runs as there are **physical** cores, and no more than fit in the usable memory.

So the reference machine gets 2 runs of 2000 MB, as in the reference experiments, and a 16-core 64 GB machine
gets 16 runs of 2000 MB. `--jobs N` and `--mem-limit-mb N` set either; `--mem-limit-mb max` shares all usable
memory among the jobs, which shows what more memory buys (with `auto`, the limit never exceeds the suite's target,
2000 MB except for `open`, so results stay comparable with the reference). `plan --suite <name>` prints the choice
and its warnings; `results.json` records it.

Two things the limit does not cover: an SMT solver started by cbmc gets its own limit of the same size, so an SMT
run can use twice the limit; and runs in parallel compete for memory bandwidth and caches, so `-j` changes timings
(see below).

## The results file

`runs/<tag>/results.json`, schema `cbmc-examples-bench/1`:

| Key | Contents |
|---|---|
| `suite`, `tag`, `status` | suite name, run directory name, `partial` or `complete` |
| `cbmc_examples` | commit and branch of this repository, and whether it had local changes |
| `settings` | timeouts, jobs, memory limit per run and how each was chosen, reserve, usable memory, `TMPDIR`, where the binaries came from |
| `machine` | [machine_info.py](machine_info.py) `--json`: CPU, cores, caches, governor, memory, swap, `/tmp`, OS, kernel, tool versions, and for each cbmc binary its version, source commit, local-change hash and CMake options |
| `runs` | one record per run: proof, configuration, variant (`nan-tolerant`, `real` or none), verdict (`SUCCESS`, `FAILED`, `TIMEOUT`, `OOM`, `ERROR`), wall time, cbmc's own runtimes (symex, solver), peak RSS, exit code, limits, flags, binary, log path, date |
| `skipped` | configurations skipped because their binary or solver was missing |

## Comparing machines

```bash
test/cbmc/bench/reproduce.py compare --suite quick runs/<tag>/results.json      # against the reference
test/cbmc/bench/reproduce.py compare runs/<a>/results.json runs/<b>/results.json # the first is the base
test/cbmc/bench/reproduce.py compare --csv all.csv runs/*/results.json         # one CSV row per run
```

`compare` counts the runs proved by both, by only one, and by neither, prints the geometric mean, median and range
of the wall-time ratios over runs both proved (leaving out runs under 1 s in the base), and lists every cell. A
proof that one set proves and the other refutes (`SUCCESS` against `FAILED`) is flagged with `!!`: one of the two
answers is wrong, which matters more than any timing.

## Where results can differ from the reference

- **Parallelism.** The committed UAV table ran 3 at a time on 2 physical cores; re-run 2 at a time, D and D-cad
  were up to 1.9x faster ([experiments/results/repeats](experiments/results/repeats/README.md)). Compare like with
  like: `--jobs 3 --mem-limit-mb 2200` reproduces the conditions of that table.
- **Noise.** Repeated runs on the reference machine stayed within about 4 % of each other
  ([repeats](experiments/results/repeats/README.md)), but most cells are single runs and solver times are sensitive
  to small changes in the formula; the experiments treat differences under 2x as not significant.
- **Timeouts and memory.** A run near 900 s or near the memory limit can change verdict between machines (`TIMEOUT`
  or `OOM` against `SUCCESS`). That is a difference in speed or memory, not in correctness.
- **Prototype version.** `build_variants.sh` builds prototype v7 (`paper-v1/refine-congruence`) by default. It runs the
  code of v5, the version behind the Ax, Ax-cad and Ruc-cad reference results, unless one of the new opt-in flags is
  given (`--share-commutative`, `--refine-congruence-comm`, `--refine-int-point`, `--refine-trivial-bypass`,
  `--refine-topo-taint`). The first Ryzen 7 5800X run used v5 (`PROTO_REV=26410a4c15`), and FORK 9cfe6859de and LAZY
  b9dcf50190; the current FORK and LAZY add the fix for division with a subnormal result
  (`regression/cbmc/Float-div-subnormal`). Configuration As is v4's narrower sharing: `PROTO_REV=83b5d558c2 build_variants.sh
  proto-cad` in a separate `ROOT`. [experiments/README.md](experiments/README.md) lists every version and commit.
- **Version strings.** cbmc reports the git state of the tree it was built from, so binaries built from a patched
  tree say `-dirty`; `~/cbmc/build` on the reference machine says `a682298e0c-dirty` although its code is 9cfe6859de
  (a regenerated version file). The source commit and local-change hash in `machine.md` are what identify a binary.
- **FOC proofs.** Do not run `make` by hand in `proofs/foc_10_step_modes`: it has no memory limit there and can use
  all of the machine's memory. `run_bench.py` and `reproduce.py` always set one.

## The CBMC variants

| Variant | Source | Configurations |
|---|---|---|
| `fork`, `fork-cad` | [meowFlute/cbmc](https://github.com/meowFlute/cbmc) tag `paper-v1/dyadic-mra` 0f90ec32a1 (branch `paper/dyadic-mra`; first Ryzen run: 9cfe6859de) | A, R, B, C, C1, C2, E0; `*-cad` with CaDiCaL |
| `lazy`, `lazy-cad` | fork tag `paper-v1/dyadic-lazy-congruence` b65f0e16ca (first Ryzen run: `paper-v1/dyadic-prototype` b9dcf50190) | D, D0, E, P, Du, Pu; D-cad |
| `exp`, `exp-cad` | fork tag `paper-v1/basis-experiments` 304ebf3fb7 (change-of-basis experiments X1 to X6, X1b, each behind its own option) | XA, XD, XA-poly, XD-poly, XD-shift, XD-lsb, XD-class, XD-comm, XD-all, XD-dbg; XD-cad, XD-comm-cad, XD-poly-cad |
| `upstream-cad` | [diffblue/cbmc](https://github.com/diffblue/cbmc) tag `cbmc-6.11.0` 820ff0f555 | Au, A-cad |
| `proto-cad` | fork tag `paper-v1/refine-congruence` f34cf82a77 (v7; first Ryzen run: v5, `paper-v1/refine-congruence-early` 26410a4c15) | Ru, Ruc, Ruc-cad, Rucn, Rucs, Ap, As, Ax, Ap-cad, Ax-cad, Bzb, Bzbn, Cvb, Msb, Z3b, Rucc*, Rucci*, Ruc-m24*, Ruc-tb-cad, Ruc-tt-cad, Ruc-gap*, Axc-cad |
| `smt2fix` | fork tag `paper-v1/smt2-fpa-struct` df98409328 | Bz, Cv, Ms, Msa, Z3 |
| `superset`, `superset-cad` | fork tag `paper-v1/upstream-superset` cec8aa5998 (branch `cand/upstream-superset`; upstream develop a48c7a531c + the clean PR stack) | S-default, S-eager, S-refine, S-dyadic, S-bz, S-bzb; S-default-cad, S-eager-cad, S-refine-cad, S-dyadic-cad |
| `split`, `split-cad` | fork tag `paper-v1/upstream-superset-split` 47639f8d83 (the superset with commutative matching as its own option) | S2-refine; S2-refine-cad, S2-refine-comm-cad |
| `bitwuzla` | Bitwuzla 0.11.1 | Bz, Bzb, Bzbn, S-bz, S-bzb |
| (not built) | the distribution's cbmc 6.6.0 | A0 |

`build_variants.sh --list` prints the same table; the commits are pinned in the script and can be overridden
(`FORK_REV`, `LAZY_REV`, `EXP_REV`, `PROTO_REV`, `SMT2_REV`, `SUPERSET_REV`, `UPSTREAM_REV`). The commits come
from `FORK_URL` (meowFlute/cbmc), so the `paper-v1/*` tags and branches must be pushed there first.

## CBMC's own tests on the superset build

`run_superset_cbmc_tests.sh` runs the unit tests (default suite, `[dyadic]`, `[fmul_symmetry]`, and with
`EXHAUSTIVE=1` the slow `[.fmul_symmetry_exhaustive]`), the `regression/cbmc` CORE suite exactly as CMake registers it,
the regression directories of the superset's own features, and a differential run of every `Float*` directory under
S-eager, S-refine and S-dyadic. It needs the superset tree with its test targets built:

```bash
SUPERSET_TESTS=1 test/cbmc/bench/build_variants.sh superset      # cbmc, unit, goto-cc, goto-instrument
ROOT=~/cbmc-repro JOBS=8 OUT=test/cbmc/bench/runs/<tag>/superset-cbmc-tests.md test/cbmc/bench/run_superset_cbmc_tests.sh
```

It writes a Markdown summary (counts per stage, failures listed; differences listed in `KNOWN_DIFFERENT` in the script
are reported as expected) and exits non-zero on an unexpected failure. `STAGES="unit core"` runs a subset. On 8 cores
it takes a few minutes.
