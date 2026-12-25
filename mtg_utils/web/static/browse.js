"use strict";
// ---------- Meine Sammlung und Tag-Ansicht: Karten filtern, sortieren, auswerten ----------
// Beide Ansichten teilen sich Oberfläche und Code, haben aber je eigene Filter und Sortierung.
// "mine": alle Drucke der Sammlung. "tag": alle Karten mit einem Tag (state.tagSlug), mit Besitz.
const MC_PAGE = 200;
const MC_RARITY = { common: 1, uncommon: 2, rare: 3, mythic: 4, special: 5, bonus: 6 };
const MC_TYPES = [["Creature", "Kreatur"], ["Instant", "Instant"], ["Sorcery", "Sorcery"], ["Artifact", "Artefakt"],
  ["Enchantment", "Verzauberung"], ["Planeswalker", "Planeswalker"], ["Battle", "Schlacht"], ["Land", "Land"]];
const MC_DEFAULTS = { text: "", tags: "", set: "", type: "", rarity: "", colors: [], colorMode: "within", finish: "", language: "",
  deck: "", owned: "", direct: "", cmcMin: "", cmcMax: "", priceMin: "", priceMax: "", countMin: "" };
const MC_INPUTS = { text: "#mc-text", tags: "#mc-tags", set: "#mc-set", type: "#mc-type", rarity: "#mc-rarity", colorMode: "#mc-color-mode",
  finish: "#mc-finish", language: "#mc-language", deck: "#mc-deck", owned: "#mc-owned", direct: "#mc-direct",
  cmcMin: "#mc-cmc-min", cmcMax: "#mc-cmc-max", priceMin: "#mc-price-min", priceMax: "#mc-price-max", countMin: "#mc-count-min" };
const BOTH = ["mine", "tag"], MINE = ["mine"], TAG = ["tag"];
// Sortierung: [Bezeichnung, Wert je Karte, Standard aufsteigend?, Ansichten]
const MC_SORTS = {
  name: ["Name", (c) => c.name, true, BOTH],
  price: ["Preis (Trend)", (c) => c.price, false, BOTH],
  total: ["Gesamtwert (Anzahl × Preis)", (c) => (c.price == null ? null : c.price * c.copies), false, MINE],
  copies: ["Anzahl", (c) => c.copies, false, MINE],
  owned: ["Besitz", (c) => c.owned, false, TAG],
  modified: ["Zuletzt geändert", (c) => c.modified || null, false, MINE],
  cmc: ["Manawert", (c) => c.cmc, true, BOTH],
  color: ["Farbe", (c) => (c.colors.length === 1 ? "WUBRG".indexOf(c.colors) : c.colors ? 5 + c.colors.length : /Land/.test(c.type_line) ? 12 : 11), true, BOTH],
  type: ["Kartentyp", (c) => { const i = MC_TYPES.findIndex(([t]) => c.type_line.includes(t)); return i < 0 ? 99 : i; }, true, BOTH],
  rarity: ["Seltenheit", (c) => MC_RARITY[c.rarity] ?? null, false, MINE],
  released: ["Erscheinungsdatum", (c) => c.released || null, false, MINE],
  set: ["Set und Nummer", (c) => (c.set ? `${c.set} ${c.number.padStart(6, "0")}` : null), true, MINE],
  edhrec: ["EDHREC-Rang", (c) => c.edhrec_rank, true, BOTH],
  paid: ["Kaufpreis", (c) => c.paid, false, MINE],
  gain: ["Wertänderung (Trend − Kaufpreis)", (c) => (c.price == null || c.paid == null ? null : c.price - c.paid), false, MINE],
};
const mcNewView = (sort) => ({ filter: { ...MC_DEFAULTS, colors: [] }, sort, rev: false, limit: MC_PAGE });
const mc = {
  views: { mine: mcNewView("name"), tag: mcNewView("edhrec") },
  data: null, loading: false, error: "",        // Meine Sammlung
  tagData: null, tagLoading: "", tagError: "",  // Tag-Ansicht; tagLoading: Slug, der gerade geladen wird
  filled: null,                                 // Daten, aus denen die Auswahllisten gerade gefüllt sind
};
const mcMode = () => (state.source === "tag" ? "tag" : "mine");
const mcView = () => mc.views[mcMode()];
const mcData = () => (mcMode() === "tag" ? (mc.tagData?.tag.slug === state.tagSlug ? mc.tagData : null) : mc.data);

