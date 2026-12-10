"""Neutrales Modell -> Textliste (`<Anzahl> <Name>` je Zeile) für den Moxfield-Import."""

from .models import Collection


def to_text(collection: Collection) -> str:
    """Eine Zeile je Karte, nach Name sortiert. Anzahl aus der Quelle, gleiche Karten summiert."""
    names = sorted(collection.names.items(), key=lambda item: item[1].casefold())
    return "".join(f"{collection.counts[key]} {name}\n" for key, name in names)
