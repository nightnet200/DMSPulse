# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import tomllib

project_root = Path(SPECPATH).resolve()
project_config = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))
distribution_version = project_config["tool"]["dmspulse"]["distribution-version"]
installer_name = f"DMSPulse-Setup_{distribution_version}"
payload = project_root / "output" / f"DMSPulse_{distribution_version}.exe"
uninstaller_script = project_root / "build" / "installer-resources" / "Uninstall-DMSPulse.ps1"

if not payload.is_file():
    raise FileNotFoundError(f"No se encuentra el ejecutable de la aplicación: {payload}")
if not uninstaller_script.is_file():
    raise FileNotFoundError(f"No se encuentra el desinstalador: {uninstaller_script}")

analysis = Analysis(
    [str(project_root / "tools" / "installer.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[
        (str(payload), "."),
        (str(uninstaller_script), "."),
        (str(project_root / "resources" / "icons" / "dmspulse.svg"), "resources/icons"),
    ],
    hiddenimports=["PySide6.QtSvg"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtPdf"],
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
    name=installer_name,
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
