import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QGroupBox, QMessageBox  # noqa: E402

from dmspulse import APP_NAME, DISPLAY_VERSION  # noqa: E402
from dmspulse.gui.document_editor import DocumentEditorDialog  # noqa: E402
from dmspulse.gui.main_window import MainWindow  # noqa: E402
from dmspulse.gui.quick_capture import QuickCaptureDialog  # noqa: E402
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
    assert not window.windowIcon().isNull()
    assert not QApplication.instance().windowIcon().isNull()
    assert "Incidencias" not in window.sidebar._buttons
    assert "Respuestas" not in window.sidebar._buttons


def test_about_menu_shows_application_description_and_version(window, monkeypatch):
    menus = window.menuBar().actions()
    assert [action.text() for action in menus] == ["Archivo", "About"]
    assert window.windowTitle().endswith(f"v{DISPLAY_VERSION}")
    assert APP_NAME.endswith("v1.0")
    brand_row = window.sidebar.layout().itemAt(0).layout()
    assert brand_row.itemAt(0).widget().pixmap().isNull() is False
    assert brand_row.itemAt(1).widget().text() == "Biblioteca Técnica"
    assert window.sidebar.layout().itemAt(2).widget().text() == "＋   Nuevo documento"

    displayed = {}
    monkeypatch.setattr(
        QMessageBox,
        "about",
        lambda parent, title, text: displayed.update(title=title, text=text),
    )
    window.menuBar().actions()[1].menu().actions()[0].trigger()

    assert displayed["title"].endswith(APP_NAME)
    assert APP_NAME in displayed["text"]
    assert "Biblioteca local" in displayed["text"]
    assert displayed["text"].endswith(f"{APP_NAME}</p>")
    assert "Creado por" in displayed["text"]
    assert "sagazmaker@gmail.com" in displayed["text"]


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


def test_document_editor_suggests_tags_and_keyword_without_overwriting_manual_values(
    window,
):
    dialog = DocumentEditorDialog(window.categories, window.classifier)
    dialog.response_input.setPlainText("Python pytest")
    dialog._suggest_classification()

    assert dialog.tags_input.text() == "Python"
    assert dialog.keywords_input.text() == "python"

    dialog.tags_input.setText("Etiqueta propia")
    dialog.keywords_input.setText("clave propia")
    dialog.response_input.setPlainText("git github")
    dialog._suggest_classification()

    assert dialog.tags_input.text() == "Etiqueta propia"
    assert dialog.keywords_input.text() == "clave propia"
    dialog.close()


def test_quick_capture_suggests_tags_and_keyword(window):
    dialog = QuickCaptureDialog(window.categories, window.classifier)
    dialog.content_input.setPlainText("Python pytest")
    suggestion = dialog._classify()

    assert suggestion is not None
    assert dialog.tags_input.text() == "Python"
    assert dialog.keywords_input.text() == "python"
    dialog.close()


def test_solution_document_uses_problem_and_response_fields(window):
    dialog = DocumentEditorDialog(window.categories, window.classifier)
    dialog.type_input.setCurrentText("solution")
    dialog.title_input.setText("Solución proxy")
    dialog.problem_input.setPlainText("Git no puede conectarse al proxy")
    dialog.response_input.setPlainText("Configurar la URL del proxy")
    dialog._save()

    document = dialog.result_document
    assert document is not None
    assert document.problem == "Git no puede conectarse al proxy"
    assert document.response == "Configurar la URL del proxy"
    assert document.solution == ""
    dialog.close()


def test_legacy_solution_loads_as_response_and_is_migrated_on_save(window):
    old_document = Document(
        title="Solución antigua",
        content_type="solution",
        problem="Problema anterior",
        solution="Respuesta almacenada en el campo antiguo",
    )
    dialog = DocumentEditorDialog(window.categories, window.classifier, old_document)

    assert dialog.response_input.toPlainText() == "Respuesta almacenada en el campo antiguo"
    dialog._save()

    migrated = dialog.result_document
    assert migrated is not None
    assert migrated.problem == "Problema anterior"
    assert migrated.response == "Respuesta almacenada en el campo antiguo"
    assert migrated.solution == ""
    dialog.close()


