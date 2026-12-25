"""Routen der Web-App als reine Funktion: (Methode, Pfad, Inhalt) -> (Status, JSON)."""

import functools
import time
from datetime import datetime, timezone
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .. import card_search
from .. import chat as chat_cli
from .. import deck_search
from ..cards import Card, fetch_named
from .. import edhrec as edhrec_source
from .. import franchises
from ..collection.models import Collection
from ..deck import config as deck_config
from ..deck import edit as deck_edit
from ..deck import rules as deck_rules
from ..deck import usage as deck_usage
from ..errors import MtgUtilsError
from ..lands import LandSource
from ..names import match_key
from ..precons import PreconStore
from ..prices.catalog import Catalog
from ..prices.models import PriceGuide
from ..sets import SetStore, check_code, check_filter
from ..tags.index import TagIndex
from . import api, browse, chat_context, config
from .api import Fetch
from .own_prints import OwnPrints
from .store import Store


class HttpError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _text(body: Any, key: str, required: bool = False) -> str | None:
    if not isinstance(body, dict) or key not in body:
        if required:
            raise HttpError(400, f'Feld "{key}" fehlt.')
        return None
    if not isinstance(body[key], str):
        raise HttpError(400, f'Feld "{key}" muss Text sein.')
    return body[key]


def _patterns(value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
        raise HttpError(400, "Erwartet wird eine Liste von Texten.")
    cleaned = list(dict.fromkeys(p.strip() for p in value if p.strip()))
    if len(cleaned) > config.MAX_PATTERNS or any(len(p) > config.MAX_PATTERN_LENGTH for p in cleaned):
        raise HttpError(400, "Blacklist zu lang.")
    return cleaned


def _categories(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > config.MAX_CATEGORIES:
        raise HttpError(400, "Kategorien: Liste mit höchstens " f"{config.MAX_CATEGORIES} Einträgen erwartet.")
    result = []
    for item in value:
        if not isinstance(item, dict):
            raise HttpError(400, "Kategorien: Objekte erwartet.")
        name = item.get("name")
        type_ = item.get("type") or ""
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > config.MAX_CATEGORY_NAME:
            raise HttpError(400, "Jede Kategorie braucht einen Namen.")
        if not isinstance(type_, str) or len(type_) > config.MAX_PATTERN_LENGTH:
            raise HttpError(400, "Ungültiger Kartentyp.")
        tags = _patterns(item.get("tags") or [])
        if len(tags) > config.MAX_CATEGORY_TAGS:
            raise HttpError(400, "Zu viele Tags in einer Kategorie.")
        if not tags and not type_.strip():
            raise HttpError(400, f"„{name.strip()}“ braucht Tags oder einen Kartentyp.")
        result.append({"name": name.strip(), "tags": tags, "type": type_.strip()})
    return result


def _commander(value: Any) -> str | None:
    if value is not None and not isinstance(value, str):
        raise HttpError(400, "Commander muss Text sein.")
    value = (value or "").strip()
    if len(value) > config.MAX_NAME_LENGTH:
        raise HttpError(400, "Commander-Name zu lang.")
    return value or None


def _check_sideboard(text: str) -> None:
    parsed = api.parse_deck(text)
    if not parsed.counts:
        raise MtgUtilsError("Das Sideboard enthält keine Karten.")
    if len(parsed.counts) > config.MAX_CARDS:
        raise MtgUtilsError(f"Zu viele Karten im Sideboard (höchstens {config.MAX_CARDS}).")


def _name(value: str | None) -> str:
    return (value or "").strip()[: config.MAX_NAME_LENGTH] or config.DEFAULT_DECK_NAME


class App:
    def __init__(
        self,
        index: TagIndex,
        lookup: Fetch,
        store: Store,
        collection: Callable[[], tuple[str, Collection]] | None = None,
        named: Callable[[str], Card] = fetch_named,
        edhrec: edhrec_source.EdhrecStore | None = None,
        sets: SetStore | None = None,
        prices: Callable[[bool], PriceGuide] | None = None,
        precons: PreconStore | None = None,
        print_lookup: browse.PrintLookup | None = None,
        oracle_lookup: browse.PrintLookup | None = None,
        catalog: Callable[[bool], Catalog] | None = None,
        card_index: Any = None,
        lands: LandSource | None = None,
        search: Callable[[Iterable[str], str], list[str]] = deck_search.matching_names,
        chat: chat_cli.Chat | None = None,
        find_cards: Callable[[str, str, int], tuple[list[Card], bool]] = card_search.search,
    ) -> None:
        self.find_cards = find_cards
        self.search = search
        self.chat = chat if chat is not None else chat_cli.Chat()
        self.card_index, self.lands = card_index, lands
        self.print_lookup, self.oracle_lookup, self.catalog = print_lookup, oracle_lookup, catalog
        self.collection_rows = getattr(collection, "rows", None)
        self.own_prints = OwnPrints(self.collection_rows, print_lookup)
        self.edhrec, self.sets, self.prices, self.precons = edhrec, sets, prices, precons
        self.collection_prints = getattr(collection, "prints", None)
        self.save_collection = getattr(collection, "save", None)
        self.index, self.lookup, self.store, self.collection = index, lookup, store, collection
        self.named = functools.lru_cache(maxsize=256)(named)

    def _prices(self) -> tuple[Catalog, PriceGuide] | None:
        """Preislisten für den Preis je Karte; ohne sie (nicht konfiguriert, Cardmarket nicht erreichbar) bleibt `price` leer."""
        if not (self.prices and self.catalog):
            return None
        try:
            return self.catalog(False), self.prices(False)
        except MtgUtilsError:
            return None

    def _build(self, text: str) -> dict[str, Any]:
        return api.build(text, self.index, self.lookup, prices=self._prices(), print_lookup=self.print_lookup,
                         own=self.own_prints)

    def _deck(self, deck_id: str) -> dict[str, Any]:
        deck = self.store.get_deck(deck_id)
        if deck is None:
            raise HttpError(404, "Deck nicht gefunden.")
        return deck

    def _owned(self) -> Collection | None:
        """Sammlung nach Name; `None`, wenn es keine gibt (der Besitz ist dann unbekannt)."""
        try:
            return self.collection()[1] if self.collection else None
        except MtgUtilsError:
            return None

    def _annotate(self, data: dict[str, Any], deck_id: str) -> dict[str, Any]:
        """Besitz und Belegung durch die anderen Decks je Karte."""
        return api.annotate(data, self._owned(), deck_usage.used_in(self.store.all_decks(), exclude=deck_id),
                            self.own_prints.listed)

    def _list_prints(self, cards: list[dict[str, Any]]) -> None:
        """Eigene Drucke für den Kartendialog eintragen (sonst macht das `_annotate`)."""
        for card in cards:
            card["owned_prints"] = self.own_prints.listed(card["name"])

    def _commander_card(self, deck: dict[str, Any]) -> Card | None:
        """Karte des Commanders; `None` ohne Commander oder wenn er nicht zu finden ist."""
        if not deck.get("commander"):
            return None
        try:
            return self.named(deck["commander"].casefold())
        except MtgUtilsError:
            return None

    def _evaluated(self, deck: dict[str, Any], data: dict[str, Any] | None = None) -> dict[str, Any]:
        """Auswertung eines Decks samt Besitz und, mit Commander, Farbidentität und Warnungen."""
        data = self._build(deck["text"]) if data is None else data
        commander = self._commander_card(deck)
        notes: list[str] = []
        if deck.get("commander"):
            parsed = api.parse_deck(deck["text"])
            notes = deck_rules.warnings(parsed, self.lookup(parsed.names.values()), commander)
            if commander is None:
                notes.insert(0, f"Commander „{deck['commander']}“ nicht gefunden, die Farbidentität ist unbekannt.")
        return {
            "text": deck["text"], "data": self._annotate(data, deck["id"]), "warnings": notes,
            "commander_colors": commander.color_identity if commander else None,
        }

    def _edit(self, deck_id: str, body: Any) -> dict[str, Any]:
        """Eine Kopie hinzufügen, entfernen oder verschieben; gespeichert wird nur, was sich auswerten lässt."""
        name = (_text(body, "name", required=True) or "").strip()
        action, source = _text(body, "action", required=True), _text(body, "list", required=True)
        if action not in ("add", "remove", "move") or source not in ("main", "side"):
            raise HttpError(400, "Ungültige Aktion oder Liste.")
        if not name or len(name) > config.MAX_CARD_NAME_LENGTH:
            raise HttpError(400, "Bitte einen Kartennamen angeben.")
        with self.store.lock:
            deck = self._deck(deck_id)
            lists = {"main": deck["text"], "side": deck.get("sideboard") or ""}
            if action == "add":
                card = self.lookup([name]).get(match_key(name))
                if card is None:
                    raise MtgUtilsError(f"Karte „{name}“ nicht gefunden.")
                own = self.own_prints([card.name]).get(match_key(card.name))
                lists[source] = deck_edit.add(
                    lists[source], card.name, (own["set"], own["number"], own["finish"]) if own else None)
            else:
                commander = deck.get("commander")
                if (source == "main" and commander and match_key(commander) == match_key(name)
                        and api.parse_deck(lists["main"]).amount(name) <= 1):
                    raise MtgUtilsError("Der Commander lässt sich im Deckbau nicht entfernen.")
                if action == "remove":
                    lists[source] = deck_edit.remove(lists[source], name)
                else:
                    target = "side" if source == "main" else "main"
                    lists[source], lists[target] = deck_edit.move(lists[source], lists[target], name)
            if not api.parse_deck(lists["side"]).counts:
                lists["side"] = ""
            data = self._build(lists["main"])
            if lists["side"]:
                _check_sideboard(lists["side"])
            deck = self.store.update_deck(deck_id, text=lists["main"], sideboard=lists["side"] or None) or deck
        result = {**self._meta(deck), **self._evaluated(deck, data), "sideboard_data": None}
        try:
            result["sideboard_data"] = self._sideboard_data(deck)
        except MtgUtilsError as error:  # das Main Deck bleibt nutzbar
            result["warnings"].append(f"Sideboard nicht auswertbar: {error}")
        return result

    def _sideboard_data(self, deck: dict[str, Any]) -> dict[str, Any] | None:
        text = deck.get("sideboard") or ""
        return self._annotate(self._build(text), deck["id"]) if text.strip() else None

    def _deck_lands(self, deck: dict[str, Any], catalog: list[Any]) -> dict[str, Any]:
        """Landauswertung eines Decks; die Farben stammen vom Commander, sonst aus den Karten des Decks."""
        parsed = api.parse_deck(deck["text"])
        colors, source = None, "deck"
        if deck.get("commander"):
            try:
                colors, source = self.named(deck["commander"].casefold()).color_identity, "commander"
            except MtgUtilsError:
                pass  # Commander unbekannt: Farben des Decks
        if colors is None:
            colors = api.build(deck["text"], self.index, self.lookup)["colors"]
        found = self.lookup(parsed.names.values())
        return {"id": deck["id"], "name": deck["name"], **api.lands_of_deck(
            parsed, found, catalog, colors, source, api.shown_prints(deck["text"], parsed, self.print_lookup, self.own_prints), self.index, self._prices())}

    @staticmethod
    def _count(text: str) -> int:
        """Anzahl Karten einer Liste, auch der bei Scryfall unbekannten (0, wenn sie leer oder unlesbar ist)."""
        try:
            return sum(api.parse_deck(text).counts.values()) if text.strip() else 0
        except MtgUtilsError:
            return 0

    @staticmethod
    def _meta(deck: dict[str, Any]) -> dict[str, Any]:
        custom = deck.get("categories")
        categories = [dict(c) for c in config.DEFAULT_CATEGORIES] if custom is None else custom
        return {
            **{k: deck[k] for k in ("id", "name", "updated", "blacklist")},
            "commander": deck.get("commander"),
            "count": App._count(deck["text"]),
            "sideboard": App._count(deck.get("sideboard") or ""),
            "categories": categories,
            "customized": custom is not None,
        }

    def _chat_context(self, deck: dict[str, Any], view: Any, with_collection: bool, with_sideboard: bool = False) -> str:
        """Alles, was die Oberfläche über das Deck weiß, als Text für die KI."""
        data = self._build(deck["text"])
        parsed = api.parse_deck(deck["text"])
        found = self.lookup(parsed.names.values())
        commander = None
        if deck.get("commander"):
            try:
                commander = self.named(deck["commander"].casefold())
            except MtgUtilsError:
                pass  # ohne Commander-Karte bleibt der Name
        meta = self._meta(deck)
        custom = self.store.blacklist()
        hidden = [*(deck_config.DEFAULT_BLACKLIST if custom is None else custom), *deck.get("blacklist", [])]
        extra = None
        if with_collection and self.collection:
            owned = self.collection()[1]
            extra = api.build_candidates(owned, deck["text"], self.index, self.lookup)["cards"]
        side = None
        if with_sideboard and (deck.get("sideboard") or "").strip():
            side_data = self._build(deck["sideboard"])
            side = (side_data, self.lookup(api.parse_deck(deck["sideboard"]).names.values()))
        return chat_context.deck_context(
            deck, data, found, meta["categories"], hidden, chat_context.clean_view(view), commander, extra, side)

    def _chat_prompt(self, body: Any) -> tuple[str, dict[str, Any]]:
        """(Prompt, Größe) für die Anfrage; die Größe ist eine Schätzung in Tokens samt Kontextfenster des Modells."""
        if not isinstance(body, dict):
            raise HttpError(400, "Erwartet wird ein Objekt.")
        messages = chat_cli.check_messages(body.get("messages"))
        deck_id = body.get("deck")
        deck = self.store.get_deck(deck_id) if isinstance(deck_id, str) else None
        if deck is None:
            raise HttpError(404, "Deck nicht gefunden.")
        available = self.chat.models()
        model, effort = chat_cli.check_choice(available, body.get("model"), body.get("effort"))
        context = self._chat_context(deck, body.get("view"), body.get("collection") is True, body.get("sideboard") is True)
        prompt = chat_cli.build_prompt(context, messages)
        entry = next((m for m in available if m["slug"] == model), available[0] if available else None)
        size = {"tokens": chat_cli.estimate_tokens(prompt), "window": entry["context_window"] if entry else 0,
                "model": model, "effort": effort}
        return prompt, size

    def _chat_answer(self, body: Any) -> str:
        prompt, size = self._chat_prompt(body)
        return self.chat.ask(prompt, size["model"], size["effort"])

    def handle(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        url = urlsplit(path)
        parts = [p for p in url.path.split("/") if p]
        try:
            return self._route(method, parts[1:], body, parse_qs(url.query))
        except MtgUtilsError as error:
            return 400, {"error": str(error)}
        except HttpError as error:
            return error.status, {"error": str(error)}

    def _route(
        self, method: str, parts: list[str], body: Any, query: dict[str, list[str]]
    ) -> tuple[int, Any]:
        match parts:
            case ["decks"]:
                if method == "GET":
                    return 200, {"decks": self.store.list_decks()}
                if method == "POST":
                    name = _text(body, "name") or ""
                    commander = _commander(body.get("commander") if isinstance(body, dict) else None)
                    if commander and "text" not in body:  # neues Deck, das nur aus dem Commander besteht
                        commander = self.named(commander.casefold()).name
                        text, name = f"1 {commander}", name if name.strip() else commander
                    else:
                        text = _text(body, "text", required=True) or ""
                    data = self._build(text)  # fehlerhafte Decks werden nicht gespeichert
                    deck = self.store.create_deck(_name(name), text, commander)
                    return 200, {**self._meta(deck), **self._evaluated(deck, data)}
            case ["decks", deck_id]:
                deck = self.store.get_deck(deck_id)
                if deck is None:
                    raise HttpError(404, "Deck nicht gefunden.")
                if method == "GET":
                    result = {**self._meta(deck), "text": deck["text"]}
                    try:
                        result.update(self._evaluated(deck))
                    except MtgUtilsError as error:  # Text bleibt bearbeitbar
                        result.update(data=None, error=str(error))
                    return 200, result
                if method == "PUT":
                    fields: dict[str, Any] = {}
                    text = _text(body, "text")
                    name = _text(body, "name")
                    data = None
                    if text is not None:
                        data = self._build(text)
                        fields["text"] = text
                    if name is not None:
                        fields["name"] = _name(name)
                    if isinstance(body, dict) and "blacklist" in body:
                        fields["blacklist"] = _patterns(body["blacklist"])
                    if isinstance(body, dict) and "commander" in body:
                        fields["commander"] = _commander(body["commander"])
                    if isinstance(body, dict) and "sideboard" in body:
                        value = body["sideboard"]
                        if value is not None and not isinstance(value, str):
                            raise HttpError(400, "Sideboard muss Text sein.")
                        if value and value.strip():
                            if value.lstrip().startswith('"') and not api.is_moxfield_csv(value):
                                raise MtgUtilsError("Das ist keine Moxfield-CSV (Spalten Count und Name fehlen).")
                            _check_sideboard(value)
                        fields["sideboard"] = value if value and value.strip() else None
                    if isinstance(body, dict) and "categories" in body:
                        value = body["categories"]
                        fields["categories"] = None if value is None else _categories(value)
                    deck = self.store.update_deck(deck_id, **fields) or deck
                    result = self._meta(deck)
                    if data is not None:
                        result.update(self._evaluated(deck, data))
                    return 200, result
                if method == "DELETE":
                    self.store.delete_deck(deck_id)
                    return 200, {}
            case ["decks", deck_id, "cards"] if method == "POST":
                return 200, self._edit(deck_id, body)
            case ["decks", deck_id, "cardsearch"] if method == "GET":
                deck = self._deck(deck_id)
                if not deck.get("commander"):
                    raise HttpError(400, "Kein Commander gewählt.")
                text = deck_search.check_query((query.get("q") or [""])[0])
                try:
                    page = int((query.get("page") or ["1"])[0])
                except ValueError:
                    raise HttpError(400, "Ungültige Seite.") from None
                colors = self.named(deck["commander"].casefold()).color_identity
                cards, more = self.find_cards(text, colors, page) if text else ([], False)
                found = {match_key(c.name): c for c in cards if c.oracle_id}
                if not found:
                    return 200, {"q": text, "data": api.empty(colors, []), "has_more": more}
                wanted = Collection()
                for card in found.values():
                    wanted.add(card.name, 1)
                data = api.assemble(wanted, found, self.index, colors, self._prices(),
                                    self.own_prints(wanted.names.values()))
                return 200, {"q": text, "data": self._annotate(data, deck_id), "has_more": more}
            case ["decks", deck_id, "collection"] if method == "GET":
                deck = self._deck(deck_id)
                if self.collection is None:
                    raise HttpError(400, "Keine Sammlung konfiguriert.")
                name, owned = self.collection()
                restrict = query.get("all") != ["1"]
                with_deck = query.get("with_deck") == ["1"]
                commander_card = self._commander_card(deck) if with_deck else None  # Deckbau: Farben des Commanders
                result = api.build_candidates(
                    owned, deck["text"], self.index, self.lookup, restrict, self._prices(), with_deck,
                    commander_card.color_identity if commander_card else None, self.own_prints)
                return 200, {**self._annotate(result, deck_id), "source": name, "restricted": restrict}
            case ["chat"]:
                if method == "GET":
                    return 200, self.chat.status()
                if method == "POST":
                    return 200, {"answer": self._chat_answer(body)}
            case ["chat", "context"] if method == "POST":
                return 200, self._chat_prompt(body)[1]
            case ["chat", "login"]:
                if method == "POST":
                    return 200, self.chat.login.start()
                if method == "DELETE":
                    self.chat.login.cancel()
                    return 200, self.chat.login.snapshot()
            case ["chat", "logout"] if method == "POST":
                self.chat.logout()
                return 200, self.chat.status()
            case ["decks", deck_id, "sideboard"] if method == "GET":
                deck = self._deck(deck_id)
                return 200, {"count": self._count(deck.get("sideboard") or ""), "data": self._sideboard_data(deck)}
            case ["decks", deck_id, "search"] if method == "GET":
                deck = self.store.get_deck(deck_id)
                if deck is None:
                    raise HttpError(404, "Deck nicht gefunden.")
                text = deck_search.check_query((query.get("q") or [""])[0])
                names = api.parse_deck(deck["text"]).names.values()
                return 200, {"q": text, "names": self.search(names, text) if text else []}
            case ["decks", deck_id, "edhrec"] if method == "GET":
                deck = self.store.get_deck(deck_id)
                if deck is None:
                    raise HttpError(404, "Deck nicht gefunden.")
                commander = deck.get("commander")
                if not commander:
                    raise HttpError(400, "Kein Commander gewählt.")
                if self.edhrec is None:
                    raise HttpError(400, "EDHREC ist nicht konfiguriert.")
                slug = edhrec_source.commander_slug(commander)
                page = self.edhrec.get(slug, refresh=query.get("refresh") == ["1"])
                owned = self._owned()
                precon_cards, precon_error = [], ""
                if page.precon and self.precons:
                    try:
                        precon_cards = self.precons.cards(page.precon)
                    except MtgUtilsError as error:  # die Empfehlungen bleiben nutzbar
                        precon_error = str(error)
                prices = self._prices()  # ohne Preise bleiben die Empfehlungen nutzbar
                data = api.build_edhrec(
                    page, api.parse_deck(deck["text"]), owned, self.index, self.lookup, precon_cards, prices, self.own_prints)
                return 200, {
                    "commander": commander,
                    "slug": slug,
                    "fetched": datetime.fromtimestamp(page.fetched, timezone.utc).isoformat(timespec="seconds"),
                    "stale": page.stale,
                    "error": page.error,
                    "decks": max((c.potential_decks for c in page.cards), default=0),
                    "owned_known": owned is not None,
                    "precon": page.precon if precon_cards else None,
                    "precon_error": precon_error,
                    "data": self._annotate(data, deck_id),
                }
            case ["treatments", "blacklist"]:
                if method == "PUT":
                    value = body.get("keys") if isinstance(body, dict) else None
                    self.store.set_treatment_blacklist(_patterns(value))
                if method in ("GET", "PUT"):
                    return 200, {"keys": self.store.treatment_blacklist()}
            case ["franchises"] if method == "GET":
                return 200, {"set": franchises.SET_CODE, "franchises": [
                    {"key": f.key, "name": f.name, "count": f.count, "query": f.query, "note": f.note}
                    for f in franchises.FRANCHISES]}
            case ["lands"] if method == "GET":
                if self.lands is None:
                    raise HttpError(400, "Dual-Lands sind nicht konfiguriert.")
                catalog = self.lands.cards()
                deck_id = (query.get("deck") or [""])[0]
                deck_info = None
                if deck_id:
                    deck = self.store.get_deck(deck_id)
                    if deck is None:
                        raise HttpError(404, "Deck nicht gefunden.")
                    deck_info = self._deck_lands(deck, catalog)
                data = api.build_lands(catalog, self._prices(), deck_info, self.own_prints)
                self._list_prints(data["cards"])
                if deck_info:
                    self._list_prints(deck_info["lands_all"])
                return 200, data
            case ["index"] if method == "GET":
                if self.card_index is None:
                    raise HttpError(404, "Kein Kartenindex.")
                return 200, self.card_index.status()
            case ["sets"] if method == "GET":
                if self.sets is None:
                    raise HttpError(400, "Sets sind nicht konfiguriert.")
                found = self.sets.sets(refresh=query.get("refresh") == ["1"])
                return 200, {"sets": [
                    {"code": s.code, "name": s.name, "released": s.released, "type": s.kind, "count": s.count}
                    for s in found]}
            case ["sets", code, "progress"] if method == "GET":
                if self.sets is None:
                    raise HttpError(400, "Sets sind nicht konfiguriert.")
                found = self.sets.progress(check_code(code), check_filter((query.get("q") or [""])[0]))
                return 200, {"progress": found, "now": time.time()}
            case ["sets", code, "treatments"] if method == "GET":
                if self.sets is None or self.prices is None:
                    raise HttpError(400, "Treatments sind nicht konfiguriert.")
                code, refresh = check_code(code), query.get("refresh") == ["1"]
                extra = check_filter((query.get("q") or [""])[0])
                fetched, prints = self.sets.prints(code, refresh=refresh, extra=extra)
                if not prints:
                    raise HttpError(404, f"Keine Karten für das Set '{code}'" + (f" und den Filter „{extra}“." if extra else "."))
                info = next((s for s in self.sets.sets() if s.code == code), None)
                guide = self.prices(refresh)
                if query.get("owned") == ["1"]:
                    if self.collection_prints is None:
                        raise HttpError(400, "Keine Sammlung konfiguriert.")
                    owned_prints = self.collection_prints()[1]
                    owned_names = self.collection()[1] if self.collection else Collection()
                    data = api.build_treatments(info, code, fetched, prints, guide, owned_prints, owned_names)
                else:
                    data = api.build_treatments(info, code, fetched, prints, guide)
                data["query"] = extra
                return 200, data
            case ["tags", slug, "cards"] if method == "GET":
                if self.oracle_lookup is None or self.prices is None or self.catalog is None:
                    raise HttpError(400, "Tag-Ansicht nicht verfügbar.")
                owned = self._owned()
                data = browse.build_tag(slug, self.index, self.oracle_lookup, self.prices(False),
                                        self.catalog(False), owned, self.own_prints)
                self._list_prints(data["cards"])
                return 200, data
            case ["collection", "cards"] if method == "GET":
                if self.collection_rows is None or self.print_lookup is None or self.prices is None:
                    raise HttpError(400, "Keine Sammlung konfiguriert.")
                name, rows = self.collection_rows()
                data = browse.build(rows, self.print_lookup, self.lookup, self.prices(False), self.index)
                return 200, {**data, "source": name}
            case ["collection"]:
                if method == "GET":
                    if self.collection is None:
                        raise HttpError(400, "Keine Sammlung konfiguriert.")
                    name, owned = self.collection()
                    return 200, {"source": name, "cards": sum(owned.counts.values())}
                if method == "PUT":
                    if self.save_collection is None:
                        raise HttpError(400, "Hochladen ist nicht möglich.")
                    name, owned = self.save_collection(_text(body, "text", required=True) or "")
                    return 200, {"source": name, "cards": sum(owned.counts.values())}
            case ["card"]:
                if method == "GET":
                    text = (query.get("name") or [""])[0].strip()
                    if not text or len(text) > config.MAX_NAME_LENGTH:
                        raise HttpError(400, "Bitte einen Kartennamen angeben.")
                    info = api.card_info(self.named(text.casefold()), self.index)
                    prices = self._prices()  # ohne Preise bleibt die Karte nutzbar
                    info["price"] = api._cheapest(info["name"], *prices) if prices else None
                    owned = self._owned()
                    return 200, {
                        **api.printed_entry(info, self.own_prints([info["name"]]).get(match_key(info["name"])), prices),
                        "owned": None if owned is None else owned.amount(info["name"]),
                        "owned_prints": self.own_prints.listed(info["name"])}
            case ["blacklist"]:
                if method == "GET":
                    custom = self.store.blacklist()
                    return 200, {
                        "patterns": list(deck_config.DEFAULT_BLACKLIST) if custom is None else custom,
                        "default": list(deck_config.DEFAULT_BLACKLIST),
                        "customized": custom is not None,
                    }
                if method == "PUT":
                    value = body.get("patterns") if isinstance(body, dict) else None
                    self.store.set_blacklist(None if value is None else _patterns(value))
                    return self._route("GET", parts, None, query)
            case _:
                raise HttpError(404, "Nicht gefunden.")
        raise HttpError(405, "Methode nicht erlaubt.")
