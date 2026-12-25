"use strict";
// ---------- Deckbau: Kandidaten aus drei Quellen in Main Deck und Sideboard legen (specs/deckbau.md) ----------
// Links die Kandidaten (EDHREC, Sammlung, alle Karten), rechts der Deckstand. Eine Änderung zeichnet nur die
// Markierungen neu, damit keine Karte unter dem Mauszeiger wegspringt.
const DB_PAGE = 120;
const dbStored = (key, fallback) => { try { return localStorage.getItem("mtg-utils." + key) ?? fallback; } catch { return fallback; } };
const dbStore = (key, value) => { try { localStorage.setItem("mtg-utils." + key, value); } catch { /* ohne Speicher gilt die Wahl bis zum Neuladen */ } };
const DB_DEFAULTS = { text: "", usage: "", inDeck: "", inSide: "", type: "", tags: "", cmcMin: "", cmcMax: "", priceMin: "", priceMax: "" };
const DB_INPUTS = { text: "#db-text", owned: "#db-owned", usage: "#db-usage", inDeck: "#db-in-deck", inSide: "#db-in-side", type: "#db-type", tags: "#db-tags",
  cmcMin: "#db-cmc-min", cmcMax: "#db-cmc-max", priceMin: "#db-price-min", priceMax: "#db-price-max" };
// Sortierung: [Bezeichnung, Wert je Karte, Standard aufsteigend?, Text an der Karte]
const DB_SORTS = {
  lift: ["Lift", (c) => dbEdValue(c, "lift"), false, (v) => (v == null ? "ohne Lift" : `Lift ${v.toFixed(1)}`)],
  synergy: ["Synergie", (c) => dbEdValue(c, "synergy"), false, (v) => (v == null ? "ohne Synergie" : `Synergie ${v > 0 ? "+" : ""}${percent(v)}`)],
  inclusion: ["Verbreitung", (c) => dbEdValue(c, "inclusion"), false, (v) => (v == null ? "ohne Verbreitung" : `Verbreitung ${percent(v)}`)],
  edhrec: ["EDHREC-Rang", (c) => c.edhrec_rank, true, (v) => (v == null ? "ohne Rang" : `EDHREC #${v}`)],
  price: ["Preis", (c) => c.price, false, (v, c) => (v == null ? "kein Preis" : cardPrice(c))],
  cmc: ["Manawert", (c) => c.cmc, true, (v) => `MW ${v}`],
  name: ["Name", (c) => c.name, true, () => null],
};
const db = {
  src: "edhrec",                       // "edhrec", "collection" oder "all"
  filter: { owned: dbStored("dbOwned", ""), ...DB_DEFAULTS, colors: [] },
  sort: "lift", rev: false, limit: DB_PAGE,
  coll: null, collError: "", collLoading: false,
  all: null, allQuery: "", allError: "", allLoading: false,  // all: {q, page, has_more, cards, tags}
  sideError: "", sideLoading: false,
  gen: 0,                              // zählt mit jedem Zurücksetzen hoch: Antworten von davor verfallen
  tiles: [],                           // Funktionen, die Markierungen und Knöpfe der gezeigten Karten auffrischen
  pending: 0, queue: Promise.resolve(),  // Änderungen laufen nacheinander
};
const DB_EMPTY = { cards: [], tags: [] };
const dbKey = (name) => fold(name.split(" // ")[0]);

// Anderes Deck, neuer Decktext oder neue Sammlung: nichts Altes zeigen
function dbReset() {
  Object.assign(db, { coll: null, collError: "", all: null, allQuery: "", allError: "", sideError: "", limit: DB_PAGE });
  db.filter.colors = [];
  db.gen++;
}

const dbData = () => (db.src === "edhrec" ? state.edhrec?.data : db.src === "collection" ? db.coll : db.all) ?? DB_EMPTY;

// Lift, Synergie und Verbreitung stammen von der EDHREC-Seite des Commanders, egal aus welcher Quelle die Karte kommt
function dbEdValue(card, field) {
  if (card[field] !== undefined) return card[field];
  const data = state.edhrec?.data;
  if (!data) return null;
  if (db.edFor !== data) { db.edFor = data; db.edByName = new Map(data.cards.map((c) => [dbKey(c.name), c])); }
  return db.edByName.get(dbKey(card.name))?.[field] ?? null;
}

