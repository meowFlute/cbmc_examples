#!/usr/bin/env python3
"""Size and speed of the generated code against the hand code.

    model/code_metrics.py [--out FILE.json] [--compare FILE.json] [--rounds N]

Blinky is measured on its simulated board (model/blinky: ATmega328P at 16 MHz in simavr), the UAV and FOC controllers on
this machine. Three versions of each are built with the same compiler and flags:
  generated   the X2C output as generated, with the X2C library blocks it uses
  controller  the same without X2C's PC-tool support: the oscilloscope block (Scope_Main) is an empty stub and the
              five online-parameter tables are not registered, so the linker drops them and what only they use
  hand        the hand code

Blinky: sizes are those of the whole firmware (start-up code, timer interrupt and controller), and the clock cycles are
those the board counts while the step runs (`make sim`, which also checks the blink rate).

UAV and FOC: each is linked with unused sections removed, starting from its init and step functions, which excludes the C library
and the test program. Reported: code (.text), ROM (constants and initial values of variables), RAM (.data + .bss).
Pointers are 8 bytes here and 4 on a 32-bit microcontroller, which matters for the generated code's RAM and ROM.

UAV and FOC speed: the existing simulators run the generated and the hand code in lockstep (sim.py --compare mbd,hand --tol 0) and
log the closed-loop inputs. Those inputs are replayed through every version; the step is timed (best of several
interleaved replays) and its instructions are counted (callgrind, C library included). Needs gcc, binutils, numpy, scipy
and valgrind, and for Blinky avr-gcc, avr-libc and libsimavr.
"""
import argparse, glob, json, os, re, statistics, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
X2C = Path(os.environ.get("X2C_ROOT", ROOT / "third_party/x2c"))
CFLAGS = ["-std=gnu11", "-O2", "-ffp-contract=off", "-fno-pic", "-ffunction-sections", "-fdata-sections",
          "-fno-asynchronous-unwind-tables", "-w"]
X2C_DEFS = ["-D__GENERIC_X86__", "-DSCOPE_SIZE=64"]
VERSIONS = ("generated", "controller", "hand")
PREFIX = {"uav": "uav_ctrl", "foc": "foc_ctrl"}
SCENARIOS = {"uav": ["ch6_tecs", "ch8", "ch11_fillet"], "foc": ["startup", "speed_steps", "load_step"]}


def sh(*cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"failed: {' '.join(map(str, cmd))[:300]}\n{r.stderr[-2000:]}")
    return r.stdout


def x2c_sources(model, gen):
    used = set(re.findall(r'#include "(\w+)\.h"', (gen / "X2C.h").read_text())) - {"CommonFcts"}
    lib = [Path(p) for b in sorted(used) for p in glob.glob(f"{X2C}/Library/*/Controller/src/{b}.c")]
    common = X2C / "Controller/Common"
    # unused lookup tables are dropped by the linker
    return lib + [common / "CommonFcts.c", common / "TableStruct.c"] + sorted(common.glob("*_Data.c"))


def strip_tool_support(gen, src, d):
    """The sources without X2C's oscilloscope and online-parameter tables."""
    text, n = re.subn(r"(?m)^\s*TableStruct->\w+ = \w+(Table|IdTable);\n", "", (gen / "X2C.c").read_text())
    assert n == 5, f"{gen}: expected 5 table registrations, found {n}"
    (d / "X2C.c").write_text(text)
    return [s for s in src if s.name not in ("X2C.c", "Scope_Main.c")] + [
        d / "X2C.c", ROOT / "test/cbmc/stubs/x2c_uav_scope_stub.c"]


