"""Modelo de dominio y serialización del documento técnico."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import UUID, uuid4


def utc_now() -> str:
    """Fecha UTC ISO-8601 con precisión de segundos."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_text(value: str) -> str:
    """Normaliza texto para comparación, sin alterar el contenido guardado."""
    return re.sub(r"\s+", " ", value.casefold()).strip()


@dataclass(slots=True)
class Document:
    """Contenido técnico y metadatos asociados a una incidencia."""

    id: str = field(default_factory=lambda: str(uuid4()))
    title: str = ""
    content_type: str = "note"
    problem: str = ""
    prompt: str = ""
    response: str = ""
    solution: str = ""
    category: str = "Sin clasificar"
    subcategory: str = ""
    application: str = ""
    technologies: list[str] = field(default_factory=list)
    operating_system: str = ""
    tags: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    rating: int = 0
    validated: bool = False
    observations: str = ""
    is_favorite: bool = False
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    deleted_at: str | None = None
    schema_version: int = 1

    def __post_init__(self) -> None:
        try:
            self.id = str(UUID(self.id))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError("El identificador debe ser un UUID válido.") from error

        string_fields = (
            "title", "content_type", "problem", "prompt", "response", "solution",
            "category", "subcategory", "application", "operating_system", "observations",
            "created_at", "updated_at",
        )
        for field_name in string_fields:
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise TypeError(f"{field_name} debe ser texto.")
            setattr(self, field_name, value.strip())

        self.title = self.title or self._suggest_title()
        if not self.title:
            raise ValueError("El documento debe contener un título o algún contenido.")
        if not self.content_type:
            self.content_type = "note"
        if not self.category:
            self.category = "Sin clasificar"

        if not isinstance(self.rating, int) or isinstance(self.rating, bool) or not 0 <= self.rating <= 5:
            raise ValueError("La valoración debe ser un entero entre 0 y 5.")

        for field_name in ("technologies", "tags", "keywords"):
            values = getattr(self, field_name)
            if not isinstance(values, (list, tuple)) or any(not isinstance(item, str) for item in values):
                raise TypeError(f"{field_name} debe ser una lista de textos.")
            setattr(self, field_name, list(dict.fromkeys(item.strip() for item in values if item.strip())))

        if self.deleted_at is not None and not isinstance(self.deleted_at, str):
            raise TypeError("deleted_at debe ser texto o None.")

    def _suggest_title(self) -> str:
        for content in (self.prompt, self.response, self.solution, self.problem):
            if content:
                return re.sub(r"\s+", " ", content).strip()[:100]
        return ""

    def to_dict(self) -> dict[str, Any]:
        """Devuelve la representación JSON-friendly del documento."""
        return asdict(self)

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Document:
        """Construye un documento desde una fila SQLite."""
        data = dict(row)
        for field_name in ("technologies", "tags", "keywords"):
            data[field_name] = json.loads(data[field_name])
        data["validated"] = bool(data["validated"])
        data["is_favorite"] = bool(data["is_favorite"])
        data.pop("title_key", None)
        data.pop("content_hash", None)
        data.pop("score", None)
        data.pop("excerpt", None)
        return cls(**data)