// ---------- Besitz und Belegung ----------
const dbBasic = (c) => c.type_line.startsWith("Basic");
const dbOwnedKnown = () => state.deck.data.cards.some((c) => c.owned != null);
const dbOwns = (c) => dbBasic(c) || c.owned > 0;
const dbTaken = (c) => (c.used_in ?? []).filter((u) => u.list === "main").reduce((n, u) => n + u.copies, 0);
const dbFree = (c) => (dbBasic(c) ? Infinity : Math.max(0, (c.owned ?? 0) - dbTaken(c)));

function dbOwnText(c) {
  if (c.owned == null) return "";
  if (!dbOwns(c)) return `Fehlt · ${c.price == null ? "kein Preis" : eur(c.price)}`;
  return dbFree(c) ? "Habe ich" : "Verbaut";
}
// „Verbaut in: Atraxa · 1 von 2 frei“, nur für vorhandene Karten
function usageText(c) {
  if (!c.used_in?.length || !(c.owned > 0)) return "";
  const names = (list) => [...new Set(c.used_in.filter((u) => u.list === list).map((u) => u.name))].join(", ");
  const main = names("main"), side = names("side");
  return [main && `Verbaut in: ${main}`, side && `Sideboard von ${side}`,
    main && c.owned > 1 && `${dbFree(c)} von ${c.owned} frei`].filter(Boolean).join(" · ");
}
function ownershipDetail(card) {
  if (card.owned == null) return [];
  const own = dbBasic(card) ? "Basic Land: gilt als vorhanden." : card.owned > 0 ? `Besitz: ${card.owned}×` : "Nicht in der Sammlung.";
  return [own, usageText(card)].filter(Boolean).map((l) => h("p", {}, l)).concat(ownPrintsDetail(card));
}
// Alle eigenen Drucke der Karte; der gezeigte ist markiert
function ownPrintsDetail(card) {
  if (!card.owned_prints?.length) return [];
  const shown = (p) => card.print?.set === p.set && card.print.number.toLowerCase() === p.number && !!card.foil === !!p.finish;
  return [h("p", {}, "Deine Drucke:"), h("ul", { class: "own-prints" }, card.owned_prints.map((p) => h("li", {},
    `${p.count}× ${p.set.toUpperCase()} ${p.number}${p.finish ? (p.finish === "etched" ? " Etched" : " Foil") : ""}`, shown(p) && h("span", { class: "muted" }, " (gezeigt)"))))];
}

// ---------- Stand von Main Deck und Sideboard ----------
const dbCards = (list) => (list === "main" ? state.deck.data : state.side?.data)?.cards ?? [];
function dbCounts() {
  const main = state.deck.data, side = state.side?.data ?? null;
  if (!db.counts || db.counts.of !== main || db.counts.ofSide !== side) {
    const count = (list) => new Map(dbCards(list).map((c) => [dbKey(c.name), c.copies]));
    db.counts = { of: main, ofSide: side, main: count("main"), side: count("side") };
  }
  return db.counts;
}
const dbCopies = (name, list) => dbCounts()[list].get(dbKey(name)) ?? 0;
const dbLocked = (name, list) => list === "main" && dbKey(name) === dbKey(state.deck.commander) && dbCopies(name, "main") <= 1;

function dbEdit(name, action, list) {
  const id = state.deck.id;
  db.pending++; dbBusy();
  db.queue = db.queue.then(async () => {
    try {
      const res = await call("POST", `/api/decks/${id}/cards`, { name, action, list });
      if (state.deck?.id === id) dbApply(res);
    } catch (e) {
      if (state.deck?.id === id) status(e.message, true);
    }
    db.pending--; dbBusy();
  });
}
const dbBusy = () => { $("#db-saving").textContent = db.pending ? "Speichert …" : ""; };

function dbApply(res) {
  const { sideboard_data: side, ...deck } = res;
  state.deck = { ...state.deck, ...deck, error: undefined };
  state.side = { count: res.sideboard, data: side };
  // Die übrigen Reiter zeigen danach den neuen Stand
  state.coll = null; state.ovFound = null;
  for (const c of state.edhrec?.data.cards ?? []) c.in_deck = dbCopies(c.name, "main") > 0;
  $("#status").style.color = "";
  if (state.source !== "build") { render(); return; }
  status(""); sideTabLabel();
  dbRenderStand();
  for (const update of db.tiles) update();
}

