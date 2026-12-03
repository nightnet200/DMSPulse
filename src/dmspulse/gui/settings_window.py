"""Preferencias de interfaz, búsqueda y copias de seguridad."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from dmspulse import APP_NAME


class SettingsDialog(QDialog):
    def __init__(self, settings: dict, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Configuración de {APP_NAME}")
        self.setMinimumWidth(520)
        self._settings = dict(settings)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.theme_input = QComboBox()
        self.theme_input.addItems(("system", "light", "dark"))
        self.theme_input.setCurrentText(str(settings.get("theme", "system")))
        self.results_page_size_input = self._spinbox(1, 1000, int(settings.get("results_page_size", 50)))
        self.search_debounce_input = self._spinbox(0, 5000, int(settings.get("search_debounce_ms", 180)))
        self.backup_interval_input = self._spinbox(0, 365, int(settings.get("backup_interval_days", 7)))
        self.backup_retention_input = self._spinbox(1, 100, int(settings.get("backup_retention_count", 10)))
        self.compact_input = QCheckBox("Mostrar resultados compactos")
        self.compact_input.setChecked(bool(settings.get("compact_mode", False)))

        self.data_directory_input = QLineEdit(str(settings.get("data_directory") or ""))
        browse_button = QWidget()
        browse_layout = QHBoxLayout(browse_button)
        browse_layout.setContentsMargins(0, 0, 0, 0)
        browse_layout.addWidget(self.data_directory_input, 1)
        browse = QPushButton("Elegir…")
        browse.clicked.connect(self._browse_data_directory)
        browse_layout.addWidget(browse)

        form.addRow("Tema", self.theme_input)
        form.addRow("Resultados por página", self.results_page_size_input)
        form.addRow("Retardo del buscador (ms)", self.search_debounce_input)
        form.addRow("Copia automática cada (días; 0 desactiva)", self.backup_interval_input)
        form.addRow("Copias conservadas", self.backup_retention_input)
        form.addRow("Interfaz", self.compact_input)
        form.addRow("Directorio de datos", browse_button)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _spinbox(minimum: int, maximum: int, value: int) -> QSpinBox:
        spinbox = QSpinBox()
        spinbox.setRange(minimum, maximum)
        spinbox.setValue(value)
        return spinbox

    def _browse_data_directory(self) -> None:
        current = self.data_directory_input.text() or str(Path.home())
        directory = QFileDialog.getExistingDirectory(self, "Directorio de datos", current)
        if directory:
            self.data_directory_input.setText(directory)

    @property
    def settings(self) -> dict:
        updated = dict(self._settings)
        updated.update(
            {
                "theme": self.theme_input.currentText(),
                "results_page_size": self.results_page_size_input.value(),
                "search_debounce_ms": self.search_debounce_input.value(),
                "backup_interval_days": self.backup_interval_input.value(),
                "backup_retention_count": self.backup_retention_input.value(),
                "compact_mode": self.compact_input.isChecked(),
                "data_directory": self.data_directory_input.text().strip() or None,
            }
        )
        return updated
