import ctypes

from dmspulse.core import email_sharing


def test_open_email_composer_attaches_all_files(tmp_path, monkeypatch):
    first = tmp_path / "copia uno.db"
    second = tmp_path / "backup-二.db"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    captured = {}

    class FakeSendMail:
        def __call__(self, parent_handle, message_pointer, flags, reserved):
            message = ctypes.cast(
                message_pointer, ctypes.POINTER(email_sharing._MapiMessageW)
            ).contents
            captured["parent_handle"] = parent_handle
            captured["flags"] = flags
            captured["reserved"] = reserved
            captured["paths"] = [
                message.lpFiles[index].lpszPathName
                for index in range(message.nFileCount)
            ]
            return 0

    class FakeLibrary:
        MAPISendMailW = FakeSendMail()

    loaded_libraries = []

    def load_fake_library(library_name):
        loaded_libraries.append(library_name)
        return FakeLibrary()

    monkeypatch.setattr(
        email_sharing.ctypes,
        "WinDLL",
        load_fake_library,
        raising=False,
    )

    assert email_sharing.open_email_composer([first, second], 42) is True
    assert loaded_libraries == ["MAPI32.DLL"]
    assert captured == {
        "parent_handle": 42,
        "flags": 0x8,
        "reserved": 0,
        "paths": [str(first.resolve()), str(second.resolve())],
    }