// ---------- Daten laden ----------
async function dbLoadSide() {
  if (db.sideLoading) return;
  const id = state.deck.id;
  db.sideLoading = true;
  try {
    const res = await call("GET", `/api/decks/${id}/sideboard`);
    if (state.deck?.id === id && !state.side) state.side = res;
  } catch (e) { if (state.deck?.id === id) db.sideError = e.message; }
  db.sideLoading = false;
  if (state.source === "build") render();
}

async function dbLoadCollection() {
  if (db.collLoading) return;
  const id = state.deck.id, gen = db.gen;
  db.collLoading = true;
  try {
    const res = await call("GET", `/api/decks/${id}/collection?with_deck=1`);
    if (db.gen === gen) db.coll = res;
  } catch (e) { if (db.gen === gen) db.collError = e.message; }
  db.collLoading = false;
  if (state.source === "build") render();
}

// Seite der freien Suche laden; weitere Seiten kommen hinter die vorhandenen Karten
async function dbSearch(next = false) {
  const q = next ? db.all.q : $("#db-query").value.trim();
  if (db.allLoading) return;
  db.allError = "";
  if (!q) { db.all = null; db.allQuery = ""; dbRenderCandidates(); return; }
  const id = state.deck.id, gen = db.gen, page = next ? db.all.page + 1 : 1;
  db.allQuery = q; db.allLoading = true;
  if (!next) { db.all = null; db.limit = DB_PAGE; dbRenderCandidates(); } else dbNotes();
  try {
    const res = await call("GET", `/api/decks/${id}/cardsearch?q=${encodeURIComponent(q)}&page=${page}`);
    if (db.gen === gen) {
      const all = next ? db.all : { cards: [], tags: [] };
      const offset = all.cards.length;
      const tags = new Map(all.tags.map((t) => [key(t), t]));
      for (const t of res.data.tags) {
        const cards = t.cards.map((c) => ({ ...c, id: c.id + offset }));
        const known = tags.get(key(t));
        tags.set(key(t), known ? { ...known, cards: [...known.cards, ...cards] } : { ...t, cards });
      }
      db.all = { q: res.q, page, has_more: res.has_more, tags: [...tags.values()],
        cards: [...all.cards, ...res.data.cards.map((c) => ({ ...c, id: c.id + offset }))] };
      if (next) db.limit += res.data.cards.length;
    }
  } catch (e) { if (db.gen === gen) db.allError = e.message; }
  db.allLoading = false;
  if (state.source === "build") dbRenderCandidates();
}

// ---------- Filtern und sortieren ----------
function dbFiltered() {
  const f = db.filter, d = dbData(), known = dbOwnedKnown();
  const tagSets = mcTagSets(d, f.tags);
  const words = fold(f.text).split(/\s+/).filter(Boolean);
  const matches = (c) => { const hay = fold(`${c.name} ${c.type_line} ${c.oracle_text}`); return words.every((w) => hay.includes(w)); };
  const number = (v) => (v === "" ? null : Number(v));
  const [cmcMin, cmcMax, priceMin, priceMax] = [f.cmcMin, f.cmcMax, f.priceMin, f.priceMax].map(number);
  const yesNo = (value, wanted) => !wanted || (wanted === "yes") === value;
  const colors = f.colors.filter((c) => c !== "C");
  return d.cards.filter((c) => tagSets.every((s) => s.has(c.id)) && (!words.length || matches(c))
    && (!known || (yesNo(dbOwns(c), f.owned)
      && (!f.usage || (f.usage === "free" ? dbOwns(c) && dbFree(c) > 0 : c.owned > 0 && dbTaken(c) > 0))))
    && yesNo(dbCopies(c.name, "main") > 0, f.inDeck) && yesNo(dbCopies(c.name, "side") > 0, f.inSide)
    && (!f.type || c.type_line.includes(f.type))
    && (!f.colors.length || [...c.color_identity].every((x) => colors.includes(x)))
    && (cmcMin == null || c.cmc >= cmcMin) && (cmcMax == null || c.cmc <= cmcMax)
    && (priceMin == null || (c.price != null && c.price >= priceMin)) && (priceMax == null || (c.price != null && c.price <= priceMax)));
}

