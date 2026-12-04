import json
from pathlib import Path

import pytest

from dmspulse.core import configuration
from dmspulse.core.configuration import ConfigurationError, ConfigurationStore


def test_settings_validation_rejects_out_of_range_values(tmp_path):
    defaults = Path(__file__).resolve().parents[1] / "config"
    store = ConfigurationStore(defaults_directory=defaults, user_directory=tmp_path / "config")
    settings = store.load("settings.json")
    settings["results_page_size"] = 0

    with pytest.raises(ConfigurationError, match="results_page_size"):
        store.save("settings.json", settings)


def test_dark_theme_is_default_and_saved_preference_is_preserved(tmp_path):
    defaults = Path(__file__).resolve().parents[1] / "config"
    store = ConfigurationStore(defaults_directory=defaults, user_directory=tmp_path / "config")
    settings = store.load("settings.json")
    assert settings["theme"] == "dark"
    settings["theme"] = "light"
    store.save("settings.json", settings)
    assert ConfigurationStore(
        defaults_directory=defaults, user_directory=tmp_path / "config"
    ).load("settings.json")["theme"] == "light"


def test_settings_allow_custom_data_directory_and_theme(tmp_path):
    defaults = Path(__file__).resolve().parents[1] / "config"
    store = ConfigurationStore(defaults_directory=defaults, user_directory=tmp_path / "config")
    settings = store.load("settings.json")
    settings.update(theme="dark", data_directory=str(tmp_path / "user data"))

    store.save("settings.json", settings)
    reloaded = json.loads((tmp_path / "config" / "settings.json").read_text(encoding="utf-8"))
    assert reloaded["theme"] == "dark"
    assert reloaded["data_directory"] == str(tmp_path / "user data")


def test_default_configuration_is_separate_and_migrates_legacy_files(tmp_path, monkeypatch):
    defaults = Path(__file__).resolve().parents[1] / "config"
    data_directory = tmp_path / "Local" / "DMSPulse"
    config_directory = tmp_path / "Roaming" / "DMSPulse" / "config"
    legacy_directory = data_directory / "config"
    legacy_directory.mkdir(parents=True)
    legacy_settings = json.loads((defaults / "settings.json").read_text(encoding="utf-8"))
    legacy_settings["theme"] = "light"
    (legacy_directory / "settings.json").write_text(
        json.dumps(legacy_settings, ensure_ascii=False), encoding="utf-8"
    )

    monkeypatch.setattr(configuration, "get_data_directory", lambda: data_directory)
    monkeypatch.setattr(configuration, "get_config_directory", lambda: config_directory)
    store = ConfigurationStore(defaults_directory=defaults)

    assert store.user_directory == config_directory
    assert store.load("settings.json")["theme"] == "light"
    assert (legacy_directory / "settings.json").is_file()
    assert (config_directory / "categories.json").is_file()