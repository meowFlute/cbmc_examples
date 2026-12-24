# Benchmark machine, 2026-12-24 12:52:08 EST

## Hardware and OS

| Item | Value |
|---|---|
| OS | Ubuntu 26.04.1 LTS |
| Kernel | Linux 7.0.0-48-generic x86_64 |
| CPU | AMD Ryzen 7 5800X 8-Core Processor |
| Physical cores / logical CPUs | 8 / 16 (1 socket(s), 2 thread(s) per core) |
| CPU max MHz | 5363.0771 |
| L2 / L3 cache | 4 MiB (8 instances) / 32 MiB (1 instance) |
| Hypervisor | none reported |
| Frequency governor | powersave |
| Memory | 30.3 GiB (26.1 GiB available when collected) |
| Swap | 8.0 GiB |
| /tmp | tmpfs 15.1G |

## Tools

| Tool | Path | Version |
|---|---|---|
| gcc | /usr/bin/gcc | gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0 |
| g++ | /usr/bin/g++ | g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0 |
| cmake | /usr/bin/cmake | cmake version 4.2.3 |
| ninja | /usr/bin/ninja | 1.13.2 |
| make | /usr/bin/make | GNU Make 4.4.1 |
| bison | /usr/bin/bison | bison (GNU Bison) 3.8.2 |
| flex | /usr/bin/flex | flex 2.6.4 |
| ccache | /usr/bin/ccache | ccache version 4.12.3 |
| git | /usr/bin/git | git version 2.53.0 |
| python3 | /usr/bin/python3 | Python 3.14.4 |
| time | /usr/bin/time | time (GNU Time) UNKNOWN |
| curl | /usr/bin/curl | curl 8.18.0 (x86_64-pc-linux-gnu) libcurl/8.18.0 OpenSSL/3.5.5 zlib/1.3.1 brotli/1.2.0 ... |
| m4 | /usr/bin/m4 | m4 (GNU M4) 1.4.21 |
| pkg-config | /usr/bin/pkg-config | 2.5.1 |
| goto-cc | /usr/bin/goto-cc | gcc (goto-cc 6.6.0 (cbmc-6.6.0)) 15.2.0 |
| cbmc | /usr/bin/cbmc | 6.6.0 (cbmc-6.6.0) |
| litani | /usr/bin/litani | 1.29.0 |
| cbmc-viewer | not found |  |
| z3 | /usr/bin/z3 | Z3 version 4.13.3 - 64 bit |
| cvc5 | /usr/bin/cvc5 | This is cvc5 version 1.3.2 |
| mathsat | /usr/local/bin/mathsat | MathSAT5 version 5.6.20 (56d63fcddd13) (Nov 12 2026 14:55:43, gmp 6.2.0, gcc 9.4.0, 64-... |
| bitwuzla | ~/cbmc-repro/bitwuzla/build/src/main/bitwuzla | 0.11.1 |

Distribution packages: cbmc 6.6.0-4ubuntu2, cvc5 1.3.2-1build1, z3 4.13.3-1build1.

## cbmc binaries used by run_bench.py

| Binary | Version | Source tag | Source commit | Local changes (diff sha1) | CMake options | Configurations |
|---|---|---|---|---|---|---|
| /usr/bin/cbmc | 6.6.0 (cbmc-6.6.0) | none | not in a git tree |  | n/a | A0 |
| ~/cbmc-repro/cbmc/build/bin/cbmc | 6.11.0 (cbmc-6.11.0-367-g9cfe6859de) | none | 9cfe6859de | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2 | A R B C1 C2 C E0 |
| ~/cbmc-repro/cbmc-lazy-congruence/build/bin/cbmc | 6.11.0 (cbmc-6.11.0-368-gb9dcf50190) | paper-v1/dyadic-prototype | b9dcf50190 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2 | D D0 E P Du Pu |
| ~/cbmc-repro/cbmc-refine-congruence/bench-cadical/build/bin/cbmc | 6.11.0 (paper-v1/refine-congruence) | paper-v1/refine-congruence | f34cf82a77 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | Ru Ruc Ruc-cad Rucn Rucs Ap As Ax Ap-cad Ax-cad Bzb Bzbn Cvb Msb Z3b Rucc Rucc-cad Rucci Rucci-cad Ruc-m24 Ruc-m24-cad Ruc-tb-cad Ruc-tt-cad Ruc-m24tb-cad Ruc-m24tt-cad Ruc-tbtt-cad Ruc-gap Ruc-gap-cad Axc-cad |
| ~/cbmc-repro/cbmc-smt2-fpa-struct/build/bin/cbmc | 6.11.0 (cbmc-6.11.0-364-gdf98409328) | paper-v1/smt2-fpa-struct | df98409328 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2 | Bz Cv Ms Msa Z3 |
| ~/cbmc-repro/cbmc-upstream/bench-cadical/build/bin/cbmc | 6.11.0 (cbmc-6.11.0) | cbmc-6.11.0 | 820ff0f555 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | Au A-cad |
| ~/cbmc-repro/cbmc/bench-cadical/build/bin/cbmc | 6.11.0 (cbmc-6.11.0-367-g9cfe6859de) | none | 9cfe6859de | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | Af-cad R-cad B-cad C1-cad C2-cad C-cad |
| ~/cbmc-repro/cbmc-lazy-congruence/bench-cadical/build/bin/cbmc | 6.11.0 (cbmc-6.11.0-368-gb9dcf50190) | paper-v1/dyadic-prototype | b9dcf50190 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | D-cad |
| ~/cbmc-repro/cbmc-exp/build/bin/cbmc | 6.11.0 (paper-v1/basis-experiments) | paper-v1/basis-experiments | 304ebf3fb7 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2 | XA XD XA-poly XD-poly XD-shift XD-lsb XD-class XD-comm XD-all XD-dbg |
| ~/cbmc-repro/cbmc-exp/bench-cadical/build/bin/cbmc | 6.11.0 (paper-v1/basis-experiments) | paper-v1/basis-experiments | 304ebf3fb7 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | XD-cad XD-comm-cad XD-poly-cad |
| ~/cbmc-repro/cbmc-superset/build/bin/cbmc | 6.11.0 (paper-v1/upstream-superset) | paper-v1/upstream-superset | cec8aa5998 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2 | S-default S-eager S-refine S-dyadic S-bzb S-bz |
| ~/cbmc-repro/cbmc-superset/bench-cadical/build/bin/cbmc | 6.11.0 (paper-v1/upstream-superset) | paper-v1/upstream-superset | cec8aa5998 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | S-default-cad S-eager-cad S-refine-cad S-dyadic-cad S-dyadic-nocomm-cad |
| ~/cbmc-repro/cbmc-superset-split/build/bin/cbmc | 6.11.0 (paper-v1/upstream-superset-1-g47639f8d83) | paper-v1/upstream-superset-split | 47639f8d83 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2 | S2-refine |
| ~/cbmc-repro/cbmc-superset-split/bench-cadical/build/bin/cbmc | 6.11.0 (paper-v1/upstream-superset-1-g47639f8d83) | paper-v1/upstream-superset-split | 47639f8d83 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | S2-refine-cad S2-refine-comm-cad |
| ~/cbmc-repro/cbmc-paper-v2/build/bin/cbmc | 6.11.0 (paper-v2) | paper-v2 | aeb2ee9980 | none | CMAKE_BUILD_TYPE=Release WITH_JBMC=OFF sat_impl=minisat2;cadical | bitblast bitblast-cad sharing sharing-cad refine refine-cad refine-cong refine-cong-cad refine-cong-comm refine-cong-comm-cad refine-cong-comm-int refine-cong-comm-int-cad tuned tuned-cad tuned-comm tuned-comm-cad dyadic dyadic-cad dyadic-nocomm dyadic-nocomm-cad dyadic-nocong dyadic-nocong-cad dyadic-noencl dyadic-noencl-cad dyadic-nocomm-poly dyadic-nocomm-poly-cad dyadic-nocomm-shift dyadic-nocomm-shift-cad dyadic-nocomm-lsb dyadic-nocomm-lsb-cad dyadic-nocomm-class dyadic-nocomm-class-cad bitwuzla-bv cvc5-bv mathsat-bv z3-bv bitwuzla-fp cvc5-fp mathsat-fp z3-fp |