function dbSorted(cards) {
  const [, value, ascending] = DB_SORTS[db.sort];
  const dir = ascending !== db.rev ? 1 : -1;
  const rank = (c) => c.edhrec_rank ?? Infinity;
  const compare = (a, b) => (typeof a === "string" ? a.localeCompare(b) : a - b);
  return cards.map((c) => [c, value(c) ?? null]).sort(([a, x], [b, y]) =>
    (x == null) - (y == null)  // ohne Wert immer ans Ende, dort nach EDHREC-Rang
      || (x == null ? 0 : dir * compare(x, y)) || (rank(a) === rank(b) ? 0 : rank(a) - rank(b)) || a.name.localeCompare(b.name)).map(([c]) => c);
}

// ---------- Darstellung ----------
const dbButton = (text, title, onclick, disabled = false) => h("button", { type: "button", title, "aria-label": title, disabled, onclick }, text);
const DB_LISTS = { main: "Main Deck", side: "Sideboard" };

// − und ⇄ für eine Liste; der letzte Commander bleibt im Deck
function dbListButtons(name, list) {
  const locked = dbLocked(name, list), none = !dbCopies(name, list);
  const why = locked ? "Der Commander bleibt im Main Deck" : null;
  return [dbButton("−", why ?? `${name}: eine Kopie aus dem ${DB_LISTS[list]} entfernen`, () => dbEdit(name, "remove", list), locked || none),
    dbButton("⇄", why ?? `${name}: eine Kopie ins ${DB_LISTS[list === "main" ? "side" : "main"]} verschieben`, () => dbEdit(name, "move", list), locked || none)];
}

function dbTile(card) {
  const images = state.view === "images";
  const open = () => showDetail(card, { ds: dbData(), where: "build" });
  const metric = DB_SORTS[db.sort][3](DB_SORTS[db.sort][1](card) ?? null, card);
  const mark = h("span", { class: "stat" }), actions = h("div", { class: "db-actions" });
  const own = dbOwnText(card), usage = usageText(card);
  const info = (own || usage) && h("div", { class: "db-own" + (own.startsWith("Fehlt") ? " missing" : own === "Verbaut" ? " taken" : "") },
    [usage && own === "Verbaut" ? null : own, usage].filter(Boolean).join(" · "));
  const face = h("div", { class: images ? "card" + (card.images ? "" : " noimg") + (card.foil ? " foil" : "") : "db-name", tabindex: 0, role: "button", "aria-label": card.name,
    onclick: open, onkeydown: (e) => { if (e.key === "Enter") open(); } },
    images && card.images ? h("img", { src: card.images.normal, alt: card.name, loading: "lazy" }) : h("span", {}, card.name),
    metric && h("span", { class: images ? "ind" : "muted" }, images ? metric : ` · ${metric}`), mark);
  if (card.images) hoverPreview(face, card);
  const el = h("div", { class: images ? "db-tile" : "db-line" }, face, info, actions);
  const update = () => {
    const main = dbCopies(card.name, "main"), side = dbCopies(card.name, "side");
    mark.textContent = [main && `Im Deck${main > 1 ? ` ×${main}` : ""}`, side && `Im Sideboard${side > 1 ? ` ×${side}` : ""}`].filter(Boolean).join(" · ");
    mark.hidden = !mark.textContent;
    mark.classList.toggle("deck", main > 0);
    el.classList.toggle("in", main + side > 0);
    const focused = [...actions.children].indexOf(document.activeElement);
    actions.replaceChildren(
      dbButton("＋ Deck", `${card.name} ins Main Deck`, () => dbEdit(card.name, "add", "main")),
      dbButton("＋ Side", `${card.name} ins Sideboard`, () => dbEdit(card.name, "add", "side")),
      ...dbListButtons(card.name, main || !side ? "main" : "side"));
    if (focused >= 0) actions.children[focused].focus({ preventScroll: true });
  };
  update();
  db.tiles.push(update);
  return el;
}

