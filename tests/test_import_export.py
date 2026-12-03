import json

import pytest

from dmspulse.core.database import Database
from dmspulse.core.document_manager import DocumentManager
from dmspulse.core.import_export import ImportExportError, ImportExportManager
from dmspulse.core.search_engine import SearchEngine, SearchFilters
from dmspulse.models import Document


@pytest.fixture
def services(tmp_path):
    database = Database(tmp_path / "import-export.db")
    manager = DocumentManager(database)
    yield manager, ImportExportManager(), SearchEngine(database)
    database.close()


@pytest.mark.parametrize("suffix", [".json", ".csv", ".md", ".txt"])
def test_round_trip_supported_formats(tmp_path, services, suffix):
    manager, transfer, _ = services
    document = Document(
        title="Error de red",
        content_type="solution",
        problem="HTTP 407",
        prompt="Diagnosticar proxy",
        solution="Configurar credenciales del proxy",
        tags=["red", "proxy"],
        technologies=["Windows 11"],
        rating=4,
        validated=True,
    )
    export_path = tmp_path / f"document{suffix}"

    assert transfer.export_documents([document], export_path) == 1
    loaded = transfer.load_documents(export_path)
    assert len(loaded) == 1
    assert loaded[0].title == document.title
    if suffix in {".json", ".csv"}:
        assert loaded[0].tags == document.tags
        assert loaded[0].solution == document.solution
        assert loaded[0].validated
    else:
        assert document.solution in loaded[0].solution


def test_import_preview_warns_about_duplicates_and_requires_explicit_choice(tmp_path, services):
    manager, transfer, _ = services
    document = Document(title="Acceso Git", solution="Solución de proxy")
    manager.create(document)
    json_path = tmp_path / "input.json"
    json_path.write_text(
        json.dumps({"schema_version": 1, "documents": [document.to_dict()]}),
        encoding="utf-8",
    )

    preview = transfer.preview_import(json_path, manager)
    assert preview.duplicate_count == 1
    report = transfer.save_preview(preview, manager)
    assert report.imported_count == 0
    assert report.skipped_duplicate_count == 1
    report = transfer.save_preview(preview, manager, save_duplicates=True)
    assert report.imported_count == 1
    document_ids = {item.id for item in manager.list_documents(limit=10)}
    assert len(document_ids) == 2
    assert document.id in document_ids


def test_text_import_and_invalid_schema(tmp_path, services):
    _, transfer, _ = services
    text_path = tmp_path / "notas.md"
    text_path.write_text("## Pasos\n\nReiniciar el servicio", encoding="utf-8")
    assert transfer.load_documents(text_path)[0].title == "notas"

    bad_json = tmp_path / "bad.json"
    bad_json.write_text('{"schema_version": 99, "documents": []}', encoding="utf-8")
    with pytest.raises(ImportExportError, match="esquema"):
        transfer.load_documents(bad_json)


def test_export_search_results_applies_filters_and_streams_pages(tmp_path, services):
    manager, transfer, search = services
    manager.create(Document(title="Git proxy", category="Git y GitHub", tags=["proxy"]))
    manager.create(Document(title="Windows update", category="Windows 11"))
    output = tmp_path / "filtered.json"

    assert transfer.export_search_results(
        search,
        output,
        filters=SearchFilters(category="Git y GitHub"),
        page_size=1,
    ) == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert [item["title"] for item in payload["documents"]] == ["Git proxy"]


def test_empty_or_malformed_import_is_rejected(tmp_path, services):
    _, transfer, _ = services
    empty = tmp_path / "empty.txt"
    empty.write_text("   ", encoding="utf-8")
    with pytest.raises(ImportExportError, match="vacío"):
        transfer.load_documents(empty)

    malformed = tmp_path / "malformed.csv"
    malformed.write_text("other\nvalue\n", encoding="utf-8")
    with pytest.raises(ImportExportError, match="title"):
        transfer.load_documents(malformed)