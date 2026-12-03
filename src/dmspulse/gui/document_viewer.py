"""Panel de lectura y acciones rápidas para el documento seleccionado."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from dmspulse.models import Document


class DocumentViewer(QFrame):
    copyRequested = Signal(str)
    editRequested = Signal()
    deleteRequested = Signal()
    restoreRequested = Signal()
    favoriteChanged = Signal(bool)

    _CONTENT_FIELDS = (
        ("problem", "Problema"),
        ("prompt", "Prompt original"),
        ("response", "Respuesta"),
        ("solution", "Solución validada"),
        ("observations", "Observaciones"),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("viewerPanel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 14)

        toolbar = QHBoxLayout()
        self.heading = QLabel("Vista previa")
        self.heading.setObjectName("sectionTitle")
        toolbar.addWidget(self.heading, 1)
        self.favorite_button = QCheckBox("★ Favorito")
        self.favorite_button.toggled.connect(self.favoriteChanged)
        toolbar.addWidget(self.favorite_button)
        outer.addLayout(toolbar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 8, 0, 8)
        self.content_layout.setSpacing(12)
        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll, 1)

        actions = QHBoxLayout()
        self.copy_all_button = QPushButton("Copiar documento")
        self.edit_button = QPushButton("Editar")
        self.delete_button = QPushButton("Eliminar")
        self.restore_button = QPushButton("Restaurar")
        self.restore_button.setVisible(False)
        self.copy_all_button.clicked.connect(self._copy_all)
        self.edit_button.clicked.connect(self.editRequested)
        self.delete_button.clicked.connect(self.deleteRequested)
        self.restore_button.clicked.connect(self.restoreRequested)
        actions.addWidget(self.copy_all_button)
        actions.addStretch(1)
        actions.addWidget(self.restore_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        outer.addLayout(actions)
        self.set_document(None)

    def set_document(self, document: Document | None) -> None:
        self._document = document
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if document is None:
            self.heading.setText("Selecciona un documento")
            self.favorite_button.blockSignals(True)
            self.favorite_button.setChecked(False)
            self.favorite_button.blockSignals(False)
            self.restore_button.setVisible(False)
            self._set_actions_enabled(False)
            return

        self.heading.setText(document.title)
        self.favorite_button.blockSignals(True)
        self.favorite_button.setChecked(document.is_favorite)
        self.favorite_button.blockSignals(False)
        self._set_actions_enabled(True)
        in_trash = document.deleted_at is not None
        self.restore_button.setVisible(in_trash)
        self.edit_button.setEnabled(not in_trash)
        self.favorite_button.setEnabled(not in_trash)
        self.delete_button.setText("Eliminar definitivamente" if in_trash else "Enviar a papelera")

        metadata = QLabel(
            f"{document.category}  ·  {document.content_type}  ·  "
            f"{document.created_at[:10]}  ·  Valoración {document.rating}/5"
        )
        metadata.setObjectName("muted")
        metadata.setWordWrap(True)
        self.content_layout.addWidget(metadata)

        tags = [*document.tags, *document.technologies]
        if tags:
            tag_label = QLabel("  ·  ".join(tags))
            tag_label.setObjectName("tagLine")
            tag_label.setWordWrap(True)
            self.content_layout.addWidget(tag_label)

        for field_name, caption in self._CONTENT_FIELDS:
            value = getattr(document, field_name)
            if field_name == "response" and document.content_type == "solution":
                value = "\n\n".join(dict.fromkeys(
                    part for part in (document.response, document.solution) if part
                ))
            elif field_name == "solution" and document.content_type == "solution":
                continue
            if not value:
                continue
            group = QGroupBox(caption)
            group_layout = QVBoxLayout(group)
            editor = QPlainTextEdit(value)
            editor.setReadOnly(True)
            editor.setMinimumHeight(68)
            editor.setMaximumHeight(180)
            group_layout.addWidget(editor)
            copy_button = QPushButton(f"Copiar {caption.lower()}")
            copy_button.clicked.connect(lambda _checked=False, text=value: self.copyRequested.emit(text))
            group_layout.addWidget(copy_button, 0)
            self.content_layout.addWidget(group)

        self.content_layout.addStretch(1)

    def _set_actions_enabled(self, enabled: bool) -> None:
        for widget in (
            self.favorite_button,
            self.copy_all_button,
            self.edit_button,
            self.delete_button,
            self.restore_button,
        ):
            widget.setEnabled(enabled)

    def _copy_all(self) -> None:
        if self._document is None:
            return
        document = self._document
        parts = [f"# {document.title}", f"Categoría: {document.category}"]
        for field_name, caption in self._CONTENT_FIELDS:
            value = getattr(document, field_name)
            if field_name == "response" and document.content_type == "solution":
                value = "\n\n".join(dict.fromkeys(
                    part for part in (document.response, document.solution) if part
                ))
            elif field_name == "solution" and document.content_type == "solution":
                continue
            if value:
                parts.extend((f"## {caption}", value))
        self.copyRequested.emit("\n\n".join(parts))
