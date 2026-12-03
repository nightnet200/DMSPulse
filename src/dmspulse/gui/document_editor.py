"""Diálogo de alta y edición con propuesta de clasificación local."""

from __future__ import annotations

from uuid import uuid4

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QPushButton,
)

from dmspulse import APP_NAME
from dmspulse.core.classifier import Classifier
from dmspulse.gui.spell_check_text_edit import SpellCheckTextEdit
from dmspulse.models import Document
from dmspulse.models.document import utc_now


class DocumentEditorDialog(QDialog):
    def __init__(
        self,
        categories: list[str],
        classifier: Classifier,
        document: Document | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        title = "Nuevo documento" if document is None else "Editar documento"
        self.setWindowTitle(f"{title} — {APP_NAME}")
        self.setMinimumSize(620, 680)
        self._document = document
        self._classifier = classifier
        self._suggested_tags = ""
        self._suggested_keywords = ""

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        form = QFormLayout(body)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.title_input = QLineEdit()
        self.type_input = QComboBox()
        self.type_input.addItems(("note", "prompt", "response", "solution", "incident"))
        self.category_input = QComboBox()
        self.category_input.setEditable(True)
        self.category_input.addItems(categories)
        self.subcategory_input = QLineEdit()
        self.application_input = QLineEdit()
        self.operating_system_input = QLineEdit()
        self.technologies_input = QLineEdit()
        self.tags_input = QLineEdit()
        self.keywords_input = QLineEdit()
        self.rating_input = QSpinBox()
        self.rating_input.setRange(0, 5)
        self.validated_input = QCheckBox("Solución validada")
        self.favorite_input = QCheckBox("Marcar como favorito")
        self.problem_input = self._text_area()
        self.prompt_input = self._text_area()
        self.response_input = self._text_area()
        self.observations_input = self._text_area()
        self._suggestion_timer = QTimer(self)
        self._suggestion_timer.setSingleShot(True)
        self._suggestion_timer.setInterval(650)
        self._suggestion_timer.timeout.connect(self._suggest_classification)
        for field in (
            self.title_input,
            self.problem_input,
            self.prompt_input,
            self.response_input,
            self.observations_input,
        ):
            signal = field.textChanged
            signal.connect(self._schedule_classification)

        form.addRow("Título", self.title_input)
        form.addRow("Tipo", self.type_input)
        form.addRow("Categoría", self.category_input)
        form.addRow("Subcategoría", self.subcategory_input)
        form.addRow("Aplicación", self.application_input)
        form.addRow("Sistema operativo", self.operating_system_input)
        form.addRow("Tecnologías (separadas por coma)", self.technologies_input)
        form.addRow("Etiquetas (separadas por coma)", self.tags_input)
        form.addRow("Palabras clave (separadas por coma)", self.keywords_input)
        form.addRow("Valoración", self.rating_input)
        form.addRow("Estado", self.validated_input)
        form.addRow("Favorito", self.favorite_input)
        form.addRow("Problema", self.problem_input)
        self.prompt_label = QLabel("Texto del prompt")
        form.addRow(self.prompt_label, self.prompt_input)
        form.addRow("Respuesta", self.response_input)
        form.addRow("Observaciones", self.observations_input)
        self.type_input.currentTextChanged.connect(
            lambda content_type: self._update_content_rows(form, content_type)
        )
        self._update_content_rows(form, self.type_input.currentText())
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        self.suggest_button = QPushButton("✦ Proponer clasificación")
        self.suggest_button.clicked.connect(self._suggest_classification)
        outer.addWidget(self.suggest_button)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        if document is not None:
            self._load_document(document)

    @staticmethod
    def _text_area() -> QPlainTextEdit:
        editor = SpellCheckTextEdit()
        editor.setMinimumHeight(80)
        editor.setMaximumHeight(160)
        return editor

    def _load_document(self, document: Document) -> None:
        self.title_input.setText(document.title)
        self.type_input.setCurrentText(document.content_type)
        self.category_input.setCurrentText(document.category)
        self.subcategory_input.setText(document.subcategory)
        self.application_input.setText(document.application)
        self.operating_system_input.setText(document.operating_system)
        self.technologies_input.setText(", ".join(document.technologies))
        self.tags_input.setText(", ".join(document.tags))
        self.keywords_input.setText(", ".join(document.keywords))
        self.rating_input.setValue(document.rating)
        self.validated_input.setChecked(document.validated)
        self.favorite_input.setChecked(document.is_favorite)
        self.problem_input.setPlainText(document.problem)
        self.prompt_input.setPlainText(document.prompt)
        response_parts = dict.fromkeys(
            part for part in (document.response, document.solution) if part
        )
        self.response_input.setPlainText("\n\n".join(response_parts))
        self.observations_input.setPlainText(document.observations)

    def _suggest_classification(self) -> None:
        content = "\n".join(
            (
                self.title_input.text(),
                self.problem_input.toPlainText(),
                self.prompt_input.toPlainText(),
                self.response_input.toPlainText(),
                self.observations_input.toPlainText(),
            )
        )
        suggestion = self._classifier.classify_text(content, title=self.title_input.text())
        if suggestion.category != "Sin clasificar":
            self.category_input.setCurrentText(suggestion.category)
            self.subcategory_input.setText(self.subcategory_input.text() or suggestion.subcategory)
        self.application_input.setText(self.application_input.text() or suggestion.application)
        self.operating_system_input.setText(
            self.operating_system_input.text() or suggestion.operating_system
        )
        self.technologies_input.setText(
            self.technologies_input.text() or ", ".join(suggestion.technologies)
        )
        self._update_suggestion_field(
            self.tags_input,
            self._suggested_tags,
            ", ".join(suggestion.tags),
        )
        self._suggested_tags = ", ".join(suggestion.tags)
        keyword = suggestion.keywords[0] if suggestion.keywords else ""
        self._update_suggestion_field(
            self.keywords_input,
            self._suggested_keywords,
            keyword,
        )
        self._suggested_keywords = keyword
        if self.type_input.currentText() == "note":
            self.type_input.setCurrentText(suggestion.content_type)

    def _schedule_classification(self, *_args) -> None:
        self._suggestion_timer.start()

    def _update_content_rows(self, form: QFormLayout, content_type: str) -> None:
        is_prompt = content_type == "prompt"
        form.setRowVisible(self.problem_input, not is_prompt)
        form.setRowVisible(self.response_input, not is_prompt)
        form.setRowVisible(self.prompt_input, content_type != "solution")
        self.prompt_label.setText("Contenido" if is_prompt else "Texto del prompt")

    @staticmethod
    def _update_suggestion_field(field: QLineEdit, previous: str, suggestion: str) -> None:
        current = field.text().strip()
        if not current or current == previous:
            field.setText(suggestion)

    @staticmethod
    def _split_values(value: str) -> list[str]:
        return list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))

    def _save(self) -> None:
        if self.type_input.currentText() == "solution" and not self.problem_input.toPlainText().strip():
            QMessageBox.warning(
                self,
                "Solución incompleta",
                "Completa el campo Problema para guardar la solución.",
            )
            return
        if self.type_input.currentText() == "solution" and not self.response_input.toPlainText().strip():
            QMessageBox.warning(
                self,
                "Solución incompleta",
                "Completa el campo Respuesta para guardar la solución.",
            )
            return
        try:
            existing = self._document
            now = utc_now()
            document = Document(
                id=existing.id if existing else str(uuid4()),
                title=self.title_input.text(),
                content_type=self.type_input.currentText(),
                problem=(
                    ""
                    if self.type_input.currentText() == "prompt"
                    else self.problem_input.toPlainText()
                ),
                prompt=self.prompt_input.toPlainText(),
                response=(
                    ""
                    if self.type_input.currentText() == "prompt"
                    else self.response_input.toPlainText()
                ),
                solution="",
                category=self.category_input.currentText(),
                subcategory=self.subcategory_input.text(),
                application=self.application_input.text(),
                technologies=self._split_values(self.technologies_input.text()),
                operating_system=self.operating_system_input.text(),
                tags=self._split_values(self.tags_input.text()),
                keywords=self._split_values(self.keywords_input.text()),
                rating=self.rating_input.value(),
                validated=self.validated_input.isChecked(),
                observations=self.observations_input.toPlainText(),
                is_favorite=self.favorite_input.isChecked(),
                created_at=existing.created_at if existing else now,
                updated_at=now,
                deleted_at=existing.deleted_at if existing else None,
            )
        except (TypeError, ValueError) as error:
            QMessageBox.warning(self, "Documento incompleto", str(error))
            return
        self._result = document
        self.accept()

    @property
    def result_document(self) -> Document | None:
        return getattr(self, "_result", None)
