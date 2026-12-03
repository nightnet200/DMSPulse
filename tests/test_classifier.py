import json

import pytest

from dmspulse.core.classifier import Classifier
from dmspulse.core.configuration import ConfigurationError, ConfigurationStore
from dmspulse.models import Document


@pytest.fixture
def classifier(tmp_path):
    source = __import__("pathlib").Path(__file__).resolve().parents[1] / "config"
    store = ConfigurationStore(defaults_directory=source, user_directory=tmp_path / "user-config")
    return Classifier(store), store


def test_classifies_known_topic_and_suggests_metadata(classifier):
    model, _ = classifier
    suggestion = model.classify_text("El comando PowerShell pwsh para Windows 11")

    assert suggestion.category == "PowerShell"
    assert suggestion.application == "PowerShell"
    assert suggestion.operating_system == "Windows"
    assert "PowerShell" in suggestion.technologies
    assert suggestion.confidence >= 0.6


def test_ambiguous_or_unknown_text_stays_unclassified(classifier):
    model, _ = classifier
    assert model.classify_text("tema muy particular sin contexto").category == "Sin clasificar"
    ambiguous = model.classify_text("python powershell")
    assert ambiguous.category == "Sin clasificar"
    assert not ambiguous.technologies


def test_classification_is_case_and_accent_insensitive(classifier):
    model, _ = classifier
    suggestion = model.classify_text("Error en la CONEXIÓN del PROXY")

    assert suggestion.category == "Redes"
    assert "Redes" in suggestion.tags


def test_type_inference_for_structured_documents(classifier):
    model, _ = classifier
    assert model.classify_document(Document(prompt="Actúa como experto en Python")).content_type == "prompt"
    assert model.classify_document(Document(problem="Error de inicio en Windows 11")).content_type == "incident"
    assert model.classify_document(Document(solution="Pasos para arreglar GitHub" )).content_type == "solution"


def test_correction_is_persisted_and_deduplicated(classifier):
    model, store = classifier
    text = "zafiro relámpago configuración especial"

    assert model.learn_from_correction(text, "Automatización", subcategory="Especial")
    learned = model.classify_text(text)
    assert learned.category == "Automatización"
    assert learned.subcategory == "Especial"
    assert not model.learn_from_correction(text, "Automatización", subcategory="Especial")
    assert any(rule["id"].startswith("learned-") for rule in store.load("classification_rules.json")["rules"])


def test_configuration_is_copied_validated_and_saved_atomically(classifier):
    _, store = classifier
    settings = store.load("settings.json")
    assert settings["results_page_size"] == 50

    settings["results_page_size"] = 75
    store.save("settings.json", settings)
    assert store.load("settings.json")["results_page_size"] == 75
    with pytest.raises(ConfigurationError):
        store.load("../../other.json")


def test_invalid_config_schema_is_rejected(classifier):
    _, store = classifier
    invalid = {"schema_version": 99, "minimum_confidence": 0.5, "rules": []}
    with pytest.raises(ConfigurationError):
        store.save("classification_rules.json", invalid)