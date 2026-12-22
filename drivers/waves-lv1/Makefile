# SD8 Control and S16 Control, the OpenStagebox I/O modules for Waves LV1 (Windows x64). Cross-compiled with
# mingw-w64 (macOS: brew install mingw-w64; Debian/Ubuntu: apt install mingw-w64; Windows: MSYS2).
#
#   make            everything below
#   make bundle     build/bundle/SD8 Control.bundle, what the Manager embeds
#   make setup      build/SD8ControlSetup.exe, small stand-alone installer for driver development
#   make tests      build/host_harness.exe and build/render_panel.exe, to run on Windows
#   make s16        the same for the S16, in build/s16/. FACE_S16=picture.png (1600 x 426) and
#                   ICON_S16=icon.png (256 wide) give its pictures; without them, a neutral drawing
#                   and no icon
CC := x86_64-w64-mingw32-gcc
CFLAGS := -O2 -Wall -Wextra -Werror -std=c11
B ?= build
PYTHON ?= python3
DEV := devices/sd8

# Date written in the DLL header. Fixed, so that the same sources and compiler give the same bytes:
# the Manager pins the SHA-256 of every file. Change it together with the module version.
export SOURCE_DATE_EPOCH ?= 1797279838

# Preferred load address. Fixed too: by default the linker derives it from the output path.
IMAGE_BASE := 0x25a360000

# Panel background and inventory icon: the Behringer SD8 front panel picture, already at display size
# (assets/). The panel masks AES50 lamp B and tags "SoundGrid" over "AES50" when it draws it.
FACE_BMP ?= $(B)/sd8_face.bmp
ICON_PNG ?= assets/sd8_icon.png

# S16. Its module has another load address than the SD8 one: LV1 loads both.
S16 := $(B)/s16
FACE_S16 ?=
ICON_S16 ?=
IMAGE_BASE_S16 := 0x25b360000

all: bundle setup tests
bundle: $(B)/sd8_paquet.bin
setup: $(B)/SD8ControlSetup.exe
tests: $(B)/host_harness.exe $(B)/render_panel.exe

$(B)/sd8_face.bmp: assets/png_to_bmp.py assets/sd8_face.png | $(B)
	$(PYTHON) $^ $@

# The linker records this file name in the DLL export table: renaming it changes the binary.
$(B)/sd8_natif.dll: $(DEV)/driver.c $(DEV)/panel.c $(DEV)/sd8.h $(FACE_BMP) | $(B)
	$(CC) $(CFLAGS) -DSD8_NATIF -DIMAGE_BMP='"$(FACE_BMP)"' -shared -static-libgcc -s \
	  -Wl,--image-base,$(IMAGE_BASE) \
	  -o $@ $(DEV)/driver.c $(DEV)/panel.c -lgdi32 -luser32 -lmsimg32

$(B)/sd8_paquet.bin: bundle/make_bundle.py $(B)/sd8_natif.dll $(ICON_PNG)
	rm -rf "$(B)/bundle"
	$(PYTHON) bundle/make_bundle.py --dll $(B)/sd8_natif.dll --icone $(ICON_PNG) --sortie $(B)

$(B)/SD8ControlSetup.exe: bundle/setup.c $(B)/sd8_paquet.bin | $(B)
	$(CC) $(CFLAGS) -Wno-format-truncation -DPAQUET='"$(B)/sd8_paquet.bin"' -o $@ $<

$(B)/host_harness.exe: tests/host_harness.c | $(B)
	$(CC) $(CFLAGS) -o $@ $<

$(B)/render_panel.exe: tests/render_panel.c $(DEV)/panel.c $(DEV)/sd8.h $(FACE_BMP) | $(B)
	$(CC) $(CFLAGS) -I$(DEV) -DSD8_NATIF -DPANNEAU_ESSAI -DIMAGE_BMP='"$(FACE_BMP)"' -o $@ $< $(DEV)/panel.c \
	  -lgdi32 -luser32

# -- S16 --
s16: $(S16)/s16_paquet.bin $(S16)/S16ControlSetup.exe $(S16)/host_harness.exe $(S16)/render_panel.exe

# Rebuilt each time the choice of picture changes.
$(S16)/s16_face.bmp: assets/png_to_bmp.py assets/neutral_face.py $(FACE_S16) $(S16)/pictures.txt
	$(PYTHON) $(if $(FACE_S16),assets/png_to_bmp.py "$(FACE_S16)",assets/neutral_face.py) $@

$(S16)/pictures.txt: FORCE | $(S16)
	@echo '$(FACE_S16) $(ICON_S16)' | cmp -s - $@ || echo '$(FACE_S16) $(ICON_S16)' > $@

$(S16)/s16_natif.dll: devices/s16/driver.c devices/s16/panel.c devices/s16/s16.h $(S16)/s16_face.bmp
	$(CC) $(CFLAGS) -DIMAGE_BMP='"$(S16)/s16_face.bmp"' -shared -static-libgcc -s \
	  -Wl,--image-base,$(IMAGE_BASE_S16) \
	  -o $@ devices/s16/driver.c devices/s16/panel.c -lgdi32 -luser32 -lmsimg32

$(S16)/s16_paquet.bin: bundle/make_bundle.py $(S16)/s16_natif.dll $(ICON_S16)
	rm -rf "$(S16)/bundle"
	$(PYTHON) bundle/make_bundle.py --appareil s16 --dll $(S16)/s16_natif.dll $(if $(ICON_S16),--icone "$(ICON_S16)") --sortie $(S16)

$(S16)/S16ControlSetup.exe: bundle/setup.c $(S16)/s16_paquet.bin
	$(CC) $(CFLAGS) -Wno-format-truncation -DNOM='"S16"' -DJOURNAL='"s16"' -DPAQUET='"$(S16)/s16_paquet.bin"' -o $@ $<

$(S16)/host_harness.exe: tests/s16/host_harness.c | $(S16)
	$(CC) $(CFLAGS) -o $@ $<

$(S16)/render_panel.exe: tests/s16/render_panel.c devices/s16/panel.c devices/s16/s16.h $(S16)/s16_face.bmp
	$(CC) $(CFLAGS) -Idevices/s16 -DPANNEAU_ESSAI -DIMAGE_BMP='"$(S16)/s16_face.bmp"' -o $@ $< devices/s16/panel.c \
	  -lgdi32 -luser32

$(B) $(S16):
	mkdir -p $@

clean:
	rm -rf $(B)

FORCE:
.PHONY: all bundle setup tests s16 clean FORCE
