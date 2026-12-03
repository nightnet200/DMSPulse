import importlib.util
from pathlib import Path
import sys

import pytest

pytest.importorskip("PySide6")

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import installer  # noqa: E402

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_installer_copies_payload_and_registers_selected_shortcut(
    tmp_path, qt_app, monkeypatch
):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    payload = bundle / installer.PAYLOAD_EXE
    payload.write_bytes(b"executable fixture")
    uninstaller = bundle / installer.UNINSTALLER_SCRIPT
    uninstaller.write_text("# fixture", encoding="utf-8")
    destination = tmp_path / "Programs" / "DMSPulse"
    calls = {}

    monkeypatch.setattr(installer, "bundle_directory", lambda: bundle)
    monkeypatch.setattr(
        installer,
        "create_shortcuts",
        lambda path, desktop: calls.update(shortcut_path=path, desktop=desktop),
    )
    monkeypatch.setattr(
        installer,
        "register_uninstaller",
        lambda path: calls.update(registered_path=path),
    )
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *args, **kwargs: QMessageBox.StandardButton.Ok,
    )

    window = installer.InstallerWindow()
    window.install_path.setText(str(destination))
    window.desktop_shortcut.setChecked(True)
    window.launch_after_install.setChecked(False)
    window._install()

    assert (destination / "DMSPulse.exe").read_bytes() == b"executable fixture"
    assert (destination / installer.UNINSTALLER_SCRIPT).read_text(encoding="utf-8") == "# fixture"
    assert calls == {
        "shortcut_path": destination,
        "desktop": True,
        "registered_path": destination,
    }
    window.close()
