"""Captura rápida de texto y sugerencia local de metadatos."""

from __future__ import annotations

from uuid import uuid4

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from dmspulse.core.classifier import Classifier
from dmspulse.core.clipboard_manager import ClipboardManager
from dmspulse.models import Document
from dmspulse.models.document import utc_now


class QuickCaptureDialog(QDialog):
    def __init__(self, categories: list[str], classifier: Classifier, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Captura rápida")
        self.setMinimumSize(580, 520)
        self._classifier = classifier
        self._suggestion = None

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_input = QLineEdit()
        self.content_input = QPlainTextEdit()
        self.content_input.setPlaceholderText("Pega o escribe aquí un prompt, respuesta o solución…")
        self.content_input.setMinimumHeight(190)
        self.type_input = QComboBox()
        self.type_input.addItems(("note", "prompt", "response", "solution", "incident"))
        self.category_input = QComboBox()
        self.category_input.setEditable(True)
        self.category_input.addItems(categories)
        self.application_input = QLineEdit()
        self.operating_system_input = QLineEdit()
        self.technologies_input = QLineEdit()
        self.tags_input = QLineEdit()
        self.keywords_input = QLineEdit()
        self.suggestion_label = QLabel("Sin analizar")
        self.suggestion_label.setWordWrap(True)
        form.addRow("Título (opcional)", self.title_input)
        form.addRow("Contenido", self.content_input)
        form.addRow("Tipo", self.type_input)
        form.addRow("Categoría", self.category_input)
        form.addRow("Aplicación", self.application_input)
        form.addRow("Sistema operativo", self.operating_system_input)
        form.addRow("Tecnologías", self.technologies_input)
        form.addRow("Etiquetas", self.tags_input)
        form.addRow("Palabras clave", self.keywords_input)
        form.addRow("Propuesta", self.suggestion_label)
        layout.addLayout(form, 1)

        actions = QVBoxLayout()
        self.paste_button = QPushButton("Pegar desde el portapapeles")
        self.paste_button.clicked.connect(self._paste)
        self.classify_button = QPushButton("Analizar y proponer")
        self.classify_button.clicked.connect(self._classify)
        actions.addWidget(self.paste_button)
        actions.addWidget(self.classify_button)
        layout.addLayout(actions)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _paste(self) -> None:
        text = ClipboardManager.read_text(QApplication.clipboard())
        if text:
            self.content_input.insertPlainText(text)
            self.content_input.setFocus()

    def _classify(self):
        text = self.content_input.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Captura rápida", "Escribe o pega contenido antes de analizarlo.")
            return None
        self._suggestion = self._classifier.classify_text(text, title=self.title_input.text())
        suggestion = self._suggestion
        if suggestion.category != "Sin clasificar":
            self.category_input.setCurrentText(suggestion.category)
        self.application_input.setText(self.application_input.text() or suggestion.application)
        self.operating_system_input.setText(
            self.operating_system_input.text() or suggestion.operating_system
        )
        self.technologies_input.setText(
            self.technologies_input.text() or ", ".join(suggestion.technologies)
        )
        self.tags_input.setText(self.tags_input.text() or ", ".join(suggestion.tags))
        self.keywords_input.setText(self.keywords_input.text() or ", ".join(suggestion.keywords))
        if self.type_input.currentText() == "note":
            self.type_input.setCurrentText(suggestion.content_type)
        self.suggestion_label.setText(
            f"{suggestion.category} · {suggestion.content_type} · "
            f"confianza {suggestion.confidence:.0%}"
            if suggestion.category != "Sin clasificar"
            else "Sin clasificar: no hay suficiente evidencia para proponer una categoría."
        )
        return suggestion

    @staticmethod
    def _split_values(value: str) -> list[str]:
        return list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))

    def _save(self) -> None:
        content = self.content_input.toPlainText().strip()
        if not content:
            QMessageBox.warning(self, "Captura vacía", "Añade un prompt, respuesta o solución para guardar.")
            return
        suggestion = self._suggestion or self._classify()
        if suggestion is None:
            return
        content_type = self.type_input.currentText()
        field_by_type = {
            "prompt": "prompt",
            "response": "response",
            "incident": "problem",
            "solution": "solution",
            "note": "solution",
        }
        content_field = field_by_type.get(content_type, "solution")
        now = utc_now()
        values = {
            "id": str(uuid4()),
            "title": self.title_input.text(),
            "content_type": content_type,
            "category": self.category_input.currentText() or suggestion.category,
            "application": self.application_input.text(),
            "operating_system": self.operating_system_input.text(),
            "technologies": self._split_values(self.technologies_input.text()),
            "tags": self._split_values(self.tags_input.text()) or list(suggestion.tags),
            "keywords": self._split_values(self.keywords_input.text()) or list(suggestion.keywords),
            "created_at": now,
            "updated_at": now,
            content_field: content,
        }
        try:
            self._result = Document(**values)
        except (TypeError, ValueError) as error:
            QMessageBox.warning(self, "No se pudo guardar", str(error))
            return
        self.accept()

    @property
    def result_document(self) -> Document | None:
        return getattr(self, "_result", None)
