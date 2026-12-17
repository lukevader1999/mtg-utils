"use strict";
// ---------- Meine Sammlung: alle Drucke filtern und sortieren ----------
const MC_PAGE = 200;
const MC_RARITY = { common: 1, uncommon: 2, rare: 3, mythic: 4, special: 5, bonus: 6 };
const MC_TYPES = [["Creature", "Kreatur"], ["Instant", "Instant"], ["Sorcery", "Sorcery"], ["Artifact", "Artefakt"],
  ["Enchantment", "Verzauberung"], ["Planeswalker", "Planeswalker"], ["Battle", "Schlacht"], ["Land", "Land"]];
const MC_DEFAULTS = { text: "", tags: "", set: "", type: "", rarity: "", colors: [], colorMode: "within", finish: "", language: "",
  deck: "", cmcMin: "", cmcMax: "", priceMin: "", priceMax: "", countMin: "" };
// Sortierung: [Bezeichnung, Wert je Karte, Standard aufsteigend?]
const MC_SORTS = {
  name: ["Name", (c) => c.name, true],
  price: ["Preis (Trend)", (c) => c.price, false],
  total: ["Gesamtwert (Anzahl × Preis)", (c) => (c.price == null ? null : c.price * c.copies), false],
  copies: ["Anzahl", (c) => c.copies, false],
  modified: ["Zuletzt geändert", (c) => c.modified || null, false],
  cmc: ["Manawert", (c) => c.cmc, true],
  color: ["Farbe", (c) => (c.colors.length === 1 ? "WUBRG".indexOf(c.colors) : c.colors ? 5 + c.colors.length : /Land/.test(c.type_line) ? 12 : 11), true],
  type: ["Kartentyp", (c) => { const i = MC_TYPES.findIndex(([t]) => c.type_line.includes(t)); return i < 0 ? 99 : i; }, true],
  rarity: ["Seltenheit", (c) => MC_RARITY[c.rarity] ?? null, false],
  released: ["Erscheinungsdatum", (c) => c.released || null, false],
  set: ["Set und Nummer", (c) => (c.set ? `${c.set} ${c.number.padStart(6, "0")}` : null), true],
  edhrec: ["EDHREC-Rang", (c) => c.edhrec_rank, true],
  paid: ["Kaufpreis", (c) => c.paid, false],
  gain: ["Wertänderung (Trend − Kaufpreis)", (c) => (c.price == null || c.paid == null ? null : c.price - c.paid), false],
};
const mc = { data: null, loading: false, error: "", filter: { ...MC_DEFAULTS }, sort: "name", rev: false, limit: MC_PAGE };

function mcNote(text, kind = "") {
  const note = $("#mc-note");
  if (kind === "busy") note.replaceChildren(h("progress"), h("p", {}, text));
  else note.replaceChildren(h("span", { class: kind }, text));
}

async function loadMine() {
  if (mc.loading) return;
  mc.loading = true; mc.error = "";
  mcNote("Sammlung wird geladen … Beim ersten Mal werden alle Drucke bei Scryfall nachgeschlagen, das dauert etwa eine Minute.", "busy");
  try {
    mc.data = await call("GET", "/api/collection/cards");
    mcFill();
  } catch (e) {
    mc.error = e.message;
  }
  mc.loading = false;
  render();
}

// Auswahllisten aus den Daten füllen
function mcFill() {
  const cards = mc.data.cards;
  const options = (id, first, list) => {
    $(id).replaceChildren(h("option", { value: "" }, first), ...list.map(([value, label]) => h("option", { value }, label)));
  };
  const sets = new Map(cards.filter((c) => c.set).map((c) => [c.set, c.set_name || c.set.toUpperCase()]));
  options("#mc-set", "alle Sets", [...sets].sort((a, b) => a[1].localeCompare(b[1])).map(([code, name]) => [code, `${name} (${code.toUpperCase()})`]));
  const languages = [...new Set(cards.flatMap((c) => c.languages))].sort();
  options("#mc-language", "alle Sprachen", languages.map((l) => [l, l]));
  const labels = [...new Set(mc.data.tags.map((t) => t.label))].sort((a, b) => a.localeCompare(b));
  $("#mc-tag-list").replaceChildren(...labels.map((l) => h("option", { value: l })));
}

