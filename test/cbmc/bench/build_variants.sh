#!/usr/bin/env bash
# Build every CBMC variant that run_bench.py uses, from pinned commits, under one directory, and write an env file
# that points run_bench.py at them. Instructions: REPRODUCING.md.
#
#   test/cbmc/bench/build_variants.sh                          # everything, under ~/cbmc-repro
#   ROOT=/data/cbmc-repro JOBS=4 test/cbmc/bench/build_variants.sh fork lazy proto-cad
#   test/cbmc/bench/build_variants.sh --checkout-only          # trees only, no builds
#   test/cbmc/bench/build_variants.sh --list                   # the table below
#   source ~/cbmc-repro/bench-env.sh && test/cbmc/bench/run_bench.py --list-configs
#
# Variant       tree under $ROOT           commit (git tag on the fork)               build dir             configurations
# fork          cbmc                       $FORK_REV 0f90ec32a1 paper-v1/dyadic-mra   build                 A R B C C1 C2 E0
#                                          (branch paper/dyadic-mra)
# fork-cad      cbmc                       (same tree)                                bench-cadical/build   Af-cad R-cad B-cad C-cad C1-cad C2-cad
# lazy          cbmc-lazy-congruence       $LAZY_REV b65f0e16ca                       build                 D D0 E P Du Pu
#                                          paper-v1/dyadic-lazy-congruence
# lazy-cad      cbmc-lazy-congruence       (same tree)                                bench-cadical/build   D-cad
# exp           cbmc-exp                   $EXP_REV 304ebf3fb7                        build                 XA XD XA-poly XD-poly XD-shift XD-lsb
#                                          paper-v1/basis-experiments                                       XD-class XD-comm XD-all XD-dbg
# exp-cad       cbmc-exp                   (same tree)                                bench-cadical/build   XD-cad XD-comm-cad XD-poly-cad
# upstream-cad  cbmc-upstream              820ff0f555 diffblue tag cbmc-6.11.0        bench-cadical/build   Au A-cad
# proto-cad     cbmc-refine-congruence     $PROTO_REV f34cf82a77 (v7)                 bench-cadical/build   Ru Ruc Ruc-cad Rucn Rucs Ap As Ax Ap-cad
#                                          paper-v1/refine-congruence                                       Ax-cad Bzb Bzbn Cvb Msb Z3b Rucc* Rucci*
#                                                                                                           Ruc-m24* Ruc-tb-cad Ruc-tt-cad Ruc-gap* Axc-cad
# smt2fix       cbmc-smt2-fpa-struct       df98409328 paper-v1/smt2-fpa-struct        build                 Bz Cv Ms Msa Z3
# superset      cbmc-superset              $SUPERSET_REV cec8aa5998                  build                 S-default S-eager S-refine S-dyadic S-bz S-bzb
#                                          paper-v1/upstream-superset
# superset-cad  cbmc-superset              (same tree)                                bench-cadical/build   S-default-cad S-eager-cad S-refine-cad S-dyadic-cad
# split         cbmc-superset-split        $SPLIT_REV 47639f8d83                      build                 S2-refine
#                                          paper-v1/upstream-superset-split (superset + crosswise as its own flag)
# split-cad     cbmc-superset-split        (same tree)                                bench-cadical/build   S2-refine-cad S2-refine-comm-cad
# paper-v2      cbmc-paper-v2              $PAPER_REV paper-v2                       build                 bitblast sharing refine* tuned* dyadic* *-bv *-fp
#                                          (one executable with MiniSat and CaDiCaL)                        (suite paper-v2: everything in the paper)
# bitwuzla      bitwuzla                   tag 0.11.1, via solvers/build_bitwuzla.sh (BASE=$ROOT)           Bzb Bzbn Bz S-bz S-bzb
#
# Tag names above are on the fork (meowFlute/cbmc); the revisions are pinned by hash, so they work before the tags exist
# as long as the commits are fetchable (push the paper-v1/* tags and branches, or set FORK_URL to a local clone).
#
# Revisions of the first Ryzen 7 5800X run (results/ryzen-5800x), kept so that those results stay explainable:
#   FORK 9cfe6859de   LAZY b9dcf50190 paper-v1/dyadic-prototype   PROTO 26410a4c15 (v5) paper-v1/refine-congruence-early
#   SMT2 df98409328 paper-v1/smt2-fpa-struct
# The current FORK and LAZY add a fix for division with a subnormal result under --refine-dyadic
# (regression/cbmc/Float-div-subnormal); PROTO v7 = the v6 tests + the opt-in flags --share-commutative,
# --refine-congruence-comm, --refine-int-point, --refine-trivial-bypass, --refine-topo-taint. With those flags off, v7
# runs the v5 code paths, so Ru/Ruc/Ruc-cad/Ax-cad/Bzb are the same as in the first run.
#
# The superset tree is a clean stack of the upstream pull requests on diffblue develop a48c7a531c (bug fixes A1-A5,
# eager sharing B1-B2, --refine-congruence C1, --refine-dyadic D1-D3). Only cbmc is built by default;
# `SUPERSET_TESTS=1` additionally builds unit, goto-cc and goto-instrument there, for run_superset_cbmc_tests.sh.
#
# A0 is the distribution's cbmc 6.6.0 (/usr/bin/cbmc); it is not built here. The same package's goto-cc builds the
# goto programs that every configuration analyses.
#
# Every cbmc build: CMake, Ninja, CMAKE_BUILD_TYPE=Release, WITH_JBMC=OFF, ccache if installed; sat_impl=minisat2
# in build/ and "minisat2;cadical" in bench-cadical/build/, as on the machine the results come from. The first
# configure of a tree downloads MiniSat 2.2.1 (and CaDiCaL 3.0.0) from the network.
#
# The trees are git worktrees of one clone of the fork ($ROOT/cbmc). A tree that exists already must be at its
# pinned commit with no changes to tracked files, otherwise the script stops. It never deletes anything.
#
# Prototype versions, all on bench/refine-congruence of the fork:
#   v1 c4fa41a5fd  v2 54cba3cc5a  v3 9d45cf5ea3  v4 83b5d558c2  v5 26410a4c15  v6 17c7683b58  v7 f34cf82a77
# The first run used v5 because every reference result with --share-float-ops (Ax, Ax-cad) and the Ruc-cad results came
# from v5, and v5 is the version proposed upstream; the default is now v7 (paper-v1/refine-congruence), which gates
# v6's commutative operand matching behind --share-commutative. The flags that later versions add are off by default, so the
# configurations without them (Ru, Ruc, Ap, Bzb, ...) run the same code on v1-v6. As needs v4 (from v5 on,
# --share-float-ops also shares typecasts and integer operations: that is Ax). v6 also matches commutative operands
# (a*b and b*a); the experiments found no difference on the benchmarks. The branch head adds regression tests only.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT=${ROOT:-$HOME/cbmc-repro}
JOBS=${JOBS:-$(nproc)}
FORK_URL=${FORK_URL:-https://github.com/meowFlute/cbmc.git}
UPSTREAM_URL=${UPSTREAM_URL:-https://github.com/diffblue/cbmc.git}
FORK_REV=${FORK_REV:-0f90ec32a1e14dadea1eeb248a773a9149ca2a06}    # paper-v1/dyadic-mra (first run: 9cfe6859de)
LAZY_REV=${LAZY_REV:-b65f0e16cae19cb1fb0891e0705fb817b14be443}    # paper-v1/dyadic-lazy-congruence (first run: b9dcf50190)
EXP_REV=${EXP_REV:-304ebf3fb71e08b62304227f1221df7a8c14c41f}      # paper-v1/basis-experiments
PROTO_REV=${PROTO_REV:-f34cf82a77ad9efdb665535b06bf79ef34c3d5ce}  # paper-v1/refine-congruence, v7 (first run: 26410a4c15)
SMT2_REV=${SMT2_REV:-df98409328867d60c3ab95ab452d65a864d73f49}    # paper-v1/smt2-fpa-struct
SPLIT_REV=${SPLIT_REV:-47639f8d83be1cdf2cfeda33c3d224ecadeb89b9}  # paper-v1/upstream-superset-split (cand/upstream-superset after the freeze): --refine-congruence-comm split out of C1
SUPERSET_REV=${SUPERSET_REV:-cec8aa5998ecf973690017320cb069a0dba19cdb}  # paper-v1/upstream-superset (cand/upstream-superset tip, 16 commits on develop a48c7a531c)
PAPER_REV=${PAPER_REV:-aeb2ee99804834d8a7116e55b884bbc5de8533ac}  # paper-v2: upstream-superset + the options of the "little benefit" experiments
UPSTREAM_TAG=${UPSTREAM_TAG:-cbmc-6.11.0}
UPSTREAM_REV=${UPSTREAM_REV:-820ff0f555b43fb78e0cd9332e498461bd14244b}
ALL="fork fork-cad lazy lazy-cad exp exp-cad upstream-cad proto-cad smt2fix superset superset-cad split split-cad paper-v2 bitwuzla"
# commit -> tag on the fork (or on diffblue/cbmc), for every commit the paper names. reproduce.py and machine_info.py
# read this table too: keep one "[hash]=tag" per line.
declare -A TAG_OF=(
  [aeb2ee99804834d8a7116e55b884bbc5de8533ac]=paper-v2
  [0f90ec32a1e14dadea1eeb248a773a9149ca2a06]=paper-v1/dyadic-mra
  [b65f0e16cae19cb1fb0891e0705fb817b14be443]=paper-v1/dyadic-lazy-congruence
  [b9dcf501902e7d3e0f5f665e92fc61f0857a758e]=paper-v1/dyadic-prototype
  [304ebf3fb71e08b62304227f1221df7a8c14c41f]=paper-v1/basis-experiments
  [f34cf82a77ad9efdb665535b06bf79ef34c3d5ce]=paper-v1/refine-congruence
  [26410a4c151c4797b3ec330264b28d5e0735f3cb]=paper-v1/refine-congruence-early
  [df98409328867d60c3ab95ab452d65a864d73f49]=paper-v1/smt2-fpa-struct
  [cec8aa5998ecf973690017320cb069a0dba19cdb]=paper-v1/upstream-superset
  [47639f8d83be1cdf2cfeda33c3d224ecadeb89b9]=paper-v1/upstream-superset-split
  [7d3572008674d0d66e0fd6db959dcc77efb644b5]=paper-v1/upstream-superset-final
  [820ff0f555b43fb78e0cd9332e498461bd14244b]=cbmc-6.11.0
)
SUPERSET_TESTS=${SUPERSET_TESTS:-0}  # 1: also build unit, goto-cc, goto-instrument in the superset tree

log() { printf '[build_variants %s] %s\n' "$(date +%H:%M:%S)" "$*"; }
die() { log "error: $*"; exit 1; }
# label <full commit hash>: "tag (short hash)", or "untagged (short hash)"
label() { printf '%s (%s)' "${TAG_OF[$1]:-untagged}" "${1:0:10}"; }

CHECKOUT_ONLY=0
args=()
for a in "$@"; do
  case $a in
    --checkout-only) CHECKOUT_ONLY=1 ;;
    --list) sed -n '/^# Variant/,/^# bitwuzla/p' "${BASH_SOURCE[0]}" | sed 's/^# //'; exit 0 ;;
    -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
    -*) die "unknown option $a" ;;
    *) [[ " $ALL " == *" $a "* ]] || die "unknown variant $a (one of: $ALL)"; args+=("$a") ;;
  esac
