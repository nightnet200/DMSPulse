"""Navegación lateral principal."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QVBoxLayout, QPushButton, QLabel


class Sidebar(QFrame):
    pageSelected = Signal(str)
    createRequested = Signal()

    _PAGES = (
        ("Inicio", "⌂"),
        ("Todos los documentos", "▤"),
        ("Prompts", "✦"),
        ("Respuestas", "↳"),
        ("Soluciones", "✓"),
        ("Incidencias", "⚑"),
        ("Categorías", "▦"),
        ("Favoritos", "★"),
        ("Etiquetas", "◇"),
        ("Historial", "◷"),
        ("Papelera", "▱"),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setMinimumWidth(178)
        self.setMaximumWidth(250)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 20, 14, 16)
        layout.setSpacing(6)

        brand = QLabel("DMSPulse")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        subtitle = QLabel("Biblioteca técnica local")
        subtitle.setObjectName("muted")
        layout.addWidget(subtitle)
        layout.addSpacing(18)

        create_button = QPushButton("＋   Nuevo documento")
        create_button.setObjectName("primaryButton")
        create_button.setMinimumHeight(40)
        create_button.clicked.connect(self.createRequested)
        layout.addWidget(create_button)
        layout.addSpacing(14)

        self._buttons: dict[str, QPushButton] = {}
        for page, icon in self._PAGES:
            button = QPushButton(f"{icon}   {page}")
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, name=page: self._select(name))
            layout.addWidget(button)
            self._buttons[page] = button

        layout.addStretch(1)
        settings_button = QPushButton("⚙   Configuración")
        settings_button.setObjectName("navButton")
        settings_button.clicked.connect(lambda: self._select("Configuración"))
        layout.addWidget(settings_button)
        self._select("Inicio")

    def _select(self, page: str) -> None:
        for name, button in self._buttons.items():
            button.setChecked(name == page)
        self.pageSelected.emit(page)
