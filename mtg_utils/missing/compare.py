"""Abgleich Setkarten gegen Sammlung (ohne Netzwerk)."""

from collections.abc import Iterable

from ..collection.models import Collection
from .models import SetCard


def missing_cards(cards: Iterable[SetCard], collection: Collection) -> list[SetCard]:
    return [card for card in cards if not collection.owns(card.name)]
