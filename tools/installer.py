"""Instalador local en castellano para DMSPulse."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from dmspulse import __version__ as APP_VERSION
from PySide6.QtGui import QIcon

APP_NAME = "DMSPulse"
DIST_VERSION = f"v{'.'.join(APP_VERSION.split('.')[:2])}"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"
PAYLOAD_EXE = f"{APP_NAME}_{DIST_VERSION}.exe"
UNINSTALLER_SCRIPT = "Uninstall-DMSPulse.ps1"


def bundle_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1] / "output"


def default_install_directory() -> Path:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return local_app_data / "Programs" / APP_NAME


def powershell_encoded(script: str) -> list[str]:
    import base64

    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    return [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        encoded,
    ]


def create_shortcuts(install_directory: Path, desktop: bool) -> None:
    script = r"""
$ErrorActionPreference = 'Stop'
$target = $env:DMSPULSE_SHORTCUT_TARGET
$working = Split-Path -Parent $target
$ws = New-Object -ComObject WScript.Shell
$programs = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\DMSPulse'
New-Item -ItemType Directory -Force -Path $programs | Out-Null
$links = @((Join-Path $programs 'DMSPulse.lnk'))
if ($env:DMSPULSE_CREATE_DESKTOP -eq '1') {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $links += Join-Path $desktop 'DMSPulse.lnk'
}
foreach ($path in $links) {
    $link = $ws.CreateShortcut($path)
    $link.TargetPath = $target
    $link.WorkingDirectory = $working
    $link.Description = 'Biblioteca local de conocimiento técnico'
    $link.IconLocation = "$target,0"
    $link.Save()
}
"""
    environment = os.environ.copy()
    environment["DMSPULSE_SHORTCUT_TARGET"] = str(install_directory / f"{APP_NAME}.exe")
    environment["DMSPULSE_CREATE_DESKTOP"] = "1" if desktop else "0"
    completed = subprocess.run(
        powershell_encoded(script),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode:
        details = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(details or "Windows no pudo crear los accesos directos.")


def register_uninstaller(install_directory: Path) -> None:
    uninstall_script = install_directory / UNINSTALLER_SCRIPT
    command = (
        'powershell.exe -NoProfile -ExecutionPolicy Bypass -File '
        f'"{uninstall_script}"'
    )
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        values = {
            "DisplayName": (f"DMSPulse {APP_VERSION}", winreg.REG_SZ),
            "DisplayVersion": (APP_VERSION, winreg.REG_SZ),
            "Publisher": ("DMSPulse", winreg.REG_SZ),
            "InstallLocation": (str(install_directory), winreg.REG_SZ),
            "DisplayIcon": (f'"{install_directory / f"{APP_NAME}.exe"}",0', winreg.REG_SZ),
            "UninstallString": (command, winreg.REG_SZ),
            "NoModify": (1, winreg.REG_DWORD),
            "NoRepair": (1, winreg.REG_DWORD),
        }
        for name, (value, value_type) in values.items():
            winreg.SetValueEx(key, name, 0, value_type, value)


class InstallerWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"Instalar {APP_NAME} {APP_VERSION}")
        icon_path = bundle_directory() / "resources" / "icons" / "dmspulse.svg"
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumWidth(580)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        layout = QVBoxLayout(self)
        title = QLabel(f"Instalar {APP_NAME}")
        title.setStyleSheet("font-size: 20pt; font-weight: 700; color: #245bc2;")
        layout.addWidget(title)
        description = QLabel(
            f"Asistente de instalación de DMSPulse {APP_VERSION}.\n"
            "La aplicación se instalará para este usuario; no se requieren permisos de administrador."
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        layout.addWidget(QLabel("Carpeta de instalación:"))
        path_row = QHBoxLayout()
        self.install_path = QLineEdit(str(default_install_directory()))
        self.browse_button = QPushButton("Examinar…")
        self.browse_button.clicked.connect(self._browse)
        path_row.addWidget(self.install_path, 1)
        path_row.addWidget(self.browse_button)
        layout.addLayout(path_row)

        self.desktop_shortcut = QCheckBox("Crear un acceso directo en el escritorio")
        self.desktop_shortcut.setChecked(True)
        layout.addWidget(self.desktop_shortcut)
        self.launch_after_install = QCheckBox("Iniciar DMSPulse al terminar")
        self.launch_after_install.setChecked(True)
        layout.addWidget(self.launch_after_install)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.install_button = QPushButton("Instalar")
        self.install_button.setDefault(True)
        self.install_button.clicked.connect(self._install)
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.clicked.connect(self.close)
        buttons.addWidget(self.install_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.setStyleSheet(
            "QWidget { font-family: 'Segoe UI'; font-size: 10pt; }"
            "QLineEdit { padding: 7px; } QPushButton { padding: 7px 14px; }"
        )

    def _browse(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self,
            "Elegir carpeta de instalación",
            self.install_path.text() or str(default_install_directory()),
        )
        if directory:
            self.install_path.setText(directory)

    def _install(self) -> None:
        target = Path(self.install_path.text().strip()).expanduser()
        if not target.is_absolute() or target == Path(target.anchor):
            QMessageBox.warning(self, "Ruta no válida", "Indica una carpeta de instalación válida.")
            return

        bundled_exe = bundle_directory() / PAYLOAD_EXE
        bundled_uninstaller = bundle_directory() / UNINSTALLER_SCRIPT
        if not bundled_exe.is_file() or not bundled_uninstaller.is_file():
            QMessageBox.critical(
                self,
                "Paquete incompleto",
                "Faltan archivos internos del instalador. Vuelve a generar el paquete de distribución.",
            )
            return

        app_exe = target / f"{APP_NAME}.exe"
        if target.exists() and any(target.iterdir()) and not app_exe.exists():
            answer = QMessageBox.question(
                self,
                "Carpeta no vacía",
                "La carpeta elegida ya contiene otros archivos. ¿Quieres instalar DMSPulse allí?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        self.install_button.setEnabled(False)
        self.browse_button.setEnabled(False)
        self.progress.show()
        self.status.setText("Copiando la aplicación y registrando accesos directos…")
        QApplication.processEvents()
        try:
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bundled_exe, app_exe)
            shutil.copy2(bundled_uninstaller, target / UNINSTALLER_SCRIPT)
            create_shortcuts(target, self.desktop_shortcut.isChecked())
            register_uninstaller(target)
        except (OSError, RuntimeError, PermissionError) as error:
            self.progress.hide()
            self.install_button.setEnabled(True)
            self.browse_button.setEnabled(True)
            self.status.setText("No se pudo completar la instalación.")
            QMessageBox.critical(self, "Error de instalación", str(error))
            return

        self.progress.hide()
        self.status.setText(f"DMSPulse se instaló correctamente en:\n{target}")
        QMessageBox.information(
            self,
            "Instalación completada",
            "DMSPulse se instaló correctamente.\n\n"
            "Los documentos y las copias se guardan en la carpeta de datos del usuario; "
            "la configuración se guarda por separado. Al desinstalar podrás decidir "
            "si conservas o eliminas cada una.",
        )
        if self.launch_after_install.isChecked():
            try:
                subprocess.Popen([str(app_exe)], cwd=str(target))
            except OSError as error:
                QMessageBox.warning(self, "No se pudo iniciar", str(error))
        self.close()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--verify-bundle":
        required = (bundle_directory() / PAYLOAD_EXE, bundle_directory() / UNINSTALLER_SCRIPT)
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            print("Recursos del instalador ausentes: " + ", ".join(missing), file=sys.stderr)
            return 2
        print("Paquete DMSPulse válido: ejecutable y desinstalador incluidos.")
        return 0

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(f"DMSPulse Setup {APP_VERSION}")
    window = InstallerWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
