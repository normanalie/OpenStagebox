"""Command-line flasher of the developers: same protocol code, its own safety checks."""
import importlib.util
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
    return str(Registry(resources).firmware[0].file)


def test_programs_the_selected_unit(tool, bit, resources, unit, usb):
    assert tool.main([bit, "--yes"], usb) == 0
    img = Registry(resources).firmware[0].firmware_image()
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
