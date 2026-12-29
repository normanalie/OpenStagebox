"""Waves LV1 operations, and the complete installation that chains firmware and driver."""
from __future__ import annotations

import logging

from ..core.errors import ManagerError
from ..integrations.waves_lv1.detect import Lv1Install
from .base import Acknowledgement, Component, Job, Operation, Outcome, Plan, Result
from .firmware import CHECK_OPENSTAGEBOX, RESTART, InstallFirmware, RestoreFactory

log = logging.getLogger(__name__)
NAME = "LV1 driver"


def lv1_compatibility(package, lv1: Lv1Install) -> str:
    """'validated', 'untested' (same LV1 release, other build) or raises."""
    if lv1.architecture != package.architecture:
        raise ManagerError("LV1_UNSUPPORTED_VERSION", f"architecture {lv1.architecture}")
    if lv1.version in package.validated_lv1_versions:
        return "validated"
    if lv1.version.split(".")[:2] == package.accepted_lv1_release.split("."):
        return "untested"
    raise ManagerError("LV1_UNSUPPORTED_VERSION", f"LV1 {lv1.version}, driver made for {package.accepted_lv1_release}",
                       what=f"This driver is made for LV1 {package.accepted_lv1_release}. "
                            f"Version {lv1.version} is installed.")


class _Lv1Operation(Operation):
    lv1: Lv1Install | None = None
    device = "behringer-sd8"
    model = "SD8"
    installed = "With the stagebox selector on A1-8, it appears as Music Tribe > SD8."
    removed = "Without the driver, set the stagebox selector to A17-24, LV1 then uses it as a DiGiGrid IOX."

    @property
    def driver(self):
        return self.s.drivers[self.device]

    def _require_closed(self) -> None:
        running = self.s.locator.running(self.driver.package.blocking_processes)
        if running:
            raise ManagerError("LV1_RUNNING", ", ".join(running))

    def _check_host(self, plan: Plan) -> bool:
        """Checks shared by installation and removal."""
        self.lv1 = None
        try:
            self.lv1 = self.s.locator.find()
            plan.ok("Waves LV1 detected", f"Version {self.lv1.version}, {self.lv1.folder}")
        except ManagerError as e:
            plan.block("Waves LV1 detected", e)
            return False
        for title, test in (("LV1 closed", self._require_closed),
                            ("Access to the modules folder", lambda: self.driver.check_writable(self.lv1))):
            try:
                test()
                plan.ok(title)
            except ManagerError as e:
                plan.block(title, e)
        return True


class InstallDriver(_Lv1Operation):
    id = "install-driver"
    title = "Install SD8 driver for LV1"

    def _prepare(self, plan: Plan) -> None:
        package = self.driver.package
        if not self._check_host(plan):
            return
        try:
            if lv1_compatibility(package, self.lv1) == "validated":
                plan.ok("LV1 version", f"{self.lv1.version} has been tried with this driver")
            else:
                plan.warn("LV1 version", f"{self.lv1.version} has not been tested with this driver")
                plan.acknowledgements.append(Acknowledgement(
                    "lv1-untested", f"Install on LV1 {self.lv1.version}, which has not been tested. "
                                    "I will test my session before the show."))
        except ManagerError as e:
            plan.block("LV1 version", e)
        try:
            package.verify()
            plan.ok("Driver integrity", f"{len(package.files)} files")
        except ManagerError as e:
            plan.block("Driver integrity", e)
        status = self.driver.status(self.lv1)
        plan.ok("Installed driver", status.label)
        plan.summary += [("Waves LV1", f"{self.lv1.version} ({self.lv1.architecture})"),
                         ("Driver folder", str(self.lv1.modules_dir / package.bundle)),
                         ("Installed driver", status.label), ("Driver to install", package.label),
                         ("LV1 files", "No existing file is replaced" if status.state == "absent" and not status.obsolete
                          else "Existing files are saved first")]
        if status.obsolete:
            plan.summary.append(("Removed", "Development module " + ", ".join(status.obsolete)))

    def _run(self, job: Job) -> Result:
        c = self.execute(job)
        if c.outcome is Outcome.FAILED:
            return Result(self.id, Outcome.FAILED, f"The {self.model} driver was not installed", [c], [c.error.next_steps],
                          retry=self.id)
        return Result(self.id, Outcome.VERIFIED, f"{self.model} driver installed", [c],
                      ["Start LV1. It loads the driver at start-up.",
                       self.installed])

    def execute(self, job: Job) -> Component:
        try:
            job.step("Checking that LV1 is closed")
            self._require_closed()
            job.step("Installing the LV1 driver", critical=True)
            done = self.driver.install(self.lv1)
            job.step("Verifying the installed files", critical=True)
            status = self.driver.status(self.lv1)
            if status.state != "current":
                raise ManagerError("VERIFY_FAILED", status.state)
        except ManagerError as e:
            if e.code == "CANCELLED":
                raise
            return Component(NAME, Outcome.FAILED, e.what, e)
        saved = f" Previous files saved as {done['backup']}." if done["backup"] else ""
        return Component(NAME, Outcome.VERIFIED,
                         f"{self.driver.package.label}: {done['files']} files installed and verified.{saved}")


