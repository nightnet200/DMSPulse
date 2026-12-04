from pathlib import Path
import tomllib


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
