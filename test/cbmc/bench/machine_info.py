#!/usr/bin/env python3
"""Describe this machine and the benchmark toolchain, so that results from different machines can be compared.

  test/cbmc/bench/machine_info.py            # Markdown
  test/cbmc/bench/machine_info.py --json     # the dictionary reproduce.py stores with every result file

Covers the hardware (CPU model, physical cores, logical CPUs, memory, swap, /tmp), the OS, the toolchain, the proof
tooling and SMT solvers, and every cbmc binary run_bench.py would use (after `source <root>/bench-env.sh` if they
were built with build_variants.sh): its version, the commit of its source tree, a sha1 of the tree's local changes
and its CMake options. Paths under $HOME are printed as ~. The host name is not recorded.
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = str(Path.home())


def sh(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, LC_ALL="C"))
        return r.stdout if r.stdout.strip() else r.stderr
    except (OSError, subprocess.SubprocessError):
        return ""


def first_line(text):
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def tilde(s):
    return s.replace(HOME, "~") if isinstance(s, str) else s


def meminfo_mb():
    out = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, v = line.split(":", 1)
            if k in ("MemTotal", "MemAvailable", "SwapTotal"):
                out[k] = int(v.split()[0]) // 1024
    except OSError:
        pass
    return {"mem_total_mb": out.get("MemTotal"), "mem_available_mb": out.get("MemAvailable"),
            "swap_total_mb": out.get("SwapTotal")}


def cpu():
    info = {"logical_cpus": os.cpu_count()}
    lscpu = sh(["lscpu"])
    fields = dict(re.findall(r"^([^:\n]+):\s*(.*)$", lscpu, re.M))
    info["model"] = fields.get("Model name") or platform.processor() or None
    info["sockets"] = fields.get("Socket(s)")
    info["threads_per_core"] = fields.get("Thread(s) per core")
    info["max_mhz"] = fields.get("CPU max MHz")
    info["l2_cache"] = fields.get("L2 cache")
    info["l3_cache"] = fields.get("L3 cache")
    info["hypervisor"] = fields.get("Hypervisor vendor")
    cores = set()
    for line in sh(["lscpu", "-p=CORE,SOCKET"]).splitlines():
        if line and not line.startswith("#"):
            cores.add(line.strip())
    if not cores:  # fall back to /proc/cpuinfo
        phys = core = None
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("physical id"):
                    phys = line.split(":")[1].strip()
                elif line.startswith("core id"):
                    core = line.split(":")[1].strip()
                    cores.add(f"{core},{phys}")
        except OSError:
            pass
    info["physical_cores"] = len(cores) or os.cpu_count()
    gov = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    info["governor"] = gov.read_text().strip() if gov.exists() else None
    return info


def os_info():
    d = {"kernel": f"{platform.system()} {platform.release()}", "arch": platform.machine()}
    try:
        osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', Path("/etc/os-release").read_text(), re.M))
        d["os"] = osr.get("PRETTY_NAME")
    except OSError:
        d["os"] = None
    tmp = sh(["findmnt", "-n", "-o", "FSTYPE,SIZE", "--target", "/tmp"]).split()
    d["tmp"] = " ".join(tmp) or None
    return d


# name, command (the first word is looked up on PATH unless it is a path)
TOOLS = [
    ("gcc", ["gcc", "--version"]), ("g++", ["g++", "--version"]), ("cmake", ["cmake", "--version"]),
    ("ninja", ["ninja", "--version"]), ("make", ["make", "--version"]), ("bison", ["bison", "--version"]),
    ("flex", ["flex", "--version"]), ("ccache", ["ccache", "--version"]), ("git", ["git", "--version"]),
    ("python3", ["python3", "--version"]), ("time", ["/usr/bin/time", "--version"]),
    ("curl", ["curl", "--version"]), ("m4", ["m4", "--version"]), ("pkg-config", ["pkg-config", "--version"]),
    ("goto-cc", ["goto-cc", "--version"]), ("cbmc", ["cbmc", "--version"]), ("litani", ["litani", "--version"]),
    ("cbmc-viewer", ["cbmc-viewer", "--version"]),
    ("z3", ["z3", "--version"]), ("cvc5", ["cvc5", "--version"]), ("mathsat", ["mathsat", "-version"]),
]


def tool(name, cmd):
    exe = cmd[0] if "/" in cmd[0] else shutil.which(cmd[0])
    if not exe or not os.access(exe, os.X_OK):
        return {"path": None, "version": None}
    v = tilde(first_line(sh([exe] + cmd[1:])))
    return {"path": tilde(exe), "version": v if len(v) <= 90 else v[:87] + "..."}


def tools():
    d = {n: tool(n, c) for n, c in TOOLS}
    bz = os.environ.get("BITWUZLA", str(Path.home() / "cbmc-bench/bitwuzla/build/src/main/bitwuzla"))
    d["bitwuzla"] = tool("bitwuzla", [bz, "--version"])
    return d


def packages():
    if not shutil.which("dpkg-query"):
        return {}
    out = sh(["dpkg-query", "-W", "-f=${Package} ${Version}\n", "cbmc", "z3", "cvc5"])
    return dict(line.split(" ", 1) for line in out.splitlines() if " " in line)


def known_tags():
    """full commit hash -> tag, from the TAG_OF table of build_variants.sh"""
    return dict(re.findall(r"^\s*\[([0-9a-f]{40})\]=(\S+)$", (HERE / "build_variants.sh").read_text(), re.M))


def commit_label(rev):
    """"tag (short hash)" for a commit (full hash or a prefix of at least 7 digits), "untagged (...)" without a tag"""
    tag = next((t for h, t in known_tags().items() if len(rev) >= 7 and h.startswith(rev)), None)
    return f"{tag or 'untagged'} ({rev[:10]})"


def binary_info(exe):
    p = Path(exe)
    if not p.exists():
        return {"binary": tilde(exe), "present": False}
    d = {"binary": tilde(exe), "present": True, "version": first_line(sh([exe, "--version"]))}
    bdir = p.parent.parent
    tree = bdir
    while tree != tree.parent and not (tree / ".git").exists():
        tree = tree.parent
    if (tree / ".git").exists():
        d["commit"] = first_line(sh(["git", "-C", str(tree), "rev-parse", "--short=10", "HEAD"]))
        d["tag"] = next((t for h, t in known_tags().items() if d["commit"] and h.startswith(d["commit"])), None)
        dirty = sh(["git", "-C", str(tree), "status", "--porcelain", "--untracked-files=no"]).strip()
        if dirty:
            import hashlib
            diff = subprocess.run(["git", "-C", str(tree), "diff"], capture_output=True).stdout
            d["local_changes_sha1"] = hashlib.sha1(diff).hexdigest()[:12]
        else:
            d["local_changes_sha1"] = None
    cache = bdir / "CMakeCache.txt"
    if cache.exists():
        opts = dict(re.findall(r"^(CMAKE_BUILD_TYPE|sat_impl|WITH_JBMC):[A-Z]*=(.*)$", cache.read_text(errors="replace"), re.M))
        d["cmake"] = opts
    return d


def cbmc_binaries():
    """name -> binary path, from run_bench.py's configuration table (environment overrides included)."""
    sys.path.insert(0, str(HERE))
    import run_bench  # noqa: E402
    seen = {}
    for name, (exe, _flags, _desc) in run_bench.configs().items():
        seen.setdefault(exe, []).append(name)
    return seen


