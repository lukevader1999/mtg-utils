"""Dateien lesen und sicher schreiben."""

import os
import shutil
import tempfile
from pathlib import Path

from .errors import MtgUtilsError


def read_text(path: Path, label: str = "Datei") -> tuple[bytes, str]:
    """Inhalt als Bytes und Text; Zeilenenden und BOM bleiben erhalten."""
    try:
        original = path.read_bytes()
        return original, original.decode("utf-8")
    except UnicodeDecodeError:
        raise MtgUtilsError(f"{label} ist nicht UTF-8-kodiert: {path}") from None
    except OSError as error:
        raise MtgUtilsError(f"{label} nicht lesbar: {path} ({error.strerror})") from None


def _current(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def write(path: Path, original: bytes | None, content: bytes) -> None:
    """Über eine temporäre Datei ersetzen, damit die Datei nie halb geschrieben ist.

    `original` ist der zuvor gelesene Inhalt, None bei einer neuen Datei.
    """
    handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    temp = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        if original is None:
            mask = os.umask(0)
            os.umask(mask)
            temp.chmod(0o666 & ~mask)
        else:
            shutil.copymode(path, temp)
        if _current(path) != original:
            raise MtgUtilsError(
                "Die Datei wurde während des Laufs geändert. Bitte erneut ausführen."
            )
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
