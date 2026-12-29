import json

import pytest

from openstagebox.core.errors import CATALOG, ManagerError
from openstagebox.devices.base import RawDevice, identify
from openstagebox.packages import registry as reg_mod
from openstagebox.packages.registry import ManifestError, Registry, validate_manifest


@pytest.fixture
def reg(resources):
    return Registry(resources)


def raw(product="SD8  03.00", pid=0x00D5, vid=0x1397, serial="S1"):
    return RawDevice(b"p", vid, pid, product, serial)


@pytest.mark.parametrize("device, problem", [
    (raw(), None),
    (raw("SD8  01.03"), "CONTROLLER_OUTDATED"),
    (raw("SD8  00.00"), "CONTROLLER_OUTDATED"),
    (raw("SD8  03.01"), "CONTROLLER_OUTDATED"),          # unknown, so not assumed compatible
    (raw("SD16 03.00"), "UNSUPPORTED_DEVICE"),           # same USB identifiers as the SD8
    (raw(pid=0x00F5), "UNSUPPORTED_DEVICE"),             # revision B
    (raw(pid=0x1234), "UNKNOWN_REVISION"),
    (raw(""), "UNKNOWN_REVISION"),
    (raw("SD8"), "UNKNOWN_REVISION"),
    (raw("SD88 03.00"), "UNKNOWN_REVISION"),
    (raw(vid=0x1111), "UNKNOWN_REVISION"),
])
def test_identification(reg, device, problem):
    d = identify(device, reg.devices)
    assert d.problem == problem
    if problem:
        with pytest.raises(ManagerError) as e:
            reg.firmware_for(d)
        assert e.value.code == problem
    else:
        assert (d.name, d.revision.id) == ("Behringer SD8", "A")
        assert reg.firmware_for(d).id == "openstagebox-sd8-1.1.2"


@pytest.mark.parametrize("device, problem", [
    (raw("S16", 0x00D2), None),
    (raw("S16  03.10", 0x00D2), None),
    (raw("S16", 0x00F6), "UNSUPPORTED_DEVICE"),          # Lattice FPGA
    (raw("S16", 0x00D5), "UNKNOWN_REVISION"),            # name and USB identifier disagree
    (raw("SD8  03.00", 0x00D2), "UNKNOWN_REVISION"),
    (raw("S160", 0x00D2), "UNKNOWN_REVISION"),
])
def test_s16_identification(reg, device, problem):
    d = identify(device, reg.devices)
    assert d.problem == problem
    if not problem:
        assert (d.name, d.revision.id) == ("Behringer S16", "A")
        assert reg.firmware_for(d).id == "openstagebox-s16-1.1.1"


def test_enabled_devices(reg):
    from openstagebox.flashing.backends import sdx_hid
    from openstagebox.operations.models import MODELS
    assert {d.id for d in reg.devices if d.enabled} == {"behringer-sd8", "behringer-s16"} == set(MODELS)
    assert {t.device for t in sdx_hid.TARGETS.values()} == set(MODELS)
    for m in MODELS:                 # each model has its own firmware, driver and official files
        assert reg.compatible(reg.firmware_of(m), reg.driver_for_host(device=m)) and reg.factory[m]["device"] == m
    assert {d.model for d in reg.devices} == {"SD8", "SD16", "S16", "S32", "DL8", "DL16", "DL32"}


def test_packages_are_intact_and_compatible(reg):
    fw, drv = reg.firmware_of("behringer-sd8"), reg.driver_for_host()
    fw.verify()
    drv.verify()
    assert reg.compatible(fw, drv)
    assert reg.verify_index() == {}


def test_one_driver_per_stagebox(reg):
    sd8, s16 = reg.driver_for_host(), reg.driver_for_host(device="behringer-s16")
    assert (sd8.bundle, sd8.vendor_device, s16.bundle, s16.vendor_device) == \
        ("SD8 Control.bundle", "11,216", "S16 Control.bundle", "11,217")
    s16.verify()
    assert not reg.compatible(reg.firmware_of("behringer-sd8"), s16), "the S16 driver never goes with the SD8 firmware"
    with pytest.raises(ManagerError):
        reg.driver_for_host(device="behringer-x")


def test_newest_compatible_package_is_selected(resource_copy, monkeypatch):
    path = resource_copy / "manifests/firmware-sd8-1.1.2.json"
    d = json.loads(path.read_text())
    for version, minimum, revs in (("1.1.10", "0.9.0", ["A"]), ("1.2.0", "99.0.0", ["A"]), ("1.3.0", "0.9.0", ["B"])):
        (resource_copy / f"manifests/{version}.json").write_text(json.dumps(
            d | {"id": version, "version": version, "minimum_manager_version": minimum, "revisions": revs}))
    r = Registry(resource_copy)
    assert r.firmware_for(identify(raw(), r.devices)).version == "1.1.10"


def test_corrupted_resources_are_refused(resource_copy):
    r = Registry(resource_copy)
    fw, drv = r.firmware_of("behringer-sd8"), r.driver_for_host()
    data = bytearray(fw.file.read_bytes())
    data[300000] ^= 1
    fw.file.write_bytes(data)
    (drv.file / "Contents/extra.dll").write_bytes(b"x")
    for use in (fw.verify, fw.firmware_image, drv.verify):
        with pytest.raises(ManagerError) as e:
            use()
        assert e.value.code == "RESOURCE_CORRUPTED"
    assert sorted(r.verify_index().values()) == ["modified", "unexpected"]
    fw.file.unlink()
    with pytest.raises(ManagerError):
        fw.verify()


@pytest.mark.parametrize("change", [
    {"sha256": None}, {"sha256": "12"}, {"kind": "x"}, {"size": "1"}, {"version": "abc"}, {"path": "../x"},
    {"path": "/etc/x"}, {"path": "C:\\x"}, {"revisions": "A"}])
def test_manifest_validation(resources, change):
    d = json.loads((resources / "manifests/firmware-sd8-1.1.2.json").read_text())
    validate_manifest(d)
    with pytest.raises(ManifestError):
        validate_manifest(d | change)


def test_broken_manifest_is_a_clear_error(resource_copy):
    (resource_copy / "manifests/firmware-sd8-1.1.2.json").write_text("{")
    with pytest.raises(ManagerError) as e:
        Registry(resource_copy)
    assert e.value.code == "RESOURCE_CORRUPTED"


def test_every_error_is_actionable():
    for code in CATALOG:
        e = ManagerError(code)
        assert e.title and e.what and e.modified and e.next_steps
        assert "something went wrong" not in (e.title + e.what).lower()
    assert reg_mod.version_key("1.10") > reg_mod.version_key("1.9")
