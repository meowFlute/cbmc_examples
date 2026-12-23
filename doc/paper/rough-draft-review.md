# Mathematics & Quantitative Review of Second Draft (2026-12-22)

This note records the mathematical audit of the second draft of the paper (`doc/paper/`, dated 2026-12-22) and the rationale for every edit applied to `sections/03_math.tex`, `sections/05_fruit.tex`, `sections/06_untangle.tex`, `sections/10_conclusion.tex`, and `scripts/generate_tables.py` (regenerating `tables/tab_foc_hard.tex`, `tables/tab_negatives.tex`, and `main.pdf`).

---

## 1. Mathematical Claims Verified as Correct (Unchanged)

The following arguments in the draft were checked and needed no mathematical correction:

- **CEGAR soundness (Lemma 1, `sections/03_math.tex`):** Soundness of `UNSAT` and model-checked `SAT` verdicts once every emitted lemma is valid with respect to the ground-truth circuit encoding.
- **Two's-complement dyadic prefix cells (Definition 2 & §3.8):** For every width $w$ and depth $0 \le d \le w$ (including $d = 0$ and $d = 1$), the $w$-bit two's-complement integers sharing a top-$d$-bit prefix form a single contiguous integer interval $[\ell, u]$ with $u - \ell = 2^{w-d} - 1$.
- **IEEE-754 single-sign prefix cells (§3.8):** Fixing the sign bit and any prefix that does not reach the all-ones special exponent yields a contiguous closed interval of finite floats, because unsigned bit-pattern order coincides with magnitude order within each sign.
- **Corner extremum proof of Theorem 1 under IEEE-754 numerical order (`<=`):** Component-wise monotonicity of $+$, $-$, bilinear $\times$, and zero-free $\div$ over real boxes $I_a \times I_b$, composed with monotonicity of all five IEEE-754 rounding modes $\mathrm{rnd}_\rho$.
- **Integer modular wrap-around threshold (§3.8):** Suppressing modular product bounds when $M - m \ge 2^w - 1$ is exact because $[m, M] \cap \mathbb{Z}$ contains $M - m + 1$ consecutive integers, covering all $2^w$ residues iff $M - m \ge 2^w - 1$. When $M - m \le 2^w - 2$, $[m, M]$ crosses at most one wrap-around boundary (spaced $2^w$ apart) and therefore always reduces modulo $2^w$ to either one interval or a union of two intervals.
- **Arithmetic right shift (§3.8):** Two's-complement arithmetic right shift satisfies $x \gg 31 = \lfloor x / 2^{31} \rfloor$ for all signed 64-bit integers (negative values included), which is non-decreasing.
- **Exhaustive `binary16` pair count & rational reconstruction (§3.6, §5.4, `mine_relations.py`):** Evaluating both $f(x, y)$ and $f(y, x)$ on all $2^{16}(2^{16}+1)/2$ unordered pairs covers all $2^{32}$ ordered pairs. In `mine_relations.py`, rational reconstruction modulo $P = 2^{61}-1$ with remainder stop threshold $N = 2^{30}$ and denominator bound $D = 2^{16}$ satisfies $2 N D = 2^{47} < P$, guaranteeing exact recovery of every reduced fraction with $|n|, d \le 2^{16}$.

---

## 2. Mathematical Fixes Applied

### 2.1 Integer $\div$ and $\bmod$ semantics (`sections/03_math.tex`, §3.1)
- **Original text:** Defined $o_k \in \{+,-,\times,\div,\bmod\}$ on $w$-bit two's-complement integers via a single formula $\llbracket a \circ b \rrbracket = (a \circ b) \bmod 2^w$.
- **Why it was wrong:** Over $\mathbb{R}$ (or $\mathbb{Z}$), $a / b$ is not an integer, and C's integer `/` and `%` are neither congruence-invariant modulo $2^w$ nor Euclidean $\bmod$ (e.g., $(-7) \mathbin{\%} 2 = -1$ in C, whereas Euclidean $\bmod$ is $+1$).
- **Edit:** Separated the ring operations $+,-,\times$ ($\llbracket a \circ b \rrbracket = (a \circ b) \bmod 2^w$, identical for signed and unsigned) from $\div,\bmod$ with $b \neq 0$, where operands are first interpreted as signed values in $[-2^{w-1}, 2^{w-1}-1]$ (or $[0, 2^w-1]$ when unsigned), C's truncated-toward-zero quotient $\mathrm{trunc}(a/b)$ or remainder $a - \mathrm{trunc}(a/b)b$ is computed, and the result is reduced modulo $2^w$ (wrapping only $(-2^{w-1}) \div (-1)$).

