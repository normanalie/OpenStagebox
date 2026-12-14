import zipfile

import pytest

from openstagebox.core.errors import ManagerError
from openstagebox.operations.base import Job, Outcome
from openstagebox.operations.firmware import InstallFirmware, RestoreFactory
from openstagebox.platform import system
from simulated import SimulatedStagebox

ALL = {"audio-safe", "keep-power"}


def test_install_writes_the_package(services, unit):
    op = InstallFirmware(services)
    plan = op.prepare()
    assert plan.ready and {a.id for a in plan.acknowledgements} == ALL
    assert not unit.reports, "the checks must not write"
    events = []
    r = op.run(Job(events.append), ALL)
    img = op.image.fpga
    assert unit.loaded_image(len(img)) == img and unit.restarted and not unit.controller
    # acknowledged is not verified: the result must say so
    assert r.outcome is Outcome.NEEDS_CHECK and "cannot be read back" in r.components[0].detail
    record = services.state.device(unit.info["serial_number"])
    assert record["status"] == "written" and record["version"] == "1.1.1"
    critical = [e for e in events if e.critical and e.total]
    assert [e.done for e in critical] == list(range(292)) and {e.total for e in critical} == {291}


def test_operation_state_transitions(services):
    op = InstallFirmware(services)
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)                       # not prepared
    op.prepare()
    with pytest.raises(ManagerError) as e:
        op.run(Job(), {"audio-safe"})            # a confirmation is missing
    assert e.value.code == "ACKNOWLEDGEMENT_MISSING" and op.phase == "prepared"
    op.run(Job(), ALL)
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)                       # never twice on the same checks


def test_no_device_and_several_devices(services, usb, unit):
    second = SimulatedStagebox(serial="SIM2")
    usb.devices.append(second)
    assert InstallFirmware(services).prepare().error.code == "MULTIPLE_DEVICES"
    services.selected_key = "SIM2"
    op = InstallFirmware(services)
    assert op.prepare().ready
    op.run(Job(), ALL)
    assert second.reports and not unit.reports
    usb.devices.clear()
    assert InstallFirmware(services).prepare().error.code == "NO_DEVICE"


@pytest.mark.parametrize("product, pid, code", [
    ("SD16 03.00", 0x00D5, "UNSUPPORTED_DEVICE"), ("SD8  03.00", 0x00F5, "UNSUPPORTED_DEVICE"),
    ("SD8  01.03", 0x00D5, "CONTROLLER_OUTDATED"), ("??", 0x00D5, "UNKNOWN_REVISION")])
def test_incompatible_hardware_is_refused(services, usb, product, pid, code):
    usb.devices[:] = [u := SimulatedStagebox(product, pid)]
    op = InstallFirmware(services)
    assert op.prepare().error.code == code
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)
    assert not u.reports


def test_device_swapped_after_the_checks(services, usb):
    op = InstallFirmware(services)
    op.prepare()
    usb.devices[:] = [other := SimulatedStagebox(serial="OTHER")]
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.FAILED and r.components[0].error.code == "NO_DEVICE" and not other.reports


def test_lost_acknowledgements_are_retried(services, unit):
    unit.flaky = {0x1005: 2}
    op = InstallFirmware(services)
    op.prepare()
    assert op.run(Job(), ALL).outcome is Outcome.NEEDS_CHECK
    assert unit.loaded_image(len(op.image.fpga)) == op.image.fpga


@pytest.mark.parametrize("failure, code", [
    (lambda u: setattr(u, "unplug_after", 4000), "DEVICE_LOST"),
    (lambda u: u.drop_acks.add(0x1080), "COMM_TIMEOUT")])
def test_interrupted_programming_then_recovery(services, unit, failure, code):
    failure(unit)
    op = InstallFirmware(services)
    op.prepare()
    r = op.run(Job(), ALL)
    err = r.components[0].error
    assert r.outcome is Outcome.FAILED and err.code == code and "partly written" in err.modified
    assert "page 0x" in err.detail and not unit.restarted
    assert services.state.device(unit.info["serial_number"])["status"] == "interrupted"
    unit.connected, unit.unplug_after, unit.drop_acks = True, None, set()
    op = InstallFirmware(services)
    assert "interrupted" in dict(op.prepare().summary)["Installed firmware"]
    assert op.run(Job(), ALL).outcome is Outcome.NEEDS_CHECK
    assert unit.loaded_image(len(op.image.fpga)) == op.image.fpga


