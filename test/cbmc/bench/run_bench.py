#!/usr/bin/env python3
"""A/B/C(/D) solver benchmark for the UAV equivalence proofs.

Runs every selected proof (test/cbmc/proofs/uav_*) under every selected solver
configuration, with a wall-clock timeout, and records the verdict, wall time,
CBMC's own phase timings (symex / solver), peak RSS, the SAT backend CBMC
reports, and the --refine-dyadic statistics line.

Results accumulate in a JSON file keyed by (proof, config): running again with
other configs (e.g. the CaDiCaL ones, after build_cadical.sh) adds to the same
data, and --skip-existing resumes an interrupted run. The Markdown table is
regenerated from the whole JSON file after every run.

The goto binaries come from the proofs' own `make goto` (system goto-cc, as
litani builds them); cbmc reads them unchanged. The cbmc arguments are the
proof's own (`make print-cbmc-args`, i.e. exactly what `make check` / litani
uses) plus the configuration's flags plus `--verbosity 8` for the timings.

Usage (from anywhere):
  test/cbmc/bench/run_bench.py --list-configs
  test/cbmc/bench/run_bench.py -c A0,B,C,D -t 900 -j 2
  test/cbmc/bench/run_bench.py -c B-cad,C-cad,D-cad -p 'uav_1*' --skip-existing

--nan-tolerant builds and runs the NaN-tolerant harness variant
(`make UAV_NAN_TOLERANT=1`, gotos in gotos-nan-tolerant/; see
test/cbmc/include/uav_fp_compare.h). It proves a weaker property, so its
results must go to their own --out file.

--foc-real-arith builds and runs the FOC proofs with real multiplication and
division instead of their uninterpreted-function abstraction (`make
FOC_MUL_UF=0`, gotos in gotos-real/; see proofs/Makefile-foc-defines). Same
property, different formula: its results also need their own --out file.

--mutants runs the mutants of mutants.json instead of the proofs (-p then
matches mutant names): each is built from a copy of the hand code with one
replacement, under --mutant-dir, with real FOC arithmetic. Nothing in the
repository is changed, so mutants can run in parallel.
"""

import argparse
import concurrent.futures
import fnmatch
import functools
import hashlib
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROOFS = HERE.parent / "proofs"
REPO = HERE.parent.parent.parent
HOME = Path.home()
SOLVERS = HERE / "solvers"  # SMT solver wrappers and solvers/build_bitwuzla.sh


def binary(env, default):
    return os.environ.get(env, str(default))


# Flags of the superset's "refine" configurations (S-refine, S-refine-cad).
# Headline --refine-arithmetic configuration of the superset build: congruence with crosswise lemmas (C1), integer
# point lemmas (C2, results/refine-congruence-comm) and the three gap mechanisms that together prove EKF and GPS
# (C3, C4, --max-node-refinement 24; results/refine-gap-ablation).
S_REFINE_FLAGS = ["--refine-arithmetic", "--refine-congruence", "--refine-int-point", "--max-node-refinement", "24",
                  "--refine-trivial-bypass", "--refine-topo-taint"]
# The same flags on the post-freeze superset, where they no longer include crosswise congruence.
S2_REFINE_FLAGS = S_REFINE_FLAGS