### 2.2 Non-functional corner cases of CBMC's exact circuits & missing validity guards in Equations (2), (3), and (4) (`sections/03_math.tex`, §§3.1, 3.4–3.6)
- **Original text:** Stated that $\llbracket o \rrbracket$ is always a function, and wrote point lemmas (Eq. 2), congruence lemmas (Eq. 3), and commutativity lemmas (Eq. 4) without restricting $\rho$ to valid IEEE-754 rounding modes or $b \neq 0$ for integer $\div,\bmod$. (Section 3.4 also had a minor prose contradiction, saying upstream `--refine-arithmetic` emits $\rho_k = v_\rho$ two sentences before noting that upstream omits $\rho_k = v_\rho$ in Issue 05.)
- **Why it was wrong:** Definition 1 defines lemma validity against all satisfying assignments of CBMC's ground-truth circuits $C_o$. In two cases $C_o$ is a **nondeterministic relation**, not a function:
  1. **Invalid rounding modes ($\rho \notin \mathcal{R} = \{0,1,2,3,4\}$):** CBMC represents `__CPROVER_rounding_mode` as a 32-bit `int`. Outside $\{0..4\}$, `float_utilst::rounder` allocates a fresh unconstrained variable (`prop.new_variable()`). Two identical operations with $\rho_i = \rho_j = 5$ receive independent unconstrained rounding bits and can satisfy $C_o$ with $r_i \neq r_j$, falsifying $(a_i = a_j \land b_i = b_j \land \rho_i = \rho_j) \Rightarrow r_i = r_j$. (This is why commits A5, B1, C1, D3, and D4 guard on valid rounding modes.)
  2. **Integer division/remainder by zero ($b = 0$):** Equivalence harnesses run with `--no-standard-checks`, and `bv_utilst::divider` leaves quotient and remainder unconstrained when $b = 0$. Two divisions by zero can satisfy $C_\div$ with $r_i \neq r_j$, falsifying $(a_i = a_j \land b_i = b_j) \Rightarrow r_i = r_j$ unless $b_i \neq 0$. (Commit B1 enforces this for eager circuit sharing.)
- **Edit:** Defined $\mathcal{R} = \{0,1,2,3,4\}$ in §3.1, noted explicitly that $C_o$ is a relation outside $\rho \in \mathcal{R}$ and $b \neq 0$, added $\rho \in \mathcal{R}$ and $b \neq 0$ (for integer $\div,\bmod$) to Equations (2)–(4) and eager sharing, and fixed the Issue 05 attribution in §3.4.
- **Code follow-up to double-check:** Commit B1 checks that a divisor bit is constant-true before sharing integer `/` or `%`; confirm that `C1`, `C2`, and `D3` on the CBMC branch similarly skip integer `/, %` point and congruence lemmas when the witness has $v_b = 0$.

### 2.3 Signed zeros (`+0.0` vs. `-0.0`), "finite floats", and singleton termination in Eq. (5) (`sections/03_math.tex`, §§3.1, 3.8)
- **Original text:**
  1. §3.1 defined $\llbracket a \circ_\rho b \rrbracket = \mathrm{rnd}_\rho(a \circ b)$ "for finite floats" and placed "zeros" in the separate special-case list.
  2. §3.8 stated: *"At full depth a cell is a single point and (\ref{eq:encl}) becomes a point lemma, so the loop still terminates."*
- **Why it was wrong:**
  1. In IEEE-754, $\pm 0$ *are* finite floats, and when an operand is $\pm 0$ the output sign bit is not determined by the real number $a \circ b = 0 \in \mathbb{R}$ alone (e.g., $(-0.0) \times 1.0 = -0.0$ vs. $(+0.0) \times 1.0 = +0.0$).
  2. Theorem 1 is valid under **IEEE-754 numerical comparison** (`<=`, where $-0.0 \le +0.0$ and $+0.0 \le -0.0$), which is what CBMC's two float comparators encode. Under IEEE `<=`, however, Eq. (5) at full depth ($L = U = +0.0$, e.g. for $1.0 + (-1.0)$ in RNE) asserts $+0.0 \le r_k \le +0.0$, which permits **both** $r_k = +0.0$ and $r_k = -0.0$. Because CBMC's miter and `check_SAT` compare floats **bit-for-bit**, a spurious witness with $r_k = -0.0$ violates the exact operation yet already satisfies Eq. (5) at full depth. Termination in the implementation actually comes from emitting bit-exact equality on singleton cells (`EXACT_BITS`) and falling back to the exact circuit after a split cap on binary operations.
