import sqlite3
import os
from datetime import datetime, timezone

import pytest

from dmspulse.core.backup_manager import BackupError, BackupManager
from dmspulse.core.database import Database, SCHEMA_VERSION
from dmspulse.core.document_manager import DocumentManager
from dmspulse.models import Document


@pytest.fixture
def services(tmp_path):
    database = Database(tmp_path / "live.db")
    manager = DocumentManager(database)
    backups = BackupManager(database, tmp_path / "backups")
    yield database, manager, backups
    database.close()


def test_backup_is_valid_and_restore_recovers_database(services):
    database, manager, backups = services
    original = manager.create(Document(title="Registro original", solution="pasos originales"))
    backup_path = backups.create_backup()
    assert backup_path in backups.list_backups()

    manager.update(Document(id=original.id, title="Registro cambiado", solution="otra cosa"))
    assert manager.get(original.id).title == "Registro cambiado"
    backups.restore_backup(backup_path)

    restored = manager.get(original.id)
    assert restored is not None
    assert restored.title == "Registro original"
    assert restored.solution == "pasos originales"
    assert database.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_backup_retention_keeps_newest_requested_count(services):
    _, manager, backups = services
    manager.create(Document(title="Persistente"))

    for _ in range(3):
        backups.create_backup(retention_count=2)

    assert len(backups.list_backups()) == 2


def test_backup_leaves_no_sidecar_files(services):
    _, manager, backups = services
    manager.create(Document(title="Sin residuos"))
    backups.create_backup()

    assert sorted(path.suffix for path in backups.backup_directory.iterdir()) == [".db"]


def test_backup_due_respects_interval_and_can_be_disabled(services, tmp_path):
    _, manager, backups = services
    manager.create(Document(title="Backup programado"))
    assert backups.is_backup_due(7)
    backup = backups.create_backup()
    now = datetime.now(timezone.utc)
    assert not backups.is_backup_due(7, now=now)
    os.utime(backup, (now.timestamp() - 8 * 24 * 3600, now.timestamp() - 8 * 24 * 3600))
    assert backups.is_backup_due(7, now=now)
    assert not backups.is_backup_due(0, now=now)
    with pytest.raises(ValueError):
        backups.is_backup_due(-1, now=now)


def test_restore_rejects_corrupt_or_future_schema_backup(tmp_path, services):
    database, manager, backups = services
    original = manager.create(Document(title="Debe conservarse"))
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"not a sqlite database")
    with pytest.raises(BackupError):
        backups.restore_backup(corrupt)
    assert manager.get(original.id) is not None

    future = tmp_path / "future.db"
    connection = sqlite3.connect(future)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    connection.executescript(
        "CREATE TABLE documents (id TEXT); CREATE VIRTUAL TABLE documents_fts USING fts5(title);"
    )
    connection.close()
    with pytest.raises(BackupError, match="posterior"):
        backups.restore_backup(future)
    assert database.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_restore_rejects_missing_backup(services, tmp_path):
    _, _, backups = services
    with pytest.raises(BackupError, match="No existe"):
        backups.restore_backup(tmp_path / "missing.db")


def test_backup_rename_export_delete(services, tmp_path):
    _, manager, backups = services
    manager.create(Document(title="Copia exportable"))
    original = backups.create_backup()
    renamed = backups.rename_backup(original, "Antes de actualizar")
    assert renamed in backups.list_backups()
    exported = backups.export_backup(renamed, tmp_path / "export" / "snapshot.db")
    assert exported.read_bytes() == renamed.read_bytes()
    backups.delete_backup(renamed)
    assert not renamed.exists()
    assert exported.exists()


def test_backup_operations_reject_unsafe_paths(services, tmp_path):
    _, manager, backups = services
    manager.create(Document(title="Seguridad"))
    original = backups.create_backup()
    with pytest.raises(BackupError):
        backups.rename_backup(original, "../otra")
    with pytest.raises(BackupError):
        backups.export_backup(original, original)
    outside = tmp_path / "dmspulse_foreign.db"
    outside.write_bytes(b"no borrar")
    with pytest.raises(BackupError):
        backups.delete_backup(outside)
    assert outside.exists()