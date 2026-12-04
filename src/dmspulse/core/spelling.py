"""Corrector ortográfico local en castellano."""

from __future__ import annotations

import re
from collections.abc import Iterable

from spellchecker import SpellChecker

_WORD_PATTERN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)


class SpellingCorrector:
    """Detecta errores comunes y propone alternativas sin conexión."""

    def __init__(self) -> None:
        self._dictionary = SpellChecker(language="es")

    @staticmethod
    def should_check(word: str) -> bool:
        """Evita marcar siglas, identificadores y palabras demasiado cortas."""
        return (
            len(word) > 2
            and not any(character.isdigit() for character in word)
            and not word.isupper()
            and not any(character.isupper() for character in word[1:])
        )

    def is_misspelled(self, word: str) -> bool:
        if not self.should_check(word):
            return False
        normalized = word.casefold()
        return normalized not in self._dictionary

    def find_misspellings(
        self, text: str, ignored_words: Iterable[str] = ()
    ) -> list[tuple[str, int, int]]:
        ignored = {word.casefold() for word in ignored_words}
        return [
            (match.group(), match.start(), match.end())
            for match in _WORD_PATTERN.finditer(text)
            if match.group().casefold() not in ignored and self.is_misspelled(match.group())
        ]

    def suggestions(self, word: str, limit: int = 5) -> list[str]:
        if limit <= 0 or not self.should_check(word):
            return []

        normalized = word.casefold()
        candidates = self._dictionary.candidates(normalized) or set()
        ordered = sorted(
            candidates,
            key=lambda candidate: self._dictionary.word_frequency[candidate],
            reverse=True,
        )[:limit]
        if word[:1].isupper():
            return [candidate.capitalize() for candidate in ordered]
        return ordered


_default_corrector: SpellingCorrector | None = None


def get_default_corrector() -> SpellingCorrector:
    """Devuelve la instancia compartida para evitar cargar varias veces el diccionario."""
    global _default_corrector
    if _default_corrector is None:
        _default_corrector = SpellingCorrector()
    return _default_corrector
