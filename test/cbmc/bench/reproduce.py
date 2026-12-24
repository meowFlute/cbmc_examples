#!/usr/bin/env python3
"""Reproduce the cbmc_examples solver benchmarks on this machine: one command from a fresh clone.

  test/cbmc/bench/reproduce.py                      # check, set up and run the 'quick' suite
  test/cbmc/bench/reproduce.py --suite uav          # another suite; `reproduce.py suites` lists them
  test/cbmc/bench/reproduce.py check  --suite all   # only the dependency checklist
  test/cbmc/bench/reproduce.py plan                 # only the jobs / memory plan for this machine
  test/cbmc/bench/reproduce.py setup --suite quick  # only build what the suite needs
  test/cbmc/bench/reproduce.py run --suite quick    # only run (binaries already built)
  test/cbmc/bench/reproduce.py gaps --suite paper-v1-gaps --have runs/paper-v1/results.json runs/paper-v1-controls/results.json
  test/cbmc/bench/reproduce.py run --suite paper-v1-gaps --have runs/paper-v1/results.json runs/paper-v1-controls/results.json --parts 1,2
  test/cbmc/bench/reproduce.py compare runs/<a>/results.json runs/<b>/results.json ...
  test/cbmc/bench/reproduce.py compare --suite quick runs/<a>/results.json   # against the reference results
  test/cbmc/bench/reproduce.py compare --csv all.csv runs/*/results.json    # one CSV row per run, every machine

Steps of the default command:
  1. check: every tool the suite needs, with versions; missing ones are listed with install hints, and the
     script stops (you install them yourself). Version differences from the reference machine are warnings.
  2. setup: build_variants.sh builds the cbmc variants the suite needs (and Bitwuzla, if needed) under --root.
  3. run: run_bench.py for each part of the suite, then one standard results file:
       test/cbmc/bench/runs/<tag>/results.json  (schema "cbmc-examples-bench/1": machine, settings, runs)
     plus machine.md and the cbmc logs. Running again with the same --tag resumes.

Jobs and memory (--jobs, --mem-limit-mb; both default to auto):
  Each run gets an address-space limit (ulimit -v). An SMT solver started by cbmc gets its own limit of the same
  size. The usable RAM is the host's total minus --reserve-mb (default: 15 % of RAM, at least 1024 MB).
  - auto/auto: 2000 MB per run (as in the reference runs), and as many parallel runs as there are physical
    cores and as fit in the usable RAM, at least 1. On the reference machine (2 cores, 7.7 GiB) that is 2 x 2000 MB.
  - --jobs N: N runs; auto memory is then min(2000, usable / N).
  - --mem-limit-mb N: N MB per run; auto jobs then fit N into the usable RAM.
  - --mem-limit-mb max: the usable RAM shared among the jobs (to see what more memory buys).
  The chosen values and how they were chosen are stored in results.json.
"""
import argparse
import datetime
import fnmatch
import json
import math
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROOFS = HERE.parent / "proofs"
REPO = HERE.parent.parent.parent
CODE_METRICS = REPO / "model/code_metrics.py"  # size and speed of generated vs. hand code
sys.path.insert(0, str(HERE))
import machine_info  # noqa: E402

SCHEMA = "cbmc-examples-bench/1"
REF_MEM_MB = 2000

# configuration -> build_variants.sh variant (A0 is the system cbmc)
VARIANT = {}
for v, cs in {
    "fork": "A R B C C1 C2 E0", "fork-cad": "Af-cad R-cad B-cad C-cad C1-cad C2-cad",
    "lazy": "D D0 E P Du Pu", "lazy-cad": "D-cad", "upstream-cad": "Au A-cad",
    "exp": "XA XD XA-poly XD-poly XD-shift XD-lsb XD-class XD-comm XD-all XD-dbg",
    "exp-cad": "XD-cad XD-comm-cad XD-poly-cad",
    "proto-cad": "Ru Ruc Ruc-cad Rucn Rucs Ap As Ax Ap-cad Ax-cad Bzb Bzbn Cvb Msb Z3b "
                 "Rucc Rucc-cad Rucci Rucci-cad Ruc-m24 Ruc-m24-cad Ruc-tb-cad Ruc-tt-cad Ruc-gap Ruc-gap-cad Axc-cad "
                 "Ruc-m24tb-cad Ruc-m24tt-cad Ruc-tbtt-cad",
    "smt2fix": "Bz Cv Ms Msa Z3",
    "superset": "S-default S-eager S-refine S-dyadic S-bz S-bzb",
    "superset-cad": "S-default-cad S-eager-cad S-refine-cad S-dyadic-cad S-dyadic-nocomm-cad",
    "paper-v2": " ".join(c + s for c in "bitblast sharing refine refine-cong refine-cong-comm refine-cong-comm-int tuned "
                         "tuned-comm dyadic dyadic-nocomm dyadic-nocong dyadic-noencl dyadic-nocomm-poly "
                         "dyadic-nocomm-shift dyadic-nocomm-lsb dyadic-nocomm-class".split() for s in ("", "-cad"))
                + " bitwuzla-bv cvc5-bv mathsat-bv z3-bv bitwuzla-fp cvc5-fp mathsat-fp z3-fp",
    "split": "S2-refine", "split-cad": "S2-refine-cad S2-refine-comm-cad",
}.items():
    for c in cs.split():
        VARIANT[c] = v
SOLVER = {**{f"{s}-{t}": s for s in ("bitwuzla", "cvc5", "mathsat", "z3") for t in ("bv", "fp")},
          "Bzb": "bitwuzla", "Bzbn": "bitwuzla", "Bz": "bitwuzla", "Cvb": "cvc5", "Cv": "cvc5",
          "S-bz": "bitwuzla", "S-bzb": "bitwuzla",
          "Msb": "mathsat", "Ms": "mathsat", "Msa": "mathsat", "Z3b": "z3", "Z3": "z3"}

# Reference versions (machine-2026-12-19.md) and install hints (Debian/Ubuntu names first)
REFERENCE = {"goto-cc": "6.6.0", "cbmc": "6.6.0", "litani": "1.29.0", "z3": "4.13.3", "cvc5": "1.3.2",
             "mathsat": "5.6.20", "gcc": "15.2.0"}
HINT = {
    "git": "apt install git", "make": "apt install make", "gcc": "apt install gcc",
    "time": "apt install time (GNU time at /usr/bin/time)",
    "goto-cc": "apt install cbmc (the reference used Ubuntu's cbmc 6.6.0-4ubuntu2), or a cbmc 6.6.0 release from "
               "https://github.com/diffblue/cbmc/releases/tag/cbmc-6.6.0",
    "cbmc": "apt install cbmc (6.6.0 on the reference machine; only configuration A0 uses it)",
    "litani": "the litani .deb from https://github.com/awslabs/aws-build-accumulator/releases (1.29.0 on the reference)",
    "cmake": "apt install cmake", "ninja": "apt install ninja-build", "g++": "apt install g++",
    "bison": "apt install bison", "flex": "apt install flex", "ccache": "apt install ccache (optional, faster rebuilds)",
    "valgrind": "apt install valgrind", "objdump": "apt install binutils", "taskset": "apt install util-linux",
    "numpy/scipy": "apt install python3-numpy python3-scipy", "avr-gcc": "apt install gcc-avr",
    "avr-libc": "apt install avr-libc", "libsimavr": "apt install libsimavr-dev",
    "curl": "apt install curl", "m4": "apt install m4", "pkg-config": "apt install pkg-config",
    "z3": "apt install z3 (4.13.3 on the reference)", "cvc5": "apt install cvc5, or a 1.3.2 release from "
          "https://github.com/cvc5/cvc5/releases", "mathsat": "download MathSAT 5.6.20 from "
          "https://mathsat.fbk.eu/download.html and put `mathsat` on PATH (research/evaluation licence)",
}


