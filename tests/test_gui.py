import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from dmspulse.gui.main_window import MainWindow  # noqa: E402
from dmspulse.models import Document  # noqa: E402


@pytest.fixture(scope="module")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(application, tmp_path, monkeypatch):
    monkeypatch.setenv("DMSPULSE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes
    )
    main_window = MainWindow()
    yield main_window
    main_window.close()


def test_window_has_three_resizable_panels(window):
    assert window.splitter.count() == 3
    assert not window.splitter.childrenCollapsible()


def test_create_search_favorite_trash_and_restore_flow(window):
    document = Document(
        title="Error proxy HTTP 407",
        content_type="solution",
        solution="Configurar las credenciales del proxy en Git",
    )
    window._save_new_document(document)

    window.search_panel.set_query("proxy")
    window._search()
    assert window.search_panel.results_list.count() == 1
    assert window.search_panel.current_document_id == document.id
    assert window.document_viewer.heading.text() == document.title

    window._set_favorite(True)
    assert window.documents.get(document.id).is_favorite

    window._delete_selected()
    assert window.documents.get(document.id) is None
    window.sidebar._select("Papelera")
    assert window.search_panel.results_list.count() == 1
    window.search_panel.results_list.setCurrentRow(0)
    assert window.document_viewer.restore_button.isVisibleTo(window.document_viewer)

    window._restore_selected()
    assert window.documents.get(document.id) is not None


def test_trash_page_lists_only_deleted_documents(window):
    active = Document(title="Activo")
    removed = Document(title="Eliminado")
    window.documents.create(active)
    window.documents.create(removed)
    window.documents.soft_delete(removed.id)

    window.sidebar._select("Papelera")
    ids = [
        window.search_panel.results_list.item(index).data(0x0100)
        for index in range(window.search_panel.results_list.count())
    ]
    assert ids == [removed.id]