function dbNotes() {
  const note = $("#db-note"), busy = (text) => note.replaceChildren(h("progress"), h("p", {}, text));
  if (db.src === "edhrec" && !state.edhrec && !state.edError) { busy("Daten werden von EDHREC geholt und nachgeschlagen …"); return; }
  if (db.src === "collection" && !db.coll && !db.collError) { busy("Sammlung wird geladen … Beim ersten Mal nach einem Neustart kann das bis zu einer Minute dauern."); return; }
  if (db.src === "all" && db.allLoading) { busy("Suche bei Scryfall …"); return; }
  const retry = (onclick) => h("button", { type: "button", onclick }, "Erneut versuchen");
  const error = db.src === "edhrec" ? state.edError : db.src === "collection" ? db.collError : db.allError;
  const again = { edhrec: () => { state.edError = ""; render(); }, collection: () => { db.collError = ""; render(); }, all: () => dbSearch() }[db.src];
  const r = state.edhrec;
  const lines = [error && h("span", { class: "err" }, error, " ", retry(again)),
    db.src !== "edhrec" && state.edError && h("span", { class: "muted" }, `Ohne Lift, Synergie und Verbreitung: ${state.edError}`),
    db.src === "edhrec" && r?.stale && h("span", { class: "muted" }, `EDHREC liefert gerade keine neuen Daten (${r.error}). Es gelten die vom ${new Date(r.fetched).toLocaleDateString("de-DE")}.`),
    db.src === "collection" && db.coll?.unknown.length > 0 && h("span", { class: "muted" }, `Nicht gefunden: ${db.coll.unknown.join(", ")}`),
    db.src === "all" && !error && !db.all && h("span", { class: "muted" }, "Scryfall-Suche über alle Karten, z. B. t:artifact mv<=2, o:\"draw a card\", otag:ramp. Farbidentität des Commanders, Commander-Format und Papierkarten werden immer ergänzt.")];
  note.replaceChildren(...lines.filter(Boolean));
}

function dbRenderCandidates() {
  dbNotes();
  const cards = dbSorted(dbFiltered()), shown = cards.slice(0, db.limit), rest = cards.length - shown.length;
  const total = dbData().cards.length;
  $("#db-search").disabled = db.allLoading;
  $("#db-summary").textContent = total ? `${cards.length} von ${total} Karten` : "";
  const labels = [...new Set(dbData().tags.map((t) => t.label))].sort((a, b) => a.localeCompare(b));
  $("#db-tag-list").replaceChildren(...labels.map((l) => h("option", { value: l })));
  db.tiles = [];
  const loaded = total > 0 || (db.src === "all" && db.all);
  $("#db-result").replaceChildren(...[
    shown.length ? h("div", { class: state.view === "images" ? "grid" : "db-lines" }, shown.map(dbTile))
      : loaded && h("p", { class: "muted" }, total ? "Keine Karten für diese Filter." : "Keine Treffer."),
    rest > 0 && h("button", { type: "button", onclick: () => { db.limit += DB_PAGE; dbRenderCandidates(); } }, `Mehr anzeigen (noch ${rest})`),
    db.src === "all" && db.all?.has_more && h("button", { type: "button", disabled: db.allLoading, onclick: () => dbSearch(true) }, "Mehr laden"),
  ].filter(Boolean));
}

// Vorhandene und fehlende Kopien einer Liste; reicht der Besitz nur für einen Teil, steht die Karte in beiden Blöcken
function dbSplit(list) {
  const have = [], missing = [];
  for (const c of [...dbCards(list)].sort((a, b) => a.name.localeCompare(b.name))) {
    const n = !dbOwnedKnown() || dbBasic(c) ? c.copies : Math.min(c.copies, c.owned ?? 0);
    if (n) have.push({ c, n });
    if (c.copies > n) missing.push({ c, n: c.copies - n });
  }
  return { have, missing };
}
const dbSum = (items) => items.reduce((sum, { n }) => sum + n, 0);
function dbCost(items) {
  const without = items.filter(({ c }) => c.price == null).length;
  return eur(items.reduce((sum, { c, n }) => sum + (c.price ?? 0) * n, 0)) + (without ? `, ${without} ohne Preis` : "");
}

