import os

import pytest

from dmspulse.core.spelling import SpellingCorrector


def test_spelling_corrector_uses_spanish_dictionary():
    corrector = SpellingCorrector()

    assert not corrector.is_misspelled("servidor")
    assert corrector.is_misspelled("server")
    assert corrector.suggestions("holaa")[0] == "hola"
    assert "python" not in corrector.suggestions("pythno")


def test_spelling_corrector_skips_technical_identifiers_and_acronyms():
    corrector = SpellingCorrector()

    assert corrector.find_misspellings("Holaa PySide6 HTTP GitHub") == [("Holaa", 0, 5)]


def test_spelling_corrector_honors_ignored_words():
    corrector = SpellingCorrector()

    assert corrector.find_misspellings("holaa holaa", ignored_words={"Holaa"}) == []


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtGui import QTextCharFormat  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from dmspulse.gui.spell_check_text_edit import SpellCheckTextEdit  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_text_editor_underlines_typos_and_can_ignore_them(qapp):
    editor = SpellCheckTextEdit(corrector=SpellingCorrector())
    editor.setPlainText("holaa hola")
    editor._refresh_spell_check()

    selections = editor.extraSelections()
    assert len(selections) == 1
    assert selections[0].cursor.selectedText() == "holaa"
    assert (
        selections[0].format.underlineStyle()
        == QTextCharFormat.UnderlineStyle.SpellCheckUnderline
    )

    editor._ignore_word("holaa")
    assert editor.extraSelections() == []
    editor.close()


def test_text_editor_checks_automatically_while_typing(qapp):
    editor = SpellCheckTextEdit(corrector=SpellingCorrector())
    QTest.keyClicks(editor, "holaa")
    QTest.qWait(250)
    assert [selection.cursor.selectedText() for selection in editor.extraSelections()] == ["holaa"]
    editor.close()


def test_text_editor_can_replace_a_misspelled_word(qapp):
    editor = SpellCheckTextEdit(corrector=SpellingCorrector())
    editor.setPlainText("holaa mundo")

    editor._replace_range(0, 5, "hola")

    assert editor.toPlainText() == "hola mundo"
    editor.close()
