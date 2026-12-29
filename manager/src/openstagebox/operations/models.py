"""What the user reads and does differently from one stagebox to another. Everything else is common code."""
from __future__ import annotations

from dataclasses import dataclass

from .base import Acknowledgement


@dataclass(frozen=True)
class Model:
    id: str                             # device definition, manifests, backend table
    short: str
    name: str
    picture: str                        # resources/assets
    picture_text: str
    purpose: str                        # tooltip of the firmware installation
    connect: str
    connect_more: str
    restart: tuple[str, ...]
    check: tuple[str, ...]              # after the installation of OpenStagebox
    check_factory: tuple[str, ...]
    no_start: str
    file_name: str                      # official update, as named by Behringer
    driver_installed: str
    driver_removed: str
    acknowledgements: tuple[Acknowledgement, ...] = ()
    port_leds: bool = False             # the LED patterns shown after an installation were seen on this model


SD8 = Model(
    id="behringer-sd8", short="SD8", name="Behringer SD8", picture="sd8_soundgrid.png",
    picture_text="Behringer SD8 front panel, AES50 tagged SoundGrid",
    purpose="Turn the SD8 into a SoundGrid stagebox.",
    connect="1. Switch the stagebox off.\n2. Connect its USB port to this computer.\n3. Switch it on with the cable connected.",
    connect_more="A stagebox that was already on when the cable was connected is not visible.",
    restart=("Switch the stagebox off.", "Unplug the USB cable. With USB connected, it always starts in update mode.",
             "Switch it on again."),
    check=("Set the rear output selector to A1-8 (SD8 mode), or to A17-24 without the LV1 driver (IOX mode). "
           "A9-16 is reserved.",
           "Connect AES50 port A to the SoundGrid network switch.",
           "The LED of port A must turn green within 15 seconds. It flashes red briefly until LV1 takes the stagebox."),
    check_factory=("With nothing on the AES50 ports, their LEDs flash red. Connect your console to AES50 port A: the LED "
                   "turns green.",),
    no_start=("1. Check that the USB cable was unplugged when you switched the stagebox on. With USB connected, it stays "
              "in update mode with its LEDs off.\n"
              "2. If it still does not start, switch it off, connect USB, switch it on and install the firmware again.\n"
              "3. If that fails too, use “Restore original firmware”."),
    file_name="SD8/SD16 Firmware 3.1",
    driver_installed="With the stagebox selector on A1-8, it appears as Music Tribe > SD8.",
    driver_removed="Without the driver, set the stagebox selector to A17-24, LV1 then uses it as a DiGiGrid IOX.",
    port_leds=True)

S16 = Model(
    id="behringer-s16", short="S16", name="Behringer S16", picture="s16_soundgrid.png",
    picture_text="Behringer S16 front panel, AES50 tagged SoundGrid",
    purpose="Turn the S16 into a SoundGrid stagebox. Experimental: tried on one S16.",
    connect="1. Switch the stagebox off.\n2. Connect its USB port to this computer.\n"
            "3. Hold CONFIG on the front panel while you switch it on.",
    connect_more="Without CONFIG held, the S16 starts normally and is not visible here.",
    restart=("Switch the stagebox off.", "Unplug the USB cable.", "Switch it on again, without holding CONFIG."),
    check=("Check the front panel: gains and 48 V are the ones the S16 had kept, so 48 V may be on. "
           "Look before you plug anything in.",
           "Hold CONFIG and turn SELECT/ADJUST until OUT +8 and OUT +16 are off. This is the S16 mode, for the LV1 driver. "
           "With OUT +16 alone, LV1 uses it as an STG-1608 without the driver. If you changed it, restart the S16.",
           "Connect AES50 port A to the SoundGrid network switch. LV1 then finds the stagebox."),
    check_factory=("The front panel works as before. Connect your console to AES50 port A.",),
    no_start=("1. Check that CONFIG was not held when you switched the stagebox on.\n"
              "2. If it still does not start, switch it off, connect USB, hold CONFIG while you switch it on and install the "
              "firmware again.\n"
              "3. If that fails too, use “Restore original firmware”, or the official Behringer updater."),
    file_name="S16 Firmware 3.1",
    driver_installed="With OUT +8 and OUT +16 off on its front panel, the stagebox appears as Music Tribe > S16.",
    driver_removed="Without the driver, light OUT +16 on the front panel and restart the S16: LV1 uses it as an STG-1608.",
    acknowledgements=(Acknowledgement(
        "s16-controller", "This S16 has the official Behringer firmware 3.1. Older versions do not work and cannot be "
                          "recognised over USB."),))

MODELS = {m.id: m for m in (SD8, S16)}
DEFAULT = SD8.id