// Karten je angegebenem Tag (Komma = UND); unbekannter Tag findet nichts
function mcTagSets(text) {
  return text.split(",").map((t) => t.trim().toLowerCase()).filter(Boolean).map((wanted) => new Set(
    mc.data.tags.filter((t) => t.label.toLowerCase() === wanted || t.slug === wanted).flatMap((t) => t.cards.map((c) => c.id))));
}

function mcFiltered() {
  const f = mc.filter;
  const words = fold(f.text).split(/\s+/).filter(Boolean);
  const tagSets = mcTagSets(f.tags);
  const inDeck = new Set((state.deck?.data?.cards ?? []).map((c) => c.name));
  const colors = f.colors.filter((c) => c !== "C"), colorless = f.colors.includes("C");
  const number = (v) => (v === "" ? null : Number(v));
  const [cmcMin, cmcMax, priceMin, priceMax, countMin] = [f.cmcMin, f.cmcMax, f.priceMin, f.priceMax, f.countMin].map(number);
  const colorOk = (identity) => {
    if (!f.colors.length) return true;
    if (f.colorMode === "any") return colors.some((c) => identity.includes(c)) || (colorless && !identity);
    if (f.colorMode === "exact") return identity.length === colors.length && colors.every((c) => identity.includes(c));
    return [...identity].every((c) => colors.includes(c));  // "within": passt in ein Deck dieser Farben
  };
  return mc.data.cards.filter((c) => {
    if (words.length) {
      const hay = fold(`${c.name} ${c.type_line} ${c.oracle_text}`);
      if (!words.every((w) => hay.includes(w))) return false;
    }
    return tagSets.every((s) => s.has(c.id)) && colorOk(c.color_identity)
      && (!f.set || c.set === f.set) && (!f.type || c.type_line.includes(f.type)) && (!f.rarity || c.rarity === f.rarity)
      && (!f.finish || (f.finish === "foil") === (c.finish !== "")) && (!f.language || c.languages.includes(f.language))
      && (!f.deck || (f.deck === "in") === inDeck.has(c.name))
      && (cmcMin == null || c.cmc >= cmcMin) && (cmcMax == null || c.cmc <= cmcMax)
      && (priceMin == null || (c.price != null && c.price >= priceMin)) && (priceMax == null || (c.price != null && c.price <= priceMax))
      && (countMin == null || c.copies >= countMin);
  });
}

function mcSorted(cards) {
  const [, value, ascending] = MC_SORTS[mc.sort];
  const dir = ascending !== mc.rev ? 1 : -1;
  const compare = (a, b) => (typeof a === "string" ? a.localeCompare(b) : a - b);
  return [...cards].sort((a, b) => {
    const x = value(a), y = value(b);
    return (x == null) - (y == null)  // fehlende Werte immer ans Ende
      || (x == null ? 0 : dir * compare(x, y)) || a.name.localeCompare(b.name) || a.set.localeCompare(b.set);
  });
}

// Kartenmarke: Set und die Kennzahl der Sortierung (sonst der Preis)
function mcBadge(c) {
  const price = c.price == null ? "kein Preis" : eur(c.price);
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
  }[mc.sort];
  return [c.set && c.set.toUpperCase(), c.finish && "F", metric ? metric() : price].filter(Boolean).join(" · ");
}

function mcDetail(card) {
  const lines = [`${card.set_name || card.set.toUpperCase()} · Nr. ${card.number}${card.rarity ? ` · ${card.rarity}` : ""}`,
    `Besitz: ${card.copies}×${card.finish ? ` (${card.finish})` : ""}${card.languages.length ? ` · ${card.languages.join(", ")}` : ""}`,
    card.price == null ? "Kein Cardmarket-Preis bekannt." : `Cardmarket-Trend: ${eur(card.price)}`,
    card.paid != null && `Kaufpreis: ${eur(card.paid)}`];
  return lines.filter(Boolean).map((l) => h("p", {}, l));
}