done
WANT=" ${args[*]:-$ALL} "
want() { [[ $WANT == *" $1 "* ]]; }

mkdir -p "$ROOT"
G=(git -C "$ROOT/cbmc")

# --- sources ------------------------------------------------------------------------------------------------
if [ ! -d "$ROOT/cbmc/.git" ]; then
  log "clone $FORK_URL"
  git clone -q --no-checkout "$FORK_URL" "$ROOT/cbmc"
fi
have() { "${G[@]}" rev-parse -q --verify "$1^{commit}" > /dev/null; }
# A clone from an earlier run lacks branches pushed since; a plain `git fetch <url>` would only fetch the default
# branch, so fetch every branch and tag of the fork explicitly.
fetched=0
revs=()
want fork || want fork-cad         && revs+=("$FORK_REV")
want lazy || want lazy-cad         && revs+=("$LAZY_REV")
want exp || want exp-cad           && revs+=("$EXP_REV")
want proto-cad                     && revs+=("$PROTO_REV")
want smt2fix                       && revs+=("$SMT2_REV")
want superset || want superset-cad && revs+=("$SUPERSET_REV")
want split || want split-cad       && revs+=("$SPLIT_REV")
want paper-v2                      && revs+=("$PAPER_REV")
for rev in "${revs[@]}"; do
  if ! have "$rev" && [ $fetched = 0 ]; then
    log "fetch $FORK_URL ($(label "$rev") is not in $ROOT/cbmc yet)"
    "${G[@]}" fetch -q "$FORK_URL" '+refs/heads/*:refs/remotes/origin/*' '+refs/tags/*:refs/tags/*' \
      || die "git fetch $FORK_URL failed"
    fetched=1
  fi
  have "$rev" || die "$(label "$rev") is not in $FORK_URL"
