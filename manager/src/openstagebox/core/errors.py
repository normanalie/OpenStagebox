"""User-facing errors.

Every failure carries three answers for the technician: what happened, whether anything was
modified, and what to do next. The technical detail is kept apart for the logs and the advanced
panel.
"""
from __future__ import annotations

from dataclasses import dataclass

NOTHING_CHANGED = "Nothing was modified."


@dataclass(frozen=True)
class _Entry:
    title: str
    what: str
    next_steps: str
    modified: str = NOTHING_CHANGED


_BOOTLOADER_STEPS = (
    "1. Switch the stagebox off.\n"
    "2. Connect its USB port to this computer.\n"
    "3. Switch it on with the USB cable already connected."
)
_REFLASH = (
    "The stagebox keeps its USB update mode, so it can be programmed again:\n"
    + _BOOTLOADER_STEPS
    + "\n4. Run the operation again. Until it completes, the stagebox will not start normally."
)

CATALOG: dict[str, _Entry] = {
    "NO_DEVICE": _Entry(
        "No stagebox detected",
        "No stagebox in USB update mode was found on this computer.",
        _BOOTLOADER_STEPS + "\nA stagebox that was switched on before the cable was connected is not visible.",
    ),
    "OTHER_STAGEBOX": _Entry(
        "Another model is connected",
        "The connected stagebox is not the model selected in this Manager.",
        "Choose the connected model in the Stagebox list, or connect the selected one.",
    ),
    "MULTIPLE_DEVICES": _Entry(
        "Several stageboxes are connected",
        "More than one stagebox is in USB update mode.",
        "Select the stagebox to work on, or disconnect the others.",
    ),
    "UNSUPPORTED_DEVICE": _Entry(
        "This stagebox is not supported",
        "The connected stagebox was identified, but no validated firmware exists for it.",
        "Use a supported model. This stagebox was left as it is.",
    ),
    "UNKNOWN_REVISION": _Entry(
        "Hardware revision not recognised",
        "The stagebox answers on USB, but its identification does not match any known hardware revision.",
        "Do not force the installation. Export a diagnostic report and send it to the OpenStagebox project.",
    ),
    "CONTROLLER_OUTDATED": _Entry(
        "The stagebox needs the Behringer 3.x update first",
        "OpenStagebox relies on the original controller firmware, version 3.x. This stagebox has an older one.",
        "Download the official SD8/SD16 3.1 update from Behringer, then run “Restore original firmware” "
        "with that file. Once done, install OpenStagebox again.",
    ),
    "WRONG_PACKAGE": _Entry(
        "This firmware does not match the stagebox",
        "The firmware package is not made for the connected model or hardware revision.",
        "Select the stagebox again, or use a Manager release that supports it.",
    ),
    "RESOURCE_CORRUPTED": _Entry(
        "The Manager is damaged",
        "A file embedded in OpenStagebox Manager failed its integrity check.",
        "Copy OpenStagebox Manager again from its original download and compare its SHA-256 checksum.",
    ),
    "DEVICE_BUSY": _Entry(
        "The stagebox is in use by another program",
        "The USB connection to the stagebox could not be opened.",
        "Close any other update tool, including a second OpenStagebox Manager, then try again.",
    ),
    "COMM_TIMEOUT": _Entry(
        "The stagebox stopped answering",
        "The stagebox did not acknowledge a block of data after several attempts.",
        _REFLASH,
        "The firmware memory is only partly written.",
    ),
    "DEVICE_LOST": _Entry(
        "The stagebox was disconnected while being programmed",
        "The USB connection or the power was lost before the end.",
        _REFLASH,
        "The firmware memory is only partly written.",
    ),
    "VERIFY_FAILED": _Entry(
        "Verification failed",
        "The installed content does not match the expected content.",
        "Run the operation again. If it fails twice, export a diagnostic report.",
        "Files were written, but they are not correct.",
    ),
    "FACTORY_FILE_INVALID": _Entry(
        "This is not a recognised factory firmware file",
        "The selected file is not an official Behringer 3.1 update made for the selected stagebox.",
        "Download the 3.1 firmware of this stagebox from the Behringer website and select the .zip or the .exe it contains.",
    ),
    "FACTORY_UNAVAILABLE": _Entry(
        "Factory firmware not available for this stagebox",
        "Factory restoration has not been validated on this hardware revision.",
        "Use the official Behringer updater for this stagebox.",
    ),
    "BACKUP_UNAVAILABLE": _Entry(
        "The backup is missing or damaged",
        "The files saved before the installation are missing or no longer match their recorded checksums.",
        "Reinstall the original module with Waves Central, then run this operation again.",
    ),
    "BACKUP_FAILED": _Entry(
        "The backup could not be written",
        "The existing files could not be saved, so the operation was stopped before changing them.",
        "Check the free space and the permissions of the Manager data folder, then try again.",
    ),
    "DRIVER_BACKUP_INCOMPATIBLE": _Entry(
        "LV1 changed since the driver was installed",
        "The saved module comes from another LV1 version. Restoring it could break the current installation.",
        "Reinstall the original module with Waves Central. The OpenStagebox driver was left in place.",
    ),
    "LV1_NOT_FOUND": _Entry(
        "Waves LV1 is not installed",
        "No eMotion LV1 installation was found on this computer.",
        "Install LV1 with Waves Central, or select its folder with “Locate LV1…”.",
    ),
    "LV1_UNSUPPORTED_PLATFORM": _Entry(
        "The LV1 driver is for Windows",
        "This release installs the LV1 driver on Windows only.",
        "Run OpenStagebox Manager on the Windows computer that runs LV1. "
        "The stagebox firmware can be installed from this computer.",
    ),
    "LV1_UNSUPPORTED_VERSION": _Entry(
        "This LV1 version is not supported",
        "The OpenStagebox driver has not been validated with the installed LV1 version.",
        "Use a supported LV1 version, or a newer OpenStagebox Manager.",
    ),
    "LV1_RUNNING": _Entry(
        "Waves LV1 is running",
        "LV1 loads its modules when it starts, so they cannot be replaced while it runs.",
        "Save your session, close LV1, then try again.",
    ),
    "NO_PERMISSION": _Entry(
        "Windows refused access to the LV1 modules folder",
        "Your account cannot write to the SoundGrid modules folder.",
        "Use “Restart as administrator”, then try again.",
    ),
    "DRIVER_INSTALL_FAILED": _Entry(
        "The LV1 driver could not be installed",
        "Writing the driver files failed.",
        "Close any Waves application, check the free disk space, then try again.",
        "The previous state of the modules folder was put back.",
    ),
    "DRIVER_ROLLBACK_FAILED": _Entry(
        "The LV1 driver folder needs attention",
        "Writing the driver files failed, and the previous files could not be put back automatically.",
        "Do not start LV1. Install the driver again. The previous files are in the backups folder.",
        "The driver folder may be incomplete.",
    ),
    "DRIVER_NOT_INSTALLED": _Entry(
        "The OpenStagebox driver is not installed",
        "There is nothing to remove from this LV1 installation.",
        "No action is needed.",
    ),
    "OPERATION_IN_PROGRESS": _Entry(
        "Another operation is running",
        "Only one operation can run at a time, across all OpenStagebox Manager windows.",
        "Wait for the other operation to finish.",
    ),
    "USB_SUPPORT_MISSING": _Entry(
        "USB access is not available",
        "The USB component of OpenStagebox Manager could not be loaded.",
        "Copy OpenStagebox Manager again from its original download, then export a diagnostic report if it persists.",
    ),
    "CANCELLED": _Entry(
        "Operation cancelled", "You cancelled the operation before it changed anything.", "No action is needed."
    ),
    "ACKNOWLEDGEMENT_MISSING": _Entry(
        "Confirmation required",
        "The operation needs an explicit confirmation before it starts.",
        "Review the summary and tick the confirmations.",
    ),
    "INTERNAL": _Entry(
        "Unexpected software fault",
        "OpenStagebox Manager met a condition it does not handle.",
        "Export a diagnostic report and send it to the OpenStagebox project before trying again.",
        "It is not known whether something was modified.",
    ),
}


class ManagerError(Exception):
    """An actionable error. `code` is stable and appears in logs and reports."""

    def __init__(self, code: str, detail: str = "", *, what: str | None = None,
                 modified: str | None = None, next_steps: str | None = None):
        entry = CATALOG[code]
        self.code = code
        self.detail = detail
        self.title = entry.title
        self.what = what or entry.what
        self.modified = modified or entry.modified
        self.next_steps = next_steps or entry.next_steps
        super().__init__(f"{code}: {self.what}" + (f" [{detail}]" if detail else ""))

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("code", "title", "what", "modified", "next_steps", "detail")}
