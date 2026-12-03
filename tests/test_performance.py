import time

from dmspulse.core.database import Database
from dmspulse.core.search_engine import SearchEngine, SearchFilters

DOCUMENT_COUNT = 20_000


def _populate(database: Database) -> None:
    rows = (
        (
            f"00000000-0000-4000-8000-{index:012d}",
            f"Documento {index}",
            f"documento {index}",
            f"hash-{index}",
            "solution",
            f"Incidencia {index} con proxy{index % 50}",
            "",
            "",
            f"Procedimiento {index} para el servicio{index % 200}",
            "Git y GitHub" if index % 3 == 0 else "Redes",
            "2026-01-01T00:00:00+00:00",
            "2026-01-01T00:00:00+00:00",
        )
        for index in range(DOCUMENT_COUNT)
    )
    with database.transaction() as connection:
        connection.executemany(
            """INSERT INTO documents (id, title, title_key, content_hash, content_type, problem,
                   prompt, response, solution, category, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )


def test_search_stays_fast_with_tens_of_thousands_of_documents(tmp_path):
    database = Database(tmp_path / "performance.db")
    try:
        database.initialize()
        _populate(database)
        search = SearchEngine(database)

        started = time.perf_counter()
        response = search.search("servicio7", limit=50)
        filtered = search.search(
            "proxy3", SearchFilters(category="Git y GitHub"), limit=50
        )
        listing = search.search(limit=50)
        elapsed = time.perf_counter() - started

        assert response.total == DOCUMENT_COUNT // 200
        assert filtered.total > 0
        assert len(listing.results) == 50
        assert elapsed < 2.0, f"Las consultas tardaron {elapsed:.3f}s"
    finally:
        database.close()
