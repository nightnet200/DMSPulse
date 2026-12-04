"""Diálogo para crear, restaurar y eliminar copias de seguridad."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QItemSelectionModel, Qt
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
from dmspulse.core.email_sharing import EmailSharingError, open_email_composer


class BackupManagerDialog(QDialog):
    def __init__(self, backup_manager: BackupManager, retention_count: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Copias de seguridad — {APP_NAME}")
        self.setMinimumSize(720, 470)
        self.backup_manager = backup_manager
        self.retention_count = retention_count
        self._selected_backup: Path | None = None
        self._selected_backups: list[Path] = []

        layout = QVBoxLayout(self)
        heading = QLabel("Administrar copias de seguridad")
        heading.setStyleSheet("font-size: 15pt; font-weight: 650;")
        layout.addWidget(heading)
        self.location_label = QLabel(f"Ubicación: {self.backup_manager.backup_directory}")
        self.location_label.setWordWrap(True)
        self.location_label.setObjectName("muted")
        layout.addWidget(self.location_label)

        self.backup_list = QListWidget()
        self.backup_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.backup_list.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.backup_list, 1)

        actions = QHBoxLayout()
        self.create_button = QPushButton("Crear Copia")
        self.create_button.clicked.connect(self._create_backup)
        self.restore_button = QPushButton("Restaurar")
        self.restore_button.clicked.connect(self._restore_backup)
        self.delete_button = QPushButton("Eliminar")
        self.delete_button.clicked.connect(self._delete_backup)
        self.rename_button = QPushButton("Renombrar")
        self.rename_button.clicked.connect(self._rename_backup)
        self.export_button = QPushButton("Exportar")
        self.export_button.clicked.connect(self._export_backup)
        self.share_button = QPushButton("Compartir por Correo")
        self.share_button.clicked.connect(self._share_by_email)
        actions.addWidget(self.create_button)
        actions.addStretch(1)
        actions.addWidget(self.restore_button)
        actions.addWidget(self.rename_button)
        actions.addWidget(self.export_button)
        actions.addWidget(self.delete_button)
        layout.addLayout(actions)
        share_actions = QHBoxLayout()
        share_actions.addStretch(1)
        share_actions.addWidget(self.share_button)
        layout.addLayout(share_actions)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Cerrar")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        self._refresh()

    def _refresh(self) -> None:
        selected = set(self._selected_backups)
        current = self._selected_backup
        self.backup_list.clear()
        for path in self.backup_manager.list_backups():
            info = path.stat()
            timestamp = datetime.fromtimestamp(info.st_mtime).astimezone().strftime("%d/%m/%Y %H:%M:%S")
            size_mb = info.st_size / (1024 * 1024)
            item = QListWidgetItem(f"{path.name}\n{timestamp}  ·  {size_mb:.1f} MB")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.backup_list.addItem(item)
            if path in selected:
                item.setSelected(True)
                if path == current:
                    self.backup_list.setCurrentItem(
                        item, QItemSelectionModel.SelectionFlag.NoUpdate
                    )
        self._selection_changed()
        if self.backup_list.count() == 0:
            self.backup_list.addItem("Todavía no hay copias de seguridad.")
            self.backup_list.item(0).setFlags(Qt.ItemFlag.NoItemFlags)

    def _selection_changed(self) -> None:
        self._selected_backups = [
            Path(item.data(Qt.ItemDataRole.UserRole))
            for item in self.backup_list.selectedItems()
            if item.data(Qt.ItemDataRole.UserRole)
        ]
        self._selected_backup = (
            self._selected_backups[0] if len(self._selected_backups) == 1 else None
        )
        has_selection = bool(self._selected_backups)
        single_selection = len(self._selected_backups) == 1
        self.restore_button.setEnabled(single_selection)
        self.delete_button.setEnabled(has_selection)
        self.rename_button.setEnabled(single_selection)
        self.export_button.setEnabled(single_selection)
        self.share_button.setEnabled(has_selection)

    def _create_backup(self) -> None:
        try:
            path = self.backup_manager.create_backup(self.retention_count)
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.critical(self, "No se pudo crear la copia", str(error))
            return
        self._selected_backup = path
        self._selected_backups = [path]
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
        paths = list(self._selected_backups)
        if not paths:
            return
        filenames = "\n".join(path.name for path in paths)
        answer = QMessageBox.question(
            self,
            "Eliminar copias" if len(paths) > 1 else "Eliminar copia",
            (
                "¿Eliminar permanentemente las copias seleccionadas?"
                if len(paths) > 1
                else "¿Eliminar permanentemente la copia seleccionada?"
            )
            + f"\n\n{filenames}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        failures = []
        for path in paths:
            try:
                self.backup_manager.delete_backup(path)
            except (OSError, RuntimeError) as error:
                failures.append(f"{path.name}: {error}")
        self._selected_backups = []
        self._refresh()
        if failures:
            QMessageBox.warning(
                self,
                "No se pudieron eliminar todas las copias",
                "\n".join(failures),
            )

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

    def _share_by_email(self) -> None:
        if not self._selected_backups:
            return
        try:
            opened = open_email_composer(self._selected_backups, int(self.winId()))
        except (EmailSharingError, OSError, ValueError) as error:
            QMessageBox.warning(self, "No se pudo compartir por correo", str(error))
            return
        if opened:
            QMessageBox.information(
                self,
                "Borrador preparado",
                "El cliente de correo se abrió con las copias seleccionadas adjuntas.",
            )
