"""Stagebox operations: install OpenStagebox, restore the factory firmware."""
from __future__ import annotations

import logging
from pathlib import Path

from ..core.errors import ManagerError
from ..flashing import factory
from ..flashing.base import Image
from ..packages.registry import version_key
from .base import Acknowledgement, Component, Job, Operation, Outcome, Plan, Result

log = logging.getLogger(__name__)

SAFE_AUDIO = Acknowledgement(
    "audio-safe",
    "Outputs muted, phantom power off, microphones unplugged.")
POWER = Acknowledgement(
    "keep-power", "Power and USB stay connected until the end.")

RESTART = ["Switch the stagebox off.", "Unplug the USB cable. With USB connected, it always starts in update mode.",
           "Switch it on again."]
CHECK_OPENSTAGEBOX = [
    "Set the rear output selector to A1-8, or to A17-24 without the LV1 driver. LV1 then sees a DiGiGrid IOX. "
    "A9-16 is reserved: both port LEDs flash red and the stagebox stays off the network.",
    "Connect AES50 port A to the SoundGrid network switch.",
    "The LED of port A must turn green within 15 seconds. It flashes red briefly until LV1 takes the stagebox.",
]
CHECK_FACTORY = [
    "With nothing on the AES50 ports, their LEDs flash red. Connect your console to AES50 port A: the LED turns green.",
]


def device_summary(plan: Plan, device, state) -> None:
    plan.summary += [("Stagebox", device.name), ("Hardware", device.revision.name), ("Serial", device.key),
                     ("Controller firmware", f"Behringer {device.controller_version}")]
    record = state.device(device.key)
    plan.summary.append(("Installed firmware", describe_record(record)))


def describe_record(record: dict | None) -> str:
    if not record:
        return "Not readable over USB"
    status = {"writing": "programming was interrupted", "interrupted": "programming was interrupted",
              "written": "start-up not confirmed", "confirmed": "start-up confirmed",
              "startup_failed": "reported as not starting"}.get(record.get("status"), "")
    return f"{record.get('firmware', 'Unknown')} (last written {record.get('date', '')[:10]}, {status})"


def program(op: Operation, job: Job, device, image: Image, label: str, version: str | None) -> Component:
    """Send an image to the device and keep the local record truthful at every moment."""
    s = op.s
    job.step("Checking the stagebox again")
    current = s.device()
    if not current.same_unit(device):
        raise ManagerError("NO_DEVICE", f"expected {device.raw}, found {current.raw}",
                           what="The connected stagebox is not the one that was checked.")
    backend = s.backend(device)
    backend.validate(device, image)
    job.step("Starting", critical=True)
    s.state.set_device(device.key, model=device.definition.id, firmware=label, version=version, status="writing")
    try:
        report = backend.program(device, image, lambda done, total, what: job.step(what, done, total, critical=True))
    except ManagerError as e:
        s.state.set_device(device.key, status="interrupted")
        return Component("Stagebox firmware", Outcome.FAILED, e.what, e)
    s.state.set_device(device.key, status="written", detail=report.detail)
    if report.read_back:
        return Component("Stagebox firmware", Outcome.VERIFIED, f"{label} written and read back.")
    return Component("Stagebox firmware", Outcome.NEEDS_CHECK,
                     f"{label} written: the stagebox acknowledged all {report.blocks} blocks. "
                     "Its content cannot be read back over USB, so start-up is the final check.")


