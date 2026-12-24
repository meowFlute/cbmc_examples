#!/usr/bin/env bash
# CBMC's own tests against the superset build ($ROOT/cbmc-superset, built by `SUPERSET_TESTS=1 build_variants.sh superset`):
# unit tests, the regression/cbmc CORE suite, the regression directories of the superset's own features, and a
# differential run of every Float* regression directory under the opt-in modes S-eager, S-refine, S-dyadic and
# S-dyadic-share.
# Writes a Markdown summary and exits non-zero if anything unexpected fails. Instructions: REPRODUCING.md.
#
#   test/cbmc/bench/run_superset_cbmc_tests.sh                       # ROOT=~/cbmc-repro, JOBS=$(nproc)
#   ROOT=/data/cbmc-repro JOBS=8 OUT=runs/<tag>/superset-cbmc-tests.md test/cbmc/bench/run_superset_cbmc_tests.sh
#   EXHAUSTIVE=1 test/cbmc/bench/run_superset_cbmc_tests.sh          # also the slow [.fmul_symmetry_exhaustive] unit test
#   STAGES="unit core"  test/cbmc/bench/run_superset_cbmc_tests.sh   # a subset of: unit core targeted differential
#
# Stages (each one's output is in $LOGS/<stage>.log):
#   unit          build/bin/unit (run from unit/, as CMake does), then "[dyadic]", "[dyadic_lazy_comm]", "[fmul_symmetry]"
#                 (and "[.fmul_symmetry_exhaustive]" if EXHAUSTIVE=1)
#   core          the CORE profile of regression/cbmc as CMake registers it (cbmc-CORE: test.pl -e -p -C -X smt-backend,
#                 with --validate-goto-model --validate-ssa-equation)
#   targeted      the directories of the superset's features with the default command (no extra flags)
#   differential  every Float*/float* directory with test.pl -c "<cbmc> <mode flags>" for each mode; a failure here only
#                 means the mode behaves differently from the default; the ones listed in KNOWN_DIFFERENT (tests that
#                 check default-mode output such as a CNF size or a statistics line) are reported as "expected
#                 differences" and do not fail the script.
set -uo pipefail

ROOT=${ROOT:-$HOME/cbmc-repro}
JOBS=${JOBS:-$(nproc)}
OUT=${OUT:-superset-cbmc-tests.md}
EXHAUSTIVE=${EXHAUSTIVE:-0}
STAGES=${STAGES:-"unit core targeted differential"}
TREE=${TREE:-$ROOT/cbmc-superset}
CBMC=$TREE/build/bin/cbmc
UNIT=$TREE/build/bin/unit
LOGS=${LOGS:-$(dirname "$(realpath -m "$OUT")")/superset-cbmc-tests-logs}

# Differential modes: name, then the flags added to the default command.
MODE_NAMES=(S-eager S-refine S-dyadic S-dyadic-share)
declare -A MODE_FLAGS=(
  [S-eager]="--share-float-ops --share-commutative"
  [S-refine]="--refine-arithmetic --refine-congruence --refine-int-point --max-node-refinement 24 --refine-trivial-bypass --refine-topo-taint"
  [S-dyadic]="--refine-dyadic"
  [S-dyadic-share]="--refine-dyadic --share-float-ops --share-commutative"
)
# Directories of regression/cbmc that are expected to differ under a mode: "<mode>:<directory>" (or "*:<directory>").
# None: on the paper-v1 superset (2026-12-21) every Float* directory gives the default verdict under every mode.
KNOWN_DIFFERENT=()

# Feature directories (shell globs relative to regression/cbmc; those that do not exist are skipped and listed).
TARGETED=(dyadic_refinement 'share-float-ops-*' 'share-commutative-*' 'Float-div-subnormal*'
          Float-overflow-round-to-away refine-arith-symbolic-rounding Float-no-simp9 smt2-fpa-struct-float-member
          basis_experiments 'refine-congruence-*' 'refine-int-point*' 'refine-trivial-bypass*' 'refine-topo-taint*')

die() { echo "run_superset_cbmc_tests: $*" >&2; exit 2; }
[ -x "$CBMC" ] || die "$CBMC not found (build it: SUPERSET_TESTS=1 ROOT=$ROOT build_variants.sh superset)"
case " $STAGES " in *" unit "*) [ -x "$UNIT" ] || die "$UNIT not found (build with SUPERSET_TESTS=1)";; esac
command -v perl > /dev/null || die "perl is needed for regression/cbmc/test.pl"
REG=$TREE/regression/cbmc
[ -d "$REG" ] || die "$REG not found"
mkdir -p "$LOGS" "$(dirname "$OUT")"
export TESTPL_COLOR_OUTPUT=0
FAILED_STAGES=0
SUMMARY=()      # table rows
DETAILS=()      # failure lists, Markdown

add_row() { SUMMARY+=("| $1 | $2 | $3 | $4 | $5 |"); }
details() { DETAILS+=("" "### $1" "" '```' "${@:2}" '```'); }
now() { date +%s; }