def blinky(tmp):
    """Every version as AVR firmware on the simulated board of model/blinky."""
    where, res, steps = HERE / "blinky", {}, 0
    sh("make", "-s", "-C", where, "board")
    for v in VERSIONS:
        d = tmp / "blinky" / v
        d.mkdir(parents=True)
        elf = d / "blinky_avr.elf"
        args = ["make", "-s", "-C", where, "avr", f"X2C_ROOT={X2C}", f"AVR_ELF={elf}",
                f"IMPL={'hand' if v == 'hand' else 'mbd'}"]
        if v == "controller":
            gen = ROOT / "mbd/blinky/generated"
            src = x2c_sources("blinky", gen) + [gen / "X2C.c", gen / "RamTable.c", gen / "FlashTable.c",
                                                where / "controller_port_mbd.c"]
            args.append("CTRL_SRC=" + " ".join(map(str, strip_tool_support(gen, src, d))))
        sh(*args)
        sec = {m[1]: int(m[2], 16) for m in re.finditer(r"(?m)^\s*\d+ (\.\w+)\s+([0-9a-f]+) ", sh("avr-objdump", "-h", elf))}
        out = sh(where / "build/board_blinky", elf)  # exits non-zero if the blink rate is wrong or a step overruns
        m = re.search(r"mean X2C step = ([\d.]+) cycles over (\d+) steps", out)
        longest = float(re.search(r"longest X2C step = ([\d.]+) us", out)[1])
        steps = int(m[2])
        res[v] = {"code": sec[".text"], "rom": sec.get(".data", 0), "ram": sec.get(".data", 0) + sec.get(".bss", 0),
                  "cycles": float(m[1]), "us_mean": float(m[1]) / 16.0, "us_longest": longest}
    print(f"\nblinky: ATmega328P at 16 MHz (simavr), {steps} steps, blink rate as the model's")
    print(f"  {'':11}{'code B':>8}{'ROM B':>8}{'RAM B':>8}{'cycles/step':>12}{'us mean':>9}{'longest':>9}")
    for v, r in res.items():
        print(f"  {v:11}{r['code']:8}{r['rom']:8}{r['ram']:8}{r['cycles']:12.1f}{r['us_mean']:9.1f}{r['us_longest']:9.1f}")
    return {"steps": steps, "target": "ATmega328P at 16 MHz, simavr", "versions": res,
            "compiler": sh("avr-gcc", "--version").splitlines()[0]}


def build(model, version, tmp):
    """Compile one version; returns (objects, include flags, defines)."""
    d = tmp / model / version
    d.mkdir(parents=True)
    inc = [f"-I{HERE / model}"]
    if version == "hand":
        src = sorted((ROOT / "hand-code" / model).glob("*.c"))
        inc.append(f"-I{ROOT / 'hand-code' / model}")
        defs = []
    else:
        gen = ROOT / "mbd" / model / "generated"
        inc += [f"-I{gen}", f"-I{X2C}/Controller/Common"] + [f"-I{p}" for p in glob.glob(f"{X2C}/Library/*/Controller/inc")]
        defs = X2C_DEFS
        src = x2c_sources(model, gen) + [gen / "X2C.c", gen / "RamTable.c", gen / "FlashTable.c",
                                        HERE / model / "controller_port_mbd.c"]
        if version == "controller":
            src = strip_tool_support(gen, src, d)
    objs = []
    for s in src:
        o = d / f"{s.stem}.o"
        sh("gcc", *CFLAGS, *defs, *inc, "-c", s, "-o", o)
        objs.append(o)
    return objs, inc, defs


def size(model, objs, out):
    p = PREFIX[model]
    roots = [f"{p}_init", f"{p}_step"]
    sh("ld", "-r", "--gc-sections", *[a for r in roots for a in ("-u", r)], "-e", roots[1], *objs, "-o", out)
    code = rom = ram = 0
    for line in sh("objdump", "-h", "-w", out).splitlines():
        m = re.match(r"\s*\d+ (\S+)\s+([0-9a-f]+)\s.*", line)
        if not m or "ALLOC" not in line:
            continue
        name, n = m[1], int(m[2], 16)
        if name.startswith((".note", ".eh_frame")):
            continue
        if "CODE" in line:
            code += n
        elif name.startswith((".rodata", ".data.rel.ro")):
            rom += n
        elif name.startswith(".data"):
            rom += n
            ram += n
        elif name.startswith(".bss"):
            ram += n
        else:
            sys.exit(f"unexpected section {name}")
    return {"code": code, "rom": rom, "ram": ram}


