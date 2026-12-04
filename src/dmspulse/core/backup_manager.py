"""Copias de seguridad y restauración verificadas de SQLite."""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from dmspulse.core.database import SCHEMA_VERSION, Database
from dmspulse.core.paths import get_data_directory


class BackupError(RuntimeError):
    """Copia ausente, inválida, incompatible o no restaurable."""


class BackupManager:
    def __init__(self, database: Database, backup_directory: str | Path | None = None) -> None:
        self.database = database
        self.backup_directory = (
            Path(backup_directory) if backup_directory is not None else get_data_directory() / "backups"
        )
        self.database.ensure_initialized()

    def create_backup(self, retention_count: int = 10) -> Path:
        """Crea un snapshot SQLite consistente y aplica retención por antigüedad."""
        if not 1 <= retention_count <= 100:
            raise ValueError("retention_count debe estar entre 1 y 100.")
        self.backup_directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target = self.backup_directory / f"dmspulse_{timestamp}.db"
        temporary = target.with_suffix(".db.tmp")

        destination = sqlite3.connect(str(temporary), timeout=5.0)
        try:
            self.database.connection.backup(destination)
            # El snapshot hereda WAL; sin esto quedan -wal/-shm huérfanos tras renombrar.
            destination.execute("PRAGMA journal_mode = DELETE")
        except sqlite3.Error as error:
            destination.close()
            self._remove_sqlite_files(temporary)
            raise BackupError(f"No se pudo crear la copia: {error}") from error
        else:
            destination.close()

        try:
            self._validate_backup(temporary)
            os.replace(temporary, target)
        except (OSError, sqlite3.Error, BackupError) as error:
            self._remove_sqlite_files(temporary)
            if isinstance(error, BackupError):
                raise
            raise BackupError(f"No se pudo finalizar la copia: {error}") from error
        self._apply_retention(retention_count)
        return target

    def list_backups(self) -> list[Path]:
        if not self.backup_directory.exists():
            return []
        return sorted(
            self.backup_directory.glob("dmspulse_*.db"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )

    def is_backup_due(self, interval_days: int, *, now: datetime | None = None) -> bool:
        """Indica si debe crearse una copia según el intervalo configurado; 0 desactiva."""
        if interval_days < 0:
            raise ValueError("interval_days no puede ser negativo.")
        if interval_days == 0:
            return False
        backups = self.list_backups()
        if not backups:
            return True
        current = now or datetime.now(timezone.utc)
        latest_timestamp = backups[0].stat().st_mtime
        return current.timestamp() - latest_timestamp >= interval_days * 24 * 60 * 60

    def _managed_backup(self, path: str | Path) -> Path:
        source = Path(path).resolve()
        if source.parent != self.backup_directory.resolve() or not source.name.startswith("dmspulse_") or source.suffix != ".db" or not source.is_file():
            raise BackupError("La copia no pertenece al directorio administrado.")
        return source

    def rename_backup(self, path: str | Path, label: str) -> Path:
        source = self._managed_backup(path)
        label = label.strip()
        if not label or len(label) > 100 or re.search(r'[<>:"/\\|?*\x00-\x1f]', label) or label.endswith((".", " ")):
            raise BackupError("Escribe un nombre válido de hasta 100 caracteres, sin separadores de ruta.")
        target = source.with_name(f"dmspulse_{label}.db")
        if target == source:
            return source
        if target.exists():
            raise BackupError("Ya existe una copia con ese nombre.")
        source.rename(target)
        return target

    def delete_backup(self, path: str | Path) -> None:
        self._managed_backup(path).unlink()

    def export_backup(self, path: str | Path, destination: str | Path) -> Path:
        source = self._managed_backup(path)
        target = Path(destination).expanduser().resolve()
        if target == source or target.exists():
            raise BackupError("El destino ya existe; elige un archivo nuevo.")
        live_path = self.database.connection.execute("PRAGMA database_list").fetchone()[2]
        if live_path and target == Path(live_path).resolve():
            raise BackupError("No se puede exportar sobre la base de datos activa.")
        self._validate_backup(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output, source.open("rb") as input_file:
            shutil.copyfileobj(input_file, output)
        return target

    def restore_backup(self, backup_path: str | Path) -> None:
        """Restaura una copia validada en la conexión abierta de la aplicación."""
        source_path = Path(backup_path).resolve()
        if not source_path.is_file():
            raise BackupError(f"No existe la copia: {source_path}")
        if self.database.path is not None and Path(self.database.path).resolve() == source_path:
            raise BackupError("No se puede restaurar una copia sobre el mismo archivo.")
        if self.database.connection.in_transaction:
            raise BackupError("No se puede restaurar durante una transacción activa.")

        try:
            self._validate_backup(source_path)
            source = sqlite3.connect(f"{source_path.as_uri()}?mode=ro", uri=True, timeout=5.0)
            try:
                source.backup(self.database.connection)
            finally:
                source.close()
            self.database.initialize()
            result = self.database.connection.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise BackupError(f"La base restaurada no superó integrity_check: {result}")
        except BackupError:
            raise
        except sqlite3.Error as error:
            raise BackupError(f"No se pudo restaurar {source_path.name}: {error}") from error

    @staticmethod
    def _validate_backup(path: Path) -> None:
        if not path.is_file() or path.stat().st_size == 0:
            raise BackupError("El archivo de copia está vacío o no existe.")
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5.0)
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise BackupError(f"La copia no superó integrity_check: {integrity}")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > SCHEMA_VERSION:
                raise BackupError(
                    f"La copia usa el esquema {version}, posterior al admitido {SCHEMA_VERSION}."
                )
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if not {"documents", "documents_fts"}.issubset(tables):
                raise BackupError("El archivo no contiene el esquema de DMSPulse.")
        finally:
            connection.close()

    def _apply_retention(self, retention_count: int) -> None:
        for old_backup in self.list_backups()[retention_count:]:
            old_backup.unlink(missing_ok=True)

    @staticmethod
    def _remove_sqlite_files(path: Path) -> None:
        for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
            candidate.unlink(missing_ok=True)