// Alle Karten mit diesem Tag zeigen; Farben vorbelegt mit der Farbidentität des Decks
function openTag(slug, label = "") {
  mc.tagError = "";  // erneut versuchen, auch nach einem Fehler
  state.tagSlug = slug; state.tagLabel = label || slug; state.source = "tag"; state.search = "";
  const view = mcNewView("edhrec");
  if (state.deck?.data?.colors) view.filter.colors = [...state.deck.data.colors];
  mc.views.tag = view;
  if ($("#detail").open) $("#detail").close();
  $("#status").style.color = ""; status(""); writeHash(); render(); scrollTo(0, 0);
}

function mcNote(text, kind = "") {
  const note = $("#mc-note");
  if (kind === "busy" && note.querySelector("progress")) { note.querySelector("p").textContent = text; return; }
  if (kind === "busy") note.replaceChildren(h("progress"), h("p", {}, text));
  else note.replaceChildren(h("span", { class: kind }, text));
}

async function loadMine() {
  if (mc.loading) return;
  mc.loading = true; mc.error = "";
  mcNote("Sammlung wird geladen … Beim ersten Mal werden alle Drucke bei Scryfall nachgeschlagen, das dauert etwa eine Minute.", "busy");
  try {
    mc.data = await call("GET", "/api/collection/cards");
  } catch (e) {
    mc.error = e.message;
  }
  mc.loading = false;
  render();
}

async function loadTag() {
  const slug = state.tagSlug;
  if (mc.tagLoading === slug) return;
  mc.tagLoading = slug; mc.tagError = "";
  const started = Date.now();
  const note = () => mcNote(`Alle Karten mit diesem Tag werden geladen … ${Math.round((Date.now() - started) / 1000)} s. `
    + "Beim ersten Mal fragt der Server sie bei Scryfall ab, bei großen Tags (z. B. Ramp, 2500 Karten) bis zu zwei Minuten. Danach geht es schnell.", "busy");
  note();
  const timer = setInterval(() => { if (state.source === "tag" && state.tagSlug === slug) note(); }, 1000);
  try {
    const res = await call("GET", `/api/tags/${encodeURIComponent(slug)}/cards`);
    if (state.tagSlug === slug) { mc.tagData = res; state.tagLabel = res.tag.label; }
  } catch (e) {
    if (state.tagSlug === slug) mc.tagError = e.message;
  }
  clearInterval(timer);
  if (mc.tagLoading === slug) mc.tagLoading = "";
  if (state.source === "tag" && state.tagSlug === slug) { $("#mc-note").replaceChildren(); render(); }
}

// Auswahllisten aus den Daten füllen (nur wenn sich die Daten geändert haben)
function mcFill(d) {
  if (mc.filled === d) return;
  mc.filled = d;
  const options = (id, first, list) => {
    $(id).replaceChildren(h("option", { value: "" }, first), ...list.map(([value, label]) => h("option", { value }, label)));
  };
  const sets = new Map(d.cards.filter((c) => c.set).map((c) => [c.set, c.set_name || c.set.toUpperCase()]));
  options("#mc-set", "alle Sets", [...sets].sort((a, b) => a[1].localeCompare(b[1])).map(([code, name]) => [code, `${name} (${code.toUpperCase()})`]));
  const languages = [...new Set(d.cards.flatMap((c) => c.languages ?? []))].sort();
  options("#mc-language", "alle Sprachen", languages.map((l) => [l, l]));
  const labels = [...new Set(d.tags.map((t) => t.label))].sort((a, b) => a.localeCompare(b));
  $("#mc-tag-list").replaceChildren(...labels.map((l) => h("option", { value: l })));
}

// Eingabefelder auf die Filter der offenen Ansicht setzen
function mcSyncInputs() {
  const f = mcView().filter;
  for (const [key, id] of Object.entries(MC_INPUTS)) if ($(id).value !== f[key]) $(id).value = f[key];
  for (const b of document.querySelectorAll("#mc-colors button")) b.setAttribute("aria-pressed", f.colors.includes(b.dataset.color));
}

// Karten je angegebenem Tag (Komma = UND); unbekannter Tag findet nichts
function mcTagSets(d, text) {
  return text.split(",").map((t) => t.trim().toLowerCase()).filter(Boolean).map((wanted) => new Set(
    d.tags.filter((t) => t.label.toLowerCase() === wanted || t.slug === wanted).flatMap((t) => t.cards.map((c) => c.id))));
}

