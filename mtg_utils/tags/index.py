"""Index oracle_id -> Tags, ohne Netzwerk und Dateizugriff."""

from collections.abc import Iterable
from typing import Any

from ..errors import MtgUtilsError
from . import config
from .models import Tag


class TagIndex:
    def __init__(self) -> None:
        self._tags: dict[str, Tag] = {}
        self._parents: dict[str, tuple[str, ...]] = {}
        self._by_oracle: dict[str, set[str]] = {}
        self._by_slug: dict[str, Tag] = {}

    @classmethod
    def build(cls, tag_objects: Iterable[dict[str, Any]]) -> "TagIndex":
        index = cls()
        aliases: list[tuple[str, Tag]] = []
        for obj in tag_objects:
            if obj.get("type") != config.ORACLE_TYPE:
                continue
            tag_id, slug = obj.get("id"), obj.get("slug")
            if not tag_id or not slug:
                raise MtgUtilsError(f"Tag-Objekt ohne 'id' oder 'slug': {obj.get('slug') or obj}")
            tag = Tag(tag_id, slug, obj.get("label") or slug)
            index._tags[tag_id] = tag
            index._parents[tag_id] = tuple(obj.get("parent_ids") or ())
            index._by_slug[slug] = tag
            aliases.extend((alias, tag) for alias in obj.get("aliases") or ())
            for tagging in obj.get("taggings") or ():
                oracle_id = tagging.get("oracle_id") if isinstance(tagging, dict) else None
                if not oracle_id:
                    raise MtgUtilsError(f"Tagging ohne 'oracle_id' im Tag '{slug}'.")
                index._by_oracle.setdefault(oracle_id.lower(), set()).add(tag_id)
        if not index._tags:
            raise MtgUtilsError("Tag-Datei: unerwartete Datei, keine Oracle-Tags gefunden.")
        for alias, tag in aliases:  # Slugs haben Vorrang vor Aliasen
            index._by_slug.setdefault(alias, tag)
        return index

    def tags_of(self, oracle_id: str, include_ancestors: bool = False) -> frozenset[Tag]:
        """Direkte Tags, mit `include_ancestors` zusätzlich alle Vorfahren."""
        seen: set[str] = set()
        pending = list(self._by_oracle.get(oracle_id.lower(), ()))
        while pending:
            tag_id = pending.pop()
            if tag_id in seen or tag_id not in self._tags:
                continue  # Zyklus oder ID außerhalb der Datei
            seen.add(tag_id)
            if include_ancestors:
                pending.extend(self._parents[tag_id])
        return frozenset(self._tags[i] for i in seen)

    def tag_by_slug(self, slug: str) -> Tag | None:
        return self._by_slug.get(slug)