done
if want upstream-cad; then
  have "refs/tags/$UPSTREAM_TAG" || "${G[@]}" fetch -q "$UPSTREAM_URL" "refs/tags/$UPSTREAM_TAG:refs/tags/$UPSTREAM_TAG"
  [ "$("${G[@]}" rev-parse "refs/tags/$UPSTREAM_TAG^{commit}")" = "$UPSTREAM_REV" ] ||
    die "tag $UPSTREAM_TAG is not $UPSTREAM_REV"
fi

# tree <dir> <commit>: check out <commit> in <dir>, or check that <dir> already has it
tree() {
  local dir=$1 rev=$2
  rev=$("${G[@]}" rev-parse "$rev^{commit}")
  [ -e "$dir/CMakeLists.txt" ] || log "check out $(label "$rev") in $dir"
  if [ "$dir" = "$ROOT/cbmc" ] && [ ! -e "$dir/CMakeLists.txt" ]; then
    "${G[@]}" checkout -q --detach "$rev"  # first use of the clone (made with --no-checkout)
  elif [ "$dir" != "$ROOT/cbmc" ] && [ ! -e "$dir" ]; then
    "${G[@]}" worktree add -q --detach "$dir" "$rev"
  fi
  [ -z "$(git -C "$dir" status --porcelain --untracked-files=no)" ] || die "$dir has changes to tracked files"
  if [ "$(git -C "$dir" rev-parse HEAD)" != "$rev" ]; then
    # a tree from an earlier run at an older pin: move it (its build directories stay; ninja rebuilds what changed)
    log "tree $dir: $(label "$(git -C "$dir" rev-parse HEAD)") -> $(label "$rev")"
    git -C "$dir" checkout -q --detach "$rev" || die "cannot check out $rev in $dir"
  fi
  [ "$(git -C "$dir" rev-parse HEAD)" = "$rev" ] || die "$dir is not at $rev"
  log "tree $dir at $(label "$rev")"
}