const mcDeckNames = () => new Set((state.deck?.data?.cards ?? []).map((c) => c.name));

function mcFiltered(d) {
  const f = mcView().filter;
  const words = fold(f.text).split(/\s+/).filter(Boolean);
  const tagSets = mcTagSets(d, f.tags);
  const inDeck = mcDeckNames();
  const colors = f.colors.filter((c) => c !== "C"), colorless = f.colors.includes("C");
  const number = (v) => (v === "" ? null : Number(v));
  const [cmcMin, cmcMax, priceMin, priceMax, countMin] = [f.cmcMin, f.cmcMax, f.priceMin, f.priceMax, f.countMin].map(number);
  const colorOk = (identity) => {
    if (!f.colors.length) return true;
    if (f.colorMode === "any") return colors.some((c) => identity.includes(c)) || (colorless && !identity);
    if (f.colorMode === "exact") return identity.length === colors.length && colors.every((c) => identity.includes(c));
    return [...identity].every((c) => colors.includes(c));  // "within": passt in ein Deck dieser Farben
  };
  return d.cards.filter((c) => {
    if (words.length) {
      const hay = fold(`${c.name} ${c.type_line} ${c.oracle_text}`);
      if (!words.every((w) => hay.includes(w))) return false;
    }
    return tagSets.every((s) => s.has(c.id)) && colorOk(c.color_identity)
      && (!f.set || c.set === f.set) && (!f.type || c.type_line.includes(f.type)) && (!f.rarity || c.rarity === f.rarity)
      && (!f.finish || (f.finish === "foil") === (c.finish !== "")) && (!f.language || c.languages.includes(f.language))
      && (!f.deck || (f.deck === "in") === inDeck.has(c.name))
      && (!f.owned || (f.owned === "yes") === (c.owned > 0)) && (!f.direct || c.direct)
      && (cmcMin == null || c.cmc >= cmcMin) && (cmcMax == null || c.cmc <= cmcMax)
      && (priceMin == null || (c.price != null && c.price >= priceMin)) && (priceMax == null || (c.price != null && c.price <= priceMax))
      && (countMin == null || c.copies >= countMin);
  });
}

function mcSorted(cards) {
  const v = mcView();
  const [, value, ascending] = MC_SORTS[v.sort];
  const dir = ascending !== v.rev ? 1 : -1;
  const compare = (a, b) => (typeof a === "string" ? a.localeCompare(b) : a - b);
  return [...cards].sort((a, b) => {
    const x = value(a), y = value(b);
    return (x == null) - (y == null)  // fehlende Werte immer ans Ende
      || (x == null ? 0 : dir * compare(x, y)) || a.name.localeCompare(b.name) || a.set.localeCompare(b.set);
  });
}

// Kartenmarke: Set und die Kennzahl der Sortierung (sonst der Preis)
function mcBadge(c) {
  const tag = mcMode() === "tag";
  const price = c.price == null ? "kein Preis" : tag ? (c.print?.own ? cardPrice(c) : `ab ${eur(c.price)}`) : eur(c.price);
  const signed = (v) => (v > 0 ? "+" : "") + eur(v);
  const metric = {
    total: () => (c.price == null ? price : `${eur(c.price * c.copies)} gesamt`),
    modified: () => (c.modified ? new Date(c.modified.slice(0, 10)).toLocaleDateString("de-DE") : price),
    released: () => (c.released ? new Date(c.released).toLocaleDateString("de-DE") : price),
    cmc: () => `MW ${c.cmc}`,
    edhrec: () => (c.edhrec_rank ? `EDHREC #${c.edhrec_rank}` : "ohne Rang"),
    paid: () => (c.paid == null ? "ohne Kaufpreis" : `Kauf ${eur(c.paid)}`),
    gain: () => (c.price == null || c.paid == null ? price : signed(c.price - c.paid)),
    set: () => `#${c.number} · ${price}`,
  }[mcView().sort];
  const value = metric ? metric() : price;
  if (tag) return [value, metric && value !== price && price, !c.direct && "über Kind-Tag"].filter(Boolean).join(" · ");
  return [c.set && c.set.toUpperCase(), c.finish && "F", value, metric && value !== price && price].filter(Boolean).join(" · ");
}