class UninstallDriver(_Lv1Operation):
    id = "uninstall-driver"
    title = "Uninstall SD8 driver"

    def _prepare(self, plan: Plan) -> None:
        if not self._check_host(plan):
            return
        status = self.driver.status(self.lv1)
        if status.state in ("absent", "foreign"):
            return plan.block("OpenStagebox driver", ManagerError("DRIVER_NOT_INSTALLED", status.state))
        plan.ok("OpenStagebox driver", status.label)
        try:
            original = self.driver.restorable(self.lv1)
        except ManagerError as e:
            return plan.block("Original module", e)
        plan.ok("Original module", f"Backup {original.id} is valid" if original else
                "The installation replaced no Waves file")
        plan.summary += [("Waves LV1", self.lv1.version),
                         ("Removed", str(self.lv1.modules_dir / self.driver.package.bundle)),
                         ("Restored", original.data["name"] if original else "Nothing to restore"),
                         ("Kept", "LV1 sessions, settings and all other modules")]

    def _run(self, job: Job) -> Result:
        try:
            job.step("Checking that LV1 is closed")
            self._require_closed()
            job.step("Removing the LV1 driver", critical=True)
            done = self.driver.uninstall(self.lv1)
        except ManagerError as e:
            if e.code == "CANCELLED":
                raise
            return Result(self.id, Outcome.FAILED, f"The {self.model} driver was not removed",
                          [Component(NAME, Outcome.FAILED, e.what, e)], [e.next_steps], retry=self.id)
        text = "Driver removed and checked." + (" The original module was restored." if done["restored"] else "")
        return Result(self.id, Outcome.VERIFIED, f"{self.model} driver removed",
                      [Component(NAME, Outcome.VERIFIED, f"{text} A copy was kept as {done['backup']}.")],
                      [self.removed])


class _S16(_Lv1Operation):
    """The S16 driver only: this Manager does not program the S16."""
    device = "behringer-s16"
    model = "S16"
    installed = "An S16 that already runs OpenStagebox, with OUT +8 and OUT +16 off, appears as Music Tribe > S16."
    removed = "Without the driver, LV1 uses an S16 that runs OpenStagebox only in its OUT +16 mode, as an STG-1608."


class InstallS16Driver(_S16, InstallDriver):
    id = "install-driver-s16"
    title = "Install S16 driver for LV1"


class UninstallS16Driver(_S16, UninstallDriver):
    id = "uninstall-driver-s16"
    title = "Uninstall S16 driver"


class CompleteInstallation(Operation):
    id = "complete-installation"
    title = "Complete installation"

    def _prepare(self, plan: Plan) -> None:
        """Both components are checked before either is modified."""
        self.firmware, self.driver = InstallFirmware(self.s), InstallDriver(self.s)
        for op in (self.firmware, self.driver):
            sub = op.prepare()
            plan.checks += sub.checks
            plan.summary += sub.summary
            plan.acknowledgements += sub.acknowledgements
            plan.error = plan.error or sub.error
        if self.firmware.package and not self.s.registry.compatible(self.firmware.package, self.s.driver.package):
            plan.block("Firmware and driver match", ManagerError("WRONG_PACKAGE", "firmware/driver versions"))

    def _run(self, job: Job) -> Result:
        fw = self.firmware.execute(job)
        if fw.outcome is Outcome.FAILED:
            skipped = Component(NAME, Outcome.CANCELLED, "Not started, because the firmware was not installed.")
            return Result(self.id, Outcome.FAILED, "The installation did not complete", [fw, skipped],
                          [fw.error.next_steps], retry=self.id)
        try:
            drv = self.driver.execute(job)
        except ManagerError as e:      # never lose the firmware result
            drv = Component(NAME, Outcome.FAILED, e.what, e)
        if drv.outcome is Outcome.FAILED:
            return Result(self.id, Outcome.PARTIAL, "Firmware written, LV1 driver not installed", [fw, drv],
                          [drv.error.next_steps, "The firmware does not need to be written again: "
                           "run “Install SD8 driver for LV1” only.", *RESTART], device_key=self.firmware.device.key,
                          retry=InstallDriver.id)
        return Result(self.id, fw.outcome, "Written. Check that the stagebox starts", [fw, drv],
                      [*RESTART, *CHECK_OPENSTAGEBOX, "The stagebox appears as Music Tribe > SD8."],
                      device_key=self.firmware.device.key)


OPERATIONS = {c.id: c for c in (CompleteInstallation, InstallFirmware, InstallDriver, RestoreFactory, UninstallDriver,
                                InstallS16Driver, UninstallS16Driver)}
