# OpenStagebox Manager

Desktop application that installs, updates and removes the OpenStagebox components: the SD8 and S16 firmware (over USB) and
the "SD8 Control" and "S16 Control" modules of Waves eMotion LV1 (Windows). One executable, offline, no Python or FPGA tool needed by
the user.

| Read | For |
|---|---|
| [User guide](docs/user-guide.md) | sound technicians |
| [Validation status](../docs/developer/validation-status.md) | what is implemented, tested, and **not yet validated** |
| [Hardware checklist](../docs/developer/hardware-checklist.md) | tests to run on a real SD8 before a public release |
| [Third-party notices](THIRD_PARTY_NOTICES.md) | licences |

## Resources

`resources/` holds only tracked text and icons: device definitions, manifests, artwork. The compiled firmware and LV1
module are never stored in this repository. `scripts/prepare_resources.py` takes the files it is allowed to take,
checks them against the SHA-256 of the manifests and assembles everything in `build/staging/manager/resources` at the
root of the repository. A missing, unknown or different file stops the build.

## Build on Windows

Needs Windows 10 or 11 x64 and 64-bit Python 3.11 or newer, on the build machine only. The first run downloads the
pinned packages of `scripts/requirements-build.txt` into `.venv-build`.

```powershell
.\scripts\build.ps1 -Release
.\scripts\build.ps1 -Release -Python C:\path\python.exe -SignThumbprint <thumbprint>
```

Result in `dist\`: `OpenStagebox-Manager.exe`, `SHA256SUMS`, `release-manifest.json`.

Stage the resources first (`make manager` at the root does it). The build stops with a non-zero code if an embedded artifact is missing, stale or incompatible, if a test fails, or
if the finished executable does not pass its own self-test when copied alone to an empty folder with a minimal
environment. `-SignThumbprint` uses a certificate of the Windows certificate store and needs `signtool.exe`. No key is
ever read from the repository.

Offline build machine: set `PIP_NO_INDEX=1` and `PIP_FIND_LINKS=<folder of wheels>`. Outside a git checkout, set
`OPENSTAGEBOX_COMMIT` so that the release manifest names its source.

## Build on macOS

Needs the universal2 Python 3.12 from python.org (Homebrew's Python only builds for the Mac it runs on). The script
takes it from `/Library/Frameworks/Python.framework` when `PYTHON` is not universal2, and stops if there is none.

```bash
scripts/build_macos.sh                                    # or PYTHON=/path/to/python3.12 scripts/build_macos.sh
```

Result: `dist/OpenStagebox-Manager-macos.zip` (the `.app`), one application for Apple silicon and Intel Macs, macOS 14
or newer (PySide6 6.12 sets this minimum). hidapi has no universal2 wheel: the script joins its arm64 and x86_64 wheels
with `delocate-merge`. `scripts/verify_release.py` refuses any file of the app that lacks one of the two
architectures, and also runs the self-test as Intel code under Rosetta when the build Mac has it. The app is neither
signed with a Developer ID nor notarized.

## Develop

```bash
python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements-build.txt
PYTHONPATH=src .venv/bin/python -m openstagebox            # interface
PYTHONPATH=src .venv/bin/python -m openstagebox status     # command line
.venv/bin/python -m pytest -q                              # placeholders instead of the compiled artifacts
OPENSTAGEBOX_RESOURCES=../build/staging/manager/resources .venv/bin/python -m pytest -q   # the staged release files
OPENSTAGEBOX_SHOTS=/tmp/shots .venv/bin/python -m pytest -q tests/test_interface.py   # pictures of every page
```

| Folder of `src/openstagebox` | Role |
|---|---|
| `devices/` | device definitions, identification; one JSON per model in `resources/devices` |
| `flashing/` | `FlashBackend` interface, SD8 and S16 USB protocol, table of the models each USB identifier accepts, reader of the official update |
| `packages/` | registry: manifests, SHA-256, compatibility |
| `integrations/waves_lv1/` | LV1 detection, driver installation with rollback |
| `operations/` | the five operations, and the texts of each model (`models.py`): `prepare()` changes nothing, `run()` executes |
| `backups/`, `core/`, `platform/`, `diagnostics/` | backups, errors, state, paths, logs, report |
| `ui/`, `cli.py` | two front ends over the same operations |

Simulated hardware exists only in `tests/simulated.py`. The application has no simulation mode.

## Update an embedded component

Nothing is compiled here. Artifacts are staged and pinned by SHA-256.

1. Firmware: once the new `.bit` is validated on hardware, write its manifest
   (`resources/manifests/firmware-<model>-*.json`) with its hash, add the name to `ALLOWED` in
   `scripts/prepare_resources.py`, then `python3 scripts/prepare_resources.py --firmware top.bit`,
   with `--firmware` once per model.
2. Driver: `make driver TARGET=waves-lv1` at the root, then `python3 scripts/prepare_resources.py --accept-driver`,
   then set `version`, `build` and `validation` in its manifest.
3. `python3 scripts/prepare_resources.py --check`.

Write in `validation` only what was really tried, with that exact build.

## Add a stagebox model

1. Set `enabled` and fill in `resources/devices/<model>.json` with **observed** identifiers.
2. If its update protocol is the one of the SD8 and S16, add its USB identifier to `TARGETS` in
   `flashing/backends/sdx_hid.py`: this table keeps the images of different models apart. Otherwise add a backend in `flashing/backends/` and name it in the definition.
3. Add its texts in `operations/models.py`, its `factory-*.json`, its firmware manifest, then run the hardware checklist on that model.
