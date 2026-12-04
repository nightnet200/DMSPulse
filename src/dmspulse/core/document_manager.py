"""Operaciones CRUD, papelera lógica y detección de duplicados."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

from dmspulse.core.database import Database
from dmspulse.models.document import Document, normalize_text, utc_now

_DUPLICATE_SIMILARITY_THRESHOLD = 0.72
_MAX_CANDIDATES = 100


class DocumentNotFoundError(LookupError):
    """El documento solicitado no existe o está en la papelera."""


@dataclass(frozen=True, slots=True)
class DuplicateMatch:
    """Coincidencia que permite avisar sin bloquear el guardado."""

    document_id: str
    title: str
    exact: bool
    similarity: float
    matched_on: tuple[str, ...]


class DocumentManager:
    """Gestiona documentos usando una conexión SQLite del mismo hilo."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.database.ensure_initialized()

    def create(self, document: Document) -> Document:
        """Guarda un documento; las coincidencias nunca impiden guardarlo."""
        title_key, content_hash = self._fingerprints(document)
        values = self._storage_values(document, title_key, content_hash)
        with self.database.transaction() as connection:
            connection.execute(
                """INSERT INTO documents (
                    id, title, title_key, content_hash, content_type, problem, prompt,
                    response, solution, category, subcategory, application, technologies,
                    operating_system, tags, keywords, rating, validated, observations,
                    is_favorite, created_at, updated_at, deleted_at, schema_version
                ) VALUES (
                    :id, :title, :title_key, :content_hash, :content_type, :problem, :prompt,
                    :response, :solution, :category, :subcategory, :application, :technologies,
                    :operating_system, :tags, :keywords, :rating, :validated, :observations,
                    :is_favorite, :created_at, :updated_at, :deleted_at, :schema_version
                )""",
                values,
            )
        return document

    def get(self, document_id: str, *, include_deleted: bool = False) -> Document | None:
        query = "SELECT * FROM documents WHERE id = ?"
        parameters: tuple[str, ...] = (document_id,)
        if not include_deleted:
            query += " AND deleted_at IS NULL"
        row = self.database.connection.execute(query, parameters).fetchone()
        return Document.from_row(row) if row is not None else None

    def list_documents(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> list[Document]:
        if limit < 1 or offset < 0:
            raise ValueError("limit debe ser positivo y offset no puede ser negativo.")
        where = "" if include_deleted else "WHERE deleted_at IS NULL"
        rows = self.database.connection.execute(
            f"SELECT * FROM documents {where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [Document.from_row(row) for row in rows]

    def update(self, document: Document) -> Document:
        """Actualiza todos los campos y conserva la fecha de creación original."""
        existing = self.get(document.id, include_deleted=True)
        if existing is None or existing.deleted_at is not None:
            raise DocumentNotFoundError(document.id)
        updated = replace(document, created_at=existing.created_at, updated_at=utc_now())
        title_key, content_hash = self._fingerprints(updated)
        values = self._storage_values(updated, title_key, content_hash)
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """UPDATE documents SET
                    title = :title, title_key = :title_key, content_hash = :content_hash,
                    content_type = :content_type, problem = :problem, prompt = :prompt,
                    response = :response, solution = :solution, category = :category,
                    subcategory = :subcategory, application = :application,
                    technologies = :technologies, operating_system = :operating_system,
                    tags = :tags, keywords = :keywords, rating = :rating,
                    validated = :validated, observations = :observations,
                    is_favorite = :is_favorite, updated_at = :updated_at,
                    schema_version = :schema_version
                WHERE id = :id AND deleted_at IS NULL""",
                values,
            )
            if cursor.rowcount != 1:
                raise DocumentNotFoundError(document.id)
        return updated

    def soft_delete(self, document_id: str) -> None:
        """Envía un documento a la papelera sin eliminar sus datos."""
        cursor = self.database.connection.execute(
            "UPDATE documents SET deleted_at = ?, updated_at = ? "
            "WHERE id = ? AND deleted_at IS NULL",
            (utc_now(), utc_now(), document_id),
        )
        if cursor.rowcount != 1:
            raise DocumentNotFoundError(document_id)

    def restore(self, document_id: str) -> Document:
        """Restaura un documento de la papelera."""
        cursor = self.database.connection.execute(
            "UPDATE documents SET deleted_at = NULL, updated_at = ? "
            "WHERE id = ? AND deleted_at IS NOT NULL",
            (utc_now(), document_id),
        )
        if cursor.rowcount != 1:
            raise DocumentNotFoundError(document_id)
        restored = self.get(document_id)
        assert restored is not None
        return restored

    def permanently_delete(self, document_id: str) -> None:
        """Elimina físicamente solo un documento que ya está en la papelera."""
        cursor = self.database.connection.execute(
            "DELETE FROM documents WHERE id = ? AND deleted_at IS NOT NULL",
            (document_id,),
        )
        if cursor.rowcount != 1:
            raise DocumentNotFoundError(document_id)

    def find_duplicates(self, candidate: Document) -> list[DuplicateMatch]:
        """Encuentra duplicados exactos y posibles coincidencias sin modificar datos."""
        title_key, content_hash = self._fingerprints(candidate)
        rows_by_id: dict[str, sqlite3.Row] = {}
        exact_rows = self.database.connection.execute(
            "SELECT * FROM documents WHERE content_hash = ? AND deleted_at IS NULL LIMIT 20",
            (content_hash,),
        ).fetchall()
        for row in exact_rows:
            rows_by_id[row["id"]] = row

        terms = list(dict.fromkeys(re.findall(r"\w+", title_key, flags=re.UNICODE)))[:8]
        if terms:
            match_query = " OR ".join(f'"{term.replace(chr(34), chr(34) * 2)}"' for term in terms)
            try:
                possible_rows = self.database.connection.execute(
                    """SELECT documents.* FROM documents
                       JOIN documents_fts ON documents_fts.rowid = documents.rowid
                       WHERE documents_fts MATCH ? AND documents.deleted_at IS NULL
                       LIMIT ?""",
                    (match_query, _MAX_CANDIDATES),
                ).fetchall()
                for row in possible_rows:
                    rows_by_id[row["id"]] = row
            except sqlite3.OperationalError:
                # FTS5 puede no estar disponible en otra compilación de SQLite.
                pass

        matches: list[DuplicateMatch] = []
        candidate_text = self._comparison_text(candidate)
        for row in rows_by_id.values():
            exact = row["content_hash"] == content_hash
            existing_text = normalize_text(" ".join(
                row[field_name] for field_name in ("title", "problem", "prompt", "response", "solution")
            ))
            similarity = SequenceMatcher(
                None, candidate_text[:2000], existing_text[:2000], autojunk=False
            ).ratio()
            title_match = row["title_key"] == title_key
            if exact or title_match or similarity >= _DUPLICATE_SIMILARITY_THRESHOLD:
                reasons = tuple(
                    reason
                    for reason, matched in (
                        ("contenido exacto", exact),
                        ("título", title_match),
                        ("contenido similar", similarity >= _DUPLICATE_SIMILARITY_THRESHOLD),
                    )
                    if matched
                )
                matches.append(
                    DuplicateMatch(row["id"], row["title"], exact, similarity, reasons)
                )

        return sorted(matches, key=lambda match: (not match.exact, -match.similarity, match.title))

    @staticmethod
    def _comparison_text(document: Document) -> str:
        fields = (document.title, document.problem, document.prompt, document.response, document.solution)
        return normalize_text(" ".join(fields))

    @classmethod
    def _fingerprints(cls, document: Document) -> tuple[str, str]:
        title_key = normalize_text(unicodedata.normalize("NFKC", document.title))
        canonical_parts = (
            normalize_text(unicodedata.normalize("NFKC", getattr(document, name)))
            for name in ("title", "problem", "prompt", "response", "solution")
        )
        canonical_content = "\x1f".join(canonical_parts)
        return title_key, hashlib.sha256(canonical_content.encode("utf-8")).hexdigest()

    @staticmethod
    def _storage_values(
        document: Document, title_key: str, content_hash: str
    ) -> dict[str, object]:
        values = document.to_dict()
        for field_name in ("technologies", "tags", "keywords"):
            values[field_name] = json.dumps(values[field_name], ensure_ascii=False)
        values["validated"] = int(document.validated)
        values["is_favorite"] = int(document.is_favorite)
        values["title_key"] = title_key
        values["content_hash"] = content_hash
        return values
