"""Resolución de rutas de datos persistentes de DMSPulse."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIRECTORY_NAME = "DMSPulse"


def get_data_directory() -> Path:
    """Devuelve la carpeta persistente de datos del usuario sin crearla."""
    override = os.environ.get("DMSPULSE_DATA_DIR")
    if override:
        return Path(override).expanduser()

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    else:
        xdg_data_home = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg_data_home).expanduser() if xdg_data_home else Path.home() / ".local" / "share"

    return base / APP_DIRECTORY_NAME


def get_config_directory() -> Path:
    """Devuelve la carpeta persistente de configuración del usuario."""
    if sys.platform == "win32":
        roaming_app_data = os.environ.get("APPDATA")
        base = Path(roaming_app_data) if roaming_app_data else Path.home() / "AppData" / "Roaming"
    else:
        xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
        base = Path(xdg_config_home).expanduser() if xdg_config_home else Path.home() / ".config"

    return base / APP_DIRECTORY_NAME / "config"


def get_database_path() -> Path:
    """Devuelve la ubicación recomendada de la base de datos principal."""
    return get_data_directory() / "dmspulse.db"
