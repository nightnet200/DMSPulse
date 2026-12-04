"""Carga y persistencia atómica de la configuración JSON versionada."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from dmspulse.core.paths import get_config_directory, get_data_directory

CONFIG_SCHEMA_VERSION = 1
CONFIG_FILES = frozenset({"settings.json", "categories.json", "classification_rules.json"})


class ConfigurationError(ValueError):
    """Configuración ausente, inválida o de una versión no admitida."""


class ConfigurationStore:
    """Mantiene los JSON editables en la carpeta de datos del usuario."""

    def __init__(
        self,
        *,
        defaults_directory: str | Path | None = None,
        user_directory: str | Path | None = None,
    ) -> None:
        if defaults_directory is None:
            frozen_root = getattr(sys, "_MEIPASS", None)
            if frozen_root:
                defaults_directory = Path(frozen_root) / "config"
            else:
                checkout_defaults = Path(__file__).resolve().parents[3] / "config"
                installed_defaults = Path(sys.prefix) / "share" / "dmspulse" / "config"
                defaults_directory = (
                    checkout_defaults
                    if all((checkout_defaults / name).is_file() for name in CONFIG_FILES)
                    else installed_defaults
                )
        self.defaults_directory = Path(defaults_directory)
        use_default_directory = user_directory is None
        self.user_directory = Path(user_directory) if user_directory is not None else get_config_directory()
        self.user_directory.mkdir(parents=True, exist_ok=True)
        if use_default_directory:
            self._migrate_legacy_config(get_data_directory() / "config")
        self._ensure_defaults()

    def load(self, name: str) -> dict[str, Any]:
        path = self._config_path(name)
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ConfigurationError(f"No se puede leer {path.name}: {error}") from error
        self._validate(name, config)
        return config

    def save(self, name: str, config: dict[str, Any]) -> None:
        target = self._config_path(name)
        self._validate(name, config)
        temporary = target.with_name(f"{target.name}.tmp")
        try:
            temporary.write_text(
                json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            os.replace(temporary, target)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise

    def _ensure_defaults(self) -> None:
        for name in CONFIG_FILES:
            target = self.user_directory / name
            if target.exists():
                continue
            source = self.defaults_directory / name
            if not source.is_file():
                raise ConfigurationError(f"No se encuentra la configuración predeterminada {name}.")
            shutil.copyfile(source, target)

    def _migrate_legacy_config(self, legacy_directory: Path) -> None:
        """Copia la configuración del directorio de datos usado por versiones anteriores."""
        if not legacy_directory.is_dir():
            return
        for name in CONFIG_FILES:
            source = legacy_directory / name
            target = self.user_directory / name
            if source.is_file() and not target.exists():
                shutil.copy2(source, target)

    def _config_path(self, name: str) -> Path:
        if name not in CONFIG_FILES:
            raise ConfigurationError(f"Archivo de configuración no permitido: {name}")
        return self.user_directory / name

    @staticmethod
    def _validate(name: str, config: Any) -> None:
        if not isinstance(config, dict):
            raise ConfigurationError(f"{name} debe contener un objeto JSON.")
        if config.get("schema_version") != CONFIG_SCHEMA_VERSION:
            raise ConfigurationError(
                f"{name} debe usar schema_version={CONFIG_SCHEMA_VERSION}."
            )

        if name == "settings.json":
            ranges = {
                "results_page_size": (1, 1000),
                "search_debounce_ms": (0, 5000),
                "backup_interval_days": (0, 365),
                "backup_retention_count": (1, 100),
            }
            if config.get("theme", "dark") not in {"system", "light", "dark"}:
                raise ConfigurationError("theme debe ser system, light o dark.")
            for key, (minimum, maximum) in ranges.items():
                value = config.get(key)
                if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
                    raise ConfigurationError(f"{key} debe estar entre {minimum} y {maximum}.")
            if not isinstance(config.get("compact_mode", False), bool):
                raise ConfigurationError("compact_mode debe ser booleano.")
            data_directory = config.get("data_directory")
            if data_directory is not None and (
                not isinstance(data_directory, str) or not data_directory.strip()
            ):
                raise ConfigurationError("data_directory debe ser una ruta o null.")
        elif name == "categories.json":
            categories = config.get("categories")
            if not isinstance(categories, list) or not all(
                isinstance(category, str) and category.strip() for category in categories
            ):
                raise ConfigurationError("categories.json debe incluir una lista de categorías.")
        elif name == "classification_rules.json":
            rules = config.get("rules")
            confidence = config.get("minimum_confidence")
            if not isinstance(rules, list):
                raise ConfigurationError("classification_rules.json debe incluir una lista rules.")
            if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
                raise ConfigurationError("minimum_confidence debe estar entre 0 y 1.")
            for rule in rules:
                if not isinstance(rule, dict) or not isinstance(rule.get("category"), str):
                    raise ConfigurationError("Cada regla debe ser un objeto con category.")
                if not isinstance(rule.get("keywords", []), list):
                    raise ConfigurationError("Las keywords de cada regla deben ser una lista.")
