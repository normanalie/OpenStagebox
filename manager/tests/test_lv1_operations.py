import shutil
import stat
import sys

import pytest

from openstagebox.core.errors import ManagerError
from openstagebox.core.fsutil import tree_hashes
from openstagebox.integrations.waves_lv1 import detect
from openstagebox.operations.base import Job, Outcome
from openstagebox.operations.driver import CompleteInstallation, InstallDriver, UninstallDriver

ALL = {"audio-safe", "keep-power"}


def run(op, acks=frozenset()):
    plan = op.prepare()
    assert plan.ready, plan.error
    return op.run(Job(), set(acks))


def run_s16(services, op):
    """The same operation with the S16 selected, then back to the SD8."""
    services.choose_model("behringer-s16")
    try:
        return run(op(services))
    finally:
        services.choose_model("behringer-sd8")


def leftovers(lv1):
    return [p.name for p in lv1.modules.iterdir() if p.name.startswith("OpenStagebox.")]


def test_install_then_uninstall(services, lv1):
    before = tree_hashes(lv1.modules)
    r = run(InstallDriver(services))
    assert r.outcome is Outcome.VERIFIED
    assert tree_hashes(lv1.bundle) == services.driver.package.files
    assert services.driver.status(services.locator.find()).state == "current"
    assert run(UninstallDriver(services)).outcome is Outcome.VERIFIED
    assert tree_hashes(lv1.modules) == before and not leftovers(lv1)


def test_update_backs_up_the_previous_build(services, lv1):
    run(InstallDriver(services))
    dll = lv1.bundle / "Contents/Win64/SD8 Control.dll"
    dll.write_bytes(b"older build")
    assert services.driver.status(services.locator.find()).state == "different"
    r = run(InstallDriver(services))
    assert "saved as" in r.components[0].detail
    backup = services.backups.list()[0]
    backup.validate()
    assert (backup.files / "Contents/Win64/SD8 Control.dll").read_bytes() == b"older build"
    assert backup.data["lv1_version"] == lv1.version


def test_development_module_is_saved_and_removed(services, lv1):
    spy = lv1.modules / "SD8 Espion.bundle"
    spy.mkdir()
    (spy / "a").write_bytes(b"1")
    run(InstallDriver(services))
    assert not spy.exists() and any(b.data["name"] == spy.name for b in services.backups.list())


def _foreign(lv1):
    (lv1.bundle / "Contents").mkdir(parents=True)
    (lv1.bundle / "Contents/original.dll").write_bytes(b"original module")


def test_original_module_is_restored(services, lv1):
    _foreign(lv1)
    before = tree_hashes(lv1.modules)
    run(InstallDriver(services))
    run(InstallDriver(services))                 # reinstalling must not lose the original
    r = run(UninstallDriver(services))
    assert r.outcome is Outcome.VERIFIED and tree_hashes(lv1.modules) == before


def test_damaged_or_incompatible_backup_stops_the_removal(services, lv1):
    _foreign(lv1)
    run(InstallDriver(services))
    lv1.version = "16.5.300.1"
    assert UninstallDriver(services).prepare().error.code == "DRIVER_BACKUP_INCOMPATIBLE"
    lv1.version = "16.5.267.371"
    backup = services.backups.list()[0]
    (backup.files / "Contents/original.dll").write_bytes(b"damaged")
    assert UninstallDriver(services).prepare().error.code == "BACKUP_UNAVAILABLE"
    shutil.rmtree(backup.folder)
    assert UninstallDriver(services).prepare().error.code == "BACKUP_UNAVAILABLE"
    assert tree_hashes(lv1.bundle) == services.driver.package.files, "driver left in place"


def test_uninstall_never_touches_a_foreign_module(services, lv1):
    assert UninstallDriver(services).prepare().error.code == "DRIVER_NOT_INSTALLED"
    _foreign(lv1)
    assert UninstallDriver(services).prepare().error.code == "DRIVER_NOT_INSTALLED"
    assert (lv1.bundle / "Contents/original.dll").exists()


