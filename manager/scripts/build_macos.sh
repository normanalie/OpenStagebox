#!/bin/bash
# Builds dist/OpenStagebox-Manager.app and its .zip from the staged resources (scripts/prepare_resources.py).
#   PYTHON=python3.12 scripts/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf build dist
export OPENSTAGEBOX_RESOURCES="${OPENSTAGEBOX_RESOURCES:-$PWD/../build/staging/manager/resources}"
[ -x .venv-build/bin/python ] || "${PYTHON:-python3}" -m venv .venv-build
py=.venv-build/bin/python
$py -m pip install --disable-pip-version-check -q -r scripts/requirements-build.txt
$py scripts/prepare_resources.py --check
$py -m pytest -q
$py -m PyInstaller --noconfirm --log-level WARN OpenStagebox.spec
rm -rf dist/OpenStagebox-Manager
(cd dist && ditto -c -k --keepParent OpenStagebox-Manager.app OpenStagebox-Manager-macos.zip)
$py scripts/verify_release.py dist/OpenStagebox-Manager.app
echo "BUILD OK"