# name -> (binary, extra flags, description)
def configs():
    system = binary("CBMC_SYSTEM", "/usr/bin/cbmc")
    fork = binary("CBMC_FORK", HOME / "cbmc/build/bin/cbmc")
    patched = binary("CBMC_PATCHED", HOME / "cbmc-lazy-congruence/build/bin/cbmc")
    up_cad = binary("CBMC_UPSTREAM_CADICAL", HOME / "cbmc-bench/upstream/bench-cadical/build/bin/cbmc")
    fork_cad = binary("CBMC_FORK_CADICAL", HOME / "cbmc/bench-cadical/build/bin/cbmc")
    patched_cad = binary("CBMC_PATCHED_CADICAL", HOME / "cbmc-lazy-congruence/bench-cadical/build/bin/cbmc")
    dy = ["--refine-dyadic"]
    # built by solvers/build_bitwuzla.sh; the solvers/smt2-bv-bitwuzla*.sh wrappers read $BITWUZLA too
    bitwuzla = binary("BITWUZLA", HOME / "cbmc-bench/bitwuzla/build/src/main/bitwuzla")
    # upstream develop (231236a902) + fix for float members of flattened structs in SMT2 FPA mode
    smt2fix = binary("CBMC_SMT2FIX", HOME / "cbmc-bench/smt2-fpa-struct/build/bin/cbmc")
    cad = ["--sat-solver", "cadical"]
    # upstream develop (231236a902) + opt-in --refine-congruence prototype
    refcong = binary("CBMC_REFCONG", HOME / "cbmc-bench/refine-congruence/bench-cadical/build/bin/cbmc")
    table = {
        # MiniSat 2.2.1 (the default SAT backend of both builds and of the distro cbmc)
        "A0": (system, [], "cbmc 6.6.0 (distro), eager bit-blasting"),
        "A": (fork, [], "fork, eager bit-blasting (upstream code path)"),
        "R": (fork, ["--refine-arithmetic"], "fork, classic CBMC arithmetic refinement"),
        "B": (fork, dy, "fork, --refine-dyadic (all optimisations)"),
        "C1": (fork, dy + ["--no-dyadic-congruence"], "fork, --refine-dyadic without congruence sharing"),
        "C2": (fork, dy + ["--no-dyadic-linear"], "fork, --refine-dyadic without linear (M=2) bounds"),
        "C": (fork, dy + ["--no-dyadic-congruence", "--no-dyadic-linear"],
              "fork, --refine-dyadic, both optimisations off"),
        "D": (patched, dy, "fork + lazy congruence patch, --refine-dyadic"),
        "D0": (patched, dy + ["--no-dyadic-lazy-congruence"], "patched build with the patch switched off (= B)"),
        # ablation: keep the congruence lemmas, drop the interval lemmas (a
        # spurious operation goes straight to its exact circuit)
        "E": (patched, dy + ["--max-dyadic-splits", "0"],
              "D without interval lemmas: lazy congruence + immediate exact circuits"),
        # ablation: keep operations abstract with point lemmas only (no interval
        # information; float32 boxes start at full depth, ladder off), then exact
        "P": (patched, dy + ["--dyadic-initial-bits", "23"],
              "D with point boxes only: lazy congruence + point lemmas, then exact circuits"),
        "Du": (patched, dy + ["--dyadic-underapprox"],
               "D with the fork's under-approximation switched on"),
        "Pu": (patched, dy + ["--dyadic-initial-bits", "23", "--dyadic-underapprox"],
               "P with the fork's under-approximation switched on"),
        "Ru": (refcong, ["--refine-arithmetic"],
               "upstream develop, --refine-arithmetic (prototype build, flag off)"),
        "Ruc": (refcong, ["--refine-arithmetic", "--refine-congruence"],
                "upstream develop, --refine-arithmetic + congruence prototype"),
        "Ruc-cad": (refcong, ["--refine-arithmetic", "--refine-congruence"] + cad, "Ruc with CaDiCaL 3.0.0"),
        "Rucn": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-no-underapprox"],
                 "Ruc without the initial operands-zero under-approximation (fork default)"),
        "Rucs": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-one-shot-simplifier"],
                 "Ruc with the MiniSat preprocessor run only once (fork default)"),
        # Eager bit-blasting with float-operation sharing on operand literals
        # (experiments/results/share-float-ops).
        "Ap": (refcong, [], "upstream develop, eager (prototype build, flags off)"),
        # As was run with prototype patch v4 (float arithmetic only). The flag
        # now also shares typecasts and integer ops (patch v5): new runs are Ax.
        "As": (refcong, ["--share-float-ops"],
               "upstream develop, eager + reuse float circuits with identical operand literals (patch v4 results)"),
        "Ax": (refcong, ["--share-float-ops"],
               "upstream develop, eager + reuse float, typecast and integer circuits with identical operand literals"),
        "Ap-cad": (refcong, ["--sat-solver", "cadical"], "Ap with CaDiCaL"),
        "Ax-cad": (refcong, ["--share-float-ops", "--sat-solver", "cadical"], "Ax with CaDiCaL"),
        # SMT back ends (experiments/results/smt-solvers). Bit-precise:
        # CBMC bit-blasts floats, the solver sees QF_AUFBV, same question as CBMC.
        "Bzb": (refcong, ["--boolector", "--external-smt2-solver", str(SOLVERS / "smt2-bv-bitwuzla.sh")],
                "Bitwuzla 0.11.1, floats bit-blasted by CBMC (Boolector mode, QF_AUFBV)"),
        "Bzbn": (refcong, ["--boolector", "--external-smt2-solver", str(SOLVERS / "smt2-bv-bitwuzla-noabs.sh")],
                 "Bzb with Bitwuzla's abstraction module off (--no-abstraction)"),
        "Cvb": (refcong, ["--boolector", "--external-smt2-solver", str(SOLVERS / "smt2-bv-cvc5.sh")],
                "cvc5 1.3.2, floats bit-blasted by CBMC (Boolector mode, QF_AUFBV)"),
        "Msb": (refcong, ["--mathsat"], "MathSAT 5.6.20, floats bit-blasted by CBMC (MathSAT mode without --fpa)"),
        "Z3b": (refcong, ["--z3"], "z3 4.13.3, floats bit-blasted by CBMC (z3 mode without --fpa)"),
        # FP theory (SMT-LIB FloatingPoint): NaN payloads are not modelled, so
        # NaN bit patterns are unconstrained; SUCCESS is sound, FAILED may be
        # spurious. Uses develop + the struct/FPA fix (smt2fix).
        "Bz": (smt2fix, ["--bitwuzla", "--fpa", "--external-smt2-solver", bitwuzla],
               "Bitwuzla 0.11.1, SMT-LIB FP theory (develop + SMT2 struct/FPA fix)"),
        "Cv": (smt2fix, ["--cvc5"], "cvc5 1.3.2, SMT-LIB FP theory, CBMC's cvc5 options"),
        "Ms": (smt2fix, ["--mathsat", "--fpa"],
               "MathSAT 5.6.20, SMT-LIB FP theory, CBMC's options (FP by eager bit-blasting)"),
        "Msa": (smt2fix, ["--mathsat", "--fpa", "--external-smt2-solver", str(SOLVERS / "mathsat-acdcl.sh")],
                "MathSAT 5.6.20, SMT-LIB FP theory, ACDCL with interval domain (-theory.fp.mode=2)"),
        "Z3": (smt2fix, ["--z3", "--fpa"], "z3 4.13.3, SMT-LIB FP theory"),
        # paper/refine-congruence (v7 = 68f283592e + opt-in flags, results/refine-congruence-comm and
        # results/refine-gap-ablation). Every flag is off by default, so the configurations above run the same code.
        "Rucc": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-congruence-comm"],
                 "Ruc + crosswise commutative congruence lemmas (X1b on the prototype)"),
        "Rucc-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-congruence-comm"] + cad,
                     "Rucc with CaDiCaL"),
        "Rucci": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-congruence-comm",
                            "--refine-int-point"],
                  "Rucc + point lemmas before exact integer multipliers"),
        "Rucci-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-congruence-comm",
                                "--refine-int-point"] + cad, "Rucci with CaDiCaL"),
        "Ruc-m24": (refcong, ["--refine-arithmetic", "--refine-congruence", "--max-node-refinement", "24"],
                    "Ruc with 24 point lemmas per operation before the exact circuit (default 5)"),
        "Ruc-m24-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--max-node-refinement", "24"] + cad,
                        "Ruc-m24 with CaDiCaL"),
        "Ruc-tb-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-trivial-bypass"] + cad,
                       "Ruc-cad, trivial float operations (constant 0, 1, powers of two) not abstracted"),
        "Ruc-tt-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-topo-taint"] + cad,
                       "Ruc-cad, refine upstream approximations first"),
        "Ruc-m24tb-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--max-node-refinement", "24",
                                    "--refine-trivial-bypass"] + cad, "Ruc-gap-cad without topo taint"),
        "Ruc-m24tt-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--max-node-refinement", "24",
                                    "--refine-topo-taint"] + cad, "Ruc-gap-cad without trivial bypass"),
        "Ruc-tbtt-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--refine-trivial-bypass",
                                   "--refine-topo-taint"] + cad, "Ruc-gap-cad without the point-lemma cap of 24"),
        "Ruc-gap": (refcong, ["--refine-arithmetic", "--refine-congruence", "--max-node-refinement", "24",
                              "--refine-trivial-bypass", "--refine-topo-taint"],
                    "Ruc + the three D-vs-Ruc gap mechanisms (m24, trivial bypass, topo taint)"),
        "Ruc-gap-cad": (refcong, ["--refine-arithmetic", "--refine-congruence", "--max-node-refinement", "24",
                                  "--refine-trivial-bypass", "--refine-topo-taint"] + cad, "Ruc-gap with CaDiCaL"),
        "Axc-cad": (refcong, ["--share-float-ops", "--share-commutative"] + cad,
                    "Ax-cad + commutative operands in the sharing cache (v6 behaviour, now opt-in)"),
        "E0": (fork, dy + ["--max-dyadic-splits", "0"],
               "B without interval lemmas: structural congruence + immediate exact circuits"),
    }
    # CaDiCaL: same configurations on the builds made by build_cadical.sh
    # (sat_impl="minisat2;cadical"; --sat-solver cadical selects CaDiCaL).
    table.update({
        "Au": (up_cad, [], "cbmc 6.11.0 release, eager, MiniSat"),
        "A-cad": (up_cad, cad, "cbmc 6.11.0 release, eager, CaDiCaL"),
        "Af-cad": (fork_cad, cad, "fork, eager, CaDiCaL"),
        "R-cad": (fork_cad, ["--refine-arithmetic"] + cad, "fork, classic refinement, CaDiCaL"),
        "B-cad": (fork_cad, dy + cad, "fork, --refine-dyadic, CaDiCaL"),
        "C1-cad": (fork_cad, dy + ["--no-dyadic-congruence"] + cad, "fork, dyadic, no congruence, CaDiCaL"),
        "C2-cad": (fork_cad, dy + ["--no-dyadic-linear"] + cad, "fork, dyadic, no linear bounds, CaDiCaL"),
        "C-cad": (fork_cad, dy + ["--no-dyadic-congruence", "--no-dyadic-linear"] + cad,
                  "fork, dyadic, both optimisations off, CaDiCaL"),
        "D-cad": (patched_cad, dy + cad, "fork + lazy congruence patch, dyadic, CaDiCaL"),
    })
    # Change-of-basis experiments (~/change-of-bases-theory/cbmc-experiment-plan.md): one experimental binary,
    # every new behaviour behind its own option, off by default. XD with no extra option must reproduce D.
    exp = binary("CBMC_EXP", HOME / "cbmc-exp/build/bin/cbmc")
    table.update({
        "XA": (exp, [], "experiment build, eager (flags off)"),
        "XD": (exp, dy, "experiment build, --refine-dyadic (must equal D)"),
        "XA-poly": (exp, ["--polynorm"], "XA + word-level polynomial normal form (X1)"),
        "XD-poly": (exp, dy + ["--polynorm"], "XD + word-level polynomial normal form (X1)"),
        "XD-shift": (exp, dy + ["--polynorm", "--polynorm-shifts"], "XD-poly + shift quotient/remainder rule (X2)"),
        "XD-lsb": (exp, dy + ["--dyadic-lsb-cells"], "XD + LSB-exact cells for integer * (X3)"),
        "XD-class": (exp, dy + ["--dyadic-class-lemmas"], "XD + IEEE class lemmas up front (X4)"),
        "XD-comm": (exp, dy + ["--dyadic-lazy-commutative"], "XD + lazy congruence across commuted operands (X1b)"),
        "XD-all": (exp, dy + ["--polynorm", "--polynorm-shifts", "--dyadic-lazy-commutative"], "XD + polynorm + shifts + lazy commutative (X2 follow-up)"),
        "XD-dbg": (exp, dy + ["--polynorm", "--polynorm-shifts", "--polynorm-debug"], "XD-shift with the K-hit listing (X2)"),
    })
    exp_cad = binary("CBMC_EXP_CADICAL", HOME / "cbmc-exp/bench-cadical/build/bin/cbmc")
    table.update({
        "XD-cad": (exp_cad, dy + cad, "XD with CaDiCaL"),
        "XD-comm-cad": (exp_cad, dy + ["--dyadic-lazy-commutative"] + cad, "XD-comm with CaDiCaL"),
        "XD-poly-cad": (exp_cad, dy + ["--polynorm"] + cad, "XD-poly with CaDiCaL"),
    })
    # cand/upstream-superset (paper-v1/upstream-superset): upstream develop a48c7a531c + the clean PR stack (bug fixes
    # A1-A5, eager sharing B1-B2, --refine-congruence C1, --refine-dyadic D1-D3). One binary, every feature opt-in.
    superset = binary("CBMC_SUPERSET", HOME / "cbmc-bench/superset/build/bin/cbmc")
    superset_cad = binary("CBMC_SUPERSET_CADICAL", HOME / "cbmc-bench/superset/bench-cadical/build/bin/cbmc")
    # cand/upstream-superset after the freeze (47639f8d83): crosswise congruence is --refine-congruence-comm
    split = binary("CBMC_SPLIT", HOME / "cbmc-bench/superset-split/build/bin/cbmc")
    split_cad = binary("CBMC_SPLIT_CADICAL", HOME / "cbmc-bench/superset-split/bench-cadical/build/bin/cbmc")
    eager = ["--share-float-ops", "--share-commutative"]
    sdy = dy + eager
    table.update({
        "S-default": (superset, [], "superset build, default (eager bit-blasting; only the bug fixes are active)"),
        "S-default-cad": (superset_cad, cad, "S-default with CaDiCaL"),
        "S-eager": (superset, eager, "superset build, eager + reuse float, typecast and integer circuits, commutative operands"),
        "S-eager-cad": (superset_cad, eager + cad, "S-eager with CaDiCaL"),
        "S-refine": (superset, S_REFINE_FLAGS, "superset build, --refine-arithmetic + congruence (crosswise), int point lemmas, m24, trivial bypass, topo taint"),
        "S-refine-cad": (superset_cad, S_REFINE_FLAGS + cad, "S-refine with CaDiCaL"),
        "S-dyadic": (superset, sdy, "superset build, --refine-dyadic with eager sharing (every feature on)"),
        "S-dyadic-cad": (superset_cad, sdy + cad, "S-dyadic with CaDiCaL"),
        # Controls for the paper (suite paper-v1-controls):
        "S-dyadic-nocomm-cad": (superset_cad, sdy + ["--no-dyadic-lazy-commutative"] + cad,
                                "S-dyadic-cad without crosswise (commuted) lazy congruence"),
        "S2-refine": (split, S2_REFINE_FLAGS, "post-freeze superset (47639f8d83): S-refine without crosswise congruence"),
        "S2-refine-cad": (split_cad, S2_REFINE_FLAGS + cad, "S2-refine with CaDiCaL (the recommended Float32 flags)"),
        "S2-refine-comm-cad": (split_cad, S2_REFINE_FLAGS + ["--refine-congruence-comm"] + cad,
                               "S2-refine-cad + --refine-congruence-comm (should match S-refine-cad)"),
        "S-bzb": (superset, ["--boolector", "--external-smt2-solver", str(SOLVERS / "smt2-bv-bitwuzla.sh")],
                  "superset build, Bitwuzla 0.11.1, floats bit-blasted by CBMC (Boolector mode, QF_AUFBV)"),
        "S-bz": (superset, ["--bitwuzla", "--fpa", "--external-smt2-solver", bitwuzla],
                 "superset build, Bitwuzla 0.11.1, SMT-LIB FP theory"),
    })
    table.update(paper_configs(bitwuzla))
    return table


