# S16 firmware target: tests, simulations and embedded firmware. `make help` lists the commands.
# The bitstream itself needs ISE 14.7: `make firmware DEVICE=s16` at the repository root.
# The processor program and its host tests started as those of the SD8 target; identities: S16 and STG-1608.
B := build
plus1 = $(if $(filter 0,$1),1,$(if $(filter 1,$1),2,3))
REPO := ../../..
PYTHON ?= python3

help:
	@echo "make test             every test below (host and simulation)"
	@echo "make test-mac        Ethernet MAC bench"
	@echo "make test-sg         SoundGrid control plane in C against the fake_d.py reference (D, S16, STG), S16 tunnel"
	@echo "make test-audioswitch configuration switch of the audio block: nothing cut before the switch date"
	@echo "make test-mode       front-panel mode, address from the Device DNA, LED patterns"
	@echo "make test-cpu        processor self-test: host signature = simulated signature"
	@echo "make test-top        complete simulated system: gateware + firmware, simulated controller and S16 MCU"
	@echo "make test-adda       converter link: clocks from a PLL at 1024 or 512 x Fs, ADC and DAC data"
	@echo "make test-mcu        register bus: version 0x80030002, mailbox, PLL routing with 0x0B = 2"
	@echo "make test-startup    gains and 48 V at start-up: kept, whatever the way the image starts"
	@echo "make test-gains      gateware that reads the settings of the original controller"
	@echo "make test-fmeter     front-panel meter: channel, thresholds, fall-back, peak sharing; 74HC595 bench"
	@echo "make fw              embedded firmware only (IDENTITY=D: test image; RATES=4: announce 88.2 and 96 kHz)"
	@echo "make clean           remove build/"

test: test-sg test-mode test-preamp test-startup test-gains test-audioprog test-audioswitch test-servo test-mac test-audio test-adda test-mcu test-fmeter test-dna test-rmii test-cpu test-top

test-preamp:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/preamptest tests/host/preamptest.c $(HOSTFW)
	$(PYTHON) tests/host/test_preamp.py $(B)/host/preamptest

# Gains and 48 V at start-up: firmware logic against a model of the original controller, then the gateware
# that reads its frames and its console.
test-startup:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/startup tests/host/startup.c fw/preamp.c $(HOSTFW)
	$(PYTHON) tests/host/test_startup.py $(B)/host/startup

test-gains:
	@mkdir -p $(B)/gains
	iverilog -g2005 -o $(B)/gains/tb.vvp sim/tb_gain_watch.v rtl/mcu/gain_watch.v rtl/mcu/uart_log.v
	cd $(B)/gains && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/gains/tb.log

# Programmation du bloc audio aux limites matérielles (4 x 4), au-delà des 2 x 2 annoncés.
test-audioprog:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -DSG_MAX_TX=4 -DSG_MAX_RX=4 -o $(B)/host/audioprog tests/host/audioprog.c $(HOSTFW)
	$(PYTHON) tests/host/test_audioprog.py $(B)/host/audioprog

# Configuration switch of the audio block (issue 5): every register write with its sample time.
test-audioswitch:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/audioswitch tests/host/audioswitch.c fw/audio.c $(HOSTFW)
	$(PYTHON) tests/host/test_audioswitch.py $(B)/host/audioswitch

test-servo:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/servotest tests/host/servotest.c fw/servo.c -lm
	$(PYTHON) tests/host/test_servo.py $(B)/host/servotest

test-mac:
	@mkdir -p $(B)/sim
	@for lw in 9 8; do \
	  iverilog -g2005 -DRXLW=$$lw -o $(B)/sim/tb_mac_$$lw.vvp sim/tb_mac.v rtl/eth/eth_rxq.v rtl/eth/eth_txq.v || exit 1; \
	  vvp -n $(B)/sim/tb_mac_$$lw.vvp | tee $(B)/sim/tb_mac_$$lw.log; \
	  grep -q '^OK' $(B)/sim/tb_mac_$$lw.log || exit 1; \
	done

# Audio bench at 8, 16 and 32 samples per packet (LG = 0, 1, 2), then with sizes mixed per stream
# (stream 0 and reception at 16 or 8, the other transmitted streams at other sizes).
test-audio: test-audio-0 test-audio-1 test-audio-2 test-audio-mix test-audio-wide
# Wide streams (STG-1608): at 32 samples the configuration LV1 sent with IN 1-16 patched (11 + 7
# channels); at 8 and 16, 12 + 18 channels in mixed order; stream 0 looped back, 8 of its ranks to the DAC.
# (test-wide-0 to 2: one size each; test-audio-wide has a recipe so that test-audio-% is not tried)
test-audio-wide: test-wide-0 test-wide-1 test-wide-2
	@:
test-wide-%:
	@mkdir -p $(B)/audiowide$*
	iverilog -g2005 -DSIM -DLG=$* -o $(B)/audiowide$*/tb.vvp sim/tb_audio_wide.v rtl/audio/audio.v
	cd $(B)/audiowide$* && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio_wide.py $(B)/audiowide$* $(word $(call plus1,$*),8 16 32)
test-audio-mix:
	@mkdir -p $(B)/audiomix1 $(B)/audiomix2
	iverilog -g2005 -DSIM -DLG=1 -DLG1=2 -DLG2=0 -DLG3=2 -o $(B)/audiomix1/tb.vvp sim/tb_audio.v rtl/audio/audio.v
	cd $(B)/audiomix1 && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio.py $(B)/audiomix1 16,32,8,32
	iverilog -g2005 -DSIM -DLG=0 -DLG1=2 -DLG2=2 -DLG3=2 -o $(B)/audiomix2/tb.vvp sim/tb_audio.v rtl/audio/audio.v
	cd $(B)/audiomix2 && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio.py $(B)/audiomix2 8,32,32,32
test-audio-%:
	@mkdir -p $(B)/audio$*
	iverilog -g2005 -DSIM -DLG=$* -o $(B)/audio$*/tb.vvp sim/tb_audio.v rtl/audio/audio.v
	cd $(B)/audio$* && vvp -n tb.vvp > /dev/null
	$(PYTHON) tests/sim/test_audio.py $(B)/audio$* $(word $(call plus1,$*),8 16 32)

test-adda:
	@mkdir -p $(B)/adda
	iverilog -g2005 -DSIM -o $(B)/adda/tb.vvp sim/tb_adda.v rtl/audio/adda.v
	cd $(B)/adda && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/adda/tb.log

test-mcu:
	@mkdir -p $(B)/mcu
	iverilog -g2005 -DSIM -o $(B)/mcu/tb.vvp sim/tb_mcu.v rtl/mcu/mcu_bus.v
	cd $(B)/mcu && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/mcu/tb.log

test-fmeter:
	@mkdir -p $(B)/fmeter $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/fmetertest tests/host/fmetertest.c fw/fmeter.c
	$(PYTHON) tests/host/test_fmeter.py $(B)/host/fmetertest
	iverilog -g2005 -o $(B)/fmeter/tb.vvp sim/tb_front_meter.v rtl/front_meter.v
	cd $(B)/fmeter && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/fmeter/tb.log

# RMII sampling instant against a PHY whose outputs are unknown while they may change.
test-rmii:
	@mkdir -p $(B)/rmii
	iverilog -g2012 -DSIM -o $(B)/rmii/tb.vvp sim/tb_rmii_rx.v rtl/eth/rmii_rx.v
	cd $(B)/rmii && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/rmii/tb.log

test-dna:
	@mkdir -p $(B)/dna
	iverilog -g2005 -DSIM -o $(B)/dna/tb.vvp sim/tb_dna.v rtl/dna.v
	cd $(B)/dna && vvp -n tb.vvp | tee tb.log
	@grep -q '^OK' $(B)/dna/tb.log

