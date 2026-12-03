"""Campo de texto con subrayado y sugerencias ortográficas locales."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QContextMenuEvent, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from dmspulse.core.spelling import SpellingCorrector, get_default_corrector


class SpellCheckTextEdit(QPlainTextEdit):
    """Editor multilínea que permite corregir errores desde el menú contextual."""

    def __init__(
        self,
        text: str = "",
        parent=None,
        *,
        corrector: SpellingCorrector | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._corrector = corrector or get_default_corrector()
        self._ignored_words: set[str] = set()
        self._spell_timer = QTimer(self)
        self._spell_timer.setSingleShot(True)
        self._spell_timer.setInterval(180)
        self._spell_timer.timeout.connect(self._refresh_spell_check)
        self.textChanged.connect(self._schedule_spell_check)
        self._refresh_spell_check()

    def _schedule_spell_check(self) -> None:
        self._spell_timer.start()

    @staticmethod
    def _utf16_length(text: str) -> int:
        return len(text.encode("utf-16-le")) // 2

    def _refresh_spell_check(self) -> None:
        text = self.toPlainText()
        misspellings = self._corrector.find_misspellings(text, self._ignored_words)
        selections: list[QTextEdit.ExtraSelection] = []
        format_ = QTextCharFormat()
        format_.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        format_.setUnderlineColor(QColor("#d14b4b"))

        python_position = 0
        qt_position = 0
        for _word, start, end in misspellings:
            qt_position += self._utf16_length(text[python_position:start])
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(self.document())
            selection.cursor.setPosition(qt_position)
            qt_position += self._utf16_length(text[start:end])
            selection.cursor.setPosition(qt_position, QTextCursor.MoveMode.KeepAnchor)
            selection.format = format_
            selections.append(selection)
            python_position = end

        self.setExtraSelections(selections)

    def _replace_range(self, start: int, end: int, replacement: str) -> None:
        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(replacement)
        self.setTextCursor(cursor)

    def _ignore_word(self, word: str) -> None:
        self._ignored_words.add(word.casefold())
        self._refresh_spell_check()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        cursor = self.cursorForPosition(event.pos())
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        word = cursor.selectedText()
        if not word or not self._corrector.is_misspelled(word):
            self.createStandardContextMenu().exec(event.globalPos())
            return

        self.setTextCursor(cursor)
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        menu = self.createStandardContextMenu()
        if menu.actions():
            menu.addSeparator()

        suggestions = self._corrector.suggestions(word)
        if suggestions:
            for suggestion in suggestions:
                action = menu.addAction(f"Corregir a «{suggestion}»")
                action.triggered.connect(
                    lambda _checked=False, value=suggestion, first=start, last=end: self._replace_range(
                        first, last, value
                    )
                )
        else:
            unavailable = menu.addAction("No hay sugerencias")
            unavailable.setEnabled(False)

        menu.addSeparator()
        ignore_action = menu.addAction(f"Ignorar «{word}» en este campo")
        ignore_action.triggered.connect(lambda: self._ignore_word(word))
        menu.exec(event.globalPos())
