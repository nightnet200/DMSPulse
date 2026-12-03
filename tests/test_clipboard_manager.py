import pytest

from dmspulse.core.clipboard_manager import ClipboardManager
from dmspulse.models import Document


class FakeClipboard:
    def __init__(self, value=""):
        self.value = value

    def text(self):
        return self.value

    def setText(self, text):
        self.value = text


def test_clipboard_copy_paste_and_document_sections():
    clipboard = FakeClipboard("prompt pegado")
    assert ClipboardManager.read_text(clipboard) == "prompt pegado"
    ClipboardManager.copy_text(clipboard, "respuesta")
    assert ClipboardManager.read_text(clipboard) == "respuesta"

    document = Document(title="Prueba", prompt="prompt", solution="pasos")
    assert ClipboardManager.document_text(document, "prompt") == "prompt"
    assert "## Solución" in ClipboardManager.document_text(document)
    with pytest.raises(ValueError):
        ClipboardManager.document_text(document, "invalid")