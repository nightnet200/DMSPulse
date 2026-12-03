"""Funciones de portapapeles desacopladas de cualquier toolkit GUI."""

from __future__ import annotations

from typing import Protocol

from dmspulse.models import Document


class ClipboardAdapter(Protocol):
    def text(self) -> str: ...

    def setText(self, text: str) -> None: ...


class ClipboardManager:
    """Adapta un portapapeles externo; no importa PySide6 en el núcleo."""

    @staticmethod
    def read_text(clipboard: ClipboardAdapter) -> str:
        return clipboard.text()

    @staticmethod
    def copy_text(clipboard: ClipboardAdapter, text: str) -> None:
        clipboard.setText(text)

    @staticmethod
    def document_text(document: Document, section: str = "all") -> str:
        fields = {
            "prompt": ("Prompt original", document.prompt),
            "response": ("Respuesta", document.response),
            "solution": ("Solución", document.solution),
            "problem": ("Incidencia", document.problem),
        }
        if section != "all":
            if section not in fields:
                raise ValueError(f"Sección no admitida: {section}")
            return fields[section][1]
        parts = [f"# {document.title}", f"Categoría: {document.category}"]
        parts.extend(f"## {label}\n{content}" for label, content in fields.values() if content)
        return "\n\n".join(parts)
