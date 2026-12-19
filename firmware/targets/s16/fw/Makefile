# Firmware of the RV32I soft core. Pass another compiler prefix with CROSS=...
ARDUINO_GCC := $(patsubst %gcc,%,$(wildcard $(HOME)/Library/Arduino15/packages/rp2040/tools/pqt-gcc-riscv/*/bin/riscv32-unknown-elf-gcc))
CROSS ?= $(if $(shell command -v riscv32-unknown-elf-gcc 2>/dev/null),riscv32-unknown-elf-,$(firstword $(ARDUINO_GCC)))
ifeq ($(CROSS),)
$(error riscv32-unknown-elf-gcc not found: install a RISC-V toolchain or pass CROSS=<prefix>)
endif
# IDENTITY: empty (default) = SD8 and IOX, chosen at start-up by the output selector; D = test image.
# S16 target: the empty default keeps the SD8 target's identities for the network-only bring-up.
# IONIC16 is reserved for the S16's own identity (16 x 8) and is not defined yet: it stops the build.
# RATES: sample rates announced to the network (2 = 44.1 and 48 kHz, the only ones with audio;
# 4 = also 88.2 and 96 kHz). FWDEFS: extra definitions (simulation).
IDENTITY ?=
RATES ?= 2
FWDEFS ?=
ifeq ($(IDENTITY),IONIC16)
$(error IDENTITY=IONIC16: identity not defined yet, see ../README.md)
endif
B ?= ../build/fw
BIN2HEX := ../../../../tools/firmware/bin2hex.py
SRC ?= main.c sg.c audio.c servo.c util.c mode.c led.c
CC := $(CROSS)gcc
OBJCOPY := $(CROSS)objcopy
SIZE := $(CROSS)size
# Size: the program memory is 20 KB. Hence a single compilation unit (-fwhole-program, no LTO in this
# toolchain), -msave-restore and no jump tables.
CFLAGS := -I. -march=rv32i -mabi=ilp32 -Os -ffreestanding -fno-builtin -ffunction-sections -fdata-sections \
          -fwhole-program -msave-restore -fno-jump-tables \
          -Wall -Wextra -Werror -std=c11 -g
LDFLAGS := -march=rv32i -mabi=ilp32 -nostartfiles -static -Wl,-T,link.ld -Wl,--gc-sections -Wl,--no-warn-rwx-segments -Wl,-Map,$(B)/fw.map

all: $(B)/fw.hex

$(B)/fw.elf: start.S $(SRC) $(wildcard *.h) link.ld Makefile
	@mkdir -p $(B)
	@printf '#include "%s"\n' $(SRC) > $(B)/unity.c
	$(CC) $(CFLAGS) $(if $(IDENTITY),-DIDENTITY_$(IDENTITY)) -DSG_RATES=$(RATES) $(FWDEFS) $(LDFLAGS) -o $@ start.S $(B)/unity.c -lgcc
	@$(SIZE) $@

$(B)/fw.bin: $(B)/fw.elf
	$(OBJCOPY) -O binary $< $@

# 20 KB program memory made of two memories (rtl/soc.v): fw.hex (16 KB) and fw1.hex (4 KB).
$(B)/fw.hex: $(B)/fw.bin $(BIN2HEX)
	python3 $(BIN2HEX) $< $@ 4096 $(B)/fw1.hex 1024

.PHONY: all
