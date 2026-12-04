from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from dmspulse.core.database import Database, SCHEMA_VERSION

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "config_name",
    ("settings.json", "categories.json", "classification_rules.json"),
)
def test_default_config_is_valid_versioned_json(config_name):
    config = json.loads((PROJECT_ROOT / "config" / config_name).read_text(encoding="utf-8"))

    assert config["schema_version"] == 1


def test_initializes_schema_and_is_idempotent(tmp_path):
    database_path = tmp_path / "nested" / "dmspulse.db"
    with Database(database_path) as database:
        database.initialize()
        database.initialize()

        version = database.connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in database.connection.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            )
        }

    assert version == SCHEMA_VERSION
    assert "documents" in tables
    assert "documents_fts" in tables


def test_services_initialize_schema_only_once_per_connection(tmp_path):
    from dmspulse.core.backup_manager import BackupManager
    from dmspulse.core.document_manager import DocumentManager
    from dmspulse.core.search_engine import SearchEngine

    with Database(tmp_path / "dmspulse.db") as database:
        statements = []
        database.connection.set_trace_callback(statements.append)
        DocumentManager(database)
        SearchEngine(database)
        BackupManager(database, tmp_path / "backups")
        begins = [sql for sql in statements if sql.strip().upper() == "BEGIN IMMEDIATE;"]
        assert len(begins) == 1


def test_fts_tracks_insert_update_and_delete(tmp_path):
    with Database(tmp_path / "dmspulse.db") as database:
        database.initialize()
        database.connection.execute(
            """INSERT INTO documents (id, title, content_type, solution, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("doc-1", "Conexión", "solution", "proxy naranja", "2026-01-01", "2026-01-01"),
        )

        matches = database.connection.execute(
            "SELECT rowid FROM documents_fts WHERE documents_fts MATCH ?", ("naranja",)
        ).fetchall()
        assert len(matches) == 1
        assert database.connection.execute(
            "SELECT count(*) FROM documents_fts WHERE documents_fts MATCH ?", ("conexion",)
        ).fetchone()[0] == 1

        database.connection.execute(
            "UPDATE documents SET solution = ? WHERE id = ?", ("proxy violeta", "doc-1")
        )
        assert database.connection.execute(
            "SELECT count(*) FROM documents_fts WHERE documents_fts MATCH ?", ("naranja",)
        ).fetchone()[0] == 0
        assert database.connection.execute(
            "SELECT count(*) FROM documents_fts WHERE documents_fts MATCH ?", ("violeta",)
        ).fetchone()[0] == 1

        database.connection.execute("DELETE FROM documents WHERE id = ?", ("doc-1",))
        assert database.connection.execute(
            "SELECT count(*) FROM documents_fts WHERE documents_fts MATCH ?", ("violeta",)
        ).fetchone()[0] == 0


def test_json_fields_are_validated(tmp_path):
    with Database(tmp_path / "dmspulse.db") as database:
        database.initialize()
        with pytest.raises(sqlite3.IntegrityError):
            database.connection.execute(
                """INSERT INTO documents (id, title, content_type, technologies, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                ("doc-1", "Título", "note", "not-json", "2026-01-01", "2026-01-01"),
            )


def test_integrity_check_passes_after_initialization(tmp_path):
    with Database(tmp_path / "dmspulse.db") as database:
        database.initialize()
        result = database.connection.execute("PRAGMA integrity_check").fetchone()[0]

    assert result == "ok"


def test_rejects_database_from_newer_schema(tmp_path):
    with Database(tmp_path / "dmspulse.db") as database:
        database.connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")

        with pytest.raises(RuntimeError, match="esquema"):
            database.initialize()