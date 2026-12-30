# -*- mode: python ; coding: utf-8 -*-
"""Build a windowed ``Cyrrus.exe`` onedir bundle with PyInstaller.

Run from ``cyrrus/``:

    python -m PyInstaller packaging/windows/cyrrus_app.spec --noconfirm
"""

import os
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

WIN_DIR = Path(SPECPATH).resolve()
ROOT = WIN_DIR.parent.parent

raw_version = os.environ.get("CYRRUS_VERSION", "0.3.0").lstrip("v")
nums = [int(x) for x in re.findall(r"\d+", raw_version)[:4]]
while len(nums) < 4:
    nums.append(0)
ver_tuple = tuple(nums)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=ver_tuple,
        prodvers=ver_tuple,
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", "Cyrrus"),
                        StringStruct("FileDescription", "Cyrrus Desktop App"),
                        StringStruct("FileVersion", raw_version),
                        StringStruct("InternalName", "Cyrrus"),
                        StringStruct("OriginalFilename", "Cyrrus.exe"),
                        StringStruct("ProductName", "Cyrrus"),
                        StringStruct("ProductVersion", raw_version),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

hiddenimports = collect_submodules("cyrrus")

# Collect package data files except cyrrus/web/** which we filter explicitly below.
datas = [
    (src, dest)
    for src, dest in collect_data_files("cyrrus")
    if "cyrrus\\web" not in dest and "cyrrus/web" not in dest
]

web_root = ROOT / "cyrrus" / "web"
excluded_web_dirs = {"screens", "screens-real", "mock"}
if web_root.is_dir():
    for file_path in web_root.rglob("*"):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(web_root)
        if any(part in excluded_web_dirs for part in rel.parts):
            continue
        dest_dir = Path("cyrrus") / "web" / rel.parent
        datas.append((str(file_path), str(dest_dir)))

ico_path = WIN_DIR / "cyrrus.ico"
if ico_path.exists():
    datas.append((str(ico_path), "."))

a = Analysis(
    [str(WIN_DIR / "app_entrypoint.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Cyrrus",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ico_path) if ico_path.exists() else None,
    version=version_info,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Cyrrus",
)
