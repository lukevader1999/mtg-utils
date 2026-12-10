"""Sammlung für die Web-App: der neueste Moxfield-Export im Datenordner (wie bei `missing`)."""

from pathlib import Path

from .. import files
from ..collection import config as collection_config
from ..collection import moxfield
from ..collection.models import Collection
from ..errors import MtgUtilsError


class CollectionSource:
    """Liest die Sammlung bei Bedarf und merkt sie sich, solange die Datei unverändert ist."""

    def __init__(self, path: Path | None = None, folder: Path = collection_config.DATA_DIR) -> None:
        self.path, self.folder = path, folder
        self._cached: tuple[Path, float, Collection] | None = None

    def _file(self) -> Path:
        if self.path:
            return self.path
        exports = sorted(self.folder.glob("*.csv"), key=lambda p: p.stat().st_mtime)
        if not exports:
            raise MtgUtilsError(
                f"Keine Sammlung gefunden. Moxfield-CSV in '{self.folder}' ablegen "
                "oder den Server mit --collection starten."
            )
        return exports[-1]

    def __call__(self) -> tuple[str, Collection]:
        path = self._file()
        try:
            mtime = path.stat().st_mtime
        except OSError as error:
            raise MtgUtilsError(f"Sammlung nicht lesbar ({error}).") from None
        if self._cached is None or self._cached[:2] != (path, mtime):
            _, text = files.read_text(path, "Sammlung")
            self._cached = (path, mtime, moxfield.parse(text))
        return path.name, self._cached[2]
