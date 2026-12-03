"""Captura rápida de texto y sugerencia local de metadatos."""

from __future__ import annotations

from uuid import uuid4

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from dmspulse import APP_NAME
from dmspulse.core.classifier import Classifier
from dmspulse.core.clipboard_manager import ClipboardManager
from dmspulse.gui.spell_check_text_edit import SpellCheckTextEdit
from dmspulse.models import Document
from dmspulse.models.document import utc_now


class QuickCaptureDialog(QDialog):
    def __init__(self, categories: list[str], classifier: Classifier, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Captura rápida — {APP_NAME}")
        self.setMinimumSize(580, 520)
        self._classifier = classifier
        self._suggestion = None
        self._suggested_tags = ""
        self._suggested_keywords = ""

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_input = QLineEdit()
        self.problem_input = SpellCheckTextEdit()
        self.problem_input.setPlaceholderText("Describe el problema que se resolvió…")
        self.problem_input.setMinimumHeight(75)
        self.content_input = SpellCheckTextEdit()
        self.content_input.setPlaceholderText("Pega o escribe aquí un prompt, respuesta o solución…")
        self.content_input.setMinimumHeight(190)
        self._suggestion_timer = QTimer(self)
        self._suggestion_timer.setSingleShot(True)
        self._suggestion_timer.setInterval(650)
        self._suggestion_timer.timeout.connect(self._classify)
        self.title_input.textChanged.connect(self._schedule_classification)
        self.problem_input.textChanged.connect(self._schedule_classification)
        self.content_input.textChanged.connect(self._schedule_classification)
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
        self.problem_label = QLabel("Problema")
        self.content_label = QLabel("Contenido")
        form.addRow(self.problem_label, self.problem_input)
        form.addRow(self.content_label, self.content_input)
        form.addRow("Tipo", self.type_input)
        form.addRow("Categoría", self.category_input)
        form.addRow("Aplicación", self.application_input)
        form.addRow("Sistema operativo", self.operating_system_input)
        form.addRow("Tecnologías", self.technologies_input)
        form.addRow("Etiquetas", self.tags_input)
        form.addRow("Palabras clave", self.keywords_input)
        form.addRow("Propuesta", self.suggestion_label)
        self.type_input.currentTextChanged.connect(
            lambda content_type: self._update_content_fields(form, content_type)
        )
        self._update_content_fields(form, self.type_input.currentText())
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

    def _schedule_classification(self, *_args) -> None:
        if self.content_input.toPlainText().strip():
            self._suggestion_timer.start()
        else:
            self._suggestion_timer.stop()

    def _update_content_fields(self, form: QFormLayout, content_type: str) -> None:
        is_prompt = content_type == "prompt"
        is_solution = content_type == "solution"
        form.setRowVisible(self.problem_input, not is_prompt)
        if is_prompt:
            self.content_label.setText("Contenido")
            self.content_input.setPlaceholderText("Escribe aquí el contenido del prompt…")
        elif is_solution:
            self.content_label.setText("Respuesta")
            self.content_input.setPlaceholderText("Escribe la respuesta o solución…")
        elif content_type == "response":
            self.content_label.setText("Respuesta")
            self.content_input.setPlaceholderText("Escribe aquí la respuesta…")
        else:
            self.content_label.setText("Contenido")
            self.content_input.setPlaceholderText("Pega o escribe aquí el contenido…")

    def _classify(self):
        text = self.content_input.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Captura rápida", "Escribe o pega contenido antes de analizarlo.")
            return None
        problem = self.problem_input.toPlainText() if self.type_input.currentText() == "solution" else ""
        classification_text = f"{problem}\n{text}"
        self._suggestion = self._classifier.classify_text(
            classification_text, title=self.title_input.text()
        )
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
        suggested_tags = ", ".join(suggestion.tags)
        if not self.tags_input.text().strip() or self.tags_input.text().strip() == self._suggested_tags:
            self.tags_input.setText(suggested_tags)
        self._suggested_tags = suggested_tags
        suggested_keyword = suggestion.keywords[0] if suggestion.keywords else ""
        if (
            not self.keywords_input.text().strip()
            or self.keywords_input.text().strip() == self._suggested_keywords
        ):
            self.keywords_input.setText(suggested_keyword)
        self._suggested_keywords = suggested_keyword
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
            QMessageBox.warning(self, "Captura vacía", "Añade el contenido o la respuesta para guardar.")
            return
        suggestion = self._suggestion or self._classify()
        if suggestion is None:
            return
        content_type = self.type_input.currentText()
        if content_type == "solution" and not self.problem_input.toPlainText().strip():
            QMessageBox.warning(
                self,
                "Solución incompleta",
                "Completa el campo Problema para guardar la solución.",
            )
            return
        field_by_type = {
            "prompt": "prompt",
            "response": "response",
            "incident": "problem",
            "solution": "response",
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
        if content_type == "solution":
            values["problem"] = self.problem_input.toPlainText().strip()
        try:
            self._result = Document(**values)
        except (TypeError, ValueError) as error:
            QMessageBox.warning(self, "No se pudo guardar", str(error))
            return
        self.accept()

    @property
    def result_document(self) -> Document | None:
        return getattr(self, "_result", None)