def test_busy_interface(services, usb, unit):
    usb.busy = True
    op = InstallFirmware(services)
    op.prepare()
    assert op.run(Job(), ALL).components[0].error.code == "DEVICE_BUSY" and not unit.reports


def test_cancel_only_before_the_critical_step(services, unit):
    job = Job()
    assert job.cancel()
    op = InstallFirmware(services)
    op.prepare()
    assert op.run(job, ALL).outcome is Outcome.CANCELLED and not unit.reports
    answers = []
    job = Job(lambda e: answers.append(job.cancel()) if e.critical else None)
    op = InstallFirmware(services)
    op.prepare()
    assert op.run(job, ALL).outcome is Outcome.NEEDS_CHECK and not any(answers)


def test_one_operation_at_a_time(services, tmp_path, unit):
    op = InstallFirmware(services)
    op.prepare()
    with system.exclusive_lock(tmp_path / "lock"):
        r = op.run(Job(), ALL)
    assert r.components[0].error.code == "OPERATION_IN_PROGRESS" and not unit.reports


def test_downgrade_needs_its_own_confirmation(services, unit):
    services.state.set_device(unit.info["serial_number"], version="1.2.0", status="confirmed", firmware="x")
    op = InstallFirmware(services)
    assert "downgrade" in {a.id for a in op.prepare().acknowledgements}
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)


def test_oversized_image_is_refused(services, unit, monkeypatch):
    from openstagebox.flashing.backends import sdx_hid
    monkeypatch.setattr(sdx_hid.SdxHidBackend, "max_pages", 283)
    assert InstallFirmware(services).prepare().error.code == "WRONG_PACKAGE"


def test_factory_restore(services, unit, factory_file):
    path, fpga, _ = factory_file
    op = RestoreFactory(services, path)
    plan = op.prepare()
    assert plan.ready, plan.error
    r = op.run(Job(), ALL)
    assert r.outcome is Outcome.NEEDS_CHECK and unit.loaded_image(len(fpga)) == fpga
    assert not unit.controller, "an up-to-date controller is left alone"


def test_factory_restore_after_openstagebox(services, unit, factory_file):
    op = InstallFirmware(services)
    op.prepare()
    op.run(Job(), ALL)
    op = RestoreFactory(services, factory_file[0])
    op.prepare()
    op.run(Job(), ALL)
    assert unit.loaded_image(510716) == factory_file[1]


@pytest.mark.parametrize("product", ["SD8  01.03", "SD8  00.00"])
def test_factory_restore_updates_an_old_controller(services, usb, factory_file, product, tmp_path):
    path, fpga, controller = factory_file
    archive = tmp_path / "update.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("__MACOSX/._update.exe", b"junk")
        z.write(path, "Firmware/update.exe")
    usb.devices[:] = [u := SimulatedStagebox(product)]
    op = RestoreFactory(services, archive)
    assert op.prepare().ready
    op.run(Job(), ALL)
    assert b"".join(u.controller[k] for k in sorted(u.controller)) == controller
    assert u.loaded_image(len(fpga)) == fpga


def test_factory_file_refused(services, unit, factory_file, tmp_path):
    path, fpga, _ = factory_file
    modified = bytearray(path.read_bytes())
    modified[0x200 + 1000] ^= 1
    bad_zip = tmp_path / "a.zip"
    bad_zip.write_bytes(b"PK\x03\x04garbage")
    cases = {"modified.exe": bytes(modified), "text.exe": b"hello", "empty.exe": b"", "cut.exe": path.read_bytes()[:500],
             "mz.exe": b"MZ" + bytes(300)}
    files = [bad_zip]
    for name, data in cases.items():
        (tmp_path / name).write_bytes(data)
        files.append(tmp_path / name)
    for f in (*files, tmp_path / "missing.exe", None):
        assert RestoreFactory(services, f).prepare().error.code == "FACTORY_FILE_INVALID", f
    assert not unit.reports


def test_factory_restore_refused_on_other_hardware(services, usb, factory_file):
    for product, pid in (("SD16 03.00", 0x00D5), ("SD8  03.00", 0x00F5)):
        usb.devices[:] = [SimulatedStagebox(product, pid)]
        assert RestoreFactory(services, factory_file[0]).prepare().error.code == "UNSUPPORTED_DEVICE"