function mcDetail(card) {
  if (mcMode() === "tag") {
    const label = state.tagLabel;
    return [card.price == null ? "Kein Cardmarket-Preis bekannt." : card.print?.own ? `Cardmarket-Trend: ${cardPrice(card)} (dein Druck)` : `Cardmarket-Trend ab ${eur(card.price)} (günstigster Druck)`,
      card.owned == null ? "Besitz unbekannt (keine Sammlung)." : card.owned ? `Besitz: ${card.owned}×` : "Nicht in der Sammlung.",
      card.direct ? `Direkt mit „${label}“ getaggt.` : `Über einen Kind-Tag von „${label}“.`].map((l) => h("p", {}, l)).concat(ownPrintsDetail(card));
  }
  const lines = [`${card.set_name || card.set.toUpperCase()} · Nr. ${card.number}${card.rarity ? ` · ${card.rarity}` : ""}`,
    `Besitz: ${card.copies}×${card.finish ? ` (${card.finish})` : ""}${card.languages.length ? ` · ${card.languages.join(", ")}` : ""}`,
    card.price == null ? "Kein Cardmarket-Preis bekannt." : `Cardmarket-Trend: ${eur(card.price)}`,
    card.paid != null && `Kaufpreis: ${eur(card.paid)}`];
  return lines.filter(Boolean).map((l) => h("p", {}, l));
}