def paper_configs(bitwuzla):
    """The paper's configurations: ONE executable (cbmc tag paper-v2), plain names, MiniSat unless the name ends in -cad."""
    exe = binary("CBMC_PAPER", HOME / "cbmc-bench/paper-v2/build/bin/cbmc")
    share = ["--share-float-ops", "--share-commutative"]
    refine = ["--refine-arithmetic"]
    cong = refine + ["--refine-congruence"]
    comm = ["--refine-congruence-comm"]
    points = ["--refine-int-point"]
    tuned = cong + points + ["--max-node-refinement", "24", "--refine-trivial-bypass", "--refine-topo-taint"]
    dyadic = ["--refine-dyadic"] + share
    nocomm = dyadic + ["--no-dyadic-lazy-commutative"]
    bv = ["--boolector", "--external-smt2-solver"]
    both = {  # with MiniSat, and as <name>-cad with CaDiCaL
        "bitblast": ([], "CBMC's default: eager bit-blasting"),
        "sharing": (share, "bit-blasting + sharing of circuits with identical operands"),
        "refine": (refine, "upstream --refine-arithmetic"),
        "refine-cong": (cong, "refinement + lazy congruence"),
        "refine-cong-comm": (cong + comm, "refinement + congruence + commutative matching"),
        "refine-cong-comm-int": (cong + comm + points, "refine-cong-comm + integer point lemmas"),
        "tuned": (tuned, "tuned refinement: congruence, integer points and the three schedule options"),
        "tuned-comm": (tuned + comm, "tuned refinement + commutative matching"),
        "dyadic": (dyadic, "dyadic intervals (congruence, commutative matching and sharing on)"),
        "dyadic-nocomm": (nocomm, "dyadic without lazy commutative matching"),
        "dyadic-nocong": (dyadic + ["--no-dyadic-lazy-congruence"], "dyadic without lazy congruence lemmas"),
        "dyadic-noencl": (dyadic + ["--max-dyadic-splits", "0"],
                          "dyadic without enclosures: lazy congruence, then exact circuits"),
        "dyadic-nocomm-poly": (nocomm + ["--polynorm"], "dyadic-nocomm + polynomial normal form"),
        "dyadic-nocomm-shift": (nocomm + ["--polynorm", "--polynorm-shifts"],
                                "dyadic-nocomm-poly + shift quotient/remainder rule"),
        "dyadic-nocomm-lsb": (nocomm + ["--dyadic-lsb-cells"], "dyadic-nocomm + exact low-bit slices"),
        "dyadic-nocomm-class": (nocomm + ["--dyadic-class-lemmas"], "dyadic-nocomm + IEEE class lemmas up front"),
    }
    table = {}
    for name, (flags, desc) in both.items():
        table[name] = (exe, flags, desc + ", MiniSat")
        table[name + "-cad"] = (exe, flags + ["--sat-solver", "cadical"], desc + ", CaDiCaL")
    table.update({
        "bitwuzla-bv": (exe, bv + [str(SOLVERS / "smt2-bv-bitwuzla.sh")], "Bitwuzla, floats bit-blasted by CBMC"),
        "cvc5-bv": (exe, bv + [str(SOLVERS / "smt2-bv-cvc5.sh")], "cvc5, floats bit-blasted by CBMC"),
        "mathsat-bv": (exe, ["--mathsat"], "MathSAT, floats bit-blasted by CBMC"),
        "z3-bv": (exe, ["--z3"], "Z3, floats bit-blasted by CBMC"),
        "bitwuzla-fp": (exe, ["--bitwuzla", "--fpa", "--external-smt2-solver", bitwuzla], "Bitwuzla, SMT-LIB FP theory"),
        "cvc5-fp": (exe, ["--cvc5"], "cvc5, SMT-LIB FP theory"),
        "mathsat-fp": (exe, ["--mathsat", "--fpa"], "MathSAT, SMT-LIB FP theory"),
        "z3-fp": (exe, ["--z3", "--fpa"], "Z3, SMT-LIB FP theory"),
    })
    return table


