"""Navegación lateral principal."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

class Sidebar(QFrame):
    pageSelected = Signal(str)
    createRequested = Signal()

    _PAGES = (
        ("Inicio", "⌂"),
        ("Todos los documentos", "▤"),
        ("Prompts", "✦"),
        ("Soluciones", "✓"),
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

        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)
        icon_label = QLabel()
        icon_label.setObjectName("brandIcon")
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
        icon_path = bundle_root / "resources" / "icons" / "dmspulse.svg"
        icon_label.setPixmap(QIcon(str(icon_path)).pixmap(32, 32))
        icon_label.setFixedSize(32, 32)
        brand_row.addWidget(icon_label)

        brand = QLabel("Biblioteca Técnica")
        brand.setObjectName("brand")
        brand.setWordWrap(True)
        brand_row.addWidget(brand, 1)
        layout.addLayout(brand_row)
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
