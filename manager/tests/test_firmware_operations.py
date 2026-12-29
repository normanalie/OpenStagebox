import zipfile

import pytest

from openstagebox.core.errors import ManagerError
from openstagebox.flashing.backends import sdx_hid
from openstagebox.flashing.base import Image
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
    assert r.outcome is Outcome.VERIFIED and "acknowledged all" in r.components[0].detail
    record = services.state.device(unit.info["serial_number"])
    assert record["status"] == "written" and record["version"] == "1.1.2"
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
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED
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
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED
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
    assert op.run(job, ALL).outcome is Outcome.VERIFIED and not any(answers)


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
    assert r.outcome is Outcome.VERIFIED and unit.loaded_image(len(fpga)) == fpga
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


# -- S16: same FPGA and protocol as the SD8, other images ---------------------------------------------

S16_ALL = ALL | {"s16-controller"}


@pytest.fixture
def s16(services, usb, s16_unit):
    usb.devices[:] = [s16_unit]
    services.choose_model("behringer-s16")
    return s16_unit


def test_s16_install(services, s16):
    op = InstallFirmware(services)
    plan = op.prepare()
    assert plan.ready and {a.id for a in plan.acknowledgements} == S16_ALL and not s16.reports
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)                       # the controller version cannot be read: the user must confirm it
    r = op.run(Job(), S16_ALL)
    img = services.registry.firmware_of("behringer-s16").firmware_image()
    assert r.outcome is Outcome.VERIFIED and s16.loaded_image(len(img)) == img and s16.restarted and not s16.controller
    assert any("CONFIG" in x for x in r.next_steps) and not any("A1-8" in x for x in r.next_steps)
    length = int.from_bytes(bytes(s16.flash[:4]), "big")
    assert length == 510008, "never more than the length of the official S16 image"


def test_s16_factory_restore(services, s16, s16_factory_file, factory_file):
    assert RestoreFactory(services, factory_file[0]).prepare().error.code == "FACTORY_FILE_INVALID", "SD8 update"
    op = RestoreFactory(services, s16_factory_file[0])
    assert op.prepare().ready and ("Controller update", "Never written") in op.plan.summary
    assert op.run(Job(), ALL).outcome is Outcome.VERIFIED
    assert s16.loaded_image(510008) == s16_factory_file[1] and not s16.controller


def test_sd8_refuses_the_s16_update(services, unit, s16_factory_file):
    assert RestoreFactory(services, s16_factory_file[0]).prepare().error.code == "FACTORY_FILE_INVALID"
    assert not unit.reports


def test_the_other_model_is_never_touched(services, usb, unit, s16_unit, factory_file, s16_factory_file):
    """Whatever is connected, only the selected model is used, and the selection never changes by itself."""
    for model, wrong, right in (("behringer-sd8", s16_unit, unit), ("behringer-s16", unit, s16_unit)):
        services.choose_model(model)
        usb.devices[:] = [wrong]
        for op in (InstallFirmware(services), RestoreFactory(services, factory_file[0] if model.endswith("sd8")
                                                             else s16_factory_file[0])):
            assert op.prepare().error.code == "OTHER_STAGEBOX"
            with pytest.raises(ManagerError):
                op.run(Job(), S16_ALL)
        usb.devices[:] = [wrong, right]
        assert InstallFirmware(services).prepare().ready and services.model == model, "the other one is ignored"
        op = InstallFirmware(services)
        op.prepare()
        usb.devices[:] = [wrong]                 # swapped after the checks
        assert op.run(Job(), S16_ALL).outcome is Outcome.FAILED
        assert not wrong.reports and not right.reports


def test_backend_refuses_an_image_of_the_other_model(services, usb, unit, s16_unit):
    """Last barrier: the backend itself, whatever the operation or the tool in front did."""
    backend, reg = services.backends["sdx-usb-hid"], services.registry
    images = {m: reg.firmware_of(m).firmware_image() for m in ("behringer-sd8", "behringer-s16")}
    assert images["behringer-sd8"] != images["behringer-s16"]
    for target, owner in ((unit, "behringer-sd8"), (s16_unit, "behringer-s16")):
        usb.devices[:] = [target]
        (device,) = services.scan()
        for made_for in ("behringer-sd8", "behringer-s16", "", None):
            if made_for == owner:
                backend.validate(device, Image(images[owner], owner))
                continue
            for act in (backend.validate, lambda d, i: backend.program(d, i, lambda *a: None)):
                with pytest.raises(ManagerError) as e:
                    act(device, Image(images[owner], made_for))
                assert e.value.code == "WRONG_PACKAGE"
        assert not target.reports


def test_backend_never_writes_an_s16_controller(services, s16):
    (device,) = services.scan()
    img = services.registry.firmware_of("behringer-s16").firmware_image()
    for size in (0x3000, 0x4000):
        with pytest.raises(ManagerError):
            services.backends["sdx-usb-hid"].validate(device, Image(img, "behringer-s16", bytes(size)))


def test_lattice_units_are_refused(services, usb):
    for product, pid, model in (("S16", 0x00F6, "behringer-s16"), ("SD8  03.00", 0x00F5, "behringer-sd8")):
        assert pid not in sdx_hid.TARGETS and pid in sdx_hid.PIDS
        services.choose_model(model)
        usb.devices[:] = [u := SimulatedStagebox(product, pid)]
        assert InstallFirmware(services).prepare().error.code == "UNSUPPORTED_DEVICE" and not u.reports


def test_model_choice_is_kept(make_services):
    s = make_services()
    assert s.model == "behringer-sd8"
    s.selected_key = "x"
    s.choose_model("behringer-s16")
    assert s.selected_key is None and make_services().model == "behringer-s16"
    s.state.set_setting("stagebox", "unknown")
    assert make_services().model == "behringer-sd8"


def test_interrupted_s16_says_how_to_come_back(services, s16):
    s16.unplug_after = 3000
    op = InstallFirmware(services)
    op.prepare()
    e = op.run(Job(), S16_ALL).components[0].error
    assert e.code == "DEVICE_LOST" and "Hold CONFIG" in e.next_steps
