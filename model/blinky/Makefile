# Builds the Blinky board models against either:
#   IMPL=mbd   (default) -> generated X2C code (mbd/blinky/generated + X2C_ROOT)
#   IMPL=hand            -> hand-coded C       (hand-code/blinky)
#
# Run `make help` for targets and options.
IMPL ?= mbd
X2C_ROOT ?= $(HOME)/Documents/X2C
MCU ?= atmega328p
TICK_US ?= 200
SIM_MS ?= 3000

GEN := ../../mbd/blinky/generated
HAND := ../../hand-code/blinky

ifeq ($(IMPL),mbd)
BLOCKS := Constant_Bool SinGen_FiP16 Constant_FiP16 Sin3Gen_FiP16 \
          AutoSwitch_FiP16 LoopBreaker_FiP16 Scope_Main \
          I_FiP16 Negation_FiP16
LIB_SRC := $(foreach b,$(BLOCKS),$(wildcard $(X2C_ROOT)/Library/*/Controller/src/$(b).c))
CORE_SRC := $(X2C_ROOT)/Controller/Common/CommonFcts.c \
            $(X2C_ROOT)/Controller/Common/TableStruct.c \
            $(X2C_ROOT)/Controller/Common/Sin_Data.c \
            $(X2C_ROOT)/Controller/Common/Sin2_Data.c
GEN_SRC := $(GEN)/X2C.c $(GEN)/RamTable.c $(GEN)/FlashTable.c

CTRL_SRC := controller_port_mbd.c $(GEN_SRC) $(LIB_SRC) $(CORE_SRC)
CTRL_INCS := -I. -I$(GEN) -I$(X2C_ROOT)/Controller/Common \
             $(foreach d,$(wildcard $(X2C_ROOT)/Library/*/Controller/inc),-I$(d))
CTRL_DEFS_HOST := -D__GENERIC_X86__ -DSCOPE_SIZE=64 -Wno-pointer-to-int-cast -Wno-int-to-pointer-cast
CTRL_DEFS_AVR := -D__GENERIC_MICROCHIP_DSPIC__ -DSCOPE_SIZE=64 -Wno-pointer-to-int-cast -Wno-int-to-pointer-cast
else ifeq ($(IMPL),hand)
CTRL_SRC := controller_port_hand.c $(HAND)/blinky.c
CTRL_INCS := -I. -I$(HAND)
CTRL_DEFS_HOST :=
CTRL_DEFS_AVR :=
else
$(error Unknown IMPL='$(IMPL)'. Expected 'mbd' or 'hand')
endif

HOST_BIN := build/$(IMPL)/host/blinky_host
AVR_ELF := build/$(IMPL)/avr/blinky_avr.elf
AVR_VCD := build/$(IMPL)/avr/board.vcd
BOARD_BIN := build/board_blinky

CFLAGS_HOST := -std=gnu11 -O1 -Wall $(CTRL_DEFS_HOST) $(CTRL_INCS)

CFLAGS_AVR := -std=gnu11 -Os -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,-u,_mmcu,--section-start=.mmcu=0x910000 -Wall \
              -idirafter /usr/include -mmcu=$(MCU) -DMCU_NAME='"$(MCU)"' -DTICK_US=$(TICK_US) -DF_CPU=16000000UL \
              $(CTRL_DEFS_AVR) $(CTRL_INCS)

.PHONY: help host run avr board sim vcd clean
help:
	@echo "Blinky board models (current IMPL=$(IMPL))"
	@echo ""
	@echo "Targets:"
	@echo "  make run [IMPL=mbd|hand]   Build and run x86-64 host board model"
	@echo "  make avr [IMPL=mbd|hand]   Build AVR firmware ($(AVR_ELF))"
	@echo "  make sim [IMPL=mbd|hand]   Run deterministic libsimavr board test + timing check"
	@echo "  make vcd [IMPL=mbd|hand]   Run stock simavr CLI (~3 s) to capture blinky_avr.vcd"
	@echo "  make clean                 Remove build/"
	@echo ""
	@echo "Options: IMPL=mbd|hand  MCU=$(MCU)  TICK_US=$(TICK_US)  SIM_MS=$(SIM_MS)"

host: $(HOST_BIN)

$(HOST_BIN): host_main.c controller_port.h $(CTRL_SRC)
	@mkdir -p $(@D)
	gcc $(CFLAGS_HOST) -o $@ $(filter %.c,$^)

avr: $(AVR_ELF)

$(AVR_ELF): avr_main.c controller_port.h $(CTRL_SRC)
	@mkdir -p $(@D)
	avr-gcc $(CFLAGS_AVR) -o $@ $(filter %.c,$^)
	avr-size $@

# Level 2: libsimavr board model, deterministic simulated time, PASS/FAIL exit code
board: $(BOARD_BIN)
$(BOARD_BIN): board_main.c
	@mkdir -p $(@D)
	gcc -std=gnu11 -O1 -Wall -o $@ $< -lsimavr -lm

# Level 1: stock simavr CLI + VCD (wall-clock limited), open with gtkwave
vcd: avr
	(cd build/$(IMPL)/avr && timeout -s INT 3 simavr blinky_avr.elf ; ls -la blinky_avr.vcd)

sim: avr board
	$(BOARD_BIN) $(AVR_ELF) --tick-us $(TICK_US) --sim-ms $(SIM_MS) \
	    --expect-half-ticks 630 --vcd $(AVR_VCD)

run: host
	$(HOST_BIN)

clean:
	rm -rf build