# build <tree> <build dir> <sat_impl> [extra ninja targets]
build() {
  local src=$1 bdir=$1/$2 sat=$3 targets=(cbmc "${@:4}") launcher=() what
  what=$(label "$(git -C "$1" rev-parse HEAD)")
  command -v ccache > /dev/null && launcher=(-DCMAKE_CXX_COMPILER_LAUNCHER=ccache)
  mkdir -p "$bdir"
  if [ ! -f "$bdir/build.ninja" ]; then
    log "configure $what in $bdir (sat_impl=$sat)"
    cmake -S "$src" -B "$bdir" -G Ninja -DCMAKE_BUILD_TYPE=Release -DWITH_JBMC=OFF "-Dsat_impl=$sat" "${launcher[@]}" \
      > "$bdir/configure.log" 2>&1 || { tail -n 30 "$bdir/configure.log"; die "configure failed: $bdir/configure.log"; }
  fi
  log "build $what in $bdir (ninja -j$JOBS ${targets[*]})"
  ninja -C "$bdir" -j"$JOBS" "${targets[@]}" > "$bdir/build.log" 2>&1 || { tail -n 30 "$bdir/build.log"; die "build failed: $bdir/build.log"; }
  log "built $what: $bdir/bin/cbmc, version $("$bdir/bin/cbmc" --version)"
}