def log(msg):
    print(f"[reproduce {datetime.datetime.now():%H:%M:%S}] {msg}", flush=True)


# --- suites ----------------------------------------------------------------------------------------------------
def load_suites():
    return json.loads((HERE / "suites.json").read_text())


def suite(name):
    s = load_suites()
    if name not in s:
        sys.exit(f"unknown suite {name}; one of: {', '.join(s)}")
    d = s[name]
    mem = d.get("mem_target_mb", REF_MEM_MB)
    # a part may override the suite's timeout_s and mem_target_mb; mem_target_mb is the per-run memory the part wants
    parts = [dict(p, timeout_s=p.get("timeout_s", d.get("timeout_s", 900)), mem_target_mb=p.get("mem_target_mb", mem))
             for p in d.get("parts", [])]
    refs = list(d.get("reference", []))
    if "includes" in d:  # the parts of the included suites first, then this suite's own parts
        inc_parts, inc_refs = [], []
        for sub in d["includes"]:
            t = suite(sub)
            inc_parts += t["parts"]
            inc_refs += t["reference"]
        parts, refs = inc_parts + parts, inc_refs + refs
        mem = REF_MEM_MB if "mem_target_mb" not in d else mem
    for i, p in enumerate(parts, 1):
        p["part_index"] = i
    return {"name": name, "description": d["description"], "parts": parts, "reference": refs, "mem_target_mb": mem,
            "code_metrics": d.get("code_metrics", False), "cbmc_tests": d.get("cbmc_tests", False),
            "one_binary": d.get("one_binary", False), "estimate_from": d.get("estimate_from", {})}


def filter_parts(s, parts_spec):
    """Return a copy of suite s containing only the 1-indexed parts in parts_spec, preserving part_index."""
    if not parts_spec:
        return s
    n = len(s["parts"])
    wanted = []
    for tok in str(parts_spec).split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "-" in tok:
            lo_s, hi_s = tok.split("-", 1)
            if not (lo_s.isdigit() and hi_s.isdigit()):
                sys.exit(f"--parts: invalid range '{tok}' (expected 1..{n})")
            lo, hi = int(lo_s), int(hi_s)
            if lo < 1 or hi > n or lo > hi:
                sys.exit(f"--parts: range {tok} out of bounds for suite '{s['name']}' (1..{n})")
            wanted.extend(range(lo, hi + 1))
        else:
            if not tok.isdigit():
                sys.exit(f"--parts: invalid part index '{tok}' (expected 1..{n})")
            idx = int(tok)
            if idx < 1 or idx > n:
                sys.exit(f"--parts: {idx} out of bounds for suite '{s['name']}' (1..{n})")
            wanted.append(idx)
    if not wanted:
        sys.exit(f"--parts: no parts selected for suite '{s['name']}'")
    wanted_set = set(wanted)
    selected = [p for p in s["parts"] if p.get("part_index", 0) in wanted_set]
    return dict(s, parts=selected, code_metrics=False, cbmc_tests=False)  # chosen parts only


def expand(part):
    """The proofs (or, with --mutants, the mutants) of a suite part."""
    gs = [g.strip() for g in part["proofs"].split(",") if g.strip()]
    if "--mutants" in part.get("flags", []):
        import run_bench
        return sorted(m for m in run_bench.load_mutants() if any(fnmatch.fnmatch(m, g) for g in gs))
    return sorted(p.name for p in PROOFS.iterdir()
                  if (p / "cbmc-proof.txt").exists() and any(fnmatch.fnmatch(p.name, g) for g in gs))


def suite_configs(s):
    return sorted({c for p in s["parts"] for c in p["configs"]})


# --- environment ------------------------------------------------------------------------------------------------
USER_ENV = {k for k in os.environ if k.startswith("CBMC_") or k == "BITWUZLA"}  # set by the user: they win


def root_env(root):
    """The binary locations build_variants.sh uses under root (the same as the bench-env.sh it writes)."""
    return {"CBMC_FORK": root / "cbmc/build/bin/cbmc", "CBMC_FORK_CADICAL": root / "cbmc/bench-cadical/build/bin/cbmc",
            "CBMC_PATCHED": root / "cbmc-lazy-congruence/build/bin/cbmc",
            "CBMC_PATCHED_CADICAL": root / "cbmc-lazy-congruence/bench-cadical/build/bin/cbmc",
            "CBMC_UPSTREAM_CADICAL": root / "cbmc-upstream/bench-cadical/build/bin/cbmc",
            "CBMC_REFCONG": root / "cbmc-refine-congruence/bench-cadical/build/bin/cbmc",
            "CBMC_SMT2FIX": root / "cbmc-smt2-fpa-struct/build/bin/cbmc",
            "CBMC_EXP": root / "cbmc-exp/build/bin/cbmc", "CBMC_EXP_CADICAL": root / "cbmc-exp/bench-cadical/build/bin/cbmc",
            "CBMC_SUPERSET": root / "cbmc-superset/build/bin/cbmc",
            "CBMC_SUPERSET_CADICAL": root / "cbmc-superset/bench-cadical/build/bin/cbmc",
            "CBMC_PAPER": root / "cbmc-paper-v2/build/bin/cbmc",
            "CBMC_SPLIT": root / "cbmc-superset-split/build/bin/cbmc",
            "CBMC_SPLIT_CADICAL": root / "cbmc-superset-split/bench-cadical/build/bin/cbmc",
            "BITWUZLA": root / "bitwuzla/build/src/main/bitwuzla"}


def apply_env(args):
    """Point run_bench.py at the binaries under --root, except variables the user set; with --local-builds, at
    run_bench.py's defaults (the author's ~/cbmc, ~/cbmc-lazy-congruence, ~/cbmc-bench/...)."""
    if args.local_builds:
        return
    for k, v in root_env(Path(args.root).expanduser()).items():
        if k not in USER_ENV:
            os.environ[k] = str(v)


def config_table():
    import importlib
    import run_bench
    importlib.reload(run_bench)  # environment may have changed
    return run_bench.configs()


def bitwuzla_path():
    return os.environ.get("BITWUZLA", str(Path.home() / "cbmc-bench/bitwuzla/build/src/main/bitwuzla"))


def solver_present(name):
    if name == "bitwuzla":
        return os.access(bitwuzla_path(), os.X_OK)
    return shutil.which(name) is not None


