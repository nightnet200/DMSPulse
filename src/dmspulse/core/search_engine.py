"""Búsqueda paginada en SQLite FTS5 con filtros combinables."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from dmspulse.core.database import Database
from dmspulse.models.document import Document, utc_now

_MAX_SEARCH_HISTORY = 50
_SORT_COLUMNS = {
    "created_at": "d.created_at",
    "updated_at": "d.updated_at",
    "title": "d.title COLLATE NOCASE",
    "rating": "d.rating",
}


@dataclass(frozen=True, slots=True)
class SearchFilters:
    """Filtros opcionales que se aplican conjuntamente a los resultados."""

    category: str | None = None
    content_type: str | None = None
    application: str | None = None
    operating_system: str | None = None
    technologies: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    validated: bool | None = None
    favorites_only: bool = False
    include_deleted: bool = False
    only_deleted: bool = False
    minimum_rating: int | None = None


@dataclass(frozen=True, slots=True)
class SearchResult:
    document: Document
    score: float
    excerpt: str


@dataclass(frozen=True, slots=True)
class SearchResponse:
    query: str
    total: int
    results: tuple[SearchResult, ...] = field(default_factory=tuple)
    limit: int = 50
    offset: int = 0


class SearchEngine:
    """Consulta FTS5 y carga únicamente la página solicitada."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.database.ensure_initialized()

    def search(
        self,
        query: str = "",
        filters: SearchFilters | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "relevance",
        descending: bool = True,
    ) -> SearchResponse:
        if limit < 1 or limit > 1000 or offset < 0:
            raise ValueError("limit debe estar entre 1 y 1000; offset no puede ser negativo.")
        if sort_by != "relevance" and sort_by not in _SORT_COLUMNS:
            raise ValueError(f"Ordenación no admitida: {sort_by}")

        filters = filters or SearchFilters()
        clean_query = query.strip()
        fts_query = self._build_fts_query(clean_query)
        clauses: list[str] = []
        parameters: list[object] = []
        if filters.only_deleted:
            clauses.append("d.deleted_at IS NOT NULL")
        elif not filters.include_deleted:
            clauses.append("d.deleted_at IS NULL")
        if fts_query:
            clauses.append("documents_fts MATCH ?")
            parameters.append(fts_query)

        self._add_text_filter(clauses, parameters, "d.category", filters.category)
        self._add_text_filter(clauses, parameters, "d.content_type", filters.content_type)
        self._add_text_filter(clauses, parameters, "d.application", filters.application)
        self._add_text_filter(clauses, parameters, "d.operating_system", filters.operating_system)
        self._add_json_filter(clauses, parameters, "d.technologies", filters.technologies)
        self._add_json_filter(clauses, parameters, "d.tags", filters.tags)
        if filters.validated is not None:
            clauses.append("d.validated = ?")
            parameters.append(int(filters.validated))
        if filters.favorites_only:
            clauses.append("d.is_favorite = 1")
        if filters.minimum_rating is not None:
            if not 0 <= filters.minimum_rating <= 5:
                raise ValueError("minimum_rating debe estar entre 0 y 5.")
            clauses.append("d.rating >= ?")
            parameters.append(filters.minimum_rating)

        from_sql = "documents d"
        if fts_query:
            from_sql += " JOIN documents_fts ON documents_fts.rowid = d.rowid"
        where_sql = " WHERE " + " AND ".join(clauses) if clauses else ""
        total = self.database.connection.execute(
            f"SELECT COUNT(*) FROM {from_sql}{where_sql}", parameters
        ).fetchone()[0]

        if fts_query:
            order_sql = "bm25(documents_fts) ASC, d.updated_at DESC"
            excerpt_sql = "snippet(documents_fts, -1, '⟦', '⟧', ' … ', 18)"
        else:
            column = _SORT_COLUMNS.get(sort_by, "d.updated_at")
            direction = "DESC" if descending else "ASC"
            order_sql = f"{column} {direction}, d.id"
            excerpt_sql = "''"

        rows = self.database.connection.execute(
            f"""SELECT d.*, {('bm25(documents_fts)' if fts_query else '0.0')} AS score,
                       {excerpt_sql} AS excerpt
                FROM {from_sql}{where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?""",
            (*parameters, limit, offset),
        ).fetchall()

        results = []
        for row in rows:
            document = Document.from_row(row)
            excerpt = row["excerpt"] or self._fallback_excerpt(document)
            results.append(SearchResult(document, float(row["score"]), excerpt))
        return SearchResponse(clean_query, int(total), tuple(results), limit, offset)

    def record_search(self, query: str, result_count: int) -> None:
        """Guarda una búsqueda explícita y conserva solo el historial reciente."""
        clean_query = query.strip()
        if not clean_query:
            return
        if result_count < 0:
            raise ValueError("result_count no puede ser negativo.")
        with self.database.transaction() as connection:
            connection.execute("DELETE FROM search_history WHERE query = ? COLLATE NOCASE", (clean_query,))
            connection.execute(
                "INSERT INTO search_history(query, searched_at, result_count) VALUES (?, ?, ?)",
                (clean_query, utc_now(), result_count),
            )
            connection.execute(
                """DELETE FROM search_history WHERE id NOT IN (
                       SELECT id FROM search_history ORDER BY id DESC LIMIT ?
                   )""",
                (_MAX_SEARCH_HISTORY,),
            )

    def recent_searches(self, limit: int = 10) -> list[tuple[str, str, int]]:
        if not 1 <= limit <= _MAX_SEARCH_HISTORY:
            raise ValueError(f"limit debe estar entre 1 y {_MAX_SEARCH_HISTORY}.")
        rows = self.database.connection.execute(
            "SELECT query, searched_at, result_count FROM search_history "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [(row["query"], row["searched_at"], row["result_count"]) for row in rows]

    def category_counts(self) -> list[tuple[str, int]]:
        """Categorías en uso con el número de documentos activos."""
        rows = self.database.connection.execute(
            "SELECT category, COUNT(*) AS total FROM documents "
            "WHERE deleted_at IS NULL GROUP BY category ORDER BY total DESC, category COLLATE NOCASE"
        ).fetchall()
        return [(row["category"], int(row["total"])) for row in rows]

    def tag_counts(self, limit: int = 200) -> list[tuple[str, int]]:
        """Etiquetas más usadas en documentos activos."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit debe estar entre 1 y 1000.")
        rows = self.database.connection.execute(
            """SELECT lower(tag.value) AS name, COUNT(*) AS total
               FROM documents d, json_each(d.tags) AS tag
               WHERE d.deleted_at IS NULL
               GROUP BY lower(tag.value)
               ORDER BY total DESC, name
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [(row["name"], int(row["total"])) for row in rows]

    @staticmethod
    def _build_fts_query(query: str) -> str:
        terms = re.findall(r"\w+", query, flags=re.UNICODE)
        return " AND ".join(f'"{term}"' for term in terms)

    @staticmethod
    def _add_text_filter(
        clauses: list[str], parameters: list[object], column: str, value: str | None
    ) -> None:
        if value:
            clauses.append(f"{column} = ? COLLATE NOCASE")
            parameters.append(value)

    @staticmethod
    def _add_json_filter(
        clauses: list[str], parameters: list[object], column: str, values: tuple[str, ...]
    ) -> None:
        clean_values = tuple(value for value in values if value)
        if clean_values:
            placeholders = ", ".join("?" for _ in clean_values)
            clauses.append(
                f"EXISTS (SELECT 1 FROM json_each({column}) "
                f"WHERE value COLLATE NOCASE IN ({placeholders}))"
            )
            parameters.extend(clean_values)

    @staticmethod
    def _fallback_excerpt(document: Document) -> str:
        for content in (document.problem, document.solution, document.response, document.prompt):
            if content:
                return content[:220]
        return ""