function renderMine() {
  const mode = mcMode(), tag = mode === "tag", v = mcView(), d = mcData();
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === tabOf(state.source));
  $("#colors-label").hidden = true;
  $("#app").hidden = false;
  $("#app").classList.add("overview");
  $("aside").hidden = $("#cards").hidden = $("#overview").hidden = true;
  $("#mycards").hidden = false;
  for (const el of document.querySelectorAll("#mycards [data-only]")) el.hidden = el.dataset.only !== mode;
  if (!$("#status").style.color) status("");
  $("#mc-title").textContent = tag ? `Tag: ${state.tagLabel || state.tagSlug}` : "Sammlung durchsuchen";
  $("#mc-scryfall").hidden = !tag;
  if (tag) $("#mc-scryfall").href = `https://scryfall.com/search?order=edhrec&q=otag%3A${encodeURIComponent(state.tagSlug)}`;
  if ($("#mc-sort").dataset.mode !== mode) {
    $("#mc-sort").dataset.mode = mode;
    $("#mc-sort").replaceChildren(...Object.entries(MC_SORTS).filter(([, s]) => s[3].includes(mode))
      .map(([value, [label]]) => h("option", { value }, label)));
  }
  $("#mc-sort").value = v.sort;
  dirButton("#mc-dir", MC_SORTS[v.sort][2], v.rev);
  for (const b of document.querySelectorAll("#mc-view button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  mcSyncInputs();
  if (tag ? mc.tagLoading === state.tagSlug : mc.loading) return;
  if (!d) {
    $("#mc-info").textContent = ""; $("#mc-summary").textContent = ""; $("#mc-stats").replaceChildren(); $("#mc-result").replaceChildren();
    const error = tag ? mc.tagError : mc.error;
    if (error) mcNote(error, "err"); else if (tag) loadTag(); else loadMine();
    return;
  }
  mcFill(d);
  mcSyncInputs();
  $("#mc-info").textContent = `Preise: Cardmarket-Trend vom ${new Date(d.price_date).toLocaleDateString("de-DE")}`
    + (tag ? ", eigener Druck, sonst der günstigste" : "");
  const notes = tag
    ? [d.missing > 0 && `${d.missing} getaggte Karten hat Scryfall nicht geliefert.`,
       !d.owned_known && "Keine Sammlung gefunden: Besitz ist unbekannt."]
    : [d.unknown.length && `Nicht gefunden: ${d.unknown.join(", ")}`];
  mcNote(notes.filter(Boolean).join(" "), "muted");
  mcResult();
}

// Auswertung der gefilterten Karten: Typen und Manakurve, ein Klick filtert darauf
function mcStats(found) {
  const f = mcView().filter;
  const types = MC_TYPES.map(([type, label]) => [type, label, found.filter((c) => c.type_line.includes(type)).length]).filter(([, , n]) => n);
  const spells = found.filter((c) => !/\bLand\b/.test(c.type_line));
  const curve = [0, 1, 2, 3, 4, 5, 6, 7].map((mv) => [mv, spells.filter((c) => (mv === 7 ? c.cmc >= 7 : Math.floor(c.cmc) === mv)).length]);
  const set = (changes) => { Object.assign(f, changes); mcSyncInputs(); mcView().limit = MC_PAGE; mcResult(); };
  const chip = (text, pressed, onclick) => h("button", { type: "button", class: "chip", "aria-pressed": pressed, onclick }, text);
  return [
    h("span", { class: "muted" }, "Typen:"),
    ...types.map(([type, label, n]) => chip(`${label} ${n}`, f.type === type, () => set({ type: f.type === type ? "" : type }))),
    h("span", { class: "muted" }, "Manawert (ohne Länder):"),
    ...curve.map(([mv, n]) => {
      const on = f.cmcMin === String(mv) && f.cmcMax === (mv === 7 ? "" : String(mv));
      return chip(`${mv === 7 ? "7+" : mv}: ${n}`, on, () => set(on ? { cmcMin: "", cmcMax: "" } : { cmcMin: String(mv), cmcMax: mv === 7 ? "" : String(mv) }));
    }),
  ];
}

function mcResult() {
  const tag = mcMode() === "tag", v = mcView(), d = mcData();
  const found = mcSorted(mcFiltered(d));
  const inDeck = mcDeckNames();
  if (tag) {
    const deckCount = found.filter((c) => inDeck.has(c.name)).length;
    const missing = found.filter((c) => !inDeck.has(c.name) && !(c.owned > 0));
    const cost = missing.reduce((n, c) => n + (c.price ?? 0), 0);
    $("#mc-summary").textContent = `${found.length} Karten · ${deckCount} im Deck`
      + (d.owned_known ? ` · ${found.filter((c) => c.owned > 0).length} in Sammlung · ${missing.length} fehlen (ab ${eur(cost)})` : "");
  } else {
    const copies = found.reduce((n, c) => n + c.copies, 0);
    const value = found.reduce((n, c) => n + (c.price ?? 0) * c.copies, 0);
    $("#mc-summary").textContent = `${found.length} Drucke · ${copies} Karten · Wert ${eur(value)}`;
  }
  $("#mc-stats").replaceChildren(...mcStats(found));
  $("#mc-export").onclick = () => exportCards(tag ? `Tag ${state.tagLabel}` : "Sammlung", found.map((c) => ({ id: c.id })));
  if (!found.length) { $("#mc-result").replaceChildren(h("p", { class: "muted" }, "Keine Karten für diese Filter.")); return; }
  const mark = (c) => (inDeck.has(c.name) ? "Im Deck" : tag && c.owned > 0 ? `Besitz ×${c.owned}` : "");
  const items = found.slice(0, v.limit).map((c) => ({ id: c.id, direct: true, badge: mcBadge(c), inDeck: inDeck.has(c.name), mark: mark(c) }));
  const rest = found.length - items.length;
  $("#mc-result").replaceChildren(state.view === "images" ? grid(items, true) : names(items, true),
    ...(rest > 0 ? [h("button", { type: "button", onclick: () => { v.limit += MC_PAGE; mcResult(); } }, `Mehr anzeigen (noch ${rest})`)] : []));
}

function initMine() {
  const update = () => { mcView().limit = MC_PAGE; if (mcData()) mcResult(); };
  $("#mc-type").append(...MC_TYPES.map(([value, label]) => h("option", { value }, label)));
  for (const [key, id] of Object.entries(MC_INPUTS)) $(id).oninput = (e) => { mcView().filter[key] = e.target.value; update(); };
  for (const b of document.querySelectorAll("#mc-colors button")) b.onclick = () => {
    const f = mcView().filter, color = b.dataset.color, on = !f.colors.includes(color);
    f.colors = on ? [...f.colors, color] : f.colors.filter((c) => c !== color);
    b.setAttribute("aria-pressed", on); update();
  };
  $("#mc-reset").onclick = () => { mcView().filter = { ...MC_DEFAULTS, colors: [] }; mcSyncInputs(); update(); };
  $("#mc-sort").onchange = (e) => { const v = mcView(); v.sort = e.target.value; v.rev = false; v.limit = MC_PAGE; render(); };
  $("#mc-dir").onclick = () => { const v = mcView(); v.rev = !v.rev; v.limit = MC_PAGE; render(); };
  for (const b of document.querySelectorAll("#mc-view button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
}
