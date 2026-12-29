"""Command-line flasher of the developers: same protocol code, its own safety checks."""
import importlib.util
import shutil
from pathlib import Path

import pytest

from openstagebox.flashing.backends import sdx_hid
from openstagebox.packages.registry import Registry
from simulated import SimulatedStagebox, SimulatedUsb

TOOL = Path(__file__).resolve().parents[2] / "tools/flashing/sd8_flash.py"


@pytest.fixture
def tool():
    spec = importlib.util.spec_from_file_location("sd8_flash", TOOL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def bit(resources):
    return str(Registry(resources).firmware_of("behringer-sd8").file)


def test_programs_the_selected_unit(tool, bit, resources, unit, usb):
    assert tool.main([bit, "--yes"], usb) == 0
    img = Registry(resources).firmware_of("behringer-sd8").firmware_image()
    assert unit.loaded_image(len(img)) == img and unit.restarted


def test_nothing_is_written_without_confirmation(tool, bit, unit, usb, monkeypatch):
    assert tool.main([bit, "--dry-run"], usb) == 0
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert tool.main([bit], usb) == 3
    assert not unit.reports


def test_refusals(tool, bit, unit, usb, tmp_path, monkeypatch, capsys):
    (tmp_path / "x.bin").write_bytes(bytes(5000))
    assert tool.main([str(tmp_path / "x.bin"), "--yes"], usb) == 1
    assert tool.main([bit, "--yes", "--serial", "other"], usb) == 1
    assert tool.main([bit, "--yes"], SimulatedUsb(SimulatedStagebox(pid=0x00F5))) == 1
    monkeypatch.setattr(sdx_hid.SdxHidBackend, "max_pages", 283)
    assert tool.main([bit, "--yes"], usb) == 1
    assert "--allow-unproven-size" in capsys.readouterr().err and not unit.reports
    assert tool.main([bit, "--yes", "--allow-unproven-size"], usb) == 0


def test_images_never_cross_models(tool, resources, unit, usb, s16_unit, tmp_path, monkeypatch):
    """The two stageboxes have the same FPGA: only the model given with the image keeps them apart."""
    monkeypatch.setattr(tool, "MANAGER", tmp_path)             # the manifests of the test, with the hashes of its files
    shutil.copytree(resources, tmp_path / "resources")
    reg, s16 = Registry(resources), SimulatedUsb(s16_unit)
    sd8_bit, s16_bit = (str(reg.firmware_of(f"behringer-{m}").file) for m in ("sd8", "s16"))
    dev = tmp_path / "dev.bit"                                 # a development build: no manifest knows it
    dev.write_bytes(reg.firmware_of("behringer-sd8").file.read_bytes()[:-1] + b"\x55")
    for args, api in (([sd8_bit], s16), ([sd8_bit, "--device", "s16"], s16), ([s16_bit], s16), ([s16_bit], usb),
                      ([s16_bit, "--device", "s16"], usb), ([str(dev)], s16), ([str(dev), "--device", "s16"], usb)):
        assert tool.main([*args, "--yes"], api) == 1, args
    assert not unit.reports and not s16_unit.reports
    assert tool.main([s16_bit, "--device", "s16", "--yes"], s16) == 0 and s16_unit.restarted
    img = reg.firmware_of("behringer-s16").firmware_image()
    assert s16_unit.loaded_image(len(img)) == img
