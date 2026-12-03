# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import tomllib
from PyInstaller.utils.hooks import collect_data_files

project_root = Path(SPECPATH).resolve()
project = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
distribution_version = tomllib.loads(
    (project_root / "pyproject.toml").read_text(encoding="utf-8")
)["tool"]["dmspulse"]["distribution-version"]

analysis = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[
        (str(project_root / "config"), "config"),
        (str(project_root / "resources" / "icons" / "dmspulse.svg"), "resources/icons"),
        (str(project_root / "resources" / "icons" / "dmspulse.ico"), "resources/icons"),
    ] + collect_data_files(
        "spellchecker", includes=["resources/es.json.gz", "resources/en.json.gz"]
    ),
    hiddenimports=["PySide6.QtSvg"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(analysis.pure)

executable = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name=f"DMSPulse_{distribution_version}",
    icon=str(project_root / "resources" / "icons" / "dmspulse.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
