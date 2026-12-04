"""Panel de lectura y acciones rápidas para el documento seleccionado."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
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

        output_actions = QHBoxLayout()
        actions = QHBoxLayout()
        self.copy_all_button = QPushButton("Copiar documento")
        self.print_button = QPushButton("Imprimir")
        self.pdf_button = QPushButton("Exportar PDF")
        self.edit_button = QPushButton("Editar")
        self.delete_button = QPushButton("Eliminar")
        self.restore_button = QPushButton("Restaurar")
        self.restore_button.setVisible(False)
        self.copy_all_button.clicked.connect(self._copy_all)
        self.print_button.clicked.connect(self._print_document)
        self.pdf_button.clicked.connect(self._export_pdf)
        self.edit_button.clicked.connect(self.editRequested)
        self.delete_button.clicked.connect(self.deleteRequested)
        self.restore_button.clicked.connect(self.restoreRequested)
        output_actions.addWidget(self.copy_all_button)
        output_actions.addWidget(self.print_button)
        output_actions.addWidget(self.pdf_button)
        output_actions.addStretch(1)
        outer.addLayout(output_actions)
        actions.addStretch(1)
        actions.addWidget(self.restore_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        outer.addLayout(actions)
        self.set_document(None)

    def set_document(self, document: Document | None) -> None:
        if hasattr(self, "_document") and self._document == document:
            return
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

        for caption, value in self._content_sections(document):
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
            self.print_button,
            self.pdf_button,
            self.edit_button,
            self.delete_button,
            self.restore_button,
        ):
            widget.setEnabled(enabled)

    @classmethod
    def _content_sections(cls, document: Document) -> list[tuple[str, str]]:
        sections = []
        for field_name, caption in cls._CONTENT_FIELDS:
            value = getattr(document, field_name)
            if field_name == "response" and document.content_type == "solution":
                value = "\n\n".join(dict.fromkeys(
                    part for part in (document.response, document.solution) if part
                ))
            elif field_name == "solution" and document.content_type == "solution":
                continue
            if value:
                sections.append((caption, value))
        return sections

    def _copy_all(self) -> None:
        if self._document is None:
            return
        document = self._document
        parts = [f"# {document.title}", f"Categoría: {document.category}"]
        for caption, value in self._content_sections(document):
            parts.extend((f"## {caption}", value))
        self.copyRequested.emit("\n\n".join(parts))

    def _printable_document(self) -> QTextDocument:
        document = self._document
        if document is None:
            raise ValueError("No hay ningún documento seleccionado.")
        metadata = (
            ("Categoría", document.category),
            ("Tipo", document.content_type),
            ("Subcategoría", document.subcategory),
            ("Aplicación", document.application),
            ("Sistema operativo", document.operating_system),
            ("Tecnologías", ", ".join(document.technologies)),
            ("Etiquetas", ", ".join(document.tags)),
            ("Palabras clave", ", ".join(document.keywords)),
            ("Valoración", f"{document.rating}/5"),
            ("Validado", "Sí" if document.validated else "No"),
            ("Favorito", "Sí" if document.is_favorite else "No"),
            ("Creado", document.created_at),
            ("Actualizado", document.updated_at),
        )
        parts = [document.title]
        parts.extend(
            f"{label}: {value}"
            for label, value in metadata
            if value
        )
        for caption, value in self._content_sections(document):
            parts.extend((caption, value))
        printable = QTextDocument()
        printable.setPlainText("\n\n".join(parts))
        return printable

    def _print_document(self) -> None:
        if self._document is None:
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dialog = QPrintDialog(printer, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._printable_document().print_(printer)
        if printer.printerState() == QPrinter.PrinterState.Error:
            QMessageBox.warning(self, "Error de impresión", "No se pudo imprimir el documento.")

    def _export_pdf(self) -> None:
        if self._document is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Exportar documento a PDF", "", "PDF (*.pdf)"
        )
        if not filename:
            return
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
            if Path(filename).exists():
                answer = QMessageBox.question(
                    self,
                    "Reemplazar archivo",
                    f"El archivo {filename} ya existe. ¿Quieres reemplazarlo?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(filename)
        self._printable_document().print_(printer)
        try:
            file_created = Path(filename).is_file() and Path(filename).stat().st_size > 0
        except OSError as error:
            QMessageBox.warning(self, "Error al exportar", str(error))
            return
        if printer.printerState() == QPrinter.PrinterState.Error or not file_created:
            QMessageBox.warning(self, "Error al exportar", "No se pudo crear el archivo PDF.")