function dbRow({ c, n }, list, missing) {
  const usage = usageText(c);
  const ds = list === "main" ? state.deck.data : state.side.data;
  const name = h("button", { type: "button", class: "linklike", onclick: () => showDetail(c, { ds, where: "build" }) }, c.name);
  if (c.images) hoverPreview(name, c);
  return h("li", {}, h("span", { class: "n" }, n),
    h("span", { class: "db-card" }, name, missing && h("span", { class: "muted" }, ` ${c.price == null ? "kein Preis" : eur(c.price)}`),
      usage && h("small", { class: dbFree(c) ? "muted" : "taken" }, usage)),
    h("span", { class: "db-actions" }, dbButton("＋", `${c.name}: eine Kopie ins ${DB_LISTS[list]}`, () => dbEdit(c.name, "add", list)), dbListButtons(c.name, list)));
}

function dbExport(title, items, unknown = []) {
  const merged = new Map();
  for (const { c, n } of items) merged.set(c.name, (merged.get(c.name) ?? 0) + n);
  const lines = [...merged].sort(([a], [b]) => a.localeCompare(b)).map(([name, n]) => `${n} ${name}`);
  showExport(title, lines, unknown.length ? ` Nicht enthalten, weil unbekannt: ${unknown.join(", ")}.` : "");
}

function dbRenderStand() {
  const deck = state.deck, known = dbOwnedKnown(), box = $("#db-stand"), scroll = box.scrollTop;
  const focused = [...box.querySelectorAll("button")].indexOf(document.activeElement);
  const splits = { main: dbSplit("main"), side: dbSplit("side") };
  const all = (list) => dbCards(list).map((c) => ({ c, n: c.copies }));
  const missing = [...splits.main.missing, ...splits.side.missing];
  const sideUnknown = state.side?.data?.unknown ?? [];
  const block = (title, items, list, isMissing) => items.length > 0 && [h("h4", {}, title), h("ul", { class: "db-list" }, items.map((i) => dbRow(i, list, isMissing)))];
  const section = (list, count) => [h("h3", {}, `${DB_LISTS[list]} (${count})`),
    ...(known ? [block(`Habe ich (${dbSum(splits[list].have)})`, splits[list].have, list, false),
      block(`Fehlt (${dbSum(splits[list].missing)} · ${dbCost(splits[list].missing)})`, splits[list].missing, list, true)]
      : [block("Karten", splits[list].have, list, false)]).filter(Boolean).flat()];
  const unknownNote = (names) => names.length > 0 && h("p", { class: "muted" }, `Nicht gefunden: ${names.join(", ")}`);
  box.replaceChildren(...[
    h("h2", {}, deck.commander),
    h("p", {}, h("strong", { class: deck.count === 100 ? "" : "db-off" }, `${deck.count}/100`), ` Karten · Sideboard ${deck.sideboard} `, h("span", { id: "db-saving", class: "muted", role: "status" })),
    deck.warnings?.length > 0 && h("ul", { class: "db-warn" }, deck.warnings.map((w) => h("li", {}, w))),
    h("div", { class: "row" }, h("span", { class: "muted" }, "Exportieren:"),
      dbButton("Deck", "Main Deck als Textliste", () => dbExport(deck.name, all("main"), deck.data.unknown)),
      dbButton("Sideboard", "Sideboard als Textliste", () => dbExport(`${deck.name} Sideboard`, all("side"), sideUnknown), !dbCards("side").length),
      known && dbButton("Fehlt", "Fehlende Karten aus Main Deck und Sideboard als Einkaufsliste", () => dbExport(`${deck.name} fehlt`, missing), !missing.length)),
    !known && h("p", { class: "muted" }, "Keine Sammlung gefunden: Besitz ist unbekannt."),
    ...section("main", deck.count), unknownNote(deck.data.unknown),
    ...section("side", deck.sideboard), unknownNote(sideUnknown),
    db.sideError && h("p", { class: "err" }, `Sideboard: ${db.sideError}`),
    !deck.sideboard && h("p", { class: "muted" }, "Noch leer."),
  ].filter(Boolean));
  dbBusy();
  box.scrollTop = scroll;
  if (focused >= 0) box.querySelectorAll("button")[focused]?.focus({ preventScroll: true });
}

function dbSyncInputs() {
  const f = db.filter, known = dbOwnedKnown();
  for (const [field, id] of Object.entries(DB_INPUTS)) if ($(id).value !== f[field]) $(id).value = f[field];
  $("#db-owned-label").hidden = $("#db-usage-label").hidden = !known;
  for (const b of document.querySelectorAll("#db-src button")) b.setAttribute("aria-pressed", b.dataset.src === db.src);
  for (const b of document.querySelectorAll("#db-view button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  const colors = [...(state.deck.commander_colors ?? "WUBRG"), "C"];
  $("#db-colors").replaceChildren(...colors.map((c) => h("button", { type: "button", title: c === "C" ? "Farblos" : LD_NAMES[c], "aria-pressed": f.colors.includes(c),
    onclick: () => { f.colors = f.colors.includes(c) ? f.colors.filter((x) => x !== c) : [...f.colors, c]; dbSyncInputs(); dbUpdate(); } }, c)));
  $("#db-sort").value = db.sort;
  dirButton("#db-dir", DB_SORTS[db.sort][2], db.rev);
  $("#db-search-row").hidden = db.src !== "all";
  if (document.activeElement !== $("#db-query")) $("#db-query").value = db.allQuery;
}
function dbUpdate() { db.limit = DB_PAGE; dbRenderCandidates(); }

function renderDeckbuildTab() {
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === "build");
  $("#colors-label").hidden = true;
  $("#app").hidden = false;
  $("#app").classList.add("overview");
  $("aside").hidden = $("#cards").hidden = $("#overview").hidden = true;
  $("#deckbuild").hidden = false;
  if (!$("#status").style.color) status("");
  const ready = !!state.deck.commander;
  $("#db-pick").hidden = ready; $("#db-main").hidden = !ready;
  if (!ready) {
    $("#db-cmd-list").replaceChildren(...state.deck.data.cards.filter((c) => /Legendary/.test(c.type_line)).map((c) => h("option", { value: c.name.split(" // ")[0] })));
    return;
  }
  if (!state.side && !db.sideError) dbLoadSide();
  if (!state.edhrec && !state.edError) loadEdhrec();  // liefert auch den anderen Quellen Lift, Synergie und Verbreitung
  if (db.src === "collection" && !db.coll && !db.collError) dbLoadCollection();
  dbSyncInputs();
  dbRenderStand();
  dbRenderCandidates();
}

// Commander im Deck speichern und das Deck neu auswerten (Farbidentität und Warnungen hängen daran)
async function setCommander(name) {
  const id = state.deck.id;
  await call("PUT", `/api/decks/${id}`, { commander: name || null });
  if (state.deck?.id !== id) return;
  state.edhrec = null; state.edError = ""; dbReset();
  await refreshDeck();
}

function initDeckbuild() {
  $("#db-type").append(...MC_TYPES.map(([value, label]) => h("option", { value }, label)));
  $("#db-sort").append(...Object.entries(DB_SORTS).map(([value, [label]]) => h("option", { value }, label)));
  for (const [field, id] of Object.entries(DB_INPUTS)) $(id).oninput = (e) => {
    db.filter[field] = e.target.value;
    if (field === "owned") dbStore("dbOwned", e.target.value);
    dbUpdate();
  };
  for (const b of document.querySelectorAll("#db-src button")) b.onclick = () => { db.src = b.dataset.src; db.limit = DB_PAGE; render(); };
  for (const b of document.querySelectorAll("#db-view button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
  $("#db-sort").onchange = (e) => { db.sort = e.target.value; db.rev = false; dbSyncInputs(); dbUpdate(); };
  $("#db-dir").onclick = () => { db.rev = !db.rev; dbSyncInputs(); dbUpdate(); };
  $("#db-reset").onclick = () => { db.filter = { ...DB_DEFAULTS, owned: "", colors: [] }; dbStore("dbOwned", ""); dbSyncInputs(); dbUpdate(); };
  $("#db-search").onclick = () => dbSearch();
  $("#db-query").onkeydown = (e) => { if (e.key === "Enter") dbSearch(); };
  const pick = async () => {
    const name = $("#db-commander").value.trim();
    if (!name) return;
    try { await setCommander(name); } catch (e) { status(e.message, true); }
  };
  $("#db-pick-save").onclick = pick;
  $("#db-commander").onkeydown = (e) => { if (e.key === "Enter") pick(); };
}
