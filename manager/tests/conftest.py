import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from openstagebox.core.fsutil import sha256_bytes, sha256_file, tree_hashes, write_json  # noqa: E402
from openstagebox.flashing.backends import sdx_hid, sdx_protocol  # noqa: E402
from openstagebox.integrations.waves_lv1 import detect  # noqa: E402
from openstagebox.operations.services import Services  # noqa: E402
from openstagebox.packages.registry import INDEX, Registry  # noqa: E402
from openstagebox.platform import system  # noqa: E402
from openstagebox.platform.paths import DataPaths  # noqa: E402
from simulated import SimulatedStagebox, SimulatedUsb, factory_updater  # noqa: E402

LV1_VERSION = "16.5.267.371"
HEADER = b"\xff" * 16 + bytes.fromhex("aa9930a10007200031") + b"\0" * 3 + bytes.fromhex("31c202230093")


def fake_artifacts(res: Path) -> None:
    """Placeholder firmware and driver, pinned in a copy of the manifests. The real ones are not in the repository."""
    for f in sorted((res / "manifests").glob("firmware-*.json")):
        d = json.loads(f.read_text("utf-8"))
        payload = (HEADER + d["device"].encode() + bytes(range(256)) * 2400)[:d["size"] - 71]     # one content per model
        bit = res / d["path"]
        bit.parent.mkdir(parents=True)
        fields = b"".join(k + len(v).to_bytes(2, "big") + v for k, v in
                          ((b"a", b"top.ncd\0"), (b"b", b"3s1400aft256\0"), (b"c", b"2000/01/01\0"), (b"d", b"00:00:00\0")))
        start = bytes.fromhex("00090ff00ff00ff00ff0000001")
        bit.write_bytes(start + fields + b"e" + len(payload).to_bytes(4, "big") + payload)
        d.update(size=bit.stat().st_size, sha256=sha256_file(bit))
        write_json(f, d)
    for f in (res / "manifests").glob("driver-*.json"):
        d = json.loads(f.read_text("utf-8"))
        bundle = res / d["path"]
        for name in d["files"]:
            (bundle / name).parent.mkdir(parents=True, exist_ok=True)
            content = {".wfi": f'<version value="{d["compatible_firmware"][0]}"/>', "VDID/1000": d["vendor_device"], "IOM_VERSION/1000": d["version"]}
            text = next((v for k, v in content.items() if name.endswith(k)), f"placeholder for {name}")
            (bundle / name).write_bytes(text.encode())
        d["files"] = tree_hashes(bundle)
        write_json(f, d)
    write_json(res / INDEX, {"files": tree_hashes(res)})


@pytest.fixture(scope="session")
def resources(tmp_path_factory):
    """Staged release resources when OPENSTAGEBOX_RESOURCES names them, placeholders otherwise."""
    if staged := os.environ.get("OPENSTAGEBOX_RESOURCES"):
        return Path(staged)
    res = tmp_path_factory.mktemp("res") / "resources"
    shutil.copytree(ROOT / "resources", res, ignore=shutil.ignore_patterns(".DS_Store"))
    fake_artifacts(res)
    return res


@pytest.fixture
def resource_copy(tmp_path, resources):
    """A copy that a test may damage."""
    return Path(shutil.copytree(resources, tmp_path / "resources"))


@pytest.fixture
def unit():
    return SimulatedStagebox()


@pytest.fixture
def usb(unit):
    return SimulatedUsb(unit)


@pytest.fixture
def lv1(tmp_path, monkeypatch):
    """A fake LV1 installation: folders and version, no Waves content."""
    program_data, folder = tmp_path / "ProgramData", tmp_path / "LV1"
    modules = program_data / detect.MODULES
    (modules / "DiGiGrid IOX Control.bundle/Contents").mkdir(parents=True)
    (modules / "DiGiGrid IOX Control.bundle/Contents/x.dll").write_bytes(b"other vendor")
    folder.mkdir()
    (folder / detect.EXE).write_bytes(b"MZ")
    monkeypatch.setenv("ProgramData", str(program_data))
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(detect, "_registry_folder", lambda: folder)

    class Host:
        version, arch, processes = LV1_VERSION, "x64", []
    host = Host()
    host.folder, host.modules = folder, modules
    host.bundle, host.s16 = modules / "SD8 Control.bundle", modules / "S16 Control.bundle"
    monkeypatch.setattr(system, "file_version", lambda p: host.version)
    monkeypatch.setattr(system, "pe_architecture", lambda p: host.arch)
    monkeypatch.setattr(system, "running_processes", lambda: ["explorer.exe", *host.processes])
    return host


@pytest.fixture
def make_services(tmp_path, resources, usb, lv1):
    def make(root=resources, api=usb, platform="win32"):
        registry = Registry(root)
        for d in registry.drivers:       # the simulated LV1 counts as tried, whatever the embedded driver has passed
            d.data["validated_lv1_versions"] = [LV1_VERSION]
        return Services(DataPaths(tmp_path / "data").create(), registry,
                        [sdx_hid.SdxHidBackend(api, sleep=lambda s: None)],
                        detect.Lv1Locator(platform=platform), tmp_path / "lock")
    return make


@pytest.fixture
def services(make_services):
    return make_services()


def _factory(tmp_path, services, device):
    f = services.registry.factory[device]
    fpga = (HEADER + device.encode() + bytes(range(256)) * 2000)[:f["payloads"]["fpga"]["size"]]
    controller = bytes(i * 7 & 0xFF for i in range(f["payloads"]["controller"]["size"]))
    f["releases"][0]["sha256"] = {"fpga": sha256_bytes(fpga), "controller": sha256_bytes(controller)}
    path = tmp_path / f"update-{device}.exe"
    path.write_bytes(factory_updater(fpga, controller))
    return path, fpga, controller


@pytest.fixture
def factory_file(tmp_path, services):
    """Fake official SD8 updater, and the services told to accept its (fake) hashes."""
    return _factory(tmp_path, services, "behringer-sd8")


@pytest.fixture
def s16_factory_file(tmp_path, services):
    return _factory(tmp_path, services, "behringer-s16")


@pytest.fixture
def s16_unit():
    return SimulatedStagebox("S16", 0x00D2, "SIMS160000000001")


@pytest.fixture
def tmp_path():
    """Plain temporary folder. The built-in fixture creates links that Windows refuses to follow in SSH sessions."""
    with tempfile.TemporaryDirectory(prefix="osb-test-", ignore_cleanup_errors=True) as folder:
        yield Path(folder).resolve()
