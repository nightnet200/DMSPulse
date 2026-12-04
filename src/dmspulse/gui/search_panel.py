"""Panel central para consulta, filtros y resultados paginados."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QHBoxLayout,
)

from dmspulse.core.search_engine import SearchResponse


class SearchPanel(QFrame):
    searchRequested = Signal(str, str, str)
    searchSubmitted = Signal(str, int)
    documentSelected = Signal(str)

    def __init__(self, categories: list[str], debounce_ms: int = 180, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("searchPanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 14)
        layout.setSpacing(10)

        heading = QLabel("Buscar conocimiento")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar en títulos, prompts, respuestas y soluciones…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumHeight(40)
        self.search_input.returnPressed.connect(self._submit)
        layout.addWidget(self.search_input)

        filters = QHBoxLayout()
        self.category_filter = QComboBox()
        self.category_filter.addItem("Todas las categorías", None)
        for category in categories:
            self.category_filter.addItem(category, category)
        self.type_filter = QComboBox()
        self.type_filter.addItem("Todos los tipos", None)
        for content_type in ("prompt", "response", "solution", "incident", "note"):
            self.type_filter.addItem(content_type.capitalize(), content_type)
        filters.addWidget(self.category_filter, 2)
        filters.addWidget(self.type_filter, 1)
        layout.addLayout(filters)

        self.results_label = QLabel("Resultados")
        self.results_label.setObjectName("muted")
        layout.addWidget(self.results_label)

        self.results_list = QListWidget()
        self.results_list.setObjectName("resultsList")
        self.results_list.setSpacing(4)
        self._compact_mode = False
        self.results_list.currentItemChanged.connect(self._select_item)
        layout.addWidget(self.results_list, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(max(0, debounce_ms))
        self._timer.timeout.connect(self._request_search)
        self.search_input.textChanged.connect(lambda _text: self._timer.start())
        self.category_filter.currentIndexChanged.connect(self._request_search)
        self.type_filter.currentIndexChanged.connect(self._request_search)

    @property
    def query(self) -> str:
        return self.search_input.text().strip()

    def set_query(self, query: str) -> None:
        self.search_input.setText(query)

    def set_debounce_ms(self, milliseconds: int) -> None:
        self._timer.setInterval(max(0, milliseconds))

    def set_compact_mode(self, compact: bool) -> None:
        self._compact_mode = compact
        self.results_list.setSpacing(1 if compact else 4)

    def populate(self, response: SearchResponse) -> None:
        selected_id = self.current_document_id
        blocker = QSignalBlocker(self.results_list)
        self.results_list.clear()
        self.results_label.setText(f"{response.total:,} resultados")
        selected_item = None
        for result in response.results:
            document = result.document
            excerpt = result.excerpt.replace("\n", " ")
            if self._compact_mode:
                text = f"{document.title}\n{document.category}  ·  {document.created_at[:10]}"
            else:
                text = (
                    f"{document.title}\n{document.category}  ·  {document.content_type}  ·  "
                    f"{document.created_at[:10]}\n{excerpt}"
                )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, document.id)
            item.setToolTip(document.title)
            self.results_list.addItem(item)
            if document.id == selected_id:
                selected_item = item
        if selected_item is not None:
            self.results_list.setCurrentItem(selected_item)
        elif self.results_list.count():
            self.results_list.setCurrentRow(0)
        del blocker
        current = self.results_list.currentItem()
        if current is not None:
            self._select_item(current)

    @property
    def current_document_id(self) -> str | None:
        item = self.results_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _request_search(self, *_args) -> None:
        self.searchRequested.emit(
            self.query,
            self.category_filter.currentData() or "",
            self.type_filter.currentData() or "",
        )

    def _submit(self) -> None:
        self._timer.stop()
        self._request_search()
        self.searchSubmitted.emit(self.query, 0)

    def _select_item(self, current: QListWidgetItem | None, _previous=None) -> None:
        if current is not None:
            document_id = current.data(Qt.ItemDataRole.UserRole)
            if document_id:
                self.documentSelected.emit(document_id)