def test_quick_capture_solution_saves_problem_and_response(window):
    dialog = QuickCaptureDialog(window.categories, window.classifier)
    dialog.type_input.setCurrentText("solution")
    dialog.title_input.setText("Solución rápida")
    dialog.problem_input.setPlainText("No resuelve el nombre DNS")
    dialog.content_input.setPlainText("Vaciar la caché DNS")
    dialog._suggestion = window.classifier.classify_text(
        "No resuelve el nombre DNS Vaciar la caché DNS"
    )
    dialog._save()

    document = dialog.result_document
    assert document is not None
    assert document.problem == "No resuelve el nombre DNS"
    assert document.response == "Vaciar la caché DNS"
    assert document.solution == ""
    dialog.close()


def test_prompt_editor_shows_and_saves_only_prompt_text(window):
    dialog = DocumentEditorDialog(window.categories, window.classifier)
    dialog.type_input.setCurrentText("prompt")

    assert dialog.problem_input.isHidden()
    assert dialog.response_input.isHidden()
    assert not dialog.prompt_input.isHidden()
    assert dialog.prompt_label.text() == "Contenido"

    dialog.title_input.setText("Prompt de prueba")
    dialog.prompt_input.setPlainText("Actúa como experto en Python")
    dialog._save()
    document = dialog.result_document
    assert document is not None
    assert document.prompt == "Actúa como experto en Python"
    assert document.problem == ""
    assert document.response == ""
    dialog.close()


def test_quick_capture_prompt_hides_problem_and_saves_only_prompt(window):
    dialog = QuickCaptureDialog(window.categories, window.classifier)
    dialog.type_input.setCurrentText("prompt")

    assert dialog.problem_input.isHidden()
    assert dialog.content_label.text() == "Contenido"

    dialog.title_input.setText("Prompt rápido")
    dialog.content_input.setPlainText("Actúa como experto en Python")
    dialog._classify()
    dialog._save()
    document = dialog.result_document
    assert document is not None
    assert document.prompt == "Actúa como experto en Python"
    assert document.problem == ""
    assert document.response == ""
    assert document.solution == ""
    dialog.close()


@pytest.mark.parametrize("missing_field", ["problem", "response"])
def test_solution_requires_both_parts(window, monkeypatch, missing_field):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    dialog = DocumentEditorDialog(window.categories, window.classifier)
    dialog.type_input.setCurrentText("solution")
    dialog.problem_input.setPlainText("Problema" if missing_field != "problem" else " ")
    dialog.response_input.setPlainText("Respuesta" if missing_field != "response" else " ")
    dialog._save()
    assert dialog.result_document is None
    assert len(warnings) == 1
    dialog.close()


def test_legacy_solution_preserves_both_answer_fields(window):
    original = Document(
        title="Documento antiguo",
        content_type="solution",
        problem="Problema original",
        response="Primera respuesta",
        solution="Pasos adicionales",
    )
    dialog = DocumentEditorDialog(window.categories, window.classifier, original)
    assert dialog.response_input.toPlainText() == "Primera respuesta\n\nPasos adicionales"
    dialog._save()
    assert dialog.result_document.response == "Primera respuesta\n\nPasos adicionales"
    dialog.close()

    viewer = window.document_viewer
    viewer.set_document(original)
    assert [group.title() for group in viewer.content.findChildren(QGroupBox)] == [
        "Problema", "Respuesta"
    ]
    copied = []
    viewer.copyRequested.connect(copied.append)
    viewer._copy_all()
    assert "## Problema" in copied[0]
    assert "## Respuesta" in copied[0]
    assert "Primera respuesta\n\nPasos adicionales" in copied[0]
    assert "## Solución validada" not in copied[0]