def available(cfg, table):
    """(usable, reason) for one configuration with the binaries currently configured."""
    exe = table[cfg][0]
    if not Path(exe).exists():
        return False, f"binary {exe} not found"
    s = SOLVER.get(cfg)
    if s and not solver_present(s):
        return False, f"solver {s} not found"
    return True, ""


# --- check ---------------------------------------------------------------------------------------------------------
def version_of(text):
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", text or "")
    return m.group(1) if m else None


# The source tree of each variant under --root and the build_variants.sh variable that pins it.
TREE_OF = {"fork": ("cbmc", "FORK_REV"), "fork-cad": ("cbmc", "FORK_REV"),
           "lazy": ("cbmc-lazy-congruence", "LAZY_REV"), "lazy-cad": ("cbmc-lazy-congruence", "LAZY_REV"),
           "exp": ("cbmc-exp", "EXP_REV"), "exp-cad": ("cbmc-exp", "EXP_REV"),
           "superset": ("cbmc-superset", "SUPERSET_REV"), "superset-cad": ("cbmc-superset", "SUPERSET_REV"),
           "paper-v2": ("cbmc-paper-v2", "PAPER_REV"),
           "split": ("cbmc-superset-split", "SPLIT_REV"), "split-cad": ("cbmc-superset-split", "SPLIT_REV"),
           "upstream-cad": ("cbmc-upstream", "UPSTREAM_REV"), "proto-cad": ("cbmc-refine-congruence", "PROTO_REV"),
           "smt2fix": ("cbmc-smt2-fpa-struct", "SMT2_REV")}


def pinned_revs():
    """The commits build_variants.sh pins (VAR=${VAR:-<sha>}), overridden by the same variables in the environment."""
    text = (HERE / "build_variants.sh").read_text()
    revs = dict(re.findall(r"^([A-Z0-9_]+_REV)=\$\{\1:-([0-9a-f]{7,40})\}", text, re.M))
    return {k: os.environ.get(k, v) for k, v in revs.items()}


def pinned_label(variant):
    """"tag (short hash)" of the commit build_variants.sh pins for a variant"""
    rev = pinned_revs().get(TREE_OF[variant][1]) if variant in TREE_OF else None
    return machine_info.commit_label(rev) if rev else "no pinned commit"


def binary_label(exe):
    """"tag (short hash)" of the source tree a cbmc binary is in, whichever commit is pinned"""
    b = machine_info.binary_info(exe)
    if not b["present"]:
        return "not built"
    if not b.get("commit"):
        return b["version"] or "unknown version"
    return machine_info.commit_label(b["commit"]) + (" + local changes" if b.get("local_changes_sha1") else "")


def log_builds(cfgs, table, prefix):
    """One line per cbmc build: its tag and commit, and the configurations it runs."""
    used = {}
    for c in cfgs:
        used.setdefault(table[c][0], []).append(c)
    for exe, cs in used.items():
        log(f"{prefix}: cbmc {binary_label(exe)} runs {' '.join(cs)}")


def stale_tree(variant, root):
    """True if the variant's source tree under root exists but is not at its pinned commit (a tree from an earlier
    run): its binary then predates the pin and must be rebuilt, even though it exists."""
    if variant not in TREE_OF:
        return False
    sub, var = TREE_OF[variant]
    rev = pinned_revs().get(var)
    tree = root / sub
    if not rev or not (tree / ".git").exists():
        return False
    head = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return not head.startswith(rev) and not rev.startswith(head or "-")


def check(s, args, quiet=False):
    configs = suite_configs(s)
    variants = sorted({VARIANT[c] for c in configs if c in VARIANT})
    solvers = sorted({SOLVER[c] for c in configs if c in SOLVER})
    tools = machine_info.tools()
    apply_env(args)
    table = config_table()
    need_build = [v for v in variants
                  if not all(Path(table[c][0]).exists() for c in configs if VARIANT.get(c) == v)
                  or (not args.local_builds and stale_tree(v, Path(args.root).expanduser()))]
    rows = []  # (status, name, version, why)

    def need(name, why, required=True, ref=None):
        t = tools.get(name, {})
        if not t.get("path"):
            rows.append(("MISSING" if required else "optional", name, "", why))
            return
        v = version_of(t["version"])
        if name == "time":
            gnu = "GNU" in (t["version"] or "")
            rows.append(("ok" if gnu else "MISSING", name, "GNU time" if gnu else t["version"],
                         why + ("" if gnu else " (must be GNU time)")))
            return
        if ref and v and v != ref:
            rows.append(("warn", name, v, f"{why}; the reference machine had {ref}, so results may differ"))
        else:
            rows.append(("ok", name, v or t["version"], why))

    need("git", "clones the cbmc variants")
    need("make", "builds the proofs")
    need("gcc", "goto-cc preprocesses with it", ref=REFERENCE["gcc"])
    need("time", "run_bench.py measures every run with /usr/bin/time")
    need("goto-cc", "builds the goto programs every configuration analyses", ref=REFERENCE["goto-cc"])
    need("litani", "`make goto` runs through it", ref=REFERENCE["litani"])
    if s["code_metrics"]:
        why = "model/code_metrics.py: size and speed of the generated and the hand code"
        for t in ("valgrind", "objdump", "taskset", "avr-gcc"):
            rows.append(("ok" if shutil.which(t) else "MISSING", t, "", why))
        np_ok = subprocess.run([sys.executable, "-c", "import numpy, scipy"], capture_output=True).returncode == 0
        rows.append(("ok" if np_ok else "MISSING", "numpy/scipy", "", why + " (the simulators use them)"))
        for f, n in (("/usr/include/simavr/sim_avr.h", "libsimavr"), ("/usr/lib/avr/include/avr/io.h", "avr-libc")):
            rows.append(("ok" if Path(f).exists() else "MISSING", n, "", why))
    if "A0" in configs:
        sysbin = os.environ.get("CBMC_SYSTEM", "/usr/bin/cbmc")
        if Path(sysbin).exists():
            v = version_of(machine_info.first_line(machine_info.sh([sysbin, "--version"])))
            rows.append(("ok" if v == REFERENCE["cbmc"] else "warn", "cbmc (A0)", v,
                         "configuration A0 is the distribution's cbmc" +
                         ("" if v == REFERENCE["cbmc"] else f"; the reference had {REFERENCE['cbmc']}")))
        else:
            rows.append(("MISSING", "cbmc (A0)", "", f"configuration A0 runs {sysbin} (or set CBMC_SYSTEM)"))
    if need_build and not args.no_setup:
        why = "builds the cbmc variants " + ", ".join(need_build)
        for t in ("cmake", "ninja", "g++", "bison", "flex"):
            need(t, why)
        need("ccache", "optional: faster rebuilds", required=False)
    for sv in solvers:
        if sv == "bitwuzla":
            if solver_present("bitwuzla"):
                rows.append(("ok", "bitwuzla", version_of(machine_info.first_line(
                    machine_info.sh([bitwuzla_path(), "--version"]))), "configurations " + " ".join(
                    c for c in configs if SOLVER.get(c) == "bitwuzla")))
            elif args.no_setup:
                rows.append(("skip", "bitwuzla", "", f"not at {bitwuzla_path()} (set BITWUZLA); configurations "
                             + " ".join(c for c in configs if SOLVER.get(c) == "bitwuzla") + " will be skipped"))
            else:
                for t in ("curl", "m4", "pkg-config", "g++", "ninja"):
                    need(t, "builds Bitwuzla 0.11.1 (solvers/build_bitwuzla.sh)")
        else:
            cs = " ".join(c for c in configs if SOLVER.get(c) == sv)
            if solver_present(sv):
                need(sv, "configurations " + cs, ref=REFERENCE.get(sv))
            else:  # an SMT solver is optional: its configurations are skipped and listed in results.json
                rows.append(("skip", sv, "", f"configurations {cs} will be skipped; install {sv} to include them"))
    if not any(r[0] == "MISSING" and r[1] in ("goto-cc", "litani", "make", "gcc") for r in rows):
        rows += proof_build_check(s)
    missing = [r for r in rows if r[0] == "MISSING"]
    if not quiet or missing:
        print(f"Dependency check for suite '{s['name']}': configurations {' '.join(configs)}")
        print(f"  cbmc variants needed: {', '.join(variants) or 'none'}; to build: {', '.join(need_build) or 'none'}"
              f"{' (skipped: --no-setup)' if args.no_setup and need_build else ''}")
        for v in variants:
            print(f"    {v:13s} {pinned_label(v)}{'  (to build)' if v in need_build else ''}")
        if not need_build or args.no_setup:
            used = {}
            for c in configs:
                used.setdefault(table[c][0], []).append(c)
            for exe, cs in used.items():
                print(f"  binary {machine_info.tilde(exe)}, {binary_label(exe)}: {' '.join(cs)}"
                      f"{'' if Path(exe).exists() else '  (MISSING)'}")
        seen = set()
        for st, n, v, why in rows:
            if (st, n) in seen:
                continue
            seen.add((st, n))
            line = f"  [{st:>7}] {n:12s} {v or '':10s} {why}"
            if st in ("MISSING", "optional", "skip"):
                line += f"\n            install: {HINT.get(n.split()[0], 'see RUNBOOK.md (Troubleshooting)')}"
            print(line)
    if missing:
        print(f"{len(missing)} missing: install them and run again (REPRODUCING.md lists everything).")
    return not missing, variants, need_build


