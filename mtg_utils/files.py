"""Notizen lesen, sicher schreiben und vergleichen."""

import difflib
import os
import shutil
import tempfile
from pathlib import Path

from .errors import MtgUtilsError


def read_text(path: Path, label: str = "Notiz") -> tuple[bytes, str]:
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
    """Über eine temporäre Datei ersetzen, damit die Notiz nie halb geschrieben ist.

    `original` ist der zuvor gelesene Inhalt, None bei einer neuen Notiz.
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
                "Die Notiz wurde während des Laufs geändert. Bitte erneut ausführen."
            )
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def diff(old: str, new: str, name: str) -> str:
    lines = difflib.unified_diff(
        old.splitlines(), new.splitlines(), name, f"{name} (neu)", lineterm=""
    )
    return "\n".join(lines)
