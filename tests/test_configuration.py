import json
from pathlib import Path

import pytest

from dmspulse.core.configuration import ConfigurationError, ConfigurationStore


def test_settings_validation_rejects_out_of_range_values(tmp_path):
    defaults = Path(__file__).resolve().parents[1] / "config"
    store = ConfigurationStore(defaults_directory=defaults, user_directory=tmp_path / "config")
    settings = store.load("settings.json")
    settings["results_page_size"] = 0

    with pytest.raises(ConfigurationError, match="results_page_size"):
        store.save("settings.json", settings)


def test_settings_allow_custom_data_directory_and_theme(tmp_path):
    defaults = Path(__file__).resolve().parents[1] / "config"
    store = ConfigurationStore(defaults_directory=defaults, user_directory=tmp_path / "config")
    settings = store.load("settings.json")
    settings.update(theme="dark", data_directory=str(tmp_path / "user data"))

    store.save("settings.json", settings)
    reloaded = json.loads((tmp_path / "config" / "settings.json").read_text(encoding="utf-8"))
    assert reloaded["theme"] == "dark"
    assert reloaded["data_directory"] == str(tmp_path / "user data")