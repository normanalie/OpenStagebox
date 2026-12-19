#!/bin/bash
# Builds dist/OpenStagebox-Manager.app and its .zip from the staged resources (scripts/prepare_resources.py).
# The app runs on Apple silicon and Intel Macs, so the build needs a universal2 Python (the python.org installer).
#   PYTHON=/usr/local/bin/python3.12 scripts/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf build dist
export OPENSTAGEBOX_RESOURCES="${OPENSTAGEBOX_RESOURCES:-$PWD/../build/staging/manager/resources}"
universal() { [[ "$("$1" -c 'import sysconfig; print(sysconfig.get_platform())')" == *-universal2 ]]; }
if [ -x .venv-build/bin/python ] && ! universal .venv-build/bin/python; then rm -rf .venv-build; fi
if [ ! -x .venv-build/bin/python ]; then
    base="${PYTHON:-python3}"
    org=/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12    # python.org installer
    universal "$base" || { [ -x "$org" ] && base=$org; }
    universal "$base" || { echo "ERROR: no universal2 Python; install Python 3.12 from python.org or set PYTHON" >&2; exit 1; }
    "$base" -m venv .venv-build
fi
py=.venv-build/bin/python
pip() { $py -m pip --disable-pip-version-check -q "$@"; }
pip install -r scripts/requirements-build.txt
# hidapi has no universal2 wheel: join its arm64 and x86_64 wheels into one.
hid=$(sed -n 's/^hidapi==\([^;[:space:]]*\).*/\1/p' scripts/requirements-build.txt)
for arch in arm64 x86_64; do
    pip download --no-deps --only-binary=:all: --platform "macosx_11_0_$arch" -d "build/wheels/$arch" "hidapi==$hid"
done
.venv-build/bin/delocate-merge build/wheels/arm64/*.whl build/wheels/x86_64/*.whl -w build/wheels/universal2 >/dev/null
pip install --no-deps --force-reinstall build/wheels/universal2/*.whl
$py scripts/prepare_resources.py --check
$py -m pytest -q
$py -m PyInstaller --noconfirm --log-level WARN OpenStagebox.spec
rm -rf dist/OpenStagebox-Manager
(cd dist && ditto -c -k --keepParent OpenStagebox-Manager.app OpenStagebox-Manager-macos.zip)
$py scripts/verify_release.py dist/OpenStagebox-Manager.app
echo "BUILD OK"