- **Edit:** Restricted the real-rounding rule in §3.1 to *finite nonzero* floats (noting IEEE-754's zero-sign rule when $a + (-a) = 0$); specified IEEE-754 numerical order in Eq. (5) and Theorem 1 (and clarified overflow to $\pm\infty$ or largest finite magnitude according to $\rho$); and replaced the false full-depth point-lemma claim with singleton bit-exact equality + binary split-cap fallback.

### 2.4 Bit-level commutativity of floating-point addition (`sections/03_math.tex`, §3.6; `sections/10_conclusion.tex`, §10.1)
- **Original text:** Stated Eq. (4) for $o \in \{+, \times\}$, noted that NaN payload symmetry depends on CBMC's circuit encoding, and then justified only multiplication (`binary16` exhaustive simulator).
- **Why it needed fixing:** Left $o = +$ unjustified on NaN payloads (and unlike real x86 hardware, which propagates the first NaN operand's payload and is non-commutative on two distinct NaNs, CBMC is symmetric for a structural reason).
- **Edit:** Added both pieces of evidence from `results/share-commutative`: (1) CBMC's `pack` circuit canonicalizes every NaN output to a single quiet-NaN bit pattern regardless of operand payloads, and (2) CaDiCaL directly proved CBMC's `binary32` and `binary64` addition circuits bit-for-bit commutative across all five rounding modes in $\mathcal{R}$ (221 s). Clarified in §10.1 that the remaining unproved `binary32` symmetry gap is specifically for *multiplication*.

### 2.5 Linear envelopes and `<math.h>` ULP bounds (`sections/03_math.tex`, §3.8)
- **Original text:** Described linear envelopes for "smooth univariate functions" Inside "one binade" using "a slope that is a sum of two powers of two", called `<math.h>` "the one place where validity rests on an assumption outside IEEE-754", and wrote `<math.h>` bounds as $[\mathrm{down}(f_{\min}(I)) - u\,\mathrm{ulp},\; \mathrm{up}(f_{\max}(I)) + u\,\mathrm{ulp}]$ using "glibc's documented error bounds" as default.
- **Why it needed fixing:**
  1. Smoothness alone does not make secant and tangent lines valid bounds over a cell: $f$ must be convex or concave ($f''$ of constant sign, no inflection point in the cell), and **both** the input cell and the coarse output bound must lie within a single sign and binade (otherwise the output float's mantissa grid has a $2\times$ slope kink across output binade boundaries).
  2. Decreasing functions require **signed** dyadic slopes (numerator with at most two set bits), not only positive sums of two powers of two.
  3. Linear envelopes (including on IEEE-754 `sqrt`) also use host `long double` evaluation with outward heuristic guard margins.
  4. $\mathrm{ulp}$ is not constant across a multi-binade output range $f(I)$; the engine actually steps $u$ representable floats outward ($\mathrm{pred}^u$ / $\mathrm{succ}^u$, sign-preserving across $\pm 0$) with a uniform default $u = 2$ covering glibc's bounds on the supported functions.
- **Edit:** Updated both paragraphs in §3.8 with these exact hypotheses and notation.
- **Code detail worth keeping in mind:** Right at a power of two $2^k$ (e.g., $1.0$), one `pred` step downward moves by $\frac{1}{2}\mathrm{ulp}(2^k)$ (`2^-24` for `binary32`) rather than $1\,\mathrm{ulp}(2^k)$ (`2^-23`), which the revised text notes explicitly.

### 2.6 Modular vs. integer nullspace in trace relation mining (`sections/05_fruit.tex`, §5.3)
- **Original text:** Claimed the trace miner searched for *"linear relations modulo $2^{64}$ (by nullspace search modulo a large prime with rational reconstruction, checked on all rows)"*.
- **Why it was wrong:** Because $\gcd(2^{64}, p) = 1$ for $p = 2^{61} - 1$, there is no ring homomorphism $\mathbb{Z}/2^{64}\mathbb{Z} \to \mathbb{F}_p$. A wrapping relation $\sum_j c_j x_{i,j} + c_0 \equiv 0 \pmod{2^{64}}$ satisfies $\sum_j c_j x_{i,j} + c_0 = k_i \cdot 2^{64}$ over $\mathbb{Z}$ with a row-dependent wrap count $k_i$; modulo $p = 2^{61}-1$, this reduces to $\equiv 8 k_i \not\equiv 0 \pmod p$ whenever $k_i$ varies across rows. Nullspace search modulo $2^{61}-1$ finds **non-wrapping $\mathbb{Z}$-linear relations** with small coefficients ($|c_j| \le 2^{16}$), which are then verified modulo $2^{64}$ on all rows (finding true wrapping $\mathbb{Z}_{2^{64}}$-linear relations would require 2-adic / Howell normal form).
- **Edit:** Reworded §5.3 to *"exact integer linear relations with small coefficients (found by nullspace search modulo $2^{61}-1$ with rational reconstruction, then checked modulo $2^{64}$ on all rows)"*.

---

## 3. Baseline & Table Fixes (`scripts/generate_tables.py`, `sections/05_fruit.tex`, `sections/06_untangle.tex`)

### 3.1 Table 4 (`tables/tab_negatives.tex`) and §5.7: uncommuted experimental branches vs. commuted baseline
- **Issue:** In `runs/paper-v1/results.json` (parts 8 and 9), `XD-comm` ran `['--refine-dyadic', '--dyadic-lazy-commutative']`, whereas `XD-poly`, `XD-shift`, `XD-lsb`, and `XD-class` all ran **without** `--dyadic-lazy-commutative`. Comparing them against `XD-comm` as if each option had been added *on top of* commutative matching confounded two things:
  - `XD-lsb` (`8/20`) dropped from `10/20` only because it lacked `--dyadic-lazy-commutative` (losing `foc_11a_step_invpark` and `foc_14_step_vlim`).
  - `XD-poly` and `XD-shift` (`10/20`) *did* change verdicts: they missed `invpark` and `vlim` (no commutative matching) while closing two easier cones (`foc_11b_step_invclarke` and `foc_15c_step_duty`), proving `1/6` hard cones (Park) vs. `3/6` for `XD-comm`.
- **Edit:** Updated `gen_negatives()` in `scripts/generate_tables.py` and §5.7 in `sections/05_fruit.tex` to state explicitly that the four experimental branches build on the dyadic prototype without lazy commutative matching (`no comm.`), report `(proved/6 hard)` alongside `proved/20` on FOC, and include the uncommuted `D` baseline (`10/10`, from dataset `A` part 1) on the 10 hard UAV proofs.

### 3.2 Table 6 (`tables/tab_foc_hard.tex`) and §6.2: isolating commutative matching on classic refinement
- **Issue:** Table 6's caption states that the *without*/*with* commutative columns isolate what commutative matching contributes on top of each kind of refinement, but Column 3 used `S2-refine-cad` (*tuned* refinement without commutative) while Column 4 used `Rucci-cad` (which dropped the three loop-tuning flags `--max-node-refinement 24 --refine-trivial-bypass --refine-topo-taint`, used the prototype binary, and was labeled `"Refinement with commutative"`, a name Table 1 assigns to `Rucc` *without* `--refine-int-point`).
- **Edit:** Switched Column 4 in `gen_foc_hard()` (`scripts/generate_tables.py`) to `("P", 10, "S-refine-cad")` (*Tuned refin. with commutative*, already present in `runs/paper-v1` part 10: Clarke `1298 s`, $q$-loop `71 s`, `5/6` proved) so Columns 3 and 4 differ only in commutative matching, and updated the Clarke timing reference in `sections/06_untangle.tex` from "22--29 minutes for classic refinement" to "about 22 minutes for tuned refinement".


---

## 4. Full-Manuscript Review: Factual & Data-vs-Text Items (Open — For Orchestrator)

> **Status note:** Sections 1–3 above were applied in commit `553ba1c`, and the §2.2 zero-divisor follow-up found and fixed `--refine-dyadic`'s `approx_cache` bug in `cand/upstream-superset` commit `7d35720086` (`doc/paper/review-followup-div0.md`). Sections 4–6 below list the remaining manuscript items across `main.tex`, `sections/01`–`10`, `scripts/generate_tables.py`, and `refs.bib`.

### R1. FOC proof count (`46 + 20 + 3 proofs`) double-counts subsets and misdescribes one-sided UB harnesses
- **Where:** `sections/02_examples.tex` (§2.3 heading and bullet list, lines 17–23).
- **Issue:**
  1. Writing `(46 + 20 + 3 proofs)` next to `Blinky (6 proofs)` and `UAV (14 proofs)` reads as 69 distinct FOC proofs, whereas `test/cbmc/proofs/foc_*` contains **46 proof harnesses total** (`6 + 14 + 46 = 66` harnesses across the repository).
  2. The **20 real-arithmetic cones** and **3 uncut whole-step proofs** are subsets of those 46 harnesses recompiled with `FOC_MUL_UF=0` (and the 3 uncut step proofs *with* UF are counted both inside the 46 and again in `+ 3`).
  3. The first bullet says *"46 abstracted proofs. Multiplication and division are replaced on both sides by the same uninterpreted function..."*, which does not apply to all 46: 11 of the 46 (`foc_30_hand_ub_strict` and `foc_30a`–`foc_30j`) are one-sided undefined-behavior checks on the hand code alone, `foc_02l_mul_commutes` is a standalone commutativity check, `foc_02k_mul_uf_facts` checks UF helper assumptions, and `foc_20a_hand_glue` checks hand glue.
  4. Nowhere in the paper is the 46-harness abstracted result reported (`44/46` proved in `runs/paper-v1` part 3 under both `S-eager-cad` and `S-dyadic-cad`, failing only the two large uncut whole-step proofs `foc_10_step_modes` and `foc_10b_step_idq`).
- **Action:** Change the §2.3 heading to `(46 proofs; 20 cones + 3 whole steps also run with real arithmetic)` (or `(46 harnesses)`), break down the 46 harnesses accurately (equivalence cones, 3 uncut whole steps, init/helper/glue proofs, and 11 hand-code UB proofs), state the `44/46` abstracted result, and present the `20 + 3` real-arithmetic runs clearly as `FOC_MUL_UF=0` rebuilds of those subsets.

### R2. Uncut whole-step claims overstate failure on `foc_11` (UF vs. real) and budget scope (`3600 s / 8 GB`)
- **Where:** `sections/06_untangle.tex` (§6.4, lines 29–34).
- **Issue:**
  1. Line 32 states: *"The third, FOC's combined inverse Park and Clarke step, is proved **only** by dyadic refinement with CaDiCaL, in 138\,s."* That holds **only with real 64-bit multiplication** (`runs/paper-v1` part 6: `S-dyadic-cad` `137.7 s`, `S-eager-cad` and `S-refine-cad` TO at 900 s). *With* the multiplication abstraction (`runs/paper-v1` parts 3 & 5; dataset `A` parts 5 & 7), *every* configuration—including stock CBMC (`351–669 s`), `Bit-blast + sharing` (`125.6 s`), `Tuned refinement + commutative` (`130.0 s`), and `Dyadic` (`111.4 s`)—proves `foc_11_step_invpark_clarke`.
  2. Line 31 states: *"Every configuration in this paper fails on the uncut whole-step proofs... and the two FOC ones still fail with the multiplication abstraction, an hour and 8\,GB."* In `runs/paper-v1` (parts 1, 3, 5, 6), the integrated `S-*` configurations were only run at **900 s and 2000 MB** (`S-dyadic-cad` hit 2000 MB on `foc_10_step_modes` in `9.9 s`); only the earlier baseline suite (`O` parts 1 & 5: `A`, `Ap-cad`, `Ax-cad`, `Bzb`, `D`, `Ruc`) ran `foc_10_step_modes` and `foc_10b_step_idq` at `3600 s / 8000 MB`, and `uav_20_master_inductive` was only run at `900 s / 2000 MB`.
- **Action:** Specify *"with real multiplication"* for the `138 s` `foc_11` claim (noting that all configurations prove `foc_11` under the multiplication abstraction), and state the exact budgets used (`900 s / 2000 MB` for all configurations on `uav_20`, `foc_10`, `foc_10b`, plus `3600 s / 8000 MB` for the baseline configurations on `foc_10` and `foc_10b` with UF).

### R3. Update branch commit / `D4` description and complete binary provenance
- **Where:** `sections/07_superset.tex` (§7.1, lines 11–16) and `sections/08_guidelines.tex` (Table 8 caption, line 20).
- **Issue:**
  1. Commit `7d35720086` on `cand/upstream-superset` extended `D4` so `--refine-dyadic`'s `approx_cache` also refuses to share integer `/` and `%` without a constant-true divisor literal (`doc/paper/review-followup-div0.md`). §7.1 line 11 currently describes `D4` only for invalid rounding modes, and Table 8 cites `47639f8d83` as the branch tip.
  2. §7.1's *"Which binary produced which number"* omits several columns: `Tuned refinement + commutative` uses the split build (`S2-refine-comm-cad`, `47639f8d83`) in Table 2 and Table 5 row 1, and the frozen build (`S-refine-cad`, `cec8aa5998`) in Table 5 row 2, Table 6, and Table 7; `Refin. + comm. + int. points` (`Rucci-cad`, Table 3) also comes from prototype `f34cf82a77`; `Upstream refinement` (`Ru`, Table 2) and `Dyadic without commutative (baseline)` (`D`, Table 4) come from dataset `A` (`26410a4c15` and `b9dcf50190`); and Table 4's `XD-*` rows come from `paper-v1/basis-experiments` (`304ebf3fb7`).
  3. Also check `scripts/generate_tables.py` lines 224–225 (`gen_solvers()`): the CaDiCaL `"CBMC, bit-blast + sharing"` row currently pulls `("A", 2, "Ax-cad")` instead of `("P", 1, "S-eager-cad")` (both prove `6/10` on `UAV_HARD`, so switching the CaDiCaL row to `("P", 1, "S-eager-cad")` avoids an unnecessary extra binary in Table 7).
- **Action:** Mention `7d35720086` alongside `47639f8d83` in §7.1 (noting all FOC divisions guard `den != 0`, so no frozen benchmark verdicts/timings are affected), update `D4`'s description and Table 8's commit hash, tighten the provenance paragraph in §7.1 (and add a short note to Table 1's caption that flag names match the split branch), and optionally point Table 7's `Bit-blast + sharing (CaDiCaL)` row at `("P", 1, "S-eager-cad")`.

### R4. Recommend `Tuned refinement + commutative` (rather than untuned `Rucci-cad`) as second choice for Q31
- **Where:** `sections/08_guidelines.tex` (item 5, line 11; Table 8 row 4, line 32).
- **Issue:** Both places currently recommend *untuned* `refinement + commutative + integer points (CaD)` (`18/20`). On the integrated branch, **`Tuned refinement + commutative (CaD)`** (`S-refine-cad`) also proves `18/20` at 900 s (`runs/paper-v1` part 4) and `5/6` hard cones at 3600 s (`runs/paper-v1` part 10), and is much faster on Clarke (`1298 s` vs. `1754 s`) and $q$-loop (`71 s` vs. `199 s`).
- **Action:** Recommend `Tuned refinement + commutative (CaD)` as the parallel/second-choice configuration for \qfmt{31} cones in §8 item 5 and Table 8 row 4 so all guidelines use the same two core refinement configurations.

---

## 5. Technical & Methodological Additions Reviewers Will Expect (Open — For Orchestrator)

### R5. Resolve the visible `\authornote` in §2 (add architecture / cone-cut diagrams or remove note)
- **Where:** `sections/02_examples.tex` (line 5) and `main.tex` (line 24).
- **Issue:** The orange `[Author note: Planned addition: for each example, a figure of the model and a short description of what each block or subsystem does...]` renders in `main.pdf`.
- **Action:** Add compact block-flow TikZ diagrams (at least for `UAV` and `FOC`) showing signal flow and where the 10 `UAV` / 20 `FOC` cone cuts sit—or, if deferring figures to a later revision, remove/comment out `\authornote{...}` before circulating.

### R6. Justify compositional cone-cut soundness, state coupling, and one-sided UB checking
- **Where:** `sections/02_examples.tex` (§2.4, lines 24–25).
- **Issue:** §2.4 spends three sentences on cone cutting, while §5.3 later reveals two subtleties that make naive cutting non-trivial: (1) X2C's `Mult_FiP32` writes clamped `INT32_MIN` operands back into upstream `Out` fields in place, and (2) X2C blocks store differently scaled internal state than the hand code's `s_ctrl`. Reviewers will ask:
  - How do you guarantee that every cone's entry assumptions are discharged by upstream cone assertions + initialization proofs (`*_01_init`), with no cyclic dependencies or unmodeled reads of mutated `Out` fields across cuts?
  - Why is checking undefined behavior on the *hand code alone* sufficient when equivalence proofs use `--no-standard-checks`?
- **Action:** Expand §2.4 by one short paragraph explaining (a) the state-coupling invariants and mechanical wiring/closure check (`test/cbmc/bench/foc_wired_closure.py` and `foc_20a_hand_glue`), and (b) why separate strict UB harnesses (`blinky_06`, `uav_30`, `foc_30*`) on the hand code pair with bit-exact two's-complement / IEEE-754 equivalence harnesses.

### R7. Ground or scope the `<math.h>` and range-enclosure claims
- **Where:** `sections/03_math.tex` (§3.8), `sections/04_dyadic.tex` (§4.3, line 20), and `sections/08_guidelines.tex` (item 6 & Table 8 row 5).
- **Issue:** §3.8 presents unary linear envelopes and `--dyadic-libm-ulp`, §4.3 states *"On range and `<math.h>` obligations, where there is no twin operation to match and congruence never fires, enclosures are the only mechanism in this paper that makes progress"*, and §8 recommends `--refine-dyadic` with `--dyadic-libm-ulp`. However, none of the three MBD suites (`Blinky`, `UAV`, `FOC`) exercises unary linear envelopes or `--dyadic-libm-ulp` (`UAV` models `<math.h>` functions as shared uninterpreted functions on both sides).
- **Action:** Explicitly tie the range and `<math.h>` claims in §4.3 and Table 8 to CBMC's 36-test `dyadic_refinement` regression suite (§7.3) rather than leaving readers looking for them in the MBD tables, and cite 1–2 concrete transcendental/range tests from that suite that stock CBMC's `math.c` models cannot prove.

### R8. State the dyadic engine's default schedule parameters & internal hash-consing
- **Where:** `sections/03_math.tex` (§3.5, line 66–69; §3.8, lines 117–126).
- **Issue:**
  1. §3.7 gives exact defaults for tuned classic refinement (`24` point lemmas, constants $0, \pm 1, 2^k$), but §3.8 omits the dyadic refinement schedule parameters (`3` initial prefix bits, `3` bits per split step, and the binary-operation split caps before exact-circuit fallback, e.g., `12` for 32-bit float `+/-` and `16` for `*/÷`, `24`/`48` at 64-bit).
  2. Both `--refine-congruence` and `--refine-dyadic` already perform internal literal-level structural sharing (`approximation_cache` / `approx_cache`) on abstracted operations, whereas `--share-float-ops` adds sharing for non-abstracted bit-blasted operations and typecasts. Without stating this in §3.5, Table 1 makes `Tuned refinement` (which omits `--share-float-ops`) look as if it lacks structural sharing on multipliers.
- **Action:** Add one sentence in §3.8 giving the dyadic split defaults and caps, and one sentence in §3.5 clarifying internal approximation sharing vs. `--share-float-ops`.

### R9. Missing control cell (`--`) in Table 5 and exact baseline solver versions in §6.3 / Table 7
- **Where:** `tables/tab_ekf.tex` / `scripts/generate_tables.py` (`gen_ekf()`), `sections/06_untangle.tex` (§6.3), `sections/09_related.tex` (line 17).
- **Issue:**
  1. In Table 5 (`tab_ekf.tex`), `Dyadic without comm. (CaD)` proves the 3600 s NaN-tolerant EKF in `1089 s` (row 2), but row 1 (`Default harness (900 s)`) has `--` (not run) right next to `Dyadic with comm. (CaD)` = `TO`. Completing or explaining that cell removes a conspicuous gap in the $2 \times 2$ EKF ablation. *(Optional 15-min control run on Ryzen, or note why omitted if Ryzen is unavailable.)*
  2. In Table 7 (`tab_solvers.tex`), `CBMC, tuned refinement + commutative (CaDiCaL)` (`7/10`) is shown on the NaN-tolerant harness because `paper-v1` part 2 ran before the split; add a brief note in §6.3 or Table 7's caption explaining why `+ commutative` appears there (or run `S2-refine-cad` on NaN-tolerant `UAV_HARD`).
  3. Exact versions of the baseline solvers are recorded in `runs/paper-v1/results.json` and `runs/Ryzen-7-5800X-8-8c16t-30g-20261220-0819/results.json` (`machine.tools` / `cbmc_binaries`) but never stated in the paper: **CBMC 6.11.0** (`develop` `a48c7a531c`), **MiniSat 2.2.1**, **CaDiCaL 3.0.0**, **Bitwuzla 0.11.1**, **cvc5 1.3.2**, **MathSAT5 5.6.20**, and **Z3 4.13.3**.
- **Action:** Report the exact version of every SAT/SMT solver in §6.3 (or §3.9 + §6.3), explain the `+ commutative` row in Table 7, and either fill or explain the `--` cell in Table 5.

---

## 6. Bibliography & LaTeX Polish (Open — For Orchestrator)

### R10. Fix integer-to-integer wavelet citation in §10.3 (`DS98` $\to$ Calderbank et al. 1998)
- **Where:** `sections/10_conclusion.tex` (line 20) and `refs.bib`.
- **Issue:** §10.3 cites `\cite{DS98}` (Daubechies & Sweldens, *"Factoring Wavelet Transforms into Lifting Steps"*, *JFAA* 1998, which factors real-valued wavelets) for *"integer-to-integer wavelet monitors"*. Integer-to-integer lifting wavelets were introduced in the companion paper by **A. R. Calderbank, I. Daubechies, W. Sweldens, and B.-L. Yeo**, *"Wavelet Transforms That Map Integers to Integers"*, *Applied and Computational Harmonic Analysis*, vol. 5, no. 3, pp. 332–369, 1998 (already listed in `doc/foundations/dyadic_mra_theory.md` ref #12).
- **Action:** Add `@article{CDSY98, ...}` to `refs.bib` and cite `\cite{CDSY98}` (or `\cite{DS98,CDSY98}`) in `sections/10_conclusion.tex`.

### R11. Clean up `refs.bib` entries (`BSS19`, `MBD+18`, `Bie+24`, `BCF+06`, field consistency)
- **Where:** `refs.bib`, `sections/03_math.tex`.
- **Issue:**
  1. `BSS19` (Brain, Schanda, Sun, TACAS 2019) and `MBD+18` (Muller et al., *Handbook of Floating-Point Arithmetic*, 2018) are uncited in the `.tex` files; citing `BSS19` in §3.2 (floating-point bit-blasting) and `MBD+18` in §3.8 (monotonicity of IEEE-754 rounding and ULPs) puts both to good use (or remove them if unneeded).
  2. `sections/03_math.tex` line 168 writes `CaDiCaL~3.0~\cite{Bie+24}` while `Bie+24` is titled `{CaDiCaL} 2.0` (CAV 2024)—clarify as `CaDiCaL~3.0~\cite{Bie+24}` with version 3.0.0 noted in the solver list, or add a `note` if desired.
  3. In `BCF+06` (`refs.bib:12`), `{SMT(EUF $\cup$ T)}` has unformatted `T` (change to `{SMT($\mathcal{EUF} \cup \mathcal{T}$)}` or `{SMT(EUF $\cup$ $\mathcal{T}$)}`).
  4. Standardize missing `pages` / `volume` / `publisher` fields across `@inproceedings` and `@article` entries before submission.

### R12. Fix remaining LaTeX overfull/underfull boxes, forward-reference cues, and repository URLs
- **Where:** `main.tex`, `scripts/generate_tables.py` (`gen_ekf()`), `sections/04_dyadic.tex` (§§4.3–4.4), `sections/07_superset.tex` (line 12).
- **Issue:**
  1. `main.log` has two `Overfull \hbox` warnings:
     - `tables/tab_ekf.tex` (`4.79pt too wide`): change `\setlength{\tabcolsep}{3pt}` to `2.5pt` (or wrap in `\resizebox{\textwidth}{!}{...}`) in `gen_ekf()`.
     - `sections/07_superset.tex` line 12 (`8.54pt too wide` on `\texttt{paper-v1/basis-experiments}`): reword slightly so the monospace tag does not protrude into the margin.
  2. `main.bbl` has two `Underfull \hbox` warnings (`badness 3668` and `4341`) on the `glibc-math` URL; loading `\usepackage{xurl}` before `hyperref` in `main.tex` allows clean URL line breaks.
  3. `sections/04_dyadic.tex` (§§4.3–4.4) forward-references Tables 2, 3, 5, and 7 two to six pages before they appear; adding section pointers on first mention (e.g., `(Section~\ref{sec:fruit}, Table~\ref{tab:uav})`) tells readers those tables appear in the later empirical sections.
  4. Add the concrete public repository URLs / Zenodo archival DOI (or anonymize if targeting a double-blind venue) where `main.tex` and `sections/02_examples.tex` say *"the accompanying public repositories"*.

---

## 7. Orchestrator Verification Checklist

After implementing `R1`–`R12`:
1. Run `make -C doc/paper all` and confirm exit code `0`.
2. Check `grep -E "Overfull|Undefined|Multiply" doc/paper/main.log` returns no matches.
3. Confirm every table number in `doc/paper/tables/*.tex` is generated unmodified by `doc/paper/scripts/generate_tables.py` from `test/cbmc/bench/runs/*/results.json`.
4. Confirm every commit hash, solver version, and proof count in `sections/*.tex` matches `test/cbmc/bench/build_variants.sh`, `test/cbmc/proofs/`, and `runs/paper-v1/results.json`.