# One small proof per family the suite uses: `make goto` must work before hours of runs are started.
PROBE = {"uav": "uav_04_washout_block", "foc": "foc_02b_q31_div", "blinky": "blinky_01_init"}


def proof_build_check(s):
    fams = {p.split("_")[0] for part in s["parts"] for p in expand(part)}
    rows = []
    for fam in sorted(fams):
        probe = PROBE.get(fam)
        if not probe or not (PROOFS / probe).is_dir():
            continue
        r = subprocess.run(["make", "-s", "-C", str(PROOFS / probe), "goto"], capture_output=True, text=True)
        if r.returncode == 0:
            rows.append(("ok", "proof build", fam, f"`make goto` works (proofs/{probe})"))
        else:
            tail = " | ".join((r.stdout + r.stderr).strip().splitlines()[-3:])
            rows.append(("MISSING", "proof build", fam, f"`make goto` fails in proofs/{probe}: {tail}"))
    return rows


# --- plan ----------------------------------------------------------------------------------------------------------
def make_plan(args, target_mb=REF_MEM_MB):
    mi_cpu, mem = machine_info.cpu(), machine_info.meminfo_mb()
    total = mem["mem_total_mb"] or 4096
    reserve = args.reserve_mb if args.reserve_mb is not None else max(1024, total * 15 // 100)
    usable = max(512, total - reserve)
    cores = mi_cpu["physical_cores"] or 1
    notes = []
    mem_arg, jobs_arg = str(args.mem_limit_mb), str(args.jobs)
    if jobs_arg == "auto":
        per = None if mem_arg == "max" else (target_mb if mem_arg == "auto" else int(mem_arg))
        jobs = cores if per is None else min(cores, usable // per)
        jobs, jobs_src = max(1, jobs), "auto"
    else:
        jobs, jobs_src = int(jobs_arg), "explicit"
    if mem_arg == "auto":
        mem_mb, mem_src = min(target_mb, usable // jobs), "auto"
    elif mem_arg == "max":
        mem_mb, mem_src = usable // jobs, "max"
    else:
        mem_mb, mem_src = int(mem_arg), "explicit"
    if mem_mb < REF_MEM_MB:
        notes.append(f"{mem_mb} MB per run is below the reference runs' {REF_MEM_MB} MB: a run that needs more ends "
                     "OOM here where the reference finished")
    elif mem_mb < target_mb:
        notes.append(f"{mem_mb} MB per run is below this suite's target of {target_mb} MB (not enough RAM for more)")
    if mem_mb * jobs > usable:
        notes.append(f"{jobs} x {mem_mb} MB exceeds the usable {usable} MB: the system may run out of memory")
    if jobs > cores:
        notes.append(f"{jobs} jobs on {cores} physical cores: runs will slow each other down")
    notes.append("an SMT solver started by cbmc gets its own limit of the same size")
    return {"jobs": jobs, "jobs_source": jobs_src, "mem_limit_mb": mem_mb, "mem_source": mem_src,
            "reserve_mb": reserve, "usable_mb": usable, "mem_total_mb": total, "physical_cores": cores,
            "logical_cpus": mi_cpu["logical_cpus"], "notes": notes}


def print_plan(p):
    print(f"Machine: {p['physical_cores']} physical cores ({p['logical_cpus']} logical CPUs), {p['mem_total_mb']} MB RAM;"
          f" reserve {p['reserve_mb']} MB, usable {p['usable_mb']} MB")
    print(f"Plan: {p['jobs']} parallel run(s) [{p['jobs_source']}], {p['mem_limit_mb']} MB each [{p['mem_source']}]")
    for n in p["notes"]:
        print(f"  note: {n}")


# --- estimates and references -----------------------------------------------------------------------------------------
def variant_key(r):
    return r.get("variant") or ("real" if r.get("arith") == "real" else r.get("harness")) or ""


def part_variant(part):
    flags = part.get("flags", [])
    if "--foc-real-arith" in flags:
        return "real"
    if "--nan-tolerant" in flags:
        return "nan-tolerant"
    if "--mutants" in flags:
        return "mutant"
    return ""


def cell_settled(record, part):
    """True if record settles this part's cell within its timeout/memory target."""
    if not record:
        return False
    verdict = record.get("verdict")
    if verdict == "SUCCESS":
        wall = record.get("wall_s")
        rss = record.get("max_rss_mb")
        return ((wall is None or wall <= part["timeout_s"])
                and (rss is None or rss <= part["mem_target_mb"]))
    if verdict == "ERROR":
        return part.get("expect_error", False)  # e.g. MathSAT, which rejects the formula: that is the result
    return ((record.get("timeout_s") or 0) >= part["timeout_s"]
            and (record.get("mem_limit_mb") or 0) >= part["mem_target_mb"])


def _record_rank(r):
    return (
        1 if r.get("verdict") == "SUCCESS" else 0,
        1 if r.get("verdict") != "ERROR" else 0,
        r.get("timeout_s") or 0,
        r.get("mem_limit_mb") or 0,
        r.get("date") or "",
    )


def load_runs(path):
    """(label, {(proof, config, variant): record}) from a standard results file or run_bench.py's own JSON."""
    d = json.loads(Path(path).read_text())
    if isinstance(d, dict) and str(d.get("schema", "")).startswith("cbmc-examples-bench/"):
        runs, label = d["runs"], d.get("tag") or Path(path).parent.name
    else:
        runs, label = list(d.values()), str(path)
    out = {}
    for r in sorted(runs, key=lambda r: r.get("date") or ""):  # the latest run of a key wins
        out[(r["proof"], r["config"], variant_key(r))] = r
    return label, out


def load_have_runs(paths):
    """Merge runs from zero or more results files, keeping the best/most-settled record per key."""
    merged = {}
    for p in paths or []:
        path = Path(p).expanduser()
        if not path.exists():
            sys.exit(f"results file not found: {path}")
        _, runs = load_runs(path)
        for k, r in runs.items():
            if k not in merged or _record_rank(r) >= _record_rank(merged[k]):
                merged[k] = r
    return merged


def part_raw_runs(path, var):
    """Load {(proof, config, var): record} from a single raw part*.json file if it exists."""
    p = Path(path)
    if not p.exists():
        return {}
    out = {}
    for r in json.loads(p.read_text()).values():
        out[(r["proof"], r["config"], variant_key(r) or var)] = r
    return out


def missing_cells(s, have_runs, raw_dir=None):
    """Per part: (part, expected_count, settled_count, missing_pairs[(proof, config)])."""
    report = []
    for i, part in enumerate(s["parts"], 1):
        orig_i = part.get("part_index", i)
        var = part_variant(part)
        known = dict(have_runs)
        if raw_dir is not None:
            for k, r in part_raw_runs(Path(raw_dir) / f"part{orig_i}.json", var).items():
                if k not in known or _record_rank(r) >= _record_rank(known[k]):
                    known[k] = r
        expected = 0
        settled = 0
        missing = []
        for p in expand(part):
            for c in part["configs"]:
                expected += 1
                if cell_settled(known.get((p, c, var)), part):
                    settled += 1
                else:
                    missing.append((p, c))
        report.append((part, expected, settled, missing))
    return report


def reference_runs(s):
    merged = {}
    for f in s["reference"]:
        p = HERE / f
        if p.exists():
            merged.update(load_runs(p)[1])
    return merged


def part_plan(args, s, part, plan):
    """The jobs/memory plan of one part: the suite's, unless the part wants another per-run memory (e.g. 'open')."""
    return plan if part["mem_target_mb"] == s["mem_target_mb"] else make_plan(args, part["mem_target_mb"])


def estimate_s(s, jobs, args=None, have_runs=None):
    """(runs, runs timed from the reference, seconds); skips cells already settled in have_runs."""
    ref = reference_runs(s)
    have = have_runs or {}
    total, known, n = 0.0, 0, 0
    for part in s["parts"]:
        pj = part_plan(args, s, part, {"jobs": jobs})["jobs"] if args is not None else jobs
        total_before = total
        var = part_variant(part)
        for p in expand(part):
            for c in part["configs"]:
                if cell_settled(have.get((p, c, var)), part):
                    continue
                n += 1
                r = ref.get((p, c, var)) or ref.get((p, s["estimate_from"].get(c), var))
                unsettled_here = r and r["verdict"] != "SUCCESS" and (
                    part["timeout_s"] > (r.get("timeout_s") or 0) or part["mem_target_mb"] > (r.get("mem_limit_mb") or 0))
                if r and r.get("wall_s") is not None and not unsettled_here:
                    total += min(r["wall_s"], part["timeout_s"])
                    known += 1
                else:
                    total += part["timeout_s"]
        total = total_before + (total - total_before) * jobs / max(1, pj)
    return n, known, total / max(1, jobs)


# --- setup ----------------------------------------------------------------------------------------------------------
def setup(args, need_build, s):
    root = Path(args.root).expanduser()
    vs = list(need_build)
    if any(SOLVER.get(c) == "bitwuzla" for c in suite_configs(s)) and not solver_present("bitwuzla"):
        vs.append("bitwuzla")
    if not vs:
        log("setup: nothing to build")
        return
    env = dict(os.environ, ROOT=str(root), JOBS=str(args.build_jobs or (os.cpu_count() or 2)))
    log(f"setup: build_variants.sh {' '.join(vs)} under {root} (JOBS={env['JOBS']}); this can take hours")
    for v in vs:
        if v in TREE_OF:
            log(f"setup: {v}: {pinned_label(v)}")
    if args.dry_run:
        return
    subprocess.run([str(HERE / "build_variants.sh"), *vs], env=env, check=True)


# --- run --------------------------------------------------------------------------------------------------------------
def default_tag(m):
    model = m["cpu"].get("model") or "cpu"
    model = re.sub(r"\(R\)|\(TM\)|\bCPU\b|@.*$|\bIntel\b|\bAMD\b|\bCore\b|Processor|with.*$", " ", model)
    model = re.sub(r"[^A-Za-z0-9]+", "-", model).strip("-") or "cpu"
    gb = round((m["memory"].get("mem_total_mb") or 0) / 1024)
    return f"{model}-{m['cpu']['physical_cores']}c{m['cpu']['logical_cpus']}t-{gb}g-{datetime.datetime.now():%Y%m%d-%H%M}"


def git(*a):
    r = subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True)
    return r.stdout.strip()


def std_record(r, out):
    keep = ("proof", "config", "verdict", "wall_s", "runtime", "max_rss_mb", "rc", "timeout_s", "mem_limit_mb",
            "killed_by_system_oom", "properties", "failed", "date", "flags", "binary_sha256", "expect", "first_cnf",
            "refinement_iterations")
    d = {k: r[k] for k in keep if k in r}
    d["variant"] = variant_key(r) or None
    d["binary"] = machine_info.tilde(r.get("binary"))
    if r.get("log"):
        try:
            d["log"] = str(Path(r["log"]).relative_to(out))
        except ValueError:
            d["log"] = machine_info.tilde(r["log"])
    return d


def write_results(out, s, plan, args, mi, started, skipped, status):
    runs = []
    names = {p["part_index"]: p.get("name", f"part{p['part_index']}") for p in suite(s["name"])["parts"]}
    for f in sorted((out / "raw").glob("part*.json")):
        name = names.get(int(re.search(r"\d+", f.stem).group()), f.stem)
        runs += [dict(std_record(r, out), part=name) for r in json.loads(f.read_text()).values()]
    doc = {
        "schema": SCHEMA, "suite": s["name"], "suite_description": s["description"], "tag": out.name,
        "status": status, "started": started, "written": datetime.datetime.now().isoformat(timespec="seconds"),
        "cbmc_examples": {"commit": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
                          "local_changes": bool(git("status", "--porcelain", "--untracked-files=no"))},
        "settings": {"timeout_s": sorted({p["timeout_s"] for p in s["parts"]}), "jobs": plan["jobs"],
                     "jobs_source": plan["jobs_source"], "mem_limit_mb": plan["mem_limit_mb"],
                     "mem_source": plan["mem_source"], "mem_target_mb": s["mem_target_mb"], "reserve_mb": plan["reserve_mb"], "usable_mb": plan["usable_mb"],
                     "tmpdir": machine_info.tilde(os.environ.get("TMPDIR")),
                     "binaries": "local builds (--local-builds)" if args.local_builds else machine_info.tilde(
                         str(Path(args.root).expanduser())),
                     "binaries_set_by_user": sorted(USER_ENV)},
        "parts": s["parts"], "skipped": skipped, "machine": mi, "runs": runs,
    }
    (out / "results.json").write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n")


def run_code_metrics(args, out):
    """Size and speed of the generated and the hand code (a minute or two), before the solvers load the machine."""
    dest = out / "code_metrics.json"
    if dest.exists():
        log("code metrics: already measured, skipping")
        return True
    cmd = [sys.executable, str(CODE_METRICS), "--out", str(dest), "--compare", str(CODE_METRICS.with_suffix(".json"))]
    log(f"code metrics: {' '.join(cmd[1:])}")
    return args.dry_run or subprocess.run(cmd).returncode == 0


def run_cbmc_tests(args, out, tree):
    """CBMC's own unit and regression tests on the executable the suite runs. A failure stops the suite."""
    dest, ok = out / "cbmc-tests.md", out / "cbmc-tests.passed"
    sha = "" if args.dry_run else run_bench_sha(tree / "build/bin/cbmc")
    if ok.exists() and ok.read_text().strip() == sha:
        log("cbmc tests: already passed on this executable, skipping")
        return
    env = dict(os.environ, TREE=str(tree), OUT=str(dest), LOGS=str(out / "logs" / "cbmc-tests"), EXHAUSTIVE="1",
               JOBS=str(os.cpu_count() or 2))
    log(f"cbmc tests: run_superset_cbmc_tests.sh on {tree} -> {dest}")
    if args.dry_run:
        return
    if subprocess.run([str(HERE / "run_superset_cbmc_tests.sh")], env=env).returncode:
        sys.exit(f"CBMC's own tests failed (see {dest}): not running the suite on this executable")
    ok.write_text(sha + "\n")


def run_bench_sha(exe):
    import run_bench
    return run_bench.file_sha256(str(exe))


def check_one_binary(s, table, out):
    """The suite promises one executable for all its results: check the configurations and the results already there."""
    exes = {table[c][0] for c in suite_configs(s)}
    if len(exes) != 1:
        sys.exit(f"suite {s['name']} must use one cbmc executable, but its configurations use: {', '.join(sorted(exes))}")
    exe = exes.pop()
    if not Path(exe).exists():
        return Path(exe)
    sha = run_bench_sha(exe)
    for f in sorted((out / "raw").glob("part*.json")):
        for r in json.loads(f.read_text()).values():
            if r.get("binary_sha256") and r["binary_sha256"] != sha:
                sys.exit(f"{f} has results of another cbmc executable (sha256 {r['binary_sha256'][:12]}, now {sha[:12]}). "
                         "Use a new --tag: this suite never mixes executables.")
    log(f"one executable for every run: {machine_info.tilde(exe)}, {binary_label(exe)}, sha256 {sha[:12]}")
    return Path(exe)


def run(args, s, plan, have_runs=None):
    def stop(signum, _frame):  # `kill` or a closed terminal stops the run as Ctrl-C does; the same --tag resumes
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)
        raise KeyboardInterrupt

    if not args.dry_run:
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            if signal.getsignal(sig) != signal.SIG_IGN:  # nohup: a closed terminal must not stop the run
                signal.signal(sig, stop)
    root = Path(args.root).expanduser()
    apply_env(args)
    tmp = root / "tmp"
    if not args.dry_run:
        tmp.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(tmp)  # SMT problem files can be large; /tmp is often RAM
    mi = machine_info.collect()
    out = Path(args.out_dir).expanduser() / (args.tag or default_tag(mi))
    if not args.dry_run:
        (out / "raw").mkdir(parents=True, exist_ok=True)
        (out / "machine.md").write_text(machine_info.markdown(mi))
    started = datetime.datetime.now().isoformat(timespec="seconds")
    table = config_table()
    have = have_runs or {}
    skipped = []
    log(f"run: suite {s['name']} -> {out}")
    if s["one_binary"]:
        exe = check_one_binary(s, table, out)
        if s["cbmc_tests"]:
            run_cbmc_tests(args, out, exe.parent.parent.parent)
    metrics_ok = run_code_metrics(args, out) if s["code_metrics"] else True
    if not metrics_ok:
        log("WARNING: code metrics failed (the error is above); continuing with the solver runs")
    for i, part in enumerate(s["parts"], 1):
        orig_i = part.get("part_index", i)
        var = part_variant(part)
        cfgs = []
        for c in part["configs"]:
            ok, why = available(c, table)
            if ok:
                cfgs.append(c)
            else:
                skipped.append({"part": orig_i, "config": c, "reason": machine_info.tilde(why)})
                log(f"part {orig_i}: skipping {c}: {machine_info.tilde(why)}")
        if not cfgs:
            continue
        known = dict(have)
        for k, r in part_raw_runs(out / "raw" / f"part{orig_i}.json", var).items():
            if k not in known or _record_rank(r) >= _record_rank(known[k]):
                known[k] = r
        by_cfg = {}
        for c in cfgs:
            unsettled_proofs = tuple(sorted(
                p for p in expand(part) if not cell_settled(known.get((p, c, var)), part)
            ))
            if unsettled_proofs:
                by_cfg.setdefault(unsettled_proofs, []).append(c)
        if not by_cfg:
            log(f"part {orig_i}: all cells already settled, skipping")
            continue
        pp = part_plan(args, s, part, plan)
        if pp is not plan:
            log(f"part {orig_i}: wants {part['mem_target_mb']} MB per run: {pp['jobs']} job(s) x {pp['mem_limit_mb']} MB")
        total_pairs = sum(len(proofs) * len(cs) for proofs, cs in by_cfg.items())
        log(f"part {orig_i} ({i}/{len(s['parts'])}): {total_pairs} unsettled cell(s) across {len(by_cfg)} group(s)")
        log_builds(sorted({c for cs in by_cfg.values() for c in cs}), table, f"part {orig_i}")
        for proofs, group_cfgs in by_cfg.items():
            cmd = [sys.executable, str(HERE / "run_bench.py"), "-c", ",".join(group_cfgs), "-p", ",".join(proofs),
                   "-t", str(part["timeout_s"]), "-j", str(pp["jobs"]), "-m", str(pp["mem_limit_mb"]),
                   "--out", str(out / "raw" / f"part{orig_i}.json"), "--markdown", str(out / "raw" / f"part{orig_i}.md"),
                   "--logdir", str(out / "logs" / f"part{orig_i}"), "--skip-existing"] + part.get("flags", [])
            if "--mutants" in part.get("flags", []):
                cmd += ["--mutant-dir", str(root / "mutant-builds")]
            log(f"part {orig_i}: {' '.join(cmd[2:])}")
            if args.dry_run:
                continue
            proc = subprocess.Popen(cmd)
            try:
                rc = proc.wait()
            except KeyboardInterrupt:  # let run_bench.py stop its cbmc runs (it ignores a second signal)
                proc.terminate()
                log("interrupted: waiting for run_bench.py to stop its cbmc runs")
                try:
                    proc.wait(timeout=120)
                except subprocess.TimeoutExpired:
                    proc.kill()
                write_results(out, s, plan, args, mi, started, skipped, "interrupted")
                log(f"partial results: {out / 'results.json'}; the same command with --tag {out.name} resumes")
                sys.exit(130)
            if rc:
                write_results(out, s, plan, args, mi, started, skipped, "failed")
                log(f"part {orig_i}: run_bench.py exited {rc}; stopping (the error is above). After fixing it, the same "
                    f"command with --tag {out.name} resumes.")
                sys.exit(1)
        if not args.dry_run:
            write_results(out, s, plan, args, mi, started, skipped, "partial")
    if not args.dry_run:
        remaining = missing_cells(s, have, raw_dir=out / "raw")
        total_missing = sum(len(m) for _, _, _, m in remaining)
        status = "incomplete" if (skipped or total_missing > 0 or not metrics_ok) else "complete"
        write_results(out, s, plan, args, mi, started, skipped, status)
        log(f"results: {out / 'results.json'} (status: {status})")
        if status == "incomplete":
            log(f"WARNING: {total_missing} cell(s) still missing/unsettled and {len(skipped)} config(s) skipped")
            if not metrics_ok:
                log("WARNING: the code metrics failed; the same command with this --tag tries them again")
        if s["reference"]:
            print()
            compare_files([str(out / "results.json")], s)
    return out


# --- gaps ---------------------------------------------------------------------------------------------------------------
def report_gaps(s, paths, parts_spec=None):
    """Report missing/unsettled cells in suite s across paths. Returns 0 if complete, 1 if gaps remain."""
    have = load_have_runs(paths)
    report = missing_cells(s, have)
    total_exp = sum(e for _, e, _, _ in report)
    total_set = sum(st for _, _, st, _ in report)
    total_mis = sum(len(m) for _, _, _, m in report)
    print(f"Gap check for suite '{s['name']}': {total_set}/{total_exp} settled, {total_mis} missing/unsettled")
    if paths:
        print(f"  checked: {', '.join(str(p) for p in paths)}")
    else:
        print("  checked: (no results files found)")
    missing_parts = []
    for i, (part, exp, settled, missing) in enumerate(report, 1):
        orig_i = part.get("part_index", i)
        var = part_variant(part) or "default"
        print(f"  part {orig_i} ({var}, {part['timeout_s']}s, {part['mem_target_mb']}MB): "
              f"{settled}/{exp} settled, {len(missing)} missing")
        if missing:
            missing_parts.append(str(orig_i))
            for p, c in missing:
                print(f"    MISSING  {c:20s} {p:28s} var={var} ({part['timeout_s']}s, {part['mem_target_mb']}MB)")
    if total_mis:
        have_arg = (" --have " + " ".join(str(p) for p in paths)) if paths else ""
        parts_arg = f" --parts {parts_spec}" if parts_spec else (
            f" --parts {','.join(missing_parts)}" if len(missing_parts) < len(report) else "")
        print(f"\nTo fill gaps:\n  test/cbmc/bench/reproduce.py run --suite {s['name']}{have_arg}{parts_arg}")
        return 1
    return 0


# --- compare ------------------------------------------------------------------------------------------------------------
MIN_RATIO_S = 1.0  # runs under a second in the base are left out of the time ratios: start-up noise dominates


def load_doc(path):
    d = json.loads(Path(path).read_text())
    return d if isinstance(d, dict) and str(d.get("schema", "")).startswith("cbmc-examples-bench/") else None


def compare_files(files, s=None, csv_path=None):
    sets = []
    if s is not None:
        ref = reference_runs(s)
        if ref:
            sets.append((f"reference ({s['name']})", ref))
    sets += [load_runs(f) for f in files]
    if csv_path:
        write_csv(files, csv_path)
    if len(sets) < 2:
        if csv_path:
            return
        sys.exit("compare needs two result sets (two files, or --suite and one file)")
    base_label, base = sets[0]
    print(f"Base: {base_label}")
    for label, runs in sets[1:]:
        common = sorted(set(base) & set(runs))
        proved = lambda x: x["verdict"] == "SUCCESS"
        both = [k for k in common if proved(base[k]) and proved(runs[k])]
        only_base = [k for k in common if proved(base[k]) and not proved(runs[k])]
        only_this = [k for k in common if proved(runs[k]) and not proved(base[k])]
        conflict = [k for k in common if {base[k]["verdict"], runs[k]["verdict"]} == {"SUCCESS", "FAILED"}]
        ratios = [runs[k]["wall_s"] / base[k]["wall_s"] for k in both if (base[k].get("wall_s") or 0) >= MIN_RATIO_S]
        print(f"\n{label}: {len(runs)} runs, {len(common)} in common with the base")
        print(f"  proved by both {len(both)}, only by the base {len(only_base)}, only here {len(only_this)}, "
              f"by neither {len(common) - len(both) - len(only_base) - len(only_this)}")
        for k in conflict:
            print(f"  !! {k[0]} {k[1]} {k[2]}: {base[k]['verdict']} in the base, {runs[k]['verdict']} here: "
                  "one of the two answers is wrong")
        if ratios:
            gm = math.exp(sum(math.log(r) for r in ratios) / len(ratios))
            print(f"  wall time here / base, proved by both, base >= {MIN_RATIO_S:.0f} s: geometric mean {gm:.2f}, "
                  f"median {statistics.median(ratios):.2f}, range {min(ratios):.2f}-{max(ratios):.2f} (n={len(ratios)})")
        print(f"  {'proof':28s} {'config':8s} {'var':5s} {'base':>16s} {'here':>16s} {'ratio':>6s}")
        for k in common:
            b, r = base[k], runs[k]
            cell = lambda x: f"{x['verdict'][:7]} {x.get('wall_s') or 0:7.1f}s"
            ratio = (f"{r['wall_s'] / b['wall_s']:6.2f}" if k in both and (b.get("wall_s") or 0) >= MIN_RATIO_S else "")
            print(f"  {k[0]:28s} {k[1]:8s} {k[2][:5]:5s} {cell(b):>16s} {cell(r):>16s} {ratio:>6s}")


def write_csv(files, csv_path):
    """One row per run, from any number of standard results files, for spreadsheets and plots."""
    import csv
    cols = ["tag", "cpu", "physical_cores", "logical_cpus", "mem_total_mb", "jobs", "mem_limit_mb", "suite", "proof",
            "config", "variant", "verdict", "wall_s", "solver_s", "symex_s", "max_rss_mb", "timeout_s", "binary", "date"]
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for f in files:
            d = load_doc(f)
            if d is None:
                sys.exit(f"{f}: not a reproduce.py results file (schema {SCHEMA})")
            m, st = d["machine"], d["settings"]
            for r in d["runs"]:
                rt = r.get("runtime") or {}
                w.writerow({"tag": d["tag"], "cpu": m["cpu"].get("model"), "physical_cores": m["cpu"].get("physical_cores"),
                            "logical_cpus": m["cpu"].get("logical_cpus"), "mem_total_mb": m["memory"].get("mem_total_mb"),
                            "jobs": st["jobs"], "mem_limit_mb": r.get("mem_limit_mb"), "suite": d["suite"],
                            "proof": r["proof"], "config": r["config"], "variant": r.get("variant") or "",
                            "verdict": r["verdict"], "wall_s": r.get("wall_s"),
                            "solver_s": rt.get("solver", rt.get("decision_procedure")), "symex_s": rt.get("symex"),
                            "max_rss_mb": r.get("max_rss_mb"), "timeout_s": r.get("timeout_s"),
                            "binary": r.get("binary"), "date": r.get("date")})
    print(f"wrote {csv_path}")


# --- main ---------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="all",
                    choices=["all", "check", "plan", "setup", "run", "suites", "compare", "gaps"])
    ap.add_argument("files", nargs="*", help="compare/gaps: result files")
    ap.add_argument("--suite", default=None, help="suite name (default quick; for compare: compare with its reference)")
    ap.add_argument("--parts", default=None, help="comma-separated 1-indexed part numbers or ranges (e.g. 1,2 or 1-3)")
    ap.add_argument("--have", nargs="+", action="extend", default=[],
                    help="existing results.json files; skip cells already settled there (plan/run/all/gaps)")
    ap.add_argument("--root", default="~/cbmc-repro", help="where build_variants.sh builds (default ~/cbmc-repro)")
    ap.add_argument("--jobs", default="auto", help="parallel runs: auto or N")
    ap.add_argument("--mem-limit-mb", default="auto", help="address-space limit per run: auto, max or N")
    ap.add_argument("--reserve-mb", type=int, default=None, help="RAM left for the OS (default 15%%, at least 1024)")
    ap.add_argument("--timeout", type=int, default=None, help="seconds per run, for every part (default: the suite's)")
    ap.add_argument("--build-jobs", type=int, default=None, help="ninja -j for setup (default: logical CPUs)")
    ap.add_argument("--tag", default=None, help="name of the run directory (default: CPU, cores, RAM, time)")
    ap.add_argument("--out-dir", default=str(HERE / "runs"), help="where run directories go")
    ap.add_argument("--no-setup", action="store_true", help="do not build; use binaries already configured")
    ap.add_argument("--local-builds", action="store_true",
                    help="use run_bench.py's default binaries (the author's machine) instead of those under --root")
    ap.add_argument("--ignore-missing", action="store_true", help="run even if the check finds missing tools")
    ap.add_argument("--dry-run", action="store_true", help="print what would be built and run")
    ap.add_argument("--csv", default=None, help="compare: also write every run of the given files to this CSV")
    a = ap.parse_args()
    for v, name in ((a.jobs, "--jobs"), (a.mem_limit_mb, "--mem-limit-mb")):
        if not (str(v).isdigit() or v == "auto" or (v == "max" and name == "--mem-limit-mb")):
            sys.exit(f"{name}: expected auto{', max' if name == '--mem-limit-mb' else ''} or a number, got {v}")
        if str(v).isdigit() and int(v) < 1:
            sys.exit(f"{name}: must be at least 1")

    if a.command == "compare":
        compare_files(a.files, suite(a.suite) if a.suite else None, a.csv)
        return 0
    if a.timeout is not None and a.timeout < 1:
        sys.exit("--timeout: must be at least 1")

    def load(name):
        t = suite(name)
        if a.timeout:
            for part in t["parts"]:
                part["timeout_s"] = a.timeout
        if a.parts:
            t = filter_parts(t, a.parts)
        return t

    s = load(a.suite or "quick")
    if a.command == "gaps":
        gap_paths = list(a.have) + list(a.files)
        if not gap_paths:
            if a.tag:
                gap_paths = [str(Path(a.out_dir).expanduser() / a.tag / "results.json")]
            else:
                gap_paths = sorted(str(p) for p in Path(a.out_dir).expanduser().glob("*/results.json"))
        return report_gaps(s, gap_paths, parts_spec=a.parts)

    have_runs = load_have_runs(a.have) if a.have else {}
    if a.command == "suites":
        for name in load_suites():
            t = suite(name)
            if a.timeout:
                for part in t["parts"]:
                    part["timeout_s"] = a.timeout
            p = make_plan(a, t["mem_target_mb"])
            n, known, est = estimate_s(t, p["jobs"], a, have_runs=have_runs)
            print(f"{name:17s} {n:4d} runs  ~{est / 3600:5.1f} h at -j{p['jobs']} x {p['mem_limit_mb']} MB ({known} of {n} "
                  f"timed from the reference, the rest at the timeout)\n    {t['description']}\n"
                  f"    configurations: {' '.join(suite_configs(t))}")
        return 0
    if a.command == "plan":
        p = make_plan(a, s["mem_target_mb"])
        print_plan(p)
        n, known, est = estimate_s(s, p["jobs"], a, have_runs=have_runs)
        extra = f" (after skipping cells settled in {len(a.have)} --have file(s))" if a.have else ""
        print(f"Suite {s['name']}: {n} runs{extra} ({known} timed from the reference, the rest at the timeout), "
              f"roughly {est / 3600:.1f} h of wall time at the plan's jobs")
        for i, part in enumerate(s["parts"], 1):
            orig_i = part.get("part_index", i)
            pp = part_plan(a, s, part, p)
            if pp is not p or a.parts:
                print(f"  part {orig_i} ({' '.join(part['configs'])}; {part['proofs']}): {part['timeout_s']} s, "
                      f"{pp['jobs']} job(s) x {pp['mem_limit_mb']} MB")
        return 0
    ok, variants, need_build = check(s, a, quiet=a.command not in ("all", "check"))
    if a.command == "check":
        return 0 if ok else 1
    if not ok and not a.ignore_missing:
        return 1
    if a.command in ("all", "setup") and not a.no_setup:
        setup(a, need_build, s)
        if a.command == "setup":
            return 0
    p = make_plan(a, s["mem_target_mb"])
    print_plan(p)
    n, known, est = estimate_s(s, p["jobs"], a, have_runs=have_runs)
    log(f"suite {s['name']}: {n} runs, roughly {est / 60:.0f} min at -j{p['jobs']} on the reference machine's timings")
    run(a, s, p, have_runs=have_runs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
