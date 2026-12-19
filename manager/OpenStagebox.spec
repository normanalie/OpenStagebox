# PyInstaller recipe. Windows: one portable .exe. macOS: one .app.
import os
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH)
RESOURCES = Path(os.environ.get("OPENSTAGEBOX_RESOURCES") or ROOT.parent / "build/staging/manager/resources").resolve()
if not (RESOURCES / "resource-index.json").is_file():
    raise SystemExit(f"{RESOURCES} is not staged: run scripts/prepare_resources.py first")
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/openstagebox/__init__.py").read_text())[1]
WINDOWS = sys.platform == "win32"
# macOS: one app for Apple silicon and Intel; the oldest macOS is the one PySide6 6.12 needs.
MACOS_MINIMUM = "14.0"

a = Analysis(
    [str(ROOT / "src/openstagebox/__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(RESOURCES), "resources"), (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
           (str(ROOT / "licenses"), "licenses"), (str(ROOT / "docs/user-guide.md"), "docs")],
    hiddenimports=["hid"],
    excludes=["tkinter", "unittest", "pydoc", "PIL", "pytest", "setuptools", "PySide6.QtNetwork", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvg", "PySide6.QtTest",
              "PySide6.QtDBus"],
)
# Qt parts the hooks add and a widgets-only program never loads.
DROP = re.compile(r"(Qt6?(Network|Qml|QmlModels|QmlMeta|QmlWorkerScript|Quick|OpenGL|Pdf|Svg|VirtualKeyboard)\b"
                  r"|opengl32sw|/translations/|/(tls|networkinformation|generic|platforminputcontexts|iconengines)/"
                  r"|imageformats/(?!.*(qico|qjpeg)))", re.I)
keep = lambda toc: [t for t in toc if not DROP.search(t[0].replace("\\", "/"))]
a.binaries, a.datas = keep(a.binaries), keep(a.datas)
pyz = PYZ(a.pure)

if WINDOWS:
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                     VarStruct, VSVersionInfo)
    n = tuple(int(x) for x in VERSION.split(".")) + (0,)
    info = VSVersionInfo(ffi=FixedFileInfo(filevers=n, prodvers=n), kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "OpenStagebox project"), StringStruct("FileDescription", "OpenStagebox Manager"),
            StringStruct("FileVersion", VERSION), StringStruct("ProductName", "OpenStagebox Manager"),
            StringStruct("ProductVersion", VERSION), StringStruct("OriginalFilename", "OpenStagebox-Manager.exe")])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="OpenStagebox-Manager", console=False, upx=False,
              icon=str(ROOT / "resources/assets/icon.ico"), version=info, uac_admin=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="OpenStagebox-Manager", console=False, upx=False,
              target_arch="universal2", icon=str(ROOT / "resources/assets/icon.icns"))
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="OpenStagebox-Manager")
    app = BUNDLE(coll, name="OpenStagebox-Manager.app", icon=str(ROOT / "resources/assets/icon.icns"),
                 bundle_identifier="org.openstagebox.manager", version=VERSION,
                 info_plist={"NSHighResolutionCapable": True, "CFBundleDisplayName": "OpenStagebox Manager",
                             "LSMinimumSystemVersion": MACOS_MINIMUM})
