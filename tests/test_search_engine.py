import pytest

from dmspulse.core.database import Database
from dmspulse.core.document_manager import DocumentManager
from dmspulse.core.search_engine import SearchEngine, SearchFilters
from dmspulse.models import Document


@pytest.fixture
def services(tmp_path):
    database = Database(tmp_path / "search.db")
    manager = DocumentManager(database)
    yield manager, SearchEngine(database)
    database.close()


def test_search_finds_all_indexed_fields_and_ignores_diacritics(services):
    manager, search = services
    document = manager.create(
        Document(
            title="Solución Windows",
            problem="Fallo de inicio",
            prompt="buscar la conexión",
            response="pasos ejecutados",
            solution="reiniciar servicio",
            keywords=["adaptador de red"],
            tags=["Conexión"],
        )
    )

    assert search.search("conexion").results[0].document.id == document.id
    assert search.search("adaptador").total == 1
    assert search.search("inicio").total == 1
    assert search.search("pasos").total == 1
    assert search.search("reiniciar").total == 1


def test_filters_combine_and_pagination_is_bounded(services):
    manager, search = services
    manager.create(
        Document(
            title="Git proxy",
            category="Git y GitHub",
            content_type="solution",
            technologies=["Git", "Windows 11"],
            tags=["red", "proxy"],
            validated=True,
            is_favorite=True,
            rating=5,
        )
    )
    manager.create(Document(title="Git general", category="Git y GitHub", tags=["red"]))
    manager.create(Document(title="Windows update", category="Windows 11"))

    response = search.search(
        "git",
        SearchFilters(
            category="Git y GitHub",
            content_type="solution",
            technologies=("Windows 11",),
            tags=("proxy",),
            validated=True,
            favorites_only=True,
            minimum_rating=4,
        ),
        limit=1,
    )
    assert response.total == 1
    assert len(response.results) == 1
    assert response.results[0].excerpt
    assert "⟦" in response.results[0].excerpt
    assert search.search("git", limit=1, offset=1).total == 2
    assert len(search.search("git", limit=1, offset=1).results) == 1


def test_empty_query_returns_recent_records_and_can_filter_trash(services):
    manager, search = services
    document = manager.create(Document(title="Visible"))
    removed = manager.create(Document(title="Papelera"))
    manager.soft_delete(removed.id)

    assert search.search().total == 1
    deleted = search.search(filters=SearchFilters(include_deleted=True))
    assert deleted.total == 2
    assert {item.document.id for item in deleted.results} == {document.id, removed.id}


def test_search_history_is_explicit_deduplicated_and_limited(services):
    _, search = services
    assert search.recent_searches() == []

    search.record_search("  Git proxy  ", 3)
    search.record_search("git proxy", 5)
    search.record_search("", 0)

    recent = search.recent_searches()
    assert len(recent) == 1
    assert recent[0][0] == "git proxy"
    assert recent[0][2] == 5


def test_trash_filter_and_facets(services):
    manager, search = services
    manager.create(Document(title="Activo", category="Python", tags=["Proxy", "red"]))
    manager.create(Document(title="Otro", category="Python", tags=["proxy"]))
    removed = manager.create(Document(title="Borrado", category="Redes", tags=["proxy"]))
    manager.soft_delete(removed.id)

    trash = search.search(filters=SearchFilters(only_deleted=True))
    assert [item.document.id for item in trash.results] == [removed.id]
    assert search.category_counts() == [("Python", 2)]
    assert search.tag_counts()[0] == ("proxy", 2)
    with pytest.raises(ValueError):
        search.tag_counts(limit=0)


def test_invalid_pagination_sort_and_filters_are_rejected(services):
    _, search = services
    with pytest.raises(ValueError):
        search.search(limit=0)
    with pytest.raises(ValueError):
        search.search(sort_by="untrusted SQL")
    with pytest.raises(ValueError):
        search.search(filters=SearchFilters(minimum_rating=6))