test-cpu:
	@mkdir -p $(B)/cputest
	$(MAKE) -s -C fw B=../$(B)/cputest SRC=../tests/cpu/cputest.c
	cc -O1 -o $(B)/cputest/host tests/cpu/cputest.c
	cd $(B)/cputest && iverilog -g2005 -o tb.vvp ../../sim/tb_cpu.v ../../rtl/soc.v ../../rtl/audio/sample_clock.v ../../rtl/cpu/rv32i.v
	@h=$$($(B)/cputest/host); c=$$(cd $(B)/cputest && vvp -n tb.vvp | grep -E '^[0-9a-f]{8}$$'); \
	 echo "host signature $$h, simulated core $$c"; [ "$$h" = "$$c" ]

SEEDS ?= 1 2 3 4 5
HOSTFW := fw/sg.c fw/servo.c fw/util.c
test-sg:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/sgtest tests/host/sgtest.c $(HOSTFW) -lm
	@for s in $(SEEDS); do $(PYTHON) tests/host/test_sg.py $(B)/host/sgtest D $$s || exit 1; done
	cc -O1 -Wall -Wextra -Werror -Ifw -DSG_WITH_D=0 -o $(B)/host/sgtest_image tests/host/sgtest.c $(HOSTFW) -lm   # code of the image
	@for id in S16 STG; do \
	  for s in $(SEEDS); do $(PYTHON) tests/host/test_sg.py $(B)/host/sgtest_image $$id $$s || exit 1; done; \
	done
	cc -O1 -Wall -Wextra -Werror -Ifw -DSG_MAX_TX=1 -DSG_MAX_RX=1 -o $(B)/host/sgtest_1x1 tests/host/sgtest.c $(HOSTFW) -lm
	@for s in $(SEEDS); do SG_MAX_TX=1 SG_MAX_RX=1 $(PYTHON) tests/host/test_sg.py $(B)/host/sgtest_1x1 STG $$s || exit 1; done

# Operating mode from the front-panel mode, address from the Device DNA, LED patterns.
test-mode:
	@mkdir -p $(B)/host
	cc -O1 -Wall -Wextra -Werror -Ifw -o $(B)/host/fwtest tests/host/fwtest.c fw/mode.c fw/led.c fw/util.c
	$(PYTHON) tests/host/test_mode.py $(B)/host/fwtest

RTL := rtl/top.v rtl/soc.v rtl/cpu/rv32i.v rtl/eth/rmii_rx.v rtl/eth/eth_rxq.v rtl/eth/eth_txq.v rtl/eth/mdio_poll.v \
       rtl/mcu/mcu_bus.v rtl/mcu/uart_log.v rtl/mcu/gain_watch.v rtl/front_meter.v rtl/dna.v rtl/audio/sample_clock.v rtl/audio/pll_mon.v rtl/audio/audio.v rtl/audio/adda.v
TOP_SCENARIOS ?= s16 s16-chaud s16-512 stg erreur muet sans-dna bascule
# One target per scenario: `make -j4 test` runs them side by side.
test-top: $(TOP_SCENARIOS:%=top-%)
top-prep:
	@mkdir -p $(B)/top $(B)/host
	$(MAKE) -s -C fw B=../$(B)/top FWDEFS="-DSEL_STABLE_MS=2 -DMCU_TIMEOUT_MS=6 -DACTIVATE_LEAD=512 -DPRE_ASK_MS=12 -DPRE_QUIET_MS=8"
	cc -O1 -Ifw -DSG_RATES=2 -o $(B)/host/sgtest_top tests/host/sgtest.c $(HOSTFW) -lm   # same RATES as fw/Makefile
top-%: top-prep
	@mkdir -p $(B)/top/$* && cp $(B)/top/fw.hex $(B)/top/fw1.hex $(B)/top/$*/
	$(PYTHON) tests/sim/test_top.py prepare $(B)/top/$* $*
	iverilog -g2005 -DSIM $$($(PYTHON) tests/sim/test_top.py defines $*) -o $(B)/top/$*/tb.vvp sim/tb_top.v $(RTL)
	cd $(B)/top/$* && vvp -n tb.vvp
	$(PYTHON) tests/sim/test_top.py check $(B)/top/$* $* $(B)/host/sgtest_top

fw:
	$(MAKE) -C fw

clean:
	rm -rf build

.PHONY: help test test-startup test-gains test-rmii top-prep test-audio test-servo test-sg test-mode test-top test-mac test-cpu fw clean
