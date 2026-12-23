# model/blinky

Simple board models that run either the generated Blinky code (`IMPL=mbd`, default, from
`../../mbd/blinky/generated`) or the hand-coded refactor (`IMPL=hand`, from
`../../hand-code/blinky`) behind a thin adapter ([controller_port.h](controller_port.h)). Both MBD
builds use X2C's generic targets (`Target.h`), not the Arduino Due's vendor code (which is Atmel
ASF, and has no FOSS simulator for the SAM3X8E).

| Tier | Target | Build / run |
|------|--------|-------------|
| Host | x86-64 gcc | `make run` (or `make run IMPL=hand`) prints LED edges with simulated timestamps |
| AVR, Level 1 | ATmega328P (Uno), `avr-gcc` | `make avr [IMPL=mbd\|hand]`, then `make vcd [IMPL=...]` writes `build/<IMPL>/avr/blinky_avr.vcd` (open with `gtkwave`) |
| AVR, Level 2 | same firmware inside `board_main.c` (libsimavr "board") | `make sim [IMPL=mbd\|hand]`: deterministic simulated time, LED + BUSY pin parts, VCD at `build/<IMPL>/avr/board.vcd`, **PASS/FAIL exit code** |

Packages: `avr-gcc avr-libc simavr libsimavr-dev gtkwave` (`MCU=atmega2560` also builds).

`X2C_ROOT` must point at your X2C install (default `~/Documents/X2C`). The X2C runtime/blocks
are compiled from there; they are not copied into this repo.

## Expected behaviour
The LED toggles every **630 `X2C_Update()` calls** (63 ms at the model's 100 us step; host output below).

```
         0 us  LED=0
     63000 us  LED=1
    126000 us  LED=0
```

`make sim` checks that on AVR (tolerance 1%), independent of the tick rate, plus that each
update finishes inside its tick (PB4 "BUSY" pin high time):

```
edges=25  mean half-period=126.035 ms = 630.17 ticks (expect 630.00 +/- 1.0%)
longest X2C step = 140.4 us (tick period 200 us)
PASS
```

**Finding:** one X2C step costs ~140 us on a 16 MHz ATmega328P (16-bit fixed-point blocks incl. two
sine generators on an 8-bit CPU), so the model's 100 us step does not fit. The AVR tick defaults to
200 us (`TICK_US=`; `rm -rf build/avr` when changing it). `make sim TICK_US=100` FAILs with an overrun, which
is a useful negative test of the board runner.

## Build notes
- `-DSCOPE_SIZE=64`: X2C Scope buffer size has no default for generic targets. Scope isn't used here.
- AVR: `const` lookup tables land in RAM unless `PROGMEM`; `-ffunction-sections -fdata-sections
  -Wl,--gc-sections` drops the unused ones (RAM 7 KB -> 1 KB). Relevant when hand-coding later.
- Scope/communicator code casts pointers to `uint32` (fine on the target, truncates on x86-64; unused here).
- `--gc-sections` would discard simavr's `.mmcu` info section; the Makefile keeps it with `-Wl,-u,_mmcu`.
- `--section-start=.mmcu=0x910000` keeps that section out of flash. Without it the linker puts it between `.text` and the
  initial values of `.data`, where simavr does not expect it, and every initialized variable and table starts out wrong.
- `avr-gcc` does not search `/usr/include`, so the simavr header is found via `-idirafter /usr/include`.