@functools.lru_cache(maxsize=None)
def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- mutants ---------------------------------------------------------------------------------------------------
MUTANTS = {}  # mutant name -> {"proof": ..., "dir": build directory, "expect": ...}, filled by build_mutant


def load_mutants():
    return json.loads((HERE / "mutants.json").read_text())["mutants"]


def make_args(name):
    """(proof directory, make overrides) of a proof or a built mutant"""
    m = MUTANTS.get(name)
    if m is None:
        return PROOFS / name, []
    d, fam = m["dir"], m["proof"].split("_")[0]
    args = [f"HAND_{fam.upper()}_DIR={d / 'hand'}", f"GOTODIR={d / 'gotos'}", f"LOGDIR={d / 'logs'}"]
    return PROOFS / m["proof"], args + (["FOC_MUL_UF=0"] if fam == "foc" else [])


def build_mutant(name, spec, root):
    """Copy the hand code, apply the one replacement, `make goto` against the copy. Returns make's result."""
    fam = spec["proof"].split("_")[0]
    d = Path(root).resolve() / name
    src = REPO / "hand-code" / fam
    shutil.copytree(src, d / "hand", dirs_exist_ok=True)
    f = d / "hand" / spec["file"]
    text = (src / spec["file"]).read_text()
    if text.count(spec["old"]) != 1:
        sys.exit(f"mutant {name}: its text occurs {text.count(spec['old'])} times in {spec['file']}, expected once")
    f.write_text(text.replace(spec["old"], spec["new"]))
    MUTANTS[name] = dict(spec, dir=d)
    proof_dir, args = make_args(name)
    return subprocess.run(["make", "-s", "-C", str(proof_dir), *args, "goto"], capture_output=True, text=True)


