"""Ventana principal de DMSPulse con tres paneles redimensionables."""

from __future__ import annotations

import sys
import logging
import sqlite3
import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QSettings, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from dmspulse import APP_NAME
from dmspulse.core.backup_manager import BackupError, BackupManager
from dmspulse.core.classifier import Classifier
from dmspulse.core.clipboard_manager import ClipboardManager
from dmspulse.core.configuration import ConfigurationError, ConfigurationStore
from dmspulse.core.database import Database
from dmspulse.core.document_manager import DocumentManager
from dmspulse.core.import_export import ImportExportError, ImportExportManager
from dmspulse.core.paths import get_data_directory, get_database_path
from dmspulse.core.search_engine import SearchEngine, SearchFilters
from dmspulse.gui.backup_manager_dialog import BackupManagerDialog
from dmspulse.gui.document_editor import DocumentEditorDialog
from dmspulse.gui.document_viewer import DocumentViewer
from dmspulse.gui.quick_capture import QuickCaptureDialog
from dmspulse.gui.search_panel import SearchPanel
from dmspulse.gui.settings_window import SettingsDialog
from dmspulse.gui.sidebar import Sidebar
from dmspulse.models import Document

_STYLE = """
QMainWindow, QWidget { background: #f5f7fb; color: #172033; font-family: 'Segoe UI'; font-size: 10pt; }
#sidebar { background: #edf1f8; border-right: 1px solid #dfe5ef; }
#windowTitleBar { background: #f5f7fb; border-bottom: 1px solid #dfe5ef; }
#windowTitleLabel { font-weight: 600; color: #34415a; }
QPushButton#windowControlButton { min-width: 36px; max-width: 36px; min-height: 28px; max-height: 28px; padding: 0; border: 0; border-radius: 4px; background: transparent; color: #34415a; font-size: 12pt; }
QPushButton#windowControlButton:hover { background: #e5eaf2; }
QPushButton#windowCloseButton:hover { background: #c42b1c; color: white; }
QMenuBar { background: transparent; }
#brand { font-size: 13pt; font-weight: 700; color: #2358c4; }
#muted { color: #68758b; }
#sectionTitle { font-size: 14pt; font-weight: 650; }
#navButton { text-align: left; padding: 9px 10px; border: 0; border-radius: 7px; color: #34415a; }
#navButton:hover, #navButton:checked { background: #dce7fb; color: #184aaf; }
#primaryButton { background: #2864d7; color: white; border: 0; border-radius: 7px; font-weight: 600; }
#primaryButton:hover { background: #1d53bd; }
#searchPanel, #viewerPanel { background: white; }
#resultsList { border: 0; background: transparent; }
#resultsList::item { padding: 12px 10px; border-radius: 7px; }
#resultsList::item:selected { background: #e6efff; color: #142b54; }
#tagLine { color: #2457ad; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit { background: white; border: 1px solid #cdd6e4; border-radius: 6px; padding: 7px; }
QPushButton { padding: 7px 12px; border: 1px solid #ccd5e2; border-radius: 6px; background: white; }
QPushButton:hover { background: #edf3fd; }
QGroupBox { font-weight: 600; border: 1px solid #e1e6ee; border-radius: 8px; margin-top: 8px; padding-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QSplitter::handle { background: #e4e9f1; width: 3px; }
"""