def test_detection(services, lv1, make_services, monkeypatch, tmp_path):
    assert services.locator.find().version == lv1.version
    assert make_services(platform="darwin").locator  # construction works everywhere
    assert InstallDriver(make_services(platform="darwin")).prepare().error.code == "LV1_UNSUPPORTED_PLATFORM"
    monkeypatch.setattr(detect, "_registry_folder", lambda: None)
    assert InstallDriver(services).prepare().error.code == "LV1_NOT_FOUND"
    services.locator.selected = str(tmp_path)          # wrong folder chosen by hand
    assert InstallDriver(services).prepare().error.code == "LV1_NOT_FOUND"
    services.locator.selected = str(lv1.folder)
    assert services.locator.find().origin == "selected by the user"
    shutil.rmtree(lv1.modules)
    assert "modules folder" in InstallDriver(services).prepare().error.what


@pytest.mark.parametrize("version, arch, code", [
    ("15.0.1.2", "x64", "LV1_UNSUPPORTED_VERSION"), ("16.6.0.0", "x64", "LV1_UNSUPPORTED_VERSION"),
    ("unknown", "x64", "LV1_UNSUPPORTED_VERSION"), ("16.5.267.371", "x86", "LV1_UNSUPPORTED_VERSION")])
def test_unsupported_lv1(services, lv1, version, arch, code):
    lv1.version, lv1.arch = version, arch
    assert InstallDriver(services).prepare().error.code == code and not lv1.bundle.exists()


def test_untested_build_needs_a_confirmation(services, lv1):
    lv1.version = "16.5.999.1"
    op = InstallDriver(services)
    assert [a.id for a in op.prepare().acknowledgements] == ["lv1-untested"]
    with pytest.raises(ManagerError):
        op.run(Job())
    assert op.run(Job(), {"lv1-untested"}).outcome is Outcome.VERIFIED


def test_lv1_running(services, lv1):
    lv1.processes = ["emotion lv1.EXE"]
    assert InstallDriver(services).prepare().error.code == "LV1_RUNNING"
    assert UninstallDriver(services).prepare().error.code == "LV1_RUNNING"
    lv1.processes = []
    op = InstallDriver(services)
    op.prepare()
    lv1.processes = ["eMotion LV1.exe"]                # started after the checks
    assert op.run(Job()).components[0].error.code == "LV1_RUNNING" and not lv1.bundle.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_permission_refused(services, lv1):
    lv1.modules.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        assert InstallDriver(services).prepare().error.code == "NO_PERMISSION"
    finally:
        lv1.modules.chmod(0o755)


@pytest.mark.parametrize("fail_at", [1, 2])
def test_failed_switch_puts_everything_back(services, lv1, monkeypatch, fail_at):
    from pathlib import Path
    _foreign(lv1)
    before, real, calls = tree_hashes(lv1.modules), Path.rename, []

    def rename(self, target):
        calls.append(self)
        if len(calls) == fail_at:
            raise PermissionError(32, "file in use")
        return real(self, target)
    op = InstallDriver(services)
    op.prepare()
    monkeypatch.setattr(Path, "rename", rename)
    r = op.run(Job())
    assert r.outcome is Outcome.FAILED and r.components[0].error.code == "DRIVER_INSTALL_FAILED"
    assert tree_hashes(lv1.modules) == before and not leftovers(lv1)


def test_switch_interrupted_by_a_power_cut(services, lv1):
    _foreign(lv1)
    before = tree_hashes(lv1.bundle)
    lv1.bundle.rename(lv1.modules / "OpenStagebox.previous-abc")
    (lv1.modules / "OpenStagebox.staging-abc").mkdir()
    services.driver.recover(services.locator.find())
    assert tree_hashes(lv1.bundle) == before and not leftovers(lv1)


def test_backup_failure_stops_before_any_change(services, lv1, monkeypatch):
    _foreign(lv1)
    before = tree_hashes(lv1.modules)
    op = InstallDriver(services)
    op.prepare()
    monkeypatch.setattr(shutil, "copytree", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "disk full")))
    assert op.run(Job()).components[0].error.code == "BACKUP_FAILED"
    assert tree_hashes(lv1.modules) == before


def test_backups_are_never_overwritten(services, lv1, tmp_path):
    _foreign(lv1)
    made = {services.backups.create(lv1.bundle, kind="t").id for _ in range(5)}
    assert len(made) == 5
    out = services.backups.export(services.backups.list()[0], tmp_path / "x.zip")
    assert out.stat().st_size > 0


