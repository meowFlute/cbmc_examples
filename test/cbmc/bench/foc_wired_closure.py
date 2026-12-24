#!/usr/bin/env python3
"""Structural check of the model side of the wired step proofs (include/foc_wired_harness.h).

The wired harnesses run, on the model side, only a list of X2C block updates (the cone of the asserted property) in
place of X2C_Update_1(). That is sound when, for every unit (a wired_model_*() function or an #ifdef FOC_WIRED_* branch):

  1. every block of the list is a block X2C_Update_1() updates (and is listed once);
  2. every input of every block is wired to an inport, a constant block (no Update), a block of the same list, or a
     CUT value (a leading `M.x.Out = ...;` the harness sets, shared with the hand side);
     (an edge whose producer is updated LATER than its consumer in X2C_Update_1() reads the previous step's value: a
     state read, accepted when the producer is not in the list);
  3. for every wiring edge producer -> consumer inside the list, the list order is the order of X2C_Update_1()
     (so the consumer reads the same value, fresh or stale, as in the real update);
  4. a cut block is not also updated in the unit, and every cut value is asserted equal to the hand value by an
     assertion on `M.<block>.Out` in some other unit (the proof that justifies the cut);
  5. (coverage) every block of X2C_Update_1() is in at least one unit;
  6. (in-place clamp) Mult_FiP32 rewrites an input that is INT32_MIN in place, i.e. in its producer's Out field. The
     cuts do not model that, so every producer wired to a Mult_FiP32 input is either read by Mult_FiP32 blocks only
     (which all apply the same clamp), or never INT32_MIN: an Add/Sub (foc_02i asserts it for all inputs), or a
     block with its own `assert(M.<block>.Out != INT32_MIN)` in the harness.

It parses the generated X2C.c and the harness text; it checks the lists, not the asserted properties. Usage:
  foc_wired_closure.py [-v]
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
X2C = (ROOT / "mbd/foc/generated/X2C.c").read_text()
HARNESS = (HERE.parent / "include/foc_wired_harness.h").read_text()
PROOFS = HERE.parent / "proofs"
verbose = "-v" in sys.argv

# ---- the generated model --------------------------------------------------------------------------------------
upd_body = X2C[X2C.index("void X2C_Update_1(void)"):]
upd_body = upd_body[:upd_body.index("\n}\n")]
order = [m.group(2) for m in re.finditer(r"(\w+)_Update\(&x2cModel\.blocks\.([\w.]+)\);", upd_body)]
index = {b: i for i, b in enumerate(order)}
types = {m.group(2): m.group(1) for m in re.finditer(r"(\w+)_Update\(&x2cModel\.blocks\.([\w.]+)\);", upd_body)}

# input wiring: consumer -> {producer block path or ('inport', name)}
edges = {}
for m in re.finditer(r"x2cModel\.blocks\.([\w.]+?)\.(\w+)\s*=\s*&x2cModel\.(blocks|inports)\.([\w.]+?)(\.Out)?;", X2C):
    consumer, field, kind, prod, _ = m.groups()
    if kind == "inports":
        continue
    edges.setdefault(consumer, set()).add(prod)

# ---- the units of the harness -----------------------------------------------------------------------------------
stmt_re = re.compile(r"^\s*(?:M\.([\w.]+)\.Out\s*=[^=][^;]*;|(\w+)_Update\(&M\.([\w.]+)\);|(wired_model_\w+)\(([^)]*)\);)", re.M)

functions = {}
for m in re.finditer(r"static void (wired_model_\w+)\([^)]*\)\n\{\n(.*?)\n\}\n", HARNESS, re.S):
    functions[m.group(1)] = m.group(2)


def parse(text):
    """-> (cuts, updates) in statement order; calls to other wired_model_* functions are expanded."""
    cuts, ups = [], []
    for m in stmt_re.finditer(text):
        cut, utype, upath, call, _ = m.groups()
        if cut:
            cuts.append(cut)
        elif utype:
            ups.append(upath)
        elif call in functions:
            c2, u2 = parse(functions[call])
            cuts += c2
            ups += u2
    return cuts, ups


units = {}
for name, body in functions.items():
    units[name] = (body, name)
harness_body = HARNESS[HARNESS.index("void harness(void)"):]
for m in re.finditer(r"#ifdef (FOC_WIRED_\w+)\n(.*?)\n#endif", harness_body, re.S):
    units[m.group(1)] = (m.group(2), m.group(1))

# a unit that only calls a function is that function's unit; branches that also run inline lists are units of their own
bad = 0
covered = set()
asserted = {}   # block path -> units asserting M.<path>.Out
for uname, (text, _) in units.items():
    for a in re.finditer(r"assert\(([^;]*)\);", text):
        for p in re.finditer(r"M\.([\w.]+)\.Out(?! != INT32_MIN)", a.group(1)):
            asserted.setdefault(p.group(1), set()).add(uname)
# assertions of the plain proofs' own harnesses
for h in PROOFS.glob("foc_*/*_harness.c"):
    for a in re.finditer(r"assert\(([^;]*)\);", h.read_text()):
        for p in re.finditer(r"M\.([\w.]+)\.Out(?! != INT32_MIN)", a.group(1)):
            asserted.setdefault(p.group(1), set()).add(h.name)


def err(unit, msg):
    global bad
    bad += 1
    print(f"FAIL {unit}: {msg}")


for uname, (text, _) in sorted(units.items()):
    if uname.startswith("wired_model_"):
        continue  # checked through the branch that calls it, but also on its own below
    cuts, ups = parse(text)
    if not ups:
        continue
    units_checked = True

for uname, (text, _) in sorted(units.items()):
    cuts, ups = parse(text)
    if not ups:
        continue
    cutset = set(cuts)
    upset = set(ups)
    pos = {}
    for i, b in enumerate(ups):
        if b in pos:
            err(uname, f"{b} listed twice")
        pos[b] = i
    for b in ups:
        if b not in index:
            err(uname, f"{b} is not updated by X2C_Update_1()")
            continue
        covered.add(b)
        for y in edges.get(b, ()):
            if y in index:                      # producer is an updated block
                if y in cutset:
                    if y in upset:
                        err(uname, f"cut block {y} is also updated")
                elif y not in upset:
                    if index[y] > index[b]:
                        pass                    # stale read: the pre-step value, i.e. the coupled state (LoopBreaker)
                    else:
                        err(uname, f"input of {b}: {y} is neither in the list nor a cut")
                else:
                    if (pos[y] < pos[b]) != (index[y] < index[b]):
                        err(uname, f"order of {y} -> {b} differs from X2C_Update_1()")
            # else: constant block or non-updated source
    for c in cutset:
        others = asserted.get(c, set()) - {uname}
        if not others:
            err(uname, f"cut {c} is not asserted anywhere else")
        elif verbose:
            print(f"  {uname}: cut {c} <- {', '.join(sorted(others))}")
    if verbose:
        print(f"ok   {uname}: {len(ups)} blocks, cuts {sorted(cutset)}")

# rule 6: in-place clamping by Mult_FiP32
readers = {}
for consumer, producers in edges.items():
    for y in producers:
        readers.setdefault(y, set()).add(consumer)
never_min = set(re.findall(r"assert\(M\.([\w.]+)\.Out != INT32_MIN\)", HARNESS))
clamped = sorted({y for b in order if types[b] == "Mult_FiP32" for y in edges.get(b, ())})
for y in clamped:
    others = sorted(r for r in readers[y] if types.get(r) != "Mult_FiP32")
    if others and types.get(y) not in ("Add_FiP32", "Sub_FiP32") and y not in never_min:
        err("in-place clamp", f"{y} ({types.get(y)}) feeds a Mult_FiP32 and {', '.join(others)}, and may be INT32_MIN")
    elif verbose:
        print(f"ok   in-place clamp: {y}" + ("" if others else " (read by Mult_FiP32 only)"))

missing = [b for b in order if b not in covered]
if missing:
    print("blocks of X2C_Update_1() in no list:", ", ".join(missing))
    bad += len(missing)
print(f"{len(order)} blocks in X2C_Update_1(), {len(covered)} covered by the lists; {'NO PROBLEMS' if not bad else str(bad) + ' PROBLEM(S)'}")
sys.exit(1 if bad else 0)
