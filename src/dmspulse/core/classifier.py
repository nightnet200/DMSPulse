"""Clasificación conservadora y totalmente local basada en reglas JSON."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

from dmspulse.core.configuration import ConfigurationStore
from dmspulse.models.document import Document

_STOP_WORDS = frozenset(
    "a al algo algunas algunos ante antes como con contra cual cuando de del desde donde "
    "durante e el ella ellas ellos en entre era es esa esas ese eso esos esta estaba estas "
    "este esto estos fue ha hacia hasta hay la las le les lo los más me mi mis mucho muy "
    "no nos o para pero por porque que se sin sobre su sus te tu tus un una unas uno unos "
    "y ya the a an and are as at be by for from has have in into is it of on or that the "
    "to was were will with error fallo problema solución solucion paso pasos please help".split()
)


@dataclass(frozen=True, slots=True)
class ClassificationSuggestion:
    category: str = "Sin clasificar"
    subcategory: str = ""
    application: str = ""
    technologies: tuple[str, ...] = ()
    operating_system: str = ""
    tags: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    content_type: str = "note"
    confidence: float = 0.0
    matched_rules: tuple[str, ...] = field(default_factory=tuple)


class Classifier:
    """Propone metadatos y guarda correcciones para mejorar reglas futuras."""

    def __init__(self, configuration: ConfigurationStore | None = None) -> None:
        self.configuration = configuration or ConfigurationStore()

    def classify_text(self, text: str, *, title: str = "") -> ClassificationSuggestion:
        combined_text = f"{title}\n{text}"
        normalized = self._normalize_for_matching(combined_text)
        config = self.configuration.load("classification_rules.json")
        category_scores: Counter[str] = Counter()
        matched: list[tuple[float, dict, list[str]]] = []

        for rule in config["rules"]:
            matched_keywords = [
                keyword
                for keyword in rule.get("keywords", [])
                if self._contains_phrase(normalized, keyword)
            ]
            if not matched_keywords:
                continue
            weight = float(rule.get("weight", 1.0))
            score = weight * len(matched_keywords)
            category = rule["category"].strip()
            category_scores[category] += score
            matched.append((score, rule, matched_keywords))

        keywords = tuple(self._extract_keywords(normalized))
        content_type = self._detect_content_type(normalized)
        if not category_scores:
            return ClassificationSuggestion(keywords=keywords, content_type=content_type)

        ranked_categories = category_scores.most_common()
        category, top_score = ranked_categories[0]
        total_score = sum(category_scores.values())
        confidence = top_score / total_score if total_score else 0.0
        if confidence < float(config["minimum_confidence"]):
            return ClassificationSuggestion(
                keywords=keywords,
                content_type=content_type,
                confidence=confidence,
                matched_rules=tuple(rule.get("id", "") for _, rule, _ in matched),
            )

        winning_rules = [entry for entry in matched if entry[1]["category"].strip() == category]
        winning_rules.sort(key=lambda entry: entry[0], reverse=True)
        best_rule = winning_rules[0][1]
        return ClassificationSuggestion(
            category=category,
            subcategory=best_rule.get("subcategory", ""),
            application=best_rule.get("application", ""),
            technologies=self._unique_from_rules(winning_rules, "technologies"),
            operating_system=best_rule.get("operating_system", ""),
            tags=self._unique_from_rules(winning_rules, "tags"),
            keywords=keywords,
            content_type=content_type,
            confidence=confidence,
            matched_rules=tuple(entry[1].get("id", "") for entry in winning_rules),
        )

    def classify_document(self, document: Document) -> ClassificationSuggestion:
        fields = (document.title, document.problem, document.prompt, document.response,
                  document.solution, document.observations)
        suggestion = self.classify_text("\n".join(fields), title=document.title)
        if document.solution:
            content_type = "solution"
        elif document.prompt:
            content_type = "prompt"
        elif document.response:
            content_type = "response"
        elif document.problem:
            content_type = "incident"
        else:
            content_type = suggestion.content_type
        return ClassificationSuggestion(
            category=suggestion.category,
            subcategory=suggestion.subcategory,
            application=suggestion.application,
            technologies=suggestion.technologies,
            operating_system=suggestion.operating_system,
            tags=suggestion.tags,
            keywords=suggestion.keywords,
            content_type=content_type,
            confidence=suggestion.confidence,
            matched_rules=suggestion.matched_rules,
        )

    def learn_from_correction(
        self, text: str, category: str, *, subcategory: str = ""
    ) -> bool:
        """Persiste una regla de refuerzo para una corrección aún no aprendida."""
        category = category.strip()
        if not category:
            raise ValueError("La categoría corregida no puede estar vacía.")
        normalized = self._normalize_for_matching(text)
        terms = self._extract_keywords(normalized)
        if not terms:
            return False
        phrase = " ".join(terms[:3])
        config = self.configuration.load("classification_rules.json")
        rule_id = "learned-" + hashlib.sha256(f"{category}:{phrase}".encode("utf-8")).hexdigest()[:12]
        if any(rule.get("id") == rule_id for rule in config["rules"]):
            return False
        config["rules"].append(
            {
                "id": rule_id,
                "category": category,
                "subcategory": subcategory.strip(),
                "keywords": [phrase],
                "weight": 1.5,
            }
        )
        self.configuration.save("classification_rules.json", config)
        return True

    @staticmethod
    def _normalize_for_matching(text: str) -> str:
        decomposed = unicodedata.normalize("NFKD", text).casefold()
        without_diacritics = "".join(char for char in decomposed if not unicodedata.combining(char))
        return re.sub(r"\s+", " ", without_diacritics).strip()

    @classmethod
    def _contains_phrase(cls, normalized_text: str, phrase: str) -> bool:
        normalized_phrase = cls._normalize_for_matching(phrase)
        return bool(normalized_phrase) and re.search(
            rf"(?<!\w){re.escape(normalized_phrase)}(?!\w)", normalized_text
        ) is not None

    @staticmethod
    def _extract_keywords(text: str, limit: int = 8) -> list[str]:
        terms = re.findall(r"[\w-]{3,}", text, flags=re.UNICODE)
        filtered = [term for term in terms if term not in _STOP_WORDS and not term.isdigit()]
        counts = Counter(filtered)
        first_position = {term: filtered.index(term) for term in counts}
        ordered = sorted(counts, key=lambda term: (-counts[term], first_position[term]))
        return ordered[:limit]

    @staticmethod
    def _unique_from_rules(rules: Iterable[tuple[float, dict, list[str]]], key: str) -> tuple[str, ...]:
        values: dict[str, str] = {}
        for _, rule, _ in rules:
            for value in rule.get(key, []):
                if isinstance(value, str) and value.strip():
                    values.setdefault(value.casefold(), value.strip())
        return tuple(values.values())

    @staticmethod
    def _detect_content_type(text: str) -> str:
        if re.search(r"\b(actua como|eres un|you are|act as|prompt)\b", text):
            return "prompt"
        if re.search(r"\b(error|fallo|incidencia|exception|traceback|no inicia)\b", text):
            return "incident"
        if re.search(r"\b(solucion|arreglo|pasos para|fix|resolved)\b", text):
            return "solution"
        if re.search(r"\b(respuesta|response|resultado)\b", text):
            return "response"
        return "note"