# -- two drivers side by side ---------------------------------------------------------------------

def test_the_two_drivers_are_independent(services, lv1):
    before = tree_hashes(lv1.modules)
    sd8, s16 = services.drivers["behringer-sd8"], services.drivers["behringer-s16"]
    run_s16(services, InstallDriver)
    assert tree_hashes(lv1.s16) == s16.package.files and not lv1.bundle.exists()
    run(InstallDriver(services))
    assert tree_hashes(lv1.s16) == s16.package.files and tree_hashes(lv1.bundle) == sd8.package.files
    (lv1.s16 / "Contents/Win64/S16 Control.dll").write_bytes(b"older build")
    assert run_s16(services, InstallDriver).components[0].detail.count("saved as") == 1          # update
    run(UninstallDriver(services))
    assert not lv1.bundle.exists() and tree_hashes(lv1.s16) == s16.package.files
    assert services.state.driver(lv1.modules) is None and services.state.driver(lv1.modules, "behringer-s16")
    run_s16(services, UninstallDriver)
    assert tree_hashes(lv1.modules) == before and not leftovers(lv1)


def test_each_driver_gives_back_its_own_original(services, lv1):
    for folder, text in ((lv1.bundle, b"sd8 original"), (lv1.s16, b"s16 original")):
        (folder / "Contents").mkdir(parents=True)
        (folder / "Contents/original.dll").write_bytes(text)
    before = tree_hashes(lv1.modules)
    for op in (InstallDriver, UninstallDriver):
        run(op(services))
        run_s16(services, op)
    assert tree_hashes(lv1.modules) == before


def test_recovery_leaves_the_other_driver_alone(services, lv1):
    """Power cut while the S16 driver was replaced: only the S16 driver may take its folder back."""
    run_s16(services, InstallDriver)
    files, s16 = tree_hashes(lv1.s16), services.drivers["behringer-s16"]
    lv1.s16.rename(lv1.modules / f"{s16.previous}abc")
    run(InstallDriver(services))
    assert tree_hashes(lv1.bundle) == services.driver.package.files and not lv1.s16.exists()
    s16.recover(services.locator.find())
    assert tree_hashes(lv1.s16) == files and not leftovers(lv1)


# -- complete installation ------------------------------------------------------------------------

def test_complete_installation(services, unit, lv1):
    r = run(CompleteInstallation(services), ALL)
    assert r.outcome is Outcome.VERIFIED and [c.outcome for c in r.components] == [Outcome.VERIFIED, Outcome.VERIFIED]
    assert unit.restarted and lv1.bundle.exists()


def test_complete_checks_both_before_touching_either(services, unit, lv1):
    lv1.processes = ["eMotion LV1.exe"]
    op = CompleteInstallation(services)
    assert op.prepare().error.code == "LV1_RUNNING"
    with pytest.raises(ManagerError):
        op.run(Job(), ALL)
    assert not unit.reports


def test_partial_installation_is_reported(services, unit, lv1):
    op = CompleteInstallation(services)
    op.prepare()
    job = Job(lambda e: setattr(lv1, "processes", ["eMotion LV1.exe"]) if e.critical else None)
    r = op.run(job, ALL)
    assert r.outcome is Outcome.PARTIAL and r.retry == "install-driver"
    assert [c.outcome for c in r.components] == [Outcome.VERIFIED, Outcome.FAILED]


def test_firmware_failure_leaves_lv1_alone(services, unit, lv1):
    unit.unplug_after = 100
    r = run(CompleteInstallation(services), ALL)
    assert r.outcome is Outcome.FAILED and not lv1.bundle.exists()


def test_complete_installation_of_an_s16(services, usb, unit, s16_unit, lv1):
    services.choose_model("behringer-s16")
    usb.devices[:] = [s16_unit]
    r = run(CompleteInstallation(services), ALL | {"s16-controller"})
    assert r.outcome is Outcome.VERIFIED and s16_unit.restarted and lv1.s16.exists() and not lv1.bundle.exists()
    assert "The stagebox appears as Music Tribe > S16." in r.next_steps
