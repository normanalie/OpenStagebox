"""Command line. Uses exactly the same operations as the graphical interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import APP_NAME, __version__
from .core.errors import ManagerError
from .diagnostics import log, report
from .operations.base import Event, Job, Outcome
from .operations.driver import OPERATIONS
from .operations.models import MODELS, SD8
from .operations.services import Services
from .platform.paths import DataPaths

EXIT = {Outcome.VERIFIED: 0, Outcome.NEEDS_CHECK: 0, Outcome.CANCELLED: 3, Outcome.FAILED: 1, Outcome.PARTIAL: 4}


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="OpenStagebox-Manager", description=f"{APP_NAME} {__version__}. "
                                 "Without a command, the graphical interface opens.")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    ap.add_argument("--data-dir", help="folder for backups, logs and settings")
    sub = ap.add_subparsers(dest="command")
    sub.add_parser("status", help="stageboxes, LV1 and embedded packages").add_argument("--json", action="store_true")
    for op in OPERATIONS.values():
        p = sub.add_parser(op.id, help=op.title)
        p.add_argument("--yes", action="store_true", help="accept every confirmation listed by the checks")
        p.add_argument("--check-only", action="store_true", help="run the checks and stop: changes nothing")
        p.add_argument("--model", choices=[m.short.lower() for m in MODELS.values()], default=SD8.short.lower(),
                       help="model to work on (default: sd8). The other models are refused")
        p.add_argument("--device", help="serial of the stagebox, when several are connected")
        p.add_argument("--lv1-folder", help="folder that contains eMotion LV1.exe")
        if op.id == "restore-factory":
            p.add_argument("file", help="official Behringer update (.zip or .exe)")
    d = sub.add_parser("diagnostics", help="write a diagnostic report")
    d.add_argument("output", nargs="?", help="file to write (default: standard output)")
    t = sub.add_parser("self-test", help="check this executable: resources, USB support, interface")
    t.add_argument("--output", help="write the result to a JSON file")
    t.add_argument("--screenshots", help="folder for pictures of the interface")
    return ap


def _print_plan(plan) -> None:
    print(plan.title)
    for c in plan.checks:
        print(f"  [{ {'ok': ' ok ', 'warning': 'warn', 'blocked': 'STOP'}[c.status] }] {c.title}"
              + (f": {c.detail}" if c.detail else ""))
    for k, v in plan.summary:
        print(f"  {k}: {v}")


def _print_error(e: ManagerError) -> None:
    print(f"\n{e.title} ({e.code})\n{e.what}\n{e.modified}\n{e.next_steps}", file=sys.stderr)
    if e.detail:
        print(f"Technical detail: {e.detail}", file=sys.stderr)


def _operation(s: Services, a) -> int:
    s.model = next(m.id for m in MODELS.values() if m.short.lower() == a.model)      # for this command only
    cls = OPERATIONS[a.command]
    op = cls(s, Path(a.file)) if a.command == "restore-factory" else cls(s)
    s.selected_key = a.device
    if a.lv1_folder:
        s.locator.selected = a.lv1_folder
    plan = op.prepare()
    _print_plan(plan)
    if plan.error:
        _print_error(plan.error)
        return 1
    if a.check_only:
        print("\nChecks passed. Nothing was modified.")
        return 0
    if not a.yes:
        for ack in plan.acknowledgements:
            print(f"\n{ack.text}")
        try:
            if input("\nType YES to continue: ").strip() != "YES":
                raise ManagerError("CANCELLED")
        except EOFError:
            print("Cancelled.")
            return 3
    last = [None]

    def show(e: Event) -> None:
        if e.stage != last[0] or (e.total and e.done % 25 == 0):
            print(f"  {e.stage}" + (f" {e.done}/{e.total}" if e.total else ""), flush=True)
            last[0] = e.stage

    r = op.run(Job(show), {x.id for x in plan.acknowledgements})
    print(f"\n{r.headline} [{r.outcome.value}]")
    for c in r.components:
        print(f"  {c.name}: {c.detail}")
        if c.error:
            _print_error(c.error)
    for i, step in enumerate(r.next_steps, 1):
        print(f"  {i}. {step}")
    return EXIT[r.outcome]


def main(argv: list[str]) -> int:
    a = parser().parse_args(argv)
    if a.command is None:
        from .ui.main import run_gui
        return run_gui(a.data_dir)
    if a.command == "self-test":
        from .selftest import run
        return run(a)
    paths = DataPaths.locate(a.data_dir)
    log_file = log.start(paths.logs)
    try:
        s = Services(paths)
        if a.command == "status":
            data = report.collect(s)
            if a.json:
                print(json.dumps(data, indent=2))
                return 0
            for d in s.scan():
                print(f"Stagebox: {d.name} {d.key} ({'supported' if d.supported else d.problem})")
            if not s.scan():
                print("Stagebox: none in USB update mode")
            lv1 = data["waves_lv1"]
            print("Waves LV1: " + (f"{lv1['version']}, " + ", ".join(
                f"{n.removesuffix('.bundle')} {d['version'] or ''} {d['state']}" for n, d in lv1["drivers"].items()) if "version" in lv1 else lv1["title"]))
            for p in s.registry.firmware + s.registry.drivers:
                print(f"Embedded: {p.label}")
            return 0
        if a.command == "diagnostics":
            text = report.render(report.collect(s, log_file))
            Path(a.output).write_text(text, "utf-8") if a.output else print(text)
            return 0
        return _operation(s, a)
    except ManagerError as e:
        if e.code == "CANCELLED":
            print("Cancelled. Nothing was modified.")
            return 3
        _print_error(e)
        return 1