function renderMine() {
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === "cards");
  $("#colors-label").hidden = true;
  $("#app").hidden = false;
  $("#app").classList.add("overview");
  $("aside").hidden = $("#cards").hidden = $("#overview").hidden = true;
  $("#mycards").hidden = false;
  if (!$("#status").style.color) status("");
  $("#mc-sort").value = mc.sort;
  dirButton("#mc-dir", MC_SORTS[mc.sort][2], mc.rev);
  for (const b of document.querySelectorAll("#mc-view button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  for (const b of document.querySelectorAll("#mc-colors button")) b.setAttribute("aria-pressed", mc.filter.colors.includes(b.dataset.color));
  if (mc.loading) return;
  if (!mc.data) {
    $("#mc-info").textContent = ""; $("#mc-summary").textContent = ""; $("#mc-result").replaceChildren();
    if (mc.error) mcNote(mc.error, "err"); else loadMine();
    return;
  }
  $("#mc-info").textContent = `Preise: Cardmarket-Trend vom ${new Date(mc.data.price_date).toLocaleDateString("de-DE")}`;
  mcNote(mc.data.unknown.length ? `Nicht gefunden: ${mc.data.unknown.join(", ")}` : "", "muted");
  mcResult();
}

function mcResult() {
  const found = mcSorted(mcFiltered());
  const copies = found.reduce((n, c) => n + c.copies, 0);
  const value = found.reduce((n, c) => n + (c.price ?? 0) * c.copies, 0);
  $("#mc-summary").textContent = `${found.length} Drucke · ${copies} Karten · Wert ${eur(value)}`;
  $("#mc-export").onclick = () => exportCards("Meine Sammlung", found.map((c) => ({ id: c.id })));
  if (!found.length) { $("#mc-result").replaceChildren(h("p", { class: "muted" }, "Keine Karten für diese Filter.")); return; }
  const inDeck = new Set((state.deck?.data?.cards ?? []).map((c) => c.name));
  const items = found.slice(0, mc.limit).map((c) => ({ id: c.id, direct: true, badge: mcBadge(c), inDeck: inDeck.has(c.name), mark: inDeck.has(c.name) ? "Im Deck" : "" }));
  const rest = found.length - items.length;
  $("#mc-result").replaceChildren(state.view === "images" ? grid(items, true) : names(items, true),
    ...(rest > 0 ? [h("button", { type: "button", onclick: () => { mc.limit += MC_PAGE; mcResult(); } }, `Mehr anzeigen (noch ${rest})`)] : []));
}

function initMine() {
  const update = () => { mc.limit = MC_PAGE; if (mc.data) mcResult(); };
  const inputs = { text: "#mc-text", tags: "#mc-tags", set: "#mc-set", type: "#mc-type", rarity: "#mc-rarity", colorMode: "#mc-color-mode",
    finish: "#mc-finish", language: "#mc-language", deck: "#mc-deck", cmcMin: "#mc-cmc-min", cmcMax: "#mc-cmc-max",
    priceMin: "#mc-price-min", priceMax: "#mc-price-max", countMin: "#mc-count-min" };
  $("#mc-type").append(...MC_TYPES.map(([value, label]) => h("option", { value }, label)));
  $("#mc-sort").append(...Object.entries(MC_SORTS).map(([value, [label]]) => h("option", { value }, label)));
  for (const [key, id] of Object.entries(inputs)) $(id).oninput = (e) => { mc.filter[key] = e.target.value; update(); };
  for (const b of document.querySelectorAll("#mc-colors button")) b.onclick = () => {
    const color = b.dataset.color, on = !mc.filter.colors.includes(color);
    mc.filter.colors = on ? [...mc.filter.colors, color] : mc.filter.colors.filter((c) => c !== color);
    b.setAttribute("aria-pressed", on); update();
  };
  $("#mc-reset").onclick = () => {
    mc.filter = { ...MC_DEFAULTS, colors: [] };
    for (const [key, id] of Object.entries(inputs)) $(id).value = MC_DEFAULTS[key];
    for (const b of document.querySelectorAll("#mc-colors button")) b.setAttribute("aria-pressed", false);
    update();
  };
  $("#mc-sort").onchange = (e) => { mc.sort = e.target.value; mc.rev = false; mc.limit = MC_PAGE; render(); };
  $("#mc-dir").onclick = () => { mc.rev = !mc.rev; mc.limit = MC_PAGE; render(); };
  for (const b of document.querySelectorAll("#mc-view button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
}