def collect(with_binaries=True):
    d = {"collected": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "cpu": cpu(), "memory": meminfo_mb(), "os": os_info(),
         "tools": tools(), "packages": packages()}
    if with_binaries:
        d["cbmc_binaries"] = [dict(binary_info(exe), configs=names) for exe, names in cbmc_binaries().items()]
    return d


def markdown(d):
    c, m, o = d["cpu"], d["memory"], d["os"]
    gib = lambda mb: f"{mb / 1024:.1f} GiB" if mb else "unknown"
    L = [f"# Benchmark machine, {d['collected']}", "", "## Hardware and OS", "", "| Item | Value |", "|---|---|",
         f"| OS | {o.get('os')} |", f"| Kernel | {o.get('kernel')} {o.get('arch')} |",
         f"| CPU | {c.get('model')} |",
         f"| Physical cores / logical CPUs | {c.get('physical_cores')} / {c.get('logical_cpus')} "
         f"({c.get('sockets')} socket(s), {c.get('threads_per_core')} thread(s) per core) |",
         f"| CPU max MHz | {c.get('max_mhz')} |", f"| L2 / L3 cache | {c.get('l2_cache')} / {c.get('l3_cache')} |",
         f"| Hypervisor | {c.get('hypervisor') or 'none reported'} |", f"| Frequency governor | {c.get('governor')} |",
         f"| Memory | {gib(m.get('mem_total_mb'))} ({gib(m.get('mem_available_mb'))} available when collected) |",
         f"| Swap | {gib(m.get('swap_total_mb'))} |", f"| /tmp | {o.get('tmp')} |",
         "", "## Tools", "", "| Tool | Path | Version |", "|---|---|---|"]
    for n, t in d["tools"].items():
        L.append(f"| {n} | {t['path'] or 'not found'} | {t['version'] or ''} |")
    if d.get("packages"):
        L += ["", "Distribution packages: " + ", ".join(f"{k} {v}" for k, v in d["packages"].items()) + "."]
    if "cbmc_binaries" in d:
        L += ["", "## cbmc binaries used by run_bench.py", "",
              "| Binary | Version | Source tag | Source commit | Local changes (diff sha1) | CMake options | Configurations |",
              "|---|---|---|---|---|---|---|"]
        for b in d["cbmc_binaries"]:
            if not b["present"]:
                L.append(f"| {b['binary']} | missing | | | | | {' '.join(b['configs'])} |")
                continue
            ch = b.get("local_changes_sha1", "")
            ch = "none" if ch is None else ch
            opts = " ".join(f"{k}={v}" for k, v in sorted(b.get("cmake", {}).items())) or "n/a"
            L.append(f"| {b['binary']} | {b['version']} | {b.get('tag') or 'none'} | {b.get('commit', 'not in a git tree')} | {ch} | {opts} | "
                     f"{' '.join(b['configs'])} |")
    return "\n".join(L) + "\n"


def main():
    d = collect()
    if "--json" in sys.argv[1:]:
        print(json.dumps(d, indent=1))
    else:
        print(markdown(d), end="")


if __name__ == "__main__":
    main()