# test_pl <stage name> <cbmc command line> <test.pl options...> -- [directories]: run test.pl in regression/cbmc;
# sets T_FOUND T_FAILED T_SKIPPED T_FAILNAMES (space separated directories) T_RC.
test_pl() {
  local name=$1 cmd=$2; shift 2
  local opts=() dirs=()
  while [ $# -gt 0 ] && [ "$1" != -- ]; do opts+=("$1"); shift; done
  [ "${1:-}" = -- ] && shift
  dirs=("$@")
  local log=$LOGS/$name.log
  (cd "$REG" && perl ../test.pl -j"$JOBS" -s "ss-$name" -c "$cmd" "${opts[@]}" "${dirs[@]}") > "$log" 2>&1
  T_RC=$?  # test.pl exits with the number of failures, which wraps at 256: T_FAILED is checked as well
  T_FOUND=$(sed -n 's/^ *\([0-9]*\) tests\? found.*/\1/p' "$log" | tail -1)
  T_FAILED=$(sed -n 's/^ *\([0-9]*\) of [0-9]* tests\? failed.*/\1/p' "$log" | tail -1)
  T_SKIPPED=$(sed -n 's/.*, \([0-9]*\) tests\? skipped.*/\1/p' "$log" | tail -1)
  T_FOUND=${T_FOUND:-?}; T_FAILED=${T_FAILED:-0}; T_SKIPPED=${T_SKIPPED:-0}
  [ "$T_FAILED" != 0 ] && [ "$T_RC" = 0 ] && T_RC=1
  T_FAILNAMES=$(sed -n 's/^Failed test: \([^/]*\)\/.*/\1/p' "$log" | sort -u | tr '\n' ' ')
  mv -f "$REG/tests-ss-$name.log" "$LOGS/$name.testpl.log" 2> /dev/null
}

known_different() {  # <mode> <dir>
  local k
  for k in "${KNOWN_DIFFERENT[@]:-}"; do
    [ "$k" = "$1:$2" ] || [ "$k" = "*:$2" ] && return 0
  done
  return 1
}

want() { [[ " $STAGES " == *" $1 "* ]]; }

echo "superset tree: $TREE ($(git -C "$TREE" rev-parse --short=10 HEAD 2> /dev/null)); cbmc: $("$CBMC" --version | head -1); JOBS=$JOBS"

# --- unit -------------------------------------------------------------------------------------------------------
if want unit; then
  tags=("" "[dyadic]" "[dyadic_lazy_comm]" "[fmul_symmetry]")
  # the paper-v2 tree also has the options of the "little benefit" experiments
  [ -d "$REG/basis_experiments" ] && tags+=("[polynorm]" "[polynorm_shifts]" "[dyadic_lsb]" "[float_class_lemmas]")
  for tag in "${tags[@]}"; do
    n=${tag:-default}; n=${n//[^A-Za-z0-9_]/_}
    t0=$(now)
    # as CMake runs it: some tests read data files relative to unit/
    if [ -n "$tag" ]; then (cd "$TREE/unit" && "$UNIT" "$tag") > "$LOGS/unit-$n.log" 2>&1; else (cd "$TREE/unit" && "$UNIT") > "$LOGS/unit-$n.log" 2>&1; fi
    rc=$?
    res=$(grep -E 'test cases:|All tests passed' "$LOGS/unit-$n.log" | tr '\n' ' ')
    add_row "unit ${tag:-(default suite)}" "$([ $rc = 0 ] && echo pass || echo FAIL)" "${res:-no summary line}" "-" "$(( $(now) - t0 )) s"
    [ $rc = 0 ] || { FAILED_STAGES=$((FAILED_STAGES + 1)); details "unit $tag failed (tail of $LOGS/unit-$n.log)" "$(tail -n 25 "$LOGS/unit-$n.log")"; }
  done
  if [ "$EXHAUSTIVE" = 1 ]; then
    # one process per rounding mode (FMUL_RM, as ieee_floatt numbers them), single-threaded each: at most JOBS at a time
    tag="[.fmul_symmetry_exhaustive]"
    rm -f "$LOGS"/unit-fmul_exhaustive-rm*
    for m in 0 1 2 3 4; do
      while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
      (t0=$(now); cd "$TREE/unit"; FMUL_RM=$m "$UNIT" "$tag" > "$LOGS/unit-fmul_exhaustive-rm$m.log" 2>&1
       echo "$? $(( $(now) - t0 ))" > "$LOGS/unit-fmul_exhaustive-rm$m.rc") &
    done
    wait
    for m in 0 1 2 3 4; do
      log=$LOGS/unit-fmul_exhaustive-rm$m.log
      rc=1; secs="?"; read -r rc secs < "$LOGS/unit-fmul_exhaustive-rm$m.rc"
      # a pass must also have evaluated the pairs: a filter that matches no test exits with 0
      pairs=$(sed -n 's/^ *exhaustive check: \([0-9]*\) pairs.*/\1/p' "$log")
      [ "$rc" = 0 ] && [ -z "$pairs" ] && rc=1
      add_row "unit $tag, rounding mode $m" "$([ "$rc" = 0 ] && echo pass || echo FAIL)" "${pairs:-no} operand pairs" "-" "$secs s"
      [ "$rc" = 0 ] || { FAILED_STAGES=$((FAILED_STAGES + 1)); details "unit $tag failed in rounding mode $m (tail of $log)" "$(tail -n 25 "$log")"; }
    done
  fi
fi

# --- core -------------------------------------------------------------------------------------------------------
if want core; then
  t0=$(now)
  # as regression/cbmc/CMakeLists.txt registers cbmc-CORE: perl test.pl -e -p -c "<cbmc> --validate-goto-model
  # --validate-ssa-equation" -C CORE -X smt-backend (the -X gcc-only is MSVC only)
  test_pl core "$CBMC --validate-goto-model --validate-ssa-equation" -e -p -C -X smt-backend --
  bad=$T_FAILED; [ "$T_RC" != 0 ] && [ "$bad" = 0 ] && bad="?"
  add_row "regression/cbmc CORE" "$([ "$T_RC" = 0 ] && echo pass || echo FAIL)" "$T_FOUND found" "$bad" "$(( $(now) - t0 )) s"
  [ "$T_RC" = 0 ] || { FAILED_STAGES=$((FAILED_STAGES + 1)); details "CORE failures ($LOGS/core.log)" "${T_FAILNAMES:-see log}"; }
fi

# --- targeted ---------------------------------------------------------------------------------------------------
if want targeted; then
  t0=$(now); dirs=(); missing=()
  for g in "${TARGETED[@]}"; do
    found=0
    for d in "$REG"/$g; do [ -d "$d" ] && { dirs+=("$(basename "$d")"); found=1; }; done
    [ $found = 1 ] || missing+=("$g")
  done
  mapfile -t dirs < <(printf '%s\n' "${dirs[@]}" | sort -u)
  # Every level (CORE, THOROUGH, FUTURE, KNOWNBUG) is not wanted: CORE only, like CI.
  test_pl targeted "$CBMC" -e -p -C -- "${dirs[@]}"
  add_row "targeted feature directories (${#dirs[@]})" "$([ "$T_RC" = 0 ] && echo pass || echo FAIL)" "$T_FOUND found" "$T_FAILED" "$(( $(now) - t0 )) s"
  details "targeted directories" "${dirs[*]}" "${missing[@]:+not present in this tree: ${missing[*]}}"
  [ "$T_RC" = 0 ] || { FAILED_STAGES=$((FAILED_STAGES + 1)); details "targeted failures ($LOGS/targeted.log)" "${T_FAILNAMES:-see log}"; }
fi

# --- differential -----------------------------------------------------------------------------------------------
if want differential; then
  mapfile -t fdirs < <(cd "$REG" && ls -d Float* float* 2> /dev/null | sort -u)
  for m in "${MODE_NAMES[@]}"; do
    t0=$(now)
    test_pl "diff-$m" "$CBMC ${MODE_FLAGS[$m]}" -e -p -C -- "${fdirs[@]}"
    unexpected=(); expected=()
    for d in $T_FAILNAMES; do
      if known_different "$m" "$d"; then expected+=("$d"); else unexpected+=("$d"); fi
    done
    st=pass; [ ${#expected[@]} -gt 0 ] && st="pass (${#expected[@]} expected differences)"
    if [ ${#unexpected[@]} -gt 0 ] || { [ "$T_RC" != 0 ] && [ -z "$T_FAILNAMES" ]; }; then
      st=FAIL; FAILED_STAGES=$((FAILED_STAGES + 1))
    fi
    add_row "differential $m (${MODE_FLAGS[$m]})" "$st" "${#fdirs[@]} directories, $T_FOUND tests" "$T_FAILED" "$(( $(now) - t0 )) s"
    [ ${#expected[@]} -gt 0 ] && details "expected differences under $m" "${expected[@]}"
    [ ${#unexpected[@]} -gt 0 ] && details "UNEXPECTED failures under $m ($LOGS/diff-$m.log)" "${unexpected[@]}"
  done
fi

# --- summary ----------------------------------------------------------------------------------------------------
{
  echo "# CBMC's own tests"
  echo
  echo "- tree: \`$TREE\` at \`$(git -C "$TREE" rev-parse HEAD 2> /dev/null)\`"
  echo "- cbmc: $("$CBMC" --version | head -1), sha256 $(sha256sum "$CBMC" | cut -d" " -f1)"
  echo "- host: $(nproc) CPUs, JOBS=$JOBS, $(date -Iseconds)"
  echo "- stages: $STAGES; EXHAUSTIVE=$EXHAUSTIVE"
  echo
  echo "| stage | result | tests | failed | time |"
  echo "|---|---|---|---|---|"
  printf '%s\n' "${SUMMARY[@]}"
  [ ${#DETAILS[@]} -gt 0 ] && printf '%s\n' "${DETAILS[@]}"
  echo
  echo "Logs: \`$LOGS\`. Overall: $([ $FAILED_STAGES = 0 ] && echo PASS || echo "FAIL ($FAILED_STAGES stage(s))")."
} > "$OUT"
cat "$OUT"
[ $FAILED_STAGES = 0 ]