def make_var(name, target):
    proof_dir, args = make_args(name)
    out = subprocess.run(["make", "-s", "-C", str(proof_dir), *args, target], capture_output=True, text=True, check=True)
    return out.stdout.strip()


RUNTIME_RE = re.compile(r"^Runtime ([A-Za-z -]+): ([0-9.]+)s", re.M)
SOLVER_RE = re.compile(r"(?:Running propositional reduction|Passing problem to|Running refinement loop with|"
                       r"Solving with) ?(?:refinement loop with |propositional reduction)?(.*)$", re.M)
FAILED_RE = re.compile(r"^\*\* ([0-9]+) of ([0-9]+) failed", re.M)


def parse_log(text):
    info = {}
    if "VERIFICATION SUCCESSFUL" in text:
        info["verdict"] = "SUCCESS"
    elif "VERIFICATION FAILED" in text:
        info["verdict"] = "FAILED"
    m = FAILED_RE.search(text)
    if m:
        info["failed"], info["properties"] = int(m.group(1)), int(m.group(2))
    runtimes = {}
    for name, secs in RUNTIME_RE.findall(text):
        key = name.strip().lower().replace(" ", "_").replace("-", "_")
        runtimes[key] = runtimes.get(key, 0.0) + float(secs)
    if runtimes:
        info["runtime"] = runtimes
    for line in text.splitlines():
        if "MiniSAT" in line or "CaDiCaL" in line or "Glucose" in line:
            info["sat_backend"] = "CaDiCaL" if "CaDiCaL" in line else ("MiniSat" if "MiniSAT" in line else "Glucose")
            break
    dy = [ln for ln in text.splitlines() if "dyadic" in ln.lower() and ("stat" in ln.lower() or "congruence_hits" in ln)]
    if dy:
        info["dyadic_stats"] = dy[-1].strip()
    m = re.search(r"^([0-9]+) variables, ([0-9]+) clauses", text, re.M)
    if m:
        info["first_cnf"] = [int(m.group(1)), int(m.group(2))]
    for tag in ("polynorm:", "lsb lemmas", "class lemmas"):
        tl = [ln.strip() for ln in text.splitlines() if tag in ln]
        if tl:
            info.setdefault("exp_stats", []).append(tl[-1])
    m = re.search(r"Total iterations: ([0-9]+)", text) or re.search(r"BV-Refinement: iteration ([0-9]+)(?!.*iteration)",
                                                                       text, re.S)
    if m:
        info["refinement_iterations"] = int(m.group(1))
    return info