class InstallFirmware(Operation):
    id = "install-firmware"
    title = "Install OpenStagebox firmware"

    def _prepare(self, plan: Plan) -> None:
        self.device = self.package = self.image = None
        try:
            self.device = self.s.device()
            plan.ok("Stagebox detected", f"{self.device.name}, {self.device.key}")
        except ManagerError as e:
            return plan.block("Stagebox detected", e)
        try:
            self.package = self.s.registry.firmware_for(self.device)
            plan.ok("Model and hardware revision", f"{self.device.name}, {self.device.revision.name}")
        except ManagerError as e:
            return plan.block("Model and hardware revision", e)
        plan.ok("Controller firmware", f"Version {self.device.controller_version}")
        try:
            data = self.package.firmware_image()
            plan.ok("Firmware integrity", f"SHA-256 {self.package.sha256[:16]}…")
            self.image = Image(data)
            self.s.backend(self.device).validate(self.device, self.image)
            plan.ok("Firmware matches the stagebox", self.package.label)
        except ManagerError as e:
            return plan.block("Firmware package", e)
        plan.warn("Backup", "No backup possible. Going back needs the Behringer file.")
        device_summary(plan, self.device, self.s.state)
        plan.summary.append(("Firmware to install", self.package.label))
        plan.acknowledgements += [SAFE_AUDIO, POWER]
        record = self.s.state.device(self.device.key) or {}
        if record.get("version") and version_key(record["version"]) > version_key(self.package.version):
            plan.warn("Version", f"Version {record['version']} was written before. This is a downgrade.")
            plan.acknowledgements.append(Acknowledgement(
                "downgrade", f"Replace version {record['version']} with the older {self.package.version}."))

    def _run(self, job: Job) -> Result:
        c = self.execute(job)
        if c.outcome is Outcome.FAILED:
            return Result(self.id, Outcome.FAILED, "The firmware was not installed", [c], [c.error.next_steps],
                          retry=self.id)
        return Result(self.id, c.outcome, "Firmware written. Check that the stagebox starts", [c],
                      RESTART + CHECK_OPENSTAGEBOX, device_key=self.device.key)

    def execute(self, job: Job) -> Component:
        return program(self, job, self.device, self.image, self.package.label, self.package.version)


class RestoreFactory(Operation):
    id = "restore-factory"
    title = "Restore original firmware"

    def __init__(self, services, file: Path | None = None):
        super().__init__(services)
        self.file = file

    def _prepare(self, plan: Plan) -> None:
        self.device = self.firmware = self.image = None
        try:
            if not self.file:
                raise ManagerError("FACTORY_FILE_INVALID", "no file", what="No factory firmware file was selected.")
            self.firmware = factory.load(Path(self.file), self.s.registry.factory)
            plan.ok("Factory firmware file", f"Official Behringer {self.firmware.version} ({self.firmware.source})")
        except ManagerError as e:
            plan.block("Factory firmware file", e)
        try:
            self.device = d = self.s.device()
            plan.ok("Stagebox detected", f"{d.name}, {d.key}")
        except ManagerError as e:
            return plan.block("Stagebox detected", e)
        known = self.s.registry.factory
        # An outdated controller is fine here: this operation is precisely what updates it.
        if d.problem not in (None, "CONTROLLER_OUTDATED"):
            return plan.block("Model and hardware revision", ManagerError(d.problem, d.raw.product))
        if not d.revision.factory_restore or d.definition.id != known["device"] or d.revision.id != known["revision"]:
            return plan.block("Model and hardware revision", ManagerError("FACTORY_UNAVAILABLE", d.revision.id))
        plan.ok("Model and hardware revision", f"{d.name}, {d.revision.name}")
        if not self.firmware:
            return
        update_controller = d.controller_version != self.firmware.controller_version
        self.image = Image(self.firmware.image.fpga, self.firmware.image.controller if update_controller else None)
        try:
            self.s.backend(d).validate(d, self.image)
            plan.ok("Firmware matches the stagebox", f"Behringer {self.firmware.version}")
        except ManagerError as e:
            return plan.block("Firmware matches the stagebox", e)
        device_summary(plan, d, self.s.state)
        plan.summary += [("Firmware to install", f"Behringer {self.firmware.version} (factory)"),
                         ("Controller update", f"Yes, to {self.firmware.controller_version}" if update_controller
                          else "Not needed, already 3.x")]
        plan.acknowledgements += [SAFE_AUDIO, POWER]

    def _run(self, job: Job) -> Result:
        c = program(self, job, self.device, self.image, f"Behringer {self.firmware.version} (factory)", None)
        if c.outcome is Outcome.FAILED:
            return Result(self.id, Outcome.FAILED, "The factory firmware was not restored", [c],
                          [c.error.next_steps], retry=self.id)
        return Result(self.id, c.outcome, "Factory firmware written. Check that the stagebox starts", [c],
                      RESTART + CHECK_FACTORY, device_key=self.device.key)
