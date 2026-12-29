import json
from pathlib import Path

from openstagebox import cli
from openstagebox.core.state import State
from openstagebox.diagnostics import log, report
from openstagebox.platform.paths import DataPaths


def test_report_contains_the_facts_and_no_home_folder(services, monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    path = log.start(services.paths.logs)
    data = report.collect(services, path)
    assert data["embedded_resources"] == "all hashes match"
    assert data["stageboxes"][0]["revision"] == "A" and data["waves_lv1"]["driver"] == "absent"
    text = report.render(data)
    assert str(tmp_path) not in text and services.registry.firmware_of("behringer-sd8").sha256[:16] in text


def test_damaged_state_file_does_not_block(tmp_path):
    (tmp_path / "state").mkdir()
    (tmp_path / "state/devices.json").write_text("{oops")
    s = State(tmp_path / "state")
    assert s.device("x") is None
    s.set_device("x", status="written")
    assert s.device("x")["status"] == "written"


def test_cli(monkeypatch, services, capsys, unit, tmp_path):
    monkeypatch.setattr(cli, "Services", lambda paths: services)
    base = ["--data-dir", str(tmp_path / "data")]
    assert cli.main([*base, "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["stageboxes"][0]["name"] == "Behringer SD8"
    assert cli.main([*base, "install-firmware", "--check-only"]) == 0 and not unit.reports
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert cli.main([*base, "install-firmware"]) == 3 and not unit.reports
    assert cli.main([*base, "complete-installation", "--yes"]) == 0 and unit.restarted
    assert cli.main([*base, "restore-factory", str(tmp_path / "none.zip"), "--yes"]) == 1
    assert cli.main([*base, "uninstall-driver", "--yes"]) == 0


def test_portable_data_folder(tmp_path, monkeypatch):
    monkeypatch.setattr("openstagebox.platform.paths.executable_dir", lambda: tmp_path)
    monkeypatch.delenv("OPENSTAGEBOX_DATA", raising=False)
    (tmp_path / "OpenStagebox-Data").mkdir()
    p = DataPaths.locate()
    assert p.portable and (p.root / "backups/drivers").is_dir()