# Process groups of the cbmc runs in progress, so that Ctrl-C can stop them (they run in their own sessions and do
# not get the terminal's SIGINT). STOP tells the workers not to record runs that were cut short.
RUNNING = set()
RUNNING_LOCK = threading.Lock()
STOP = threading.Event()


def run_one(proof, cfg_name, cfg, timeout, logdir, mem_mb):
    exe, flags, _ = cfg
    proof_dir = make_args(proof)[0]
    log = logdir / proof / f"{cfg_name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        args = make_var(proof, "print-cbmc-args").split()
        goto = make_var(proof, "print-harness-goto")
    except subprocess.CalledProcessError as e:  # recorded as ERROR with make's output, not a crash of the whole run
        log.write_text(f"# make print-cbmc-args / print-harness-goto failed in {proof_dir}\n{e.stdout}{e.stderr}")
        return {"proof": proof, "config": cfg_name, "binary": cfg[0], "flags": cfg[1], "timeout_s": timeout,
                "wall_s": 0.0, "rc": None, "mem_limit_mb": mem_mb, "date": time.strftime("%Y-%m-%d %H:%M:%S"),
                "log": str(log), "verdict": "ERROR", "setup_error": "make print-cbmc-args failed"}
    cmd = ["/usr/bin/time", "-f", "BENCH_TIME %e %M", exe] + args + flags + ["--verbosity", "8", goto]
    t0 = time.monotonic()
    with open(log, "w") as fh:
        fh.write("# " + " ".join(cmd) + "\n")
        fh.flush()
        def limit():
            os.setsid()  # own process group, so a timeout can kill cbmc and not just /usr/bin/time
            if mem_mb:
                resource.setrlimit(resource.RLIMIT_AS, (mem_mb << 20, mem_mb << 20))
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, preexec_fn=limit)
        with RUNNING_LOCK:
            RUNNING.add(proc.pid)
        try:
            rc = proc.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            rc = None
            timed_out = True
        finally:
            with RUNNING_LOCK:
                RUNNING.discard(proc.pid)
    wall = time.monotonic() - t0
    text = log.read_text(errors="replace")
    rec = {"proof": proof, "config": cfg_name, "binary": exe, "binary_sha256": file_sha256(exe), "flags": flags, "timeout_s": timeout,
           "wall_s": round(wall, 2), "rc": rc, "mem_limit_mb": mem_mb, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "log": str(log)}
    rec.update(parse_log(text))
    m = re.search(r"BENCH_TIME ([0-9.]+) ([0-9]+)", text)
    if m:
        rec["max_rss_mb"] = round(int(m.group(2)) / 1024, 1)
    if timed_out:
        rec["verdict"] = "TIMEOUT"
    elif "verdict" not in rec:
        oom = ("bad_alloc" in text or "Out of memory" in text or "out of memory" in text
               or "memory exhausted" in text)
        # SIGKILL that is not our timeout: the kernel OOM killer (machine out of
        # memory with -j runs in parallel), not this run's own RLIMIT_AS
        if "terminated by signal 9" in text:
            oom = True
            rec["killed_by_system_oom"] = True
        rec["verdict"] = "OOM" if oom else "ERROR"
    return rec