want fork || want fork-cad         && tree "$ROOT/cbmc" "$FORK_REV"
want lazy || want lazy-cad         && tree "$ROOT/cbmc-lazy-congruence" "$LAZY_REV"
want exp || want exp-cad           && tree "$ROOT/cbmc-exp" "$EXP_REV"
want superset || want superset-cad && tree "$ROOT/cbmc-superset" "$SUPERSET_REV"
want split || want split-cad       && tree "$ROOT/cbmc-superset-split" "$SPLIT_REV"
want paper-v2                      && tree "$ROOT/cbmc-paper-v2" "$PAPER_REV"
want upstream-cad                  && tree "$ROOT/cbmc-upstream" "$UPSTREAM_REV"
want proto-cad                     && tree "$ROOT/cbmc-refine-congruence" "$PROTO_REV"
want smt2fix                       && tree "$ROOT/cbmc-smt2-fpa-struct" "$SMT2_REV"

cat > "$ROOT/bench-env.sh" <<EOF
# Written by test/cbmc/bench/build_variants.sh: source it before test/cbmc/bench/run_bench.py.
export CBMC_FORK=$ROOT/cbmc/build/bin/cbmc
export CBMC_FORK_CADICAL=$ROOT/cbmc/bench-cadical/build/bin/cbmc
export CBMC_PATCHED=$ROOT/cbmc-lazy-congruence/build/bin/cbmc
export CBMC_PATCHED_CADICAL=$ROOT/cbmc-lazy-congruence/bench-cadical/build/bin/cbmc
export CBMC_EXP=$ROOT/cbmc-exp/build/bin/cbmc
export CBMC_EXP_CADICAL=$ROOT/cbmc-exp/bench-cadical/build/bin/cbmc
export CBMC_SUPERSET=$ROOT/cbmc-superset/build/bin/cbmc
export CBMC_SUPERSET_CADICAL=$ROOT/cbmc-superset/bench-cadical/build/bin/cbmc
export CBMC_SPLIT=$ROOT/cbmc-superset-split/build/bin/cbmc
export CBMC_SPLIT_CADICAL=$ROOT/cbmc-superset-split/bench-cadical/build/bin/cbmc
export CBMC_PAPER=$ROOT/cbmc-paper-v2/build/bin/cbmc
export CBMC_UPSTREAM_CADICAL=$ROOT/cbmc-upstream/bench-cadical/build/bin/cbmc
export CBMC_REFCONG=$ROOT/cbmc-refine-congruence/bench-cadical/build/bin/cbmc
export CBMC_SMT2FIX=$ROOT/cbmc-smt2-fpa-struct/build/bin/cbmc
export BITWUZLA=$ROOT/bitwuzla/build/src/main/bitwuzla
EOF
log "wrote $ROOT/bench-env.sh"
[ "$CHECKOUT_ONLY" = 1 ] && { log "checkout only: no builds"; exit 0; }

# --- builds ---------------------------------------------------------------------------------------------------
want fork         && build "$ROOT/cbmc" build minisat2
want fork-cad     && build "$ROOT/cbmc" bench-cadical/build "minisat2;cadical"
want lazy         && build "$ROOT/cbmc-lazy-congruence" build minisat2
want lazy-cad     && build "$ROOT/cbmc-lazy-congruence" bench-cadical/build "minisat2;cadical"
want exp          && build "$ROOT/cbmc-exp" build minisat2
want exp-cad      && build "$ROOT/cbmc-exp" bench-cadical/build "minisat2;cadical"
want upstream-cad && build "$ROOT/cbmc-upstream" bench-cadical/build "minisat2;cadical"
want proto-cad    && build "$ROOT/cbmc-refine-congruence" bench-cadical/build "minisat2;cadical"
want smt2fix      && build "$ROOT/cbmc-smt2-fpa-struct" build minisat2
superset_extra=(); [ "$SUPERSET_TESTS" = 1 ] && superset_extra=(unit goto-cc goto-instrument)
want superset     && build "$ROOT/cbmc-superset" build minisat2 "${superset_extra[@]}"
want superset-cad && build "$ROOT/cbmc-superset" bench-cadical/build "minisat2;cadical"
want split         && build "$ROOT/cbmc-superset-split" build minisat2
want split-cad     && build "$ROOT/cbmc-superset-split" bench-cadical/build "minisat2;cadical"
want paper-v2     && build "$ROOT/cbmc-paper-v2" build "minisat2;cadical" unit goto-cc goto-instrument
want bitwuzla     && BASE=$ROOT JOBS=$JOBS "$HERE/solvers/build_bitwuzla.sh"
log "done; next: source $ROOT/bench-env.sh && $HERE/run_bench.py --list-configs"
