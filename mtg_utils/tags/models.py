"""Datenklassen."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Tag:
    id: str
    slug: str
    label: str