def fmt_cell(r):
    if r is None:
        return ""
    v = r["verdict"]
    if v == "TIMEOUT":
        return f"TO ({int(r['timeout_s'])}s)"
    if v == "OOM":
        if r.get("killed_by_system_oom"):
            return f"OOM (system, {r.get('max_rss_mb', 0):.0f} MB)"
        return f"OOM ({r.get('mem_limit_mb')} MB)"
    rt = r.get("runtime", {})
    solver = rt.get("solver") or rt.get("decision_procedure")
    s = f"{'✓' if v == 'SUCCESS' else v} {r['wall_s']:.0f}s"
    if solver is not None:
        s += f" (sat {solver:.0f}s)"
    return s


def write_markdown(results, path, cfg_table):
    proofs = sorted({r["proof"] for r in results.values()})
    order = list(cfg_table.keys())
    cfgs = [c for c in order if any(r["config"] == c for r in results.values())]
    lines = ["# UAV equivalence proofs: solver benchmark", "",
             "Generated by test/cbmc/bench/run_bench.py from results.json. A cell is the verdict and wall time "
             "(symex + solver), with CBMC's own solver time in parentheses; TO = timed out, OOM = hit the per-run memory limit.", "",
             "| proof | " + " | ".join(cfgs) + " |", "|---|" + "---|" * len(cfgs)]
    for p in proofs:
        lines.append(f"| {p} | " + " | ".join(fmt_cell(results.get(f"{p}|{c}")) for c in cfgs) + " |")
    lines += ["", "| config | binary | flags | description |", "|---|---|---|---|"]
    for c in cfgs:
        exe, flags, desc = cfg_table[c]
        lines.append(f"| {c} | `{exe}` | `{' '.join(flags)}` | {desc} |")
    path.write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-c", "--configs", default="A0,A,B,C1,C2,C,D", help="comma-separated config names")
    ap.add_argument("-p", "--proofs", default="uav_*", help="glob over test/cbmc/proofs (comma-separated)")
    ap.add_argument("-t", "--timeout", type=float, default=900, help="wall-clock timeout per run [s]")
    ap.add_argument("-j", "--jobs", type=int, default=2, help="runs in parallel (mind RAM)")
    ap.add_argument("-m", "--mem-limit-mb", type=int, default=2200, help="address-space limit per run (0: none)")
    ap.add_argument("-o", "--out", default=str(HERE / "results.json"))
    ap.add_argument("--markdown", default=str(HERE / "results.md"))
    ap.add_argument("--logdir", default=str(HERE / "logs"))
    ap.add_argument("--skip-existing", action="store_true", help="skip (proof, config) pairs already in --out (except ERROR results, which are retried)")
    ap.add_argument("--no-goto", action="store_true", help="do not run `make goto` first")
    ap.add_argument("--nan-tolerant", action="store_true",
                    help="use the NaN-tolerant harness variant (make UAV_NAN_TOLERANT=1); needs its own --out")
    ap.add_argument("--foc-real-arith", action="store_true",
                    help="FOC proofs with real * and / instead of the UF abstraction (make FOC_MUL_UF=0); needs its own --out")
    ap.add_argument("--mutants", action="store_true", help="run the mutants of mutants.json (-p matches their names)")
    ap.add_argument("--mutant-dir", default=str(HERE / "mutant-builds"), help="where the mutated copies are built")
    ap.add_argument("--list-configs", action="store_true")
    a = ap.parse_args()

    if a.nan_tolerant:
        if Path(a.out).resolve() == (HERE / "results.json").resolve():
            sys.exit("--nan-tolerant proves a weaker property: give it its own --out (and --markdown, --logdir)")
        os.environ["UAV_NAN_TOLERANT"] = "1"  # seen by every `make` below
    if a.foc_real_arith:
        if Path(a.out).resolve() == (HERE / "results.json").resolve():
            sys.exit("--foc-real-arith is a different formula: give it its own --out (and --markdown, --logdir)")
        os.environ["FOC_MUL_UF"] = "0"  # overrides the proofs' `FOC_MUL_UF ?= 1`

    table = configs()
    if a.list_configs:
        for k, (exe, flags, desc) in table.items():
            ok = "ok " if Path(exe).exists() else "-- "
            print(f"{ok}{k:7s} {desc}\n        {exe} {' '.join(flags)}")
        return 0

    names = [c.strip() for c in a.configs.split(",") if c.strip()]
    for c in names:
        if c not in table:
            sys.exit(f"unknown config {c}; see --list-configs")
        if not Path(table[c][0]).exists():
            sys.exit(f"config {c}: binary {table[c][0]} not found (build it, or set its CBMC_* variable)")
    globs = [g.strip() for g in a.proofs.split(",")]
    proofs = sorted(d.name for d in PROOFS.iterdir()
                    if (d / "cbmc-proof.txt").exists() and any(fnmatch.fnmatch(d.name, g) for g in globs))
    if a.mutants:
        if Path(a.out).resolve() == (HERE / "results.json").resolve():
            sys.exit("--mutants are not the proofs: give them their own --out (and --markdown, --logdir)")
        specs = load_mutants()
        proofs = sorted(m for m in specs if any(fnmatch.fnmatch(m, g) for g in globs))

    out = Path(a.out)
    results = json.loads(out.read_text()) if out.exists() else {}
    lock = threading.Lock()

    if a.mutants and a.no_goto:
        sys.exit("--mutants always builds its copies: drop --no-goto")
    if not a.no_goto:
        for p in proofs:
            if a.mutants:
                r = build_mutant(p, specs[p], a.mutant_dir)
            else:
                r = subprocess.run(["make", "-s", "-C", str(PROOFS / p), "goto"], capture_output=True, text=True)
            if r.returncode:
                tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-15:])
                print(f"error: `make goto` failed in proofs/{p} (exit {r.returncode}); its last lines:\n{tail}",
                      file=sys.stderr, flush=True)
                return 2

    jobs = [(p, c) for p in proofs for c in names
            if not (a.skip_existing and f"{p}|{c}" in results and results[f"{p}|{c}"].get("verdict") != "ERROR")]
    print(f"{len(jobs)} runs: {len(proofs)} proofs x {len(names)} configs, timeout {a.timeout:.0f}s, -j{a.jobs}",
          flush=True)

    def task(pc):
        p, c = pc
        if STOP.is_set():
            return
        rec = run_one(p, c, table[c], a.timeout, Path(a.logdir), a.mem_limit_mb)
        if STOP.is_set():
            return  # cut short by Ctrl-C: not a result
        if a.nan_tolerant:
            rec["harness"] = "nan-tolerant"
        if a.foc_real_arith:
            rec["arith"] = "real"
        if a.mutants:
            rec["variant"] = "mutant"
            rec["expect"] = specs[p]["expect"]
        with lock:
            results[f"{p}|{c}"] = rec
            out.write_text(json.dumps(results, indent=1, sort_keys=True))
            write_markdown(results, Path(a.markdown), table)
            print(f"{p:28s} {c:7s} {fmt_cell(rec)}", flush=True)

    def stop(signum, _frame):  # `kill` or a closed terminal: stop the cbmc runs too, as Ctrl-C does
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)
        raise KeyboardInterrupt

    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        if signal.getsignal(sig) != signal.SIG_IGN:  # nohup: a closed terminal must not stop the run
            signal.signal(sig, stop)
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs)
    futures = [ex.submit(task, j) for j in jobs]
    try:
        for f in concurrent.futures.as_completed(futures):
            f.result()
    except KeyboardInterrupt:
        STOP.set()
        with RUNNING_LOCK:
            pids = list(RUNNING)
        for pid in pids:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        for f in futures:
            f.cancel()
        ex.shutdown(wait=True)
        print(f"interrupted: stopped {len(pids)} cbmc run(s); they are not recorded. "
              f"Finished runs are in {out}; --skip-existing resumes.", flush=True)
        return 130
    ex.shutdown(wait=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