_DARK_STYLE = """
QMainWindow, QWidget { background: #171b24; color: #e7ebf3; font-family: 'Segoe UI'; font-size: 10pt; }
#sidebar { background: #202633; border-right: 1px solid #333d50; }
#windowTitleBar { background: #171b24; border-bottom: 1px solid #333d50; }
#windowTitleLabel { font-weight: 600; color: #d3d9e5; }
QPushButton#windowControlButton { min-width: 36px; max-width: 36px; min-height: 28px; max-height: 28px; padding: 0; border: 0; border-radius: 4px; background: transparent; color: #d3d9e5; font-size: 12pt; }
QPushButton#windowControlButton:hover { background: #34425c; }
QPushButton#windowCloseButton:hover { background: #c42b1c; color: white; }
QMenuBar { background: transparent; color: #e7ebf3; }
#brand { font-size: 13pt; font-weight: 700; color: #8db4ff; }
#muted { color: #a3aec2; }
#sectionTitle { font-size: 14pt; font-weight: 650; }
#navButton { text-align: left; padding: 9px 10px; border: 0; border-radius: 7px; color: #d3d9e5; background: transparent; }
#navButton:hover, #navButton:checked { background: #34425c; color: #ffffff; }
#primaryButton { background: #356fd4; color: white; border: 0; border-radius: 7px; font-weight: 600; }
#searchPanel, #viewerPanel { background: #1d232f; }
#resultsList { border: 0; background: transparent; }
#resultsList::item { padding: 12px 10px; border-radius: 7px; }
#resultsList::item:selected { background: #34425c; color: #ffffff; }
#tagLine { color: #8db4ff; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit { background: #242b38; color: #e7ebf3; border: 1px solid #465267; border-radius: 6px; padding: 7px; }
QPushButton { padding: 7px 12px; border: 1px solid #465267; border-radius: 6px; background: #242b38; color: #e7ebf3; }
QPushButton:hover { background: #34425c; }
QGroupBox { font-weight: 600; border: 1px solid #394355; border-radius: 8px; margin-top: 8px; padding-top: 10px; }
QSplitter::handle { background: #343e50; width: 3px; }
"""


