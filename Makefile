# OpenStagebox. Every target names its device or host explicitly. `make help` lists them.
PYTHON ?= python3
DEVICE ?=
TARGET ?=

help:
	@echo "make test                          all tests that need no hardware and no Xilinx tool"
	@echo "make firmware DEVICE=sd8           FPGA image through the ISE computer (toolchains/xilinx-ise)"
	@echo "make firmware DEVICE=s16           S16 bring-up image (STG-1608 identity), not validated (firmware/targets/s16)"
	@echo "make firmware-program DEVICE=sd8   embedded processor program only, no Xilinx tool (also s16)"
	@echo "make driver TARGET=waves-lv1       LV1 module, for the Manager (mingw-w64)"
	@echo "make manager                       Manager application for this computer (macOS; Windows: see manager/README.md)"
	@echo "make release                       complete release, from validated artifacts (scripts/release.py)"
	@echo "make check                         publication rules and documentation links"
	@echo "make clean                         remove build outputs"

# -- one entry per supported device and host: add a line here together with the folder --------------
firmware: need-device-$(DEVICE)
	sh toolchains/xilinx-ise/$(if $(filter s16,$(DEVICE)),build_s16_remote.sh,build_remote.sh)

firmware-program: need-device-$(DEVICE)
	$(MAKE) -C firmware/targets/$(DEVICE) fw

driver: need-target-$(TARGET)
	$(MAKE) -C drivers/$(TARGET) bundle s16

need-device-sd8 need-device-s16 need-target-waves-lv1: ;
need-device-%:
	@echo "unknown DEVICE '$(DEVICE)': sd8, s16" >&2; exit 2
need-target-%:
	@echo "unknown TARGET '$(TARGET)': waves-lv1" >&2; exit 2

# -- tests ----------------------------------------------------------------------------------------
test: check test-firmware test-manager

test-firmware:
	$(MAKE) -C firmware/targets/sd8 test
	$(MAKE) -C firmware/targets/s16 test

# Uses MANAGER_PYTHON, or creates manager/.venv with the pinned packages.
MANAGER_PYTHON ?= $(CURDIR)/manager/.venv/bin/python
$(CURDIR)/manager/.venv/bin/python:
	$(PYTHON) -m venv manager/.venv
	$@ -m pip install --disable-pip-version-check -q -r manager/scripts/requirements-build.txt

test-manager: $(MANAGER_PYTHON)
	cd manager && QT_QPA_PLATFORM=$${QT_QPA_PLATFORM:-offscreen} PYTHONPATH=src $(MANAGER_PYTHON) -m pytest -q

check:
	$(PYTHON) scripts/check_publication.py
	$(PYTHON) scripts/check_links.py

# -- Manager and release --------------------------------------------------------------------------
staging: $(MANAGER_PYTHON)
	$(MAKE) driver TARGET=waves-lv1
	$(MANAGER_PYTHON) manager/scripts/prepare_resources.py

manager: staging
	cd manager && PYTHON=$(PYTHON) ./scripts/build_macos.sh

release:
	$(PYTHON) scripts/release.py

clean:
	rm -rf build manager/build manager/dist
	$(MAKE) -C firmware/targets/sd8 clean
	$(MAKE) -C firmware/targets/s16 clean
	$(MAKE) -C drivers/waves-lv1 clean

.PHONY: help firmware firmware-program driver test test-firmware test-manager check staging manager release clean