def compare_and_log(model, tmp):
    """Run generated against hand code with the existing simulator, bit-exact; returns the logged inputs and steps."""
    path, where = tmp / f"{model}.in", HERE / model
    make = ("make", "-s", "-C", where, f"X2C_ROOT={X2C}")
    for i in ("mbd", "hand"):
        sh(*make, "lib", f"IMPL={i}")
    jobs = [(s, tmp / f"{model}-{s}.npz") for s in SCENARIOS[model]]
    procs = [subprocess.Popen([sys.executable, "sim.py", s, "--compare", "mbd,hand", "--tol", "0", "--log", str(f)],
                              cwd=where, stdout=subprocess.PIPE, text=True) for s, f in jobs]
    for (s, _), p in zip(jobs, procs):
        out = p.communicate()[0]
        if p.returncode:
            sys.exit(f"{model} {s}: sim.py --compare failed\n{out}")
    # the logged inputs, packed into the interface's own struct (sim.py's ctypes mirror of it)
    pack = """
import sys, numpy as np; sys.path.insert(0, '.')
import sim
n = 0
with open(sys.argv[1], 'wb') as f:
    for name in sys.argv[2:]:
        log = np.load(name)
        for row in zip(*(log[k].tolist() for k in sim.IN_NAMES)):
            u = sim._In()
            for (k, t), v in zip(sim._In._fields_, row):
                setattr(u, k, v if t is sim.ctypes.c_float else int(v))
            f.write(bytes(u)); n += 1
print(n)
"""
    return path, int(sh(sys.executable, "-c", pack, path, *[f for _, f in jobs], cwd=where))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out")
    ap.add_argument("--compare", metavar="FILE.json", help="also print each value next to the one in this earlier --out")
    ap.add_argument("--rounds", type=int, default=10, help="interleaved timing rounds (default 10)")
    ap.add_argument("--models", default="blinky,uav,foc")
    a = ap.parse_args()
    cpu = re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())[1]
    res = {"cpu": cpu, "compiler": sh("gcc", "--version").splitlines()[0], "cflags": CFLAGS, "scenarios": SCENARIOS,
           "models": {}}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for model in a.models.split(","):
            if model == "blinky":
                res["models"][model] = blinky(tmp)
                continue
            m, exe = {}, {}
            for v in VERSIONS:
                objs, inc, defs = build(model, v, tmp)
                m[v] = size(model, objs, tmp / f"{model}-{v}.o")
                exe[v] = tmp / f"{model}-{v}"
                sh("gcc", "-O2", "-std=gnu11", "-no-pie", f"-DBENCH_{model.upper()}", *defs, *inc,
                   HERE / "code_metrics_bench.c", *objs, "-Wl,--gc-sections", "-o", exe[v], "-lm")
            inp, n = compare_and_log(model, tmp)
            times = {v: [] for v in VERSIONS}
            for _ in range(a.rounds):
                for v in VERSIONS:
                    times[v] += map(float, sh("taskset", "-c", "1", exe[v], inp, n, 5).split())
            for v in VERSIONS:
                k = min(n, 20000)
                log = subprocess.run(["valgrind", "--tool=callgrind", f"--callgrind-out-file={tmp}/cg",
                                      f"--toggle-collect={PREFIX[model]}_step", str(exe[v]), str(inp),
                                      str(k), "1"], capture_output=True, text=True).stderr
                m[v].update(ns_best=min(times[v]), ns_median=statistics.median(times[v]),
                            instructions=int(re.search(r"Collected : (\d+)", log)[1]) / k)
            res["models"][model] = {"steps": n, "versions": m}
            print(f"\n{model}: {n} steps")
            print(f"  {'':11}{'code B':>8}{'ROM B':>8}{'RAM B':>8}{'instr/step':>12}{'ns best':>9}{'median':>9}")
            for v in VERSIONS:
                r = m[v]
                print(f"  {v:11}{r['code']:8}{r['rom']:8}{r['ram']:8}{r['instructions']:12.1f}{r['ns_best']:9.1f}{r['ns_median']:9.1f}")
    if a.compare:
        ref = json.loads(Path(a.compare).read_text())
        print(f"\nthis run / {a.compare}\n  this: {cpu}, {res['compiler']}\n  that: {ref['cpu']}, {ref['compiler']}")
        for model, m in res["models"].items():
            for v, r in m["versions"].items():
                q = ref["models"][model]["versions"][v]
                print(f"  {model:7}{v:11}" + "  ".join(f"{k} {r[k]:.0f}/{q[k]:.0f}" for k in
                                                      ("code", "rom", "ram", "cycles", "instructions", "ns_best") if k in r and k in q))
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
