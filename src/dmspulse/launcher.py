"""Arranque de la aplicación con diagnóstico claro de dependencias GUI."""

from __future__ import annotations

import sys


def main() -> int:
    try:
        from dmspulse.gui.main_window import run
    except ModuleNotFoundError as error:
        if error.name and error.name.split(".", maxsplit=1)[0] == "PySide6":
            print(
                "No se puede iniciar DMSPulse: PySide6 no está instalado en este entorno. "
                'Instala las dependencias del proyecto con: pip install -e ".[dev]". '
                "Si la descarga falla por el proxy, configura el índice corporativo o instala "
                "un wheel aprobado en el entorno .venv.",
                file=sys.stderr,
            )
            return 2
        raise
    return run()
