import pytest

from dmspulse.core.database import Database
from dmspulse.core.document_manager import DocumentManager
from dmspulse.core.search_engine import SearchEngine
from dmspulse.models import Document


def test_copy_to_preserves_documents_and_fts(tmp_path):
    source = Database(tmp_path / "source" / "dmspulse.db")
    manager = DocumentManager(source)
    document = manager.create(Document(title="Migración", solution="texto indexado"))
    destination_path = source.copy_to(tmp_path / "new-location" / "dmspulse.db")

    destination = Database(destination_path)
    try:
        destination.initialize()
        copied = DocumentManager(destination).get(document.id)
        assert copied is not None
        assert copied.solution == "texto indexado"
        assert SearchEngine(destination).search("indexado").total == 1
    finally:
        destination.close()
        source.close()


def test_copy_to_refuses_overwrite_and_memory_database(tmp_path):
    destination_path = tmp_path / "already-there.db"
    destination_path.write_bytes(b"keep")
    database = Database(tmp_path / "source.db")
    try:
        with pytest.raises(FileExistsError):
            database.copy_to(destination_path)
        assert destination_path.read_bytes() == b"keep"
    finally:
        database.close()

    with Database(":memory:") as memory_database:
        with pytest.raises(ValueError, match="memoria"):
            memory_database.copy_to(tmp_path / "memory.db")