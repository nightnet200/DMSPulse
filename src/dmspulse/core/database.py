"""Inicialización y ciclo de vida de la base de datos SQLite."""

from __future__ import annotations

import sqlite3
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Self
from uuid import uuid4

from dmspulse.core.paths import get_database_path

SCHEMA_VERSION = 1
DATABASE_TIMEOUT_SECONDS = 5.0

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    title_key TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL DEFAULT '',
    content_type TEXT NOT NULL,
    problem TEXT NOT NULL DEFAULT '',
    prompt TEXT NOT NULL DEFAULT '',
    response TEXT NOT NULL DEFAULT '',
    solution TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Sin clasificar',
    subcategory TEXT NOT NULL DEFAULT '',
    application TEXT NOT NULL DEFAULT '',
    technologies TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(technologies) AND json_type(technologies) = 'array'),
    operating_system TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(tags) AND json_type(tags) = 'array'),
    keywords TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(keywords) AND json_type(keywords) = 'array'),
    rating INTEGER NOT NULL DEFAULT 0 CHECK (rating BETWEEN 0 AND 5),
    validated INTEGER NOT NULL DEFAULT 0 CHECK (validated IN (0, 1)),
    observations TEXT NOT NULL DEFAULT '',
    is_favorite INTEGER NOT NULL DEFAULT 0 CHECK (is_favorite IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    schema_version INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_documents_category
    ON documents(category);
CREATE INDEX IF NOT EXISTS idx_documents_title_key
    ON documents(title_key);
CREATE INDEX IF NOT EXISTS idx_documents_content_hash
    ON documents(content_hash);
CREATE INDEX IF NOT EXISTS idx_documents_content_type
    ON documents(content_type);
CREATE INDEX IF NOT EXISTS idx_documents_updated_at
    ON documents(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_created_at
    ON documents(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_documents_deleted_at
    ON documents(deleted_at);
CREATE INDEX IF NOT EXISTS idx_documents_favorite
    ON documents(is_favorite) WHERE is_favorite = 1;

CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    searched_at TEXT NOT NULL,
    result_count INTEGER NOT NULL CHECK (result_count >= 0)
);
CREATE INDEX IF NOT EXISTS idx_search_history_searched_at
    ON search_history(searched_at DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    title,
    problem,
    prompt,
    response,
    solution,
    keywords,
    tags,
    content='documents',
    content_rowid='rowid',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS documents_fts_insert
AFTER INSERT ON documents BEGIN
    INSERT INTO documents_fts(rowid, title, problem, prompt, response, solution, keywords, tags)
    VALUES (new.rowid, new.title, new.problem, new.prompt, new.response, new.solution,
            new.keywords, new.tags);
END;

CREATE TRIGGER IF NOT EXISTS documents_fts_update
AFTER UPDATE ON documents BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, title, problem, prompt, response,
                              solution, keywords, tags)
    VALUES ('delete', old.rowid, old.title, old.problem, old.prompt, old.response,
            old.solution, old.keywords, old.tags);
    INSERT INTO documents_fts(rowid, title, problem, prompt, response, solution, keywords, tags)
    VALUES (new.rowid, new.title, new.problem, new.prompt, new.response, new.solution,
            new.keywords, new.tags);
END;

CREATE TRIGGER IF NOT EXISTS documents_fts_delete
AFTER DELETE ON documents BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, title, problem, prompt, response,
                              solution, keywords, tags)
    VALUES ('delete', old.rowid, old.title, old.problem, old.prompt, old.response,
            old.solution, old.keywords, old.tags);
END;

PRAGMA user_version = 1;
"""


class Database:
    """Una conexión SQLite; crear una instancia por hilo de trabajo."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None and str(path) != ":memory:" else path
        database_target = str(self.path) if self.path is not None else str(get_database_path())
        if database_target != ":memory:":
            Path(database_target).parent.mkdir(parents=True, exist_ok=True)

        self.connection = sqlite3.connect(
            database_target,
            timeout=DATABASE_TIMEOUT_SECONDS,
            isolation_level=None,
        )
        self.connection.row_factory = sqlite3.Row
        self._initialized = False
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute("PRAGMA journal_mode = WAL")

    def initialize(self) -> None:
        """Crea el esquema inicial de forma idempotente y transaccional."""
        current_version = int(self.connection.execute("PRAGMA user_version").fetchone()[0])
        if current_version > SCHEMA_VERSION:
            raise RuntimeError(
                f"La base de datos usa el esquema {current_version}, "
                f"pero esta versión solo admite hasta {SCHEMA_VERSION}."
            )

        try:
            self.connection.executescript(f"BEGIN IMMEDIATE;\n{_SCHEMA_SQL}\nCOMMIT;")
        except sqlite3.Error:
            if self.connection.in_transaction:
                self.connection.rollback()
            raise
        self._initialized = True

    def ensure_initialized(self) -> None:
        """Inicializa una vez por conexión al construir los servicios."""
        if not self._initialized:
            self.initialize()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Agrupa varias escrituras en una transacción inmediata."""
        if self.connection.in_transaction:
            raise RuntimeError("No se permiten transacciones anidadas en Database.")
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield self.connection
        except BaseException:
            self.connection.rollback()
            raise
        else:
            self.connection.commit()

    def copy_to(self, destination_path: str | Path) -> Path:
        """Crea una copia SQLite íntegra en una ruta que todavía no exista."""
        if self.path == ":memory:":
            raise ValueError("No se puede migrar una base de datos en memoria.")
        destination = Path(destination_path).expanduser().resolve()
        current_path = Path(self.path) if self.path is not None else get_database_path()
        if destination == current_path.resolve():
            raise ValueError("La ruta de destino coincide con la base actual.")
        if destination.exists():
            raise FileExistsError(f"Ya existe una base de datos en {destination}.")

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
        copied = sqlite3.connect(str(temporary), timeout=DATABASE_TIMEOUT_SECONDS)
        try:
            self.connection.backup(copied)
            copied.execute("PRAGMA journal_mode = DELETE")
            integrity = copied.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise sqlite3.DatabaseError(f"La copia no superó integrity_check: {integrity}")
            copied.close()
            os.rename(temporary, destination)
        except BaseException:
            if copied:
                copied.close()
            temporary.unlink(missing_ok=True)
            raise
        return destination

    def close(self) -> None:
        """Cierra la conexión SQLite."""
        self.connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.close()
