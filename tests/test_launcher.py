import builtins

from dmspulse.launcher import main


def test_missing_pyside_message_is_actionable(monkeypatch, capfd):
    original_import = builtins.__import__

    def import_without_qt(name, *args, **kwargs):
        if name.startswith("PySide6") or name == "dmspulse.gui.main_window":
            raise ModuleNotFoundError("PySide6 is unavailable", name="PySide6")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_qt)

    assert main() == 2
    assert "PySide6 no está instalado" in capfd.readouterr().err