import os
from pathlib import Path
import subprocess
import tomllib

import pytest


def test_distribution_names_and_installer_contract():
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    distribution_version = tomllib.loads(
        (root / "pyproject.toml").read_text(encoding="utf-8")
    )["tool"]["dmspulse"]["distribution-version"]
    version = project["version"]
    build_script = (root / "build.ps1").read_text(encoding="utf-8")
    installer = (root / "tools" / "installer.py").read_text(encoding="utf-8")
    uninstaller = (root / "tools" / "Uninstall-DMSPulse.ps1").read_text(encoding="utf-8")

    assert version == "2.0.0"
    app_spec = (root / "DMSPulse.spec").read_text(encoding="utf-8")
    installer_spec = (root / "DMSPulseInstaller.spec").read_text(encoding="utf-8")
    assert distribution_version == "v2.0"
    assert 'name=f"DMSPulse_{distribution_version}"' in app_spec
    assert 'installer_name = f"DMSPulse-Setup_{distribution_version}"' in installer_spec
    assert "outputDirectory" in build_script
    assert "New-Item -ItemType Directory -Force -Path $outputDirectory" in build_script
    assert "DMSPULSE_CREATE_DESKTOP" in installer
    assert "Sí: elimina los datos de usuario." in uninstaller
    assert "No: conserva los datos de usuario." in uninstaller
    assert "KeepConfiguration" in uninstaller
    assert "APPDATA 'DMSPulse\\config'" in uninstaller
    assert "DMSPulse.lnk" in uninstaller
    assert "User Pinned\\TaskBar" in uninstaller


@pytest.mark.skipif(os.name != "nt", reason="Requiere PowerShell de Windows")
@pytest.mark.parametrize("keep_other_files", [False, True])
def test_uninstall_cleanup_preserves_other_files(tmp_path, keep_other_files):
    root = Path(__file__).resolve().parents[1]
    installation = tmp_path / "instalación con espacios y 'comillas'"
    installation.mkdir()
    (installation / "DMSPulse.exe").write_bytes(b"app")
    (installation / "Uninstall-DMSPulse.ps1").write_text("script", encoding="utf-8")
    if keep_other_files:
        (installation / "datos.db").write_bytes(b"datos que deben conservarse")
        (installation / "config").mkdir()
        (installation / "config" / "settings.json").write_text("{}", encoding="utf-8")

    script = r"""
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:UNINSTALL_SOURCE, [ref]$tokens, [ref]$errors)
if ($errors) { throw $errors[0] }
$function = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
        $node.Name -eq 'Get-InstallationCleanupScript'
}, $true)
if (-not $function) { throw 'No se encontró la limpieza de instalación.' }
Invoke-Expression $function.Extent.Text
$cleanup = Get-InstallationCleanupScript $env:INSTALL_TEST_DIRECTORY 0
& ([scriptblock]::Create($cleanup))
"""
    environment = os.environ.copy()
    environment["UNINSTALL_SOURCE"] = str(root / "tools" / "Uninstall-DMSPulse.ps1")
    environment["INSTALL_TEST_DIRECTORY"] = str(installation)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    if keep_other_files:
        assert (installation / "datos.db").read_bytes() == b"datos que deben conservarse"
        assert (installation / "config" / "settings.json").is_file()
        assert not (installation / "DMSPulse.exe").exists()
        assert not (installation / "Uninstall-DMSPulse.ps1").exists()
    else:
        assert not installation.exists()
