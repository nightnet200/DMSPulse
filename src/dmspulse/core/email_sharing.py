"""Integración con el cliente de correo predeterminado en Windows."""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Iterable


class EmailSharingError(RuntimeError):
    """No se pudo abrir un borrador con los archivos adjuntos."""


class _MapiFileDescW(ctypes.Structure):
    _fields_ = [
        ("ulReserved", ctypes.c_ulong),
        ("flFlags", ctypes.c_ulong),
        ("nPosition", ctypes.c_long),
        ("lpszPathName", ctypes.c_wchar_p),
        ("lpszFileName", ctypes.c_wchar_p),
        ("lpFileType", ctypes.c_void_p),
    ]


class _MapiMessageW(ctypes.Structure):
    _fields_ = [
        ("ulReserved", ctypes.c_ulong),
        ("lpszSubject", ctypes.c_wchar_p),
        ("lpszNoteText", ctypes.c_wchar_p),
        ("lpszMessageType", ctypes.c_wchar_p),
        ("lpszDateReceived", ctypes.c_wchar_p),
        ("lpszConversationID", ctypes.c_wchar_p),
        ("flFlags", ctypes.c_ulong),
        ("lpOriginator", ctypes.c_void_p),
        ("nRecipCount", ctypes.c_ulong),
        ("lpRecips", ctypes.c_void_p),
        ("nFileCount", ctypes.c_ulong),
        ("lpFiles", ctypes.POINTER(_MapiFileDescW)),
    ]


def open_email_composer(
    paths: Iterable[str | Path], parent_window_handle: int = 0
) -> bool:
    """Abre el borrador del cliente MAPI predeterminado con los archivos adjuntos."""
    load_windows_library = getattr(ctypes, "WinDLL", None)
    if load_windows_library is None:
        raise EmailSharingError("Compartir copias por correo solo está disponible en Windows.")

    try:
        attachments = tuple(Path(path).resolve(strict=True) for path in paths)
    except (OSError, RuntimeError) as error:
        raise EmailSharingError(f"No se pudo acceder a una copia seleccionada: {error}") from error
    if not attachments:
        raise EmailSharingError("Selecciona al menos una copia de seguridad.")
    if any(not path.is_file() for path in attachments):
        raise EmailSharingError("Una de las copias seleccionadas ya no está disponible.")

    file_paths = [str(path) for path in attachments]
    file_names = [path.name for path in attachments]
    file_descriptors = (_MapiFileDescW * len(attachments))(
        *(
            _MapiFileDescW(
                ulReserved=0,
                flFlags=0,
                nPosition=-1,
                lpszPathName=file_path,
                lpszFileName=file_name,
                lpFileType=None,
            )
            for file_path, file_name in zip(file_paths, file_names)
        )
    )
    message = _MapiMessageW(
        ulReserved=0,
        lpszSubject="Copias de seguridad de DMSPulse",
        lpszNoteText="Se adjuntan las copias de seguridad seleccionadas de DMSPulse.",
        lpszMessageType=None,
        lpszDateReceived=None,
        lpszConversationID=None,
        flFlags=0,
        lpOriginator=None,
        nRecipCount=0,
        lpRecips=None,
        nFileCount=len(attachments),
        lpFiles=file_descriptors,
    )

    try:
        send_mail = load_windows_library("MAPI32.DLL").MAPISendMailW
    except (AttributeError, OSError) as error:
        raise EmailSharingError(
            "No se encontró un cliente de correo compatible con MAPI en este equipo."
        ) from error

    send_mail.argtypes = [
        ctypes.c_size_t,
        ctypes.POINTER(_MapiMessageW),
        ctypes.c_ulong,
        ctypes.c_ulong,
    ]
    send_mail.restype = ctypes.c_ulong
    result = send_mail(parent_window_handle, ctypes.byref(message), 0x8, 0)
    if result == 1:
        return False
    if result != 0:
        raise EmailSharingError(
            f"El cliente de correo no pudo preparar el borrador (código MAPI {result})."
        )
    return True
