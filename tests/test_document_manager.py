from dataclasses import replace

import pytest

from dmspulse.core.database import Database
from dmspulse.core.document_manager import DocumentManager, DocumentNotFoundError
from dmspulse.models import Document


@pytest.fixture
def manager(tmp_path):
    database = Database(tmp_path / "dmspulse.db")
    yield DocumentManager(database)
    database.close()


def test_create_read_update_and_paginate(manager):
    original = manager.create(Document(prompt="  Resolve el fallo de red  ", tags=["red"]))

    assert original.title == "Resolve el fallo de red"
    saved = manager.get(original.id)
    assert saved is not None
    assert saved.prompt == "Resolve el fallo de red"
    assert saved.tags == ["red"]
    assert manager.list_documents(limit=1) == [saved]

    updated = manager.update(replace(saved, solution="Reiniciar el adaptador", rating=4))
    reread = manager.get(original.id)
    assert reread is not None
    assert reread.solution == "Reiniciar el adaptador"
    assert reread.rating == 4
    assert updated.created_at == original.created_at
    assert updated.updated_at >= original.updated_at


def test_prompt_and_response_can_be_saved_independently(manager):
    prompt_only = manager.create(Document(prompt="Prompt aislado"))
    response_only = manager.create(Document(response="Respuesta aislada"))

    assert manager.get(prompt_only.id).prompt == "Prompt aislado"
    assert manager.get(response_only.id).response == "Respuesta aislada"


def test_delete_is_reversible_and_excluded_from_normal_reads(manager):
    document = manager.create(Document(title="Registro recuperable", solution="pasos"))

    manager.soft_delete(document.id)
    assert manager.get(document.id) is None
    assert manager.list_documents() == []
    deleted = manager.get(document.id, include_deleted=True)
    assert deleted is not None and deleted.deleted_at is not None

    restored = manager.restore(document.id)
    assert restored.deleted_at is None
    assert manager.get(document.id) is not None


def test_permanent_delete_requires_document_in_trash(manager):
    document = manager.create(Document(title="Borrado definitivo"))
    with pytest.raises(DocumentNotFoundError):
        manager.permanently_delete(document.id)
    manager.soft_delete(document.id)
    manager.permanently_delete(document.id)
    assert manager.get(document.id, include_deleted=True) is None


def test_duplicate_detection_reports_without_blocking_create(manager):
    existing = manager.create(
        Document(title="Error proxy", problem="Git no conecta", solution="Configurar el proxy")
    )
    candidate = Document(
        title="Error proxy",
        problem="Git no conecta",
        solution="Configurar el proxy",
        category="Git y GitHub",
    )

    matches = manager.find_duplicates(candidate)
    assert matches[0].document_id == existing.id
    assert matches[0].exact
    assert "contenido exacto" in matches[0].matched_on

    saved_anyway = manager.create(candidate)
    assert manager.get(saved_anyway.id) is not None


def test_possible_duplicate_by_title_is_not_marked_exact(manager):
    existing = manager.create(Document(title="Error de red", solution="Reiniciar servicio"))
    matches = manager.find_duplicates(Document(title="Error de red", solution="Cambiar DNS"))

    assert len(matches) == 1
    assert matches[0].document_id == existing.id
    assert not matches[0].exact
    assert matches[0].matched_on == ("título",)


def test_update_and_delete_missing_documents_raise(manager):
    document = Document(title="No guardado")
    with pytest.raises(DocumentNotFoundError):
        manager.update(document)
    with pytest.raises(DocumentNotFoundError):
        manager.soft_delete(document.id)


def test_document_validates_input():
    with pytest.raises(ValueError, match="UUID"):
        Document(id="invalid", title="Documento")
    with pytest.raises(ValueError, match="valoración"):
        Document(title="Documento", rating=6)
    with pytest.raises(ValueError, match="título"):
        Document()