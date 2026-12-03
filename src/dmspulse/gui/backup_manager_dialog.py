"""Diálogo para crear, restaurar y eliminar copias de seguridad."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QInputDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from dmspulse import APP_NAME
from dmspulse.core.backup_manager import BackupManager


class BackupManagerDialog(QDialog):
    def __init__(self, backup_manager: BackupManager, retention_count: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Copias de seguridad — {APP_NAME}")
        self.setMinimumSize(720, 470)
        self.backup_manager = backup_manager
        self.retention_count = retention_count
        self._selected_backup: Path | None = None

        layout = QVBoxLayout(self)
        heading = QLabel("Administrar copias de seguridad")
        heading.setStyleSheet("font-size: 15pt; font-weight: 650;")
        layout.addWidget(heading)
        self.location_label = QLabel(f"Ubicación: {self.backup_manager.backup_directory}")
        self.location_label.setWordWrap(True)
        self.location_label.setObjectName("muted")
        layout.addWidget(self.location_label)

        self.backup_list = QListWidget()
        self.backup_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.backup_list.currentItemChanged.connect(self._selection_changed)
        layout.addWidget(self.backup_list, 1)

        actions = QHBoxLayout()
        self.create_button = QPushButton("Crear copia ahora")
        self.create_button.clicked.connect(self._create_backup)
        self.restore_button = QPushButton("Restaurar seleccionada…")
        self.restore_button.clicked.connect(self._restore_backup)
        self.delete_button = QPushButton("Eliminar seleccionada")
        self.delete_button.clicked.connect(self._delete_backup)
        self.rename_button = QPushButton("Renombrar…")
        self.rename_button.clicked.connect(self._rename_backup)
        self.export_button = QPushButton("Exportar…")
        self.export_button.clicked.connect(self._export_backup)
        actions.addWidget(self.create_button)
        actions.addStretch(1)
        actions.addWidget(self.restore_button)
        actions.addWidget(self.rename_button)
        actions.addWidget(self.export_button)
        actions.addWidget(self.delete_button)
        layout.addLayout(actions)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        self._refresh()

    def _refresh(self) -> None:
        selected = self._selected_backup
        self.backup_list.clear()
        for path in self.backup_manager.list_backups():
            info = path.stat()
            timestamp = datetime.fromtimestamp(info.st_mtime).astimezone().strftime("%d/%m/%Y %H:%M:%S")
            size_mb = info.st_size / (1024 * 1024)
            item = QListWidgetItem(f"{path.name}\n{timestamp}  ·  {size_mb:.1f} MB")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.backup_list.addItem(item)
            if selected and path == selected:
                self.backup_list.setCurrentItem(item)
        self._selection_changed(self.backup_list.currentItem())
        if self.backup_list.count() == 0:
            self.backup_list.addItem("Todavía no hay copias de seguridad.")
            self.backup_list.item(0).setFlags(Qt.ItemFlag.NoItemFlags)

    def _selection_changed(self, current, _previous=None) -> None:
        value = current.data(Qt.ItemDataRole.UserRole) if current else None
        self._selected_backup = Path(value) if value else None
        selected = self._selected_backup is not None
        self.restore_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)
        self.rename_button.setEnabled(selected)
        self.export_button.setEnabled(selected)

    def _create_backup(self) -> None:
        try:
            path = self.backup_manager.create_backup(self.retention_count)
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.critical(self, "No se pudo crear la copia", str(error))
            return
        self._selected_backup = path
        self._refresh()
        QMessageBox.information(self, "Copia creada", f"La copia se creó correctamente:\n{path}")

    def _restore_backup(self) -> None:
        path = self._selected_backup
        if path is None:
            return
        answer = QMessageBox.warning(
            self,
            "Restaurar copia",
            "La restauración reemplazará la base actual. Se creará primero una copia automática "
            "del estado actual. ¿Quieres continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            with TemporaryDirectory(prefix="dmspulse_restore_") as directory:
                protected = self.backup_manager.export_backup(path, Path(directory) / "restore.db")
                self.backup_manager.create_backup(self.retention_count)
                self.backup_manager.restore_backup(protected)
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.critical(self, "No se pudo restaurar", str(error))
            return
        QMessageBox.information(self, "Restauración completada", "La copia se restauró correctamente.")
        self.accept()

    def _delete_backup(self) -> None:
        path = self._selected_backup
        if path is None:
            return
        answer = QMessageBox.question(
            self,
            "Eliminar copia",
            f"¿Eliminar permanentemente la copia seleccionada?\n\n{path.name}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.backup_manager.delete_backup(path)
        except (OSError, RuntimeError) as error:
            QMessageBox.critical(self, "No se pudo eliminar la copia", str(error))
            return
        self._selected_backup = None
        self._refresh()

    def _rename_backup(self) -> None:
        if self._selected_backup is None:
            return
        label, accepted = QInputDialog.getText(self, "Renombrar copia", "Nombre:", text=self._selected_backup.stem.removeprefix("dmspulse_"))
        if not accepted:
            return
        try:
            self._selected_backup = self.backup_manager.rename_backup(self._selected_backup, label)
            self._refresh()
        except (OSError, RuntimeError) as error:
            QMessageBox.warning(self, "No se pudo renombrar", str(error))

    def _export_backup(self) -> None:
        if self._selected_backup is None:
            return
        destination, _ = QFileDialog.getSaveFileName(self, "Exportar copia", self._selected_backup.name, "SQLite (*.db)")
        if not destination:
            return
        try:
            target = self.backup_manager.export_backup(self._selected_backup, destination)
            QMessageBox.information(self, "Copia exportada", str(target))
        except (OSError, RuntimeError) as error:
            QMessageBox.warning(self, "No se pudo exportar", str(error))