class PinButton(QPushButton):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("windowControlButton")
        self.setFixedSize(36, 28)
        self.setToolTip("Fijar ventana siempre visible")
        self.setAccessibleName("Fijar ventana siempre visible")
        self._pinned = False

    @property
    def is_pinned(self) -> bool:
        return self._pinned

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        description = (
            "Desfijar ventana" if pinned else "Fijar ventana siempre visible"
        )
        self.setToolTip(description)
        self.setAccessibleName(description)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(0 if self._pinned else -45)
        color = (
            self.palette().highlight().color()
            if self._pinned
            else self.palette().text().color()
        )
        painter.setPen(
            QPen(
                color,
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(color)
        painter.drawEllipse(0, -7, 5, 5)
        painter.drawLine(2, -2, 2, 5)
        painter.drawLine(-3, 0, 7, 0)
        painter.drawLine(2, 5, 2, 11)


class WindowTitleBar(QWidget):
    def __init__(self, title: str, window: QMainWindow) -> None:
        super().__init__(window)
        self._window = window
        self.setObjectName("windowTitleBar")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 6, 0)
        layout.setSpacing(0)

        title_row = QWidget(self)
        title_layout = QHBoxLayout(title_row)
        title_layout.setContentsMargins(4, 0, 0, 2)
        title_layout.setSpacing(2)
        self.title_label = QLabel(title, title_row)
        self.title_label.setObjectName("windowTitleLabel")
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        title_layout.addWidget(self.title_label, 1)

        self.pin_button = PinButton(title_row)
        self.pin_button.clicked.connect(window._toggle_always_on_top)
        title_layout.addWidget(self.pin_button)

        self.minimize_button = self._make_button("—", "Minimizar")
        self.minimize_button.clicked.connect(window.showMinimized)
        title_layout.addWidget(self.minimize_button)

        self.maximize_button = self._make_button("□", "Maximizar")
        self.maximize_button.clicked.connect(self._toggle_maximize)
        title_layout.addWidget(self.maximize_button)

        self.close_button = self._make_button("×", "Cerrar")
        self.close_button.setObjectName("windowCloseButton")
        self.close_button.clicked.connect(window.close)
        title_layout.addWidget(self.close_button)

        layout.addWidget(title_row)
        self.menu_bar = QMenuBar(self)
        layout.addWidget(self.menu_bar)

    @staticmethod
    def _make_button(text: str, description: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("windowControlButton")
        button.setFixedSize(36, 28)
        button.setToolTip(description)
        button.setAccessibleName(description)
        return button

    def _toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()
        self._update_maximize_button()

    def _update_maximize_button(self) -> None:
        maximized = self._window.isMaximized()
        self.maximize_button.setText("❐" if maximized else "□")
        self.maximize_button.setToolTip("Restaurar" if maximized else "Maximizar")
        self.maximize_button.setAccessibleName(self.maximize_button.toolTip())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()
        super().mouseDoubleClickEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(APP_NAME)
        icon_path = self._resource_path("resources/icons/dmspulse.ico")
        application_icon = QIcon(str(icon_path))
        self.setWindowIcon(application_icon)
        application = QApplication.instance()
        if application is not None:
            application.setWindowIcon(application_icon)
        self.setMinimumSize(1100, 680)
        self.resize(1440, 900)
        self.setStyleSheet(_STYLE)
        self.title_bar = WindowTitleBar(self.windowTitle(), self)
        self.setMenuWidget(self.title_bar)

        self.configuration = ConfigurationStore()
        self.settings = self.configuration.load("settings.json")
        self._configured_data_directory = self.settings.get("data_directory")
        self.categories = self.configuration.load("categories.json")["categories"]
        database_path = (
            Path(self._configured_data_directory).expanduser() / "dmspulse.db"
            if self._configured_data_directory
            else None
        )
        backup_directory = (
            Path(self._configured_data_directory).expanduser() / "backups"
            if self._configured_data_directory
            else None
        )
        self.database = Database(database_path)
        self.database.initialize()
        self.documents = DocumentManager(self.database)
        self.search_engine = SearchEngine(self.database)
        self.transfer = ImportExportManager()
        self.backups = BackupManager(self.database, backup_directory)
        self.classifier = Classifier(self.configuration)
        self._active_page = "Inicio"
        self._current_filters = SearchFilters()
        self._tag_filter: str | None = None
        self._apply_theme(self.settings.get("theme", "dark"))

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.sidebar = Sidebar()
        self.search_panel = SearchPanel(
            self.categories,
            debounce_ms=int(self.settings.get("search_debounce_ms", 180)),
        )
        self.search_panel.set_compact_mode(bool(self.settings.get("compact_mode", False)))
        self.document_viewer = DocumentViewer()
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.search_panel)
        self.splitter.addWidget(self.document_viewer)
        self.splitter.setSizes([205, 480, 650])
        self.setCentralWidget(self.splitter)

        self.sidebar.pageSelected.connect(self._select_page)
        self.sidebar.createRequested.connect(self._create_document)
        self.search_panel.searchRequested.connect(self._search)
        self.search_panel.searchSubmitted.connect(self._record_search)
        self.search_panel.documentSelected.connect(self._show_document)
        self.document_viewer.copyRequested.connect(self._copy_text)
        self.document_viewer.editRequested.connect(self._edit_selected)
        self.document_viewer.deleteRequested.connect(self._delete_selected)
        self.document_viewer.restoreRequested.connect(self._restore_selected)
        self.document_viewer.favoriteChanged.connect(self._set_favorite)
        self._build_menu()
        application = QApplication.instance()
        if application is not None:
            application.installEventFilter(self)

        self._new_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self._new_shortcut.activated.connect(self._create_document)
        self._search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self._search_shortcut.activated.connect(self.search_panel.search_input.setFocus)
        self.statusBar().showMessage("Base de datos local lista")
        self._search()
        QTimer.singleShot(0, self._schedule_backup_if_due)

    def _select_page(self, page: str) -> None:
        self._active_page = page
        if page == "Configuración":
            dialog = SettingsDialog(self.settings, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._save_settings(dialog.settings)
            return
        if page == "Categorías":
            self._choose_category()
            return
        if page == "Etiquetas":
            self._choose_tag()
            return
        if page == "Historial":
            self._choose_recent_search()
            return
        self._search()

    def _choose_category(self) -> None:
        counts = self.search_engine.category_counts()
        if not counts:
            QMessageBox.information(self, "Categorías", "Aún no hay documentos clasificados.")
            return
        labels = [f"{name} ({total})" for name, total in counts]
        label, accepted = QInputDialog.getItem(
            self, "Categorías", "Filtrar por categoría:", labels, 0, False
        )
        if accepted:
            index = self.search_panel.category_filter.findData(counts[labels.index(label)][0])
            self._active_page = "Todos los documentos"
            index = max(index, 0)
            if self.search_panel.category_filter.currentIndex() == index:
                self._search()
            else:
                self.search_panel.category_filter.setCurrentIndex(index)

    def _choose_tag(self) -> None:
        counts = self.search_engine.tag_counts()
        if not counts:
            QMessageBox.information(self, "Etiquetas", "Aún no hay etiquetas registradas.")
            return
        labels = [f"{name} ({total})" for name, total in counts]
        label, accepted = QInputDialog.getItem(
            self, "Etiquetas", "Filtrar por etiqueta:", labels, 0, False
        )
        if accepted:
            self._active_page = "Todos los documentos"
            self._tag_filter = counts[labels.index(label)][0]
            self._search()
            self._tag_filter = None

    def _choose_recent_search(self) -> None:
        history = self.search_engine.recent_searches(20)
        if not history:
            QMessageBox.information(self, "Historial", "Aún no hay búsquedas recientes.")
            return
        labels = [f"{query} ({count})" for query, _date, count in history]
        label, accepted = QInputDialog.getItem(
            self, "Historial", "Repetir búsqueda:", labels, 0, False
        )
        if accepted:
            self._active_page = "Todos los documentos"
            self.search_panel.set_query(history[labels.index(label)][0])
            self._search()

    def _save_settings(self, settings: dict) -> None:
        data_directory = settings.get("data_directory")
        if data_directory:
            data_directory = str(Path(data_directory).expanduser().resolve())
            settings["data_directory"] = data_directory
        target_database_path = (
            Path(data_directory) / "dmspulse.db" if data_directory else get_database_path()
        )
        current_database_path = (
            Path(self.database.path) if self.database.path is not None else get_database_path()
        )
        move_database = target_database_path.resolve() != current_database_path.resolve()
        new_database = None

        try:
            if move_database:
                if target_database_path.exists():
                    QMessageBox.warning(
                        self,
                        "Directorio ocupado",
                        f"Ya existe una base de datos en {target_database_path}. "
                        "Elige una carpeta vacía para evitar sobrescribir datos.",
                    )
                    return
                copied_path = self.database.copy_to(target_database_path)
                new_database = Database(copied_path)
                new_database.initialize()

            self.configuration.save("settings.json", settings)
        except (ConfigurationError, OSError, sqlite3.Error, ValueError, RuntimeError) as error:
            if new_database is not None:
                new_database.close()
            QMessageBox.warning(self, "No se guardó la configuración", str(error))
            return

        if new_database is not None:
            previous_database = self.database
            self.database = new_database
            self.documents = DocumentManager(new_database)
            self.search_engine = SearchEngine(new_database)
            backup_directory = (
                Path(data_directory) / "backups" if data_directory else None
            )
            self.backups = BackupManager(new_database, backup_directory)
            previous_database.close()

        self.settings = settings
        self._configured_data_directory = data_directory
        self._apply_theme(settings.get("theme", "dark"))
        self.search_panel.set_debounce_ms(int(settings.get("search_debounce_ms", 180)))
        self.search_panel.set_compact_mode(bool(settings.get("compact_mode", False)))
        self._search()
        QTimer.singleShot(0, self._schedule_backup_if_due)

    def _search(self, query: str = "", category: str = "", content_type: str = "") -> None:
        if query == "" and self.search_panel.query:
            query = self.search_panel.query
        if not category:
            category = self.search_panel.category_filter.currentData() or ""
        if not content_type:
            content_type = self.search_panel.type_filter.currentData() or ""

        filters = SearchFilters(
            category=category or None,
            content_type=content_type or None,
            favorites_only=self._active_page == "Favoritos",
            only_deleted=self._active_page == "Papelera",
            tags=(self._tag_filter,) if self._tag_filter else (),
        )
        if self._active_page == "Prompts":
            filters = replace(filters, content_type="prompt")
        elif self._active_page == "Soluciones":
            filters = replace(filters, content_type="solution")
        self._current_filters = filters

        response = self.search_engine.search(
            query,
            filters,
            limit=int(self.settings.get("results_page_size", 50)),
        )
        self.search_panel.populate(response)
        if not response.results:
            self.document_viewer.set_document(None)
        self.statusBar().showMessage(f"{response.total:,} documentos encontrados")

    def _record_search(self, query: str, _unused_count: int) -> None:
        if query:
            response = self.search_engine.search(query, self._current_filters, limit=1)
            self.search_engine.record_search(query, response.total)

    def _show_document(self, document_id: str) -> None:
        self.document_viewer.set_document(
            self.documents.get(document_id, include_deleted=self._active_page == "Papelera")
        )

    def _create_document(self) -> None:
        dialog = QuickCaptureDialog(self.categories, self.classifier, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_document is None:
            return
        self._save_new_document(dialog.result_document)

    def _edit_selected(self) -> None:
        document_id = self.search_panel.current_document_id
        document = self.documents.get(document_id) if document_id else None
        if document is not None:
            self._edit_document(document)

    def _edit_document(self, document: Document | None) -> None:
        dialog = DocumentEditorDialog(self.categories, self.classifier, document, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_document is None:
            return
        if document is None:
            self._save_new_document(dialog.result_document)
        else:
            self.documents.update(dialog.result_document)
            self._search()
            self._show_document(dialog.result_document.id)

    def _save_new_document(self, document: Document) -> None:
        duplicates = self.documents.find_duplicates(document)
        if duplicates and not self._confirm_duplicates(document, len(duplicates)):
            return
        self.documents.create(document)
        self._search()
        self._show_document(document.id)

    def _confirm_duplicates(self, document: Document, count: int) -> bool:
        answer = QMessageBox.question(
            self,
            "Posibles duplicados",
            f"Se encontraron {count} registros parecidos a «{document.title}». "
            "¿Quieres guardarlo de todas formas?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _delete_selected(self) -> None:
        document_id = self.search_panel.current_document_id
        if not document_id:
            return
        document = self.documents.get(
            document_id, include_deleted=self._active_page == "Papelera"
        )
        if document is None:
            return
        if document.deleted_at is not None:
            answer = QMessageBox.question(
                self,
                "Eliminar definitivamente",
                f"¿Eliminar permanentemente «{document.title}»? Esta acción no se puede deshacer.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.documents.permanently_delete(document_id)
        else:
            answer = QMessageBox.question(
                self,
                "Enviar a papelera",
                f"¿Quieres enviar «{document.title}» a la papelera? Podrás recuperarlo después.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.documents.soft_delete(document_id)
        if answer == QMessageBox.StandardButton.Yes:
            self.document_viewer.set_document(None)
            self._search()

    def _restore_selected(self) -> None:
        document_id = self.search_panel.current_document_id
        if not document_id:
            return
        try:
            self.documents.restore(document_id)
        except LookupError as error:
            QMessageBox.warning(self, "No se pudo restaurar", str(error))
            return
        self.sidebar._select("Todos los documentos")

    def _build_menu(self) -> None:
        file_menu = self.title_bar.menu_bar.addMenu("Archivo")
        file_menu.addAction("Importar…", self._import_documents)
        file_menu.addAction("Exportar resultados…", self._export_results)
        file_menu.addSeparator()
        file_menu.addAction("Administrar copias de seguridad…", self._manage_backups)
        file_menu.addAction("Crear copia de seguridad ahora", self._create_backup)
        file_menu.addAction("Restaurar copia de seguridad…", self._restore_backup)

        self.title_bar.menu_bar.addAction("About", self._show_about)

    def menuBar(self) -> QMenuBar:
        return self.title_bar.menu_bar

    def _toggle_always_on_top(self) -> None:
        pinned = not self.title_bar.pin_button.is_pinned
        was_visible = self.isVisible()
        was_maximized = self.isMaximized()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, pinned)
        self.title_bar.pin_button.set_pinned(pinned)
        if was_visible:
            self.show()
            if was_maximized:
                self.showMaximized()

    def eventFilter(self, watched, event) -> bool:
        if (
            event.type() != QEvent.Type.MouseButtonPress
            or event.button() != Qt.MouseButton.LeftButton
            or self.isMaximized()
        ):
            return super().eventFilter(watched, event)
        if not isinstance(watched, QWidget) or watched.window() is not self:
            return super().eventFilter(watched, event)

        point = event.globalPosition().toPoint()
        bounds = self.frameGeometry()
        margin = 6
        left = point.x() < bounds.left() + margin
        right = point.x() >= bounds.right() - margin
        top = point.y() < bounds.top() + margin
        bottom = point.y() >= bounds.bottom() - margin
        edges = Qt.Edge(0)
        if left:
            edges |= Qt.Edge.LeftEdge
        elif right:
            edges |= Qt.Edge.RightEdge
        if top:
            edges |= Qt.Edge.TopEdge
        elif bottom:
            edges |= Qt.Edge.BottomEdge
        if edges:
            handle = self.windowHandle()
            if handle is not None and handle.startSystemResize(edges):
                return True
        return super().eventFilter(watched, event)

    def _show_about(self) -> None:
        description = (
            "Biblioteca local para recopilar, clasificar y encontrar prompts, "
            "respuestas, soluciones e incidencias técnicas. Organiza el conocimiento "
            "con categorías, etiquetas y favoritos; permite buscar, importar y exportar "
            "documentos, y mantener copias de seguridad."
        )
        QMessageBox.about(
            self,
            f"Acerca de {APP_NAME}",
            f"<h3>{APP_NAME}</h3><p>{description}</p>"
            f"<p>Creado por <a href=\"mailto:sagazmaker@gmail.com\">"
            f"sagazmaker@gmail.com</a> · {APP_NAME}</p>",
        )

    def _manage_backups(self) -> None:
        dialog = BackupManagerDialog(
            self.backups,
            int(self.settings.get("backup_retention_count", 10)),
            self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._search()

    def _import_documents(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Importar documentos",
            "",
            "Documentos compatibles (*.json *.csv *.txt *.md *.markdown)",
        )
        if not file_path:
            return
        try:
            preview = self.transfer.preview_import(file_path, self.documents)
            save_duplicates = False
            if preview.duplicate_count:
                answer = QMessageBox.question(
                    self,
                    "Importación con posibles duplicados",
                    f"Se detectaron {preview.duplicate_count} documentos que parecen repetidos. "
                    "¿Quieres importarlos también? Si eliges No, se omitirán esos registros.",
                    QMessageBox.StandardButton.Yes
                    | QMessageBox.StandardButton.No
                    | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Cancel:
                    return
                save_duplicates = answer == QMessageBox.StandardButton.Yes
            report = self.transfer.save_preview(
                preview, self.documents, save_duplicates=save_duplicates
            )
        except (ImportExportError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Importación fallida", str(error))
            return
        self._search()
        QMessageBox.information(
            self,
            "Importación completada",
            f"Importados: {report.imported_count}\nOmitidos por duplicado: "
            f"{report.skipped_duplicate_count}",
        )

    def _export_results(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar resultados",
            "dmspulse-export.json",
            "JSON (*.json);;CSV (*.csv);;Markdown (*.md);;Texto (*.txt)",
        )
        if not file_path:
            return
        try:
            count = self.transfer.export_search_results(
                self.search_engine,
                file_path,
                query=self.search_panel.query,
                filters=self._current_filters,
            )
        except (ImportExportError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Exportación fallida", str(error))
            return
        self.statusBar().showMessage(f"Exportados {count} documentos a {file_path}", 6000)

    def _create_backup(self) -> None:
        try:
            backup = self.backups.create_backup(
                int(self.settings.get("backup_retention_count", 10))
            )
        except (BackupError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Copia no creada", str(error))
            return
        QMessageBox.information(self, "Copia creada", f"Copia de seguridad guardada en:\n{backup}")

    def _schedule_backup_if_due(self) -> None:
        interval = int(self.settings.get("backup_interval_days", 7))
        if not self.backups.is_backup_due(interval):
            return
        database_path = self.database.path
        backup_directory = self.backups.backup_directory
        retention = int(self.settings.get("backup_retention_count", 10))

        def create_scheduled_backup() -> None:
            database = Database(database_path)
            try:
                BackupManager(database, backup_directory).create_backup(retention)
            except Exception:
                logging.getLogger(__name__).exception("No se pudo crear el backup programado")
            finally:
                database.close()

        threading.Thread(
            target=create_scheduled_backup,
            name="DMSPulseBackup",
            daemon=True,
        ).start()

    def _restore_backup(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar copia de seguridad",
            str(self.backups.backup_directory),
            "Copias DMSPulse (*.db)",
        )
        if not file_path:
            return
        answer = QMessageBox.warning(
            self,
            "Restaurar base de datos",
            "La restauración reemplazará los datos actuales por los de la copia. "
            "Se creará una copia de seguridad del estado actual antes de continuar. ¿Restaurar ahora?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.backups.create_backup(int(self.settings.get("backup_retention_count", 10)))
            self.backups.restore_backup(file_path)
        except (BackupError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Restauración fallida", str(error))
            return
        self._search()
        QMessageBox.information(self, "Restauración completada", "La copia se restauró correctamente.")

    def _set_favorite(self, favorite: bool) -> None:
        document_id = self.search_panel.current_document_id
        document = self.documents.get(document_id) if document_id else None
        if document is None or document.is_favorite == favorite:
            return
        updated = self.documents.update(replace(document, is_favorite=favorite))
        self.document_viewer.set_document(updated)
        self._search()

    @staticmethod
    def _copy_text(text: str) -> None:
        ClipboardManager.copy_text(QApplication.clipboard(), text)

    def _apply_theme(self, theme: str) -> None:
        app = QApplication.instance()
        stylesheet = _DARK_STYLE if theme == "dark" else _STYLE
        self.setStyleSheet("")
        if app is not None:
            app.setStyleSheet(stylesheet)

    @staticmethod
    def _resource_path(relative_path: str) -> Path:
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
        return bundle_root / relative_path

    def closeEvent(self, event) -> None:
        self.save_window_geometry()
        application = QApplication.instance()
        if application is not None:
            application.removeEventFilter(self)
        self.database.close()
        super().closeEvent(event)

    @staticmethod
    def _window_state_store() -> QSettings:
        return QSettings(
            str(get_data_directory() / "window_state.ini"), QSettings.Format.IniFormat
        )

    def save_window_geometry(self) -> None:
        store = self._window_state_store()
        store.setValue("geometry", self.saveGeometry())
        store.sync()

    def restore_window_geometry(self) -> bool:
        geometry = self._window_state_store().value("geometry")
        return isinstance(geometry, QByteArray) and self.restoreGeometry(geometry)


def run() -> int:
    if sys.platform == "win32":
        import ctypes

        result = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "DMSPulse.DMSPulse.1"
        )
        if result != 0:
            logging.getLogger(__name__).warning(
                "No se pudo establecer la identidad de la barra de tareas: %s", result
            )
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(MainWindow._resource_path("resources/icons/dmspulse.ico"))))
    window = MainWindow()
    if not window.restore_window_geometry():
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is not None:
            window.move(screen.availableGeometry().center() - window.rect().center())
    window.show()
    return app.exec()
