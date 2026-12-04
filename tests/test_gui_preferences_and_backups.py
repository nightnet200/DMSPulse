import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox  # noqa: E402

from dmspulse.gui.backup_manager_dialog import BackupManagerDialog  # noqa: E402
from dmspulse.gui.main_window import MainWindow  # noqa: E402
from dmspulse.core.database import Database  # noqa: E402
from dmspulse.core.backup_manager import BackupManager  # noqa: E402
from dmspulse.models import Document  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_backup_dialog_uses_requested_button_labels(tmp_path, qapp):
    db = Database(tmp_path / "live.db")
    backup_manager = BackupManager(db, tmp_path / "backups")
    try:
        dialog = BackupManagerDialog(backup_manager, retention_count=5)

        assert [
            dialog.create_button.text(),
            dialog.restore_button.text(),
            dialog.rename_button.text(),
            dialog.export_button.text(),
            dialog.delete_button.text(),
            dialog.share_button.text(),
        ] == [
            "Crear Copia",
            "Restaurar",
            "Renombrar",
            "Exportar",
            "Eliminar",
            "Compartir por Correo",
        ]
        button_box = dialog.findChild(QDialogButtonBox)
        assert button_box.button(QDialogButtonBox.StandardButton.Close).text() == "Cerrar"
        dialog.close()
    finally:
        db.close()


def test_backup_dialog_lists_creates_restores_and_deletes(tmp_path, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok
    )
    db = Database(tmp_path / "live.db")
    backup_manager = BackupManager(db, tmp_path / "backups")
    try:
        dialog = BackupManagerDialog(backup_manager, retention_count=5)
        assert dialog.backup_list.count() == 1

        monkeypatch.setattr(backup_manager, "create_backup", lambda retention: backup_manager.backup_directory / "dmspulse_created.db")
        backup_manager.backup_directory.mkdir(parents=True, exist_ok=True)
        created = backup_manager.backup_directory / "dmspulse_created.db"
        created.write_bytes(b"not opened by test")
        dialog._create_backup()
        assert dialog.backup_list.count() == 1
        assert dialog.backup_list.currentItem().data(0x0100) == str(created)

        restored = []
        monkeypatch.setattr(backup_manager, "export_backup", lambda source, destination: destination)
        monkeypatch.setattr(backup_manager, "create_backup", lambda retention: created)
        monkeypatch.setattr(backup_manager, "restore_backup", lambda path: restored.append(path))
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
        dialog._restore_backup()
        assert len(restored) == 1
        assert restored[0].name == "restore.db"

        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
        dialog._delete_backup()
        assert not created.exists()
        dialog.close()
    finally:
        db.close()


def test_backup_dialog_shares_multiple_selected_backups(tmp_path, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    db = Database(tmp_path / "live.db")
    backup_manager = BackupManager(db, tmp_path / "backups")
    backup_manager.backup_directory.mkdir(parents=True, exist_ok=True)
    first = backup_manager.backup_directory / "dmspulse_first.db"
    second = backup_manager.backup_directory / "dmspulse_second.db"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    shared = []
    monkeypatch.setattr(
        "dmspulse.gui.backup_manager_dialog.open_email_composer",
        lambda paths, parent_window_handle: shared.append(list(paths)) or True,
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    try:
        dialog = BackupManagerDialog(backup_manager, retention_count=5)
        dialog.backup_list.item(0).setSelected(True)
        dialog.backup_list.item(1).setSelected(True)

        assert len(dialog.backup_list.selectedItems()) == 2
        assert dialog.restore_button.isEnabled() is False
        assert dialog.rename_button.isEnabled() is False
        assert dialog.export_button.isEnabled() is False
        assert dialog.delete_button.isEnabled() is True
        assert dialog.share_button.isEnabled() is True

        dialog._share_by_email()

        assert len(shared) == 1
        assert set(shared[0]) == {first, second}
        dialog._delete_backup()
        assert not first.exists()
        assert not second.exists()
        dialog.close()
    finally:
        db.close()


def test_dark_theme_is_applied_live_and_icon_has_alpha(tmp_path, qapp, monkeypatch):
    monkeypatch.setenv("DMSPULSE_DATA_DIR", str(tmp_path / "data"))
    window = MainWindow()
    settings = dict(window.settings)
    settings["theme"] = "dark"
    monkeypatch.setattr(window.configuration, "save", lambda name, value: None)
    window._save_settings(settings)
    assert "#171b24" in qapp.styleSheet()
    assert window.search_panel.set_compact_mode is not None

    icon_path = Path(__file__).resolve().parents[1] / "resources" / "icons" / "dmspulse.svg"
    from PySide6.QtSvg import QSvgRenderer
    renderer = QSvgRenderer(str(icon_path))
    assert renderer.isValid()
    window.close()
