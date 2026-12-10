"""Tags eines Decks zählen (ohne Netzwerk und Dateizugriff)."""

from collections import Counter
from collections.abc import Sequence
from fnmatch import fnmatchcase

from ..cards import Card
from ..collection.models import Collection
from ..errors import MtgUtilsError
from ..names import match_key
from ..tags.index import TagIndex
from ..tags.models import Tag
from .models import CardMatch, DeckStats, TagCount


def _ranked(counts: Counter[Tag]) -> list[TagCount]:
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0].label.casefold(), item[0].slug))
    return [TagCount(tag, n) for tag, n in ordered]


def count_tags(
    deck: Collection,
    cards: dict[str, Card],
    index: TagIndex,
    exclude: Sequence[str] = (),
    wanted: Sequence[Tag] = (),
) -> DeckStats:
    """Zählt je Tag die Kopien. `inherited` enthält nur Tags, die über Eltern kommen.

    `exclude` sind Slugs oder Muster mit `*`; solche Tags werden nicht ausgegeben.
    `wanted` sind Tags, deren Karten aufgelistet werden (unabhängig von `exclude`).
    """

    def shown(tag: Tag) -> bool:
        return not any(fnmatchcase(tag.slug, pattern) for pattern in exclude)

    stats = DeckStats()
    direct: Counter[Tag] = Counter()
    colors: set[str] = set()
    found: dict[str, list[CardMatch]] = {tag.id: [] for tag in wanted}
    inherited: Counter[Tag] = Counter()
    for key, amount in deck.counts.items():
        name = deck.names.get(key, key)
        card = cards.get(key) or cards.get(match_key(name))
        if card is None or not card.oracle_id:
            stats.unknown.append(name)
            continue
        stats.total += amount
        colors.update(card.color_identity)
        own = index.tags_of(card.oracle_id)
        if own:
            stats.tagged += amount
        else:
            stats.untagged.append(card.name)
        everything = index.tags_of(card.oracle_id, include_ancestors=True)
        for tag in wanted:
            if tag in everything:
                found[tag.id].append(CardMatch(card.name, card.url, amount, tag in own))
        for tag in filter(shown, own):
            direct[tag] += amount
        for tag in filter(shown, everything - own):
            inherited[tag] += amount
    if not stats.total:
        raise MtgUtilsError("Keine Karte des Decks bei Scryfall gefunden.")
    stats.colors = "".join(c for c in "WUBRG" if c in colors)
    stats.direct = _ranked(direct)
    stats.inherited = _ranked(inherited)
    for tag in wanted:
        stats.matches.append((tag, sorted(found[tag.id], key=lambda m: m.name.casefold())))
    stats.unknown.sort()
    stats.untagged.sort()
    return stats
