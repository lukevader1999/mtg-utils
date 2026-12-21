"use strict";
// ---------- Lands: Manabasis des Decks, Dual-Land-Familien und Katalog (specs/lands.md) ----------
// Der Server liefert Katalog und Deck-Auswertung in einer Antwort; Format, Budget und Farbfilter wirken im Browser.
const LD_NAMES = { W: "Weiß", U: "Blau", B: "Schwarz", R: "Rot", G: "Grün" };
const ld = {
  data: null, key: "", loading: false, error: "", errKey: "",
  format: localStorage.getItem("mtg-utils.ldFormat") ?? "commander",
  budget: "", pair: "", family: "",
  open: new Set(),    // aufgeklappte Familien im Katalog
  gap: null,          // angeklickte Lücke {family, colors}
  sel: null,          // angeklickte Kategorie der Quellen-Übersicht (nur eine zugleich)
  help: false,        // Erklärung der Quellen und Kategorien aufgeklappt
  extra: new Set(),   // zusätzlich eingeblendete Familien der Deck-Tabelle
  ds: { cards: [], tags: [] },  // Karten der Antwort mit `id` und `copies`, damit `grid`/`panel` sie darstellen können
};
const ldKey = () => (state.deck ? `${state.deck.id}:${state.deck.updated}` : "");
const LD_SIZE_NAMES = { 1: "Einzelfarben", 2: "Farbpaare", 3: "Farbtripel" };
const ldColorName = (colors) => [...colors].map((c) => LD_NAMES[c]).join("–");
const ldFamily = (key) => ld.data.families.find((f) => f.key === key);

// alle Teilmengen der Größe `size` in der Reihenfolge der Farben
function ldCombos(colors, size) {
  const out = [], list = [...colors];
  const walk = (start, acc) => {
    if (acc.length === size) { out.push(acc.join("")); return; }
    for (let i = start; i < list.length; i++) walk(i + 1, [...acc, list[i]]);
  };
  walk(0, []);
  return out;
}

function ldNote(text, kind = "", retry = false) {
  const note = $("#ld-note");
  if (kind === "busy") note.replaceChildren(h("progress"), h("p", {}, text));
  else note.replaceChildren(...[h("span", { class: kind }, text),
    retry && h("button", { type: "button", onclick: () => { ld.error = ""; render(); } }, "Erneut versuchen")].filter(Boolean));
}

async function loadLands() {
  if (ld.loading) return;
  ld.loading = true; ld.error = "";
  const key = ldKey();
  if (ld.key !== key) { ld.data = null; ld.gap = null; ld.sel = null; ld.extra = new Set(); }
  $("#ld-mana").replaceChildren(); $("#ld-deck").replaceChildren(); $("#ld-catalog").replaceChildren(); $("#ld-gap").replaceChildren();
  ldNote("Landkatalog wird aus dem Kartenindex gelesen …", "busy");
  try {
    const res = await call("GET", `/api/lands${state.deck ? "?deck=" + encodeURIComponent(state.deck.id) : ""}`);
    res.cards.forEach((c, i) => { c.id = i; c.copies = 1; });
    // Länder des Decks stehen hinter den Katalogkarten, damit Bilder und Detailansicht sie darstellen können
    const owned = (res.deck?.lands_all ?? []).map((c, i) => Object.assign(c, { id: res.cards.length + i, family: ["basic", "other"].includes(c.kind) ? "" : c.kind, colors: c.produced }));
    ld.data = res; ld.key = key; ld.ds = { cards: [...res.cards, ...owned], tags: [] };
  } catch (e) {
    ld.error = e.message; ld.errKey = key;
  }
  ld.loading = false;
  render();
}

function renderLandsTab() {
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === "lands");
  $("#colors-label").hidden = true;
  $("#app").hidden = false;
  $("#app").classList.add("overview");
  $("aside").hidden = $("#cards").hidden = $("#overview").hidden = true;
  $("#lands").hidden = false;
  if (!$("#status").style.color) status("");
  if (ld.loading) return;
  const key = ldKey();
  if (!ld.data || ld.key !== key) {
    if (ld.error && ld.errKey === key) { ldNote(ld.error, "err", true); return; }
    loadLands(); return;
  }
  ldFillToolbar();
  renderLands();
}

function ldFillToolbar() {
  const d = ld.data;
  if (!$("#ld-format").options.length) {
    $("#ld-format").append(h("option", { value: "" }, "alle Formate"), ...d.formats.map((f) => h("option", { value: f.key }, f.label)));
    $("#ld-pair").append(h("option", { value: "" }, "alle Farben"),
      ...[...ldCombos("WUBRG", 2), ...ldCombos("WUBRG", 3)].map((p) => h("option", { value: p }, `${ldColorName(p)} (${p})`)));
    $("#ld-family").append(h("option", { value: "" }, "alle Familien"), ...d.families.map((f) => h("option", { value: f.key }, f.label)));
  }
  $("#ld-format").value = ld.format; $("#ld-format").disabled = !d.legality_known;
  $("#ld-pair").value = ld.pair; $("#ld-family").value = ld.family;
  if (document.activeElement !== $("#ld-budget")) $("#ld-budget").value = ld.budget;
  for (const b of document.querySelectorAll("#ld-view button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
}

// Karte passt zu Format und Budget (Lücken-Vorschläge und Katalog); ohne bekannte Legalität zählt jede Karte als spielbar
const ldFits = (c) => (!ld.format || !ld.data.legality_known || !c.legal || c.legal.includes(ld.format))
  && (ld.budget === "" || (c.price != null && c.price <= Number(ld.budget)));
const ldShown = (c) => ldFits(c) && (!ld.pair || c.colors === ld.pair) && (!ld.family || c.family === ld.family);
// Plakette der Länder im Deck: günstigster Cardmarket-Trend (vom Server, auch für Basics und Länder ohne Familie)
const ldPrice = (c) => (c.price != null ? eur(c.price) + (c.foil ? " F" : "") : "");
const ldByPrice = (a, b) => (a.price == null) - (b.price == null) || a.price - b.price || a.name.localeCompare(b.name);

function renderLands() {
  const d = ld.data, deck = d.deck;
  $("#ld-info").textContent = deck
    ? `${deck.name} · Farben: ${deck.colors ? ldColorName(deck.colors) : "farblos"} (${deck.colors_source === "commander" ? "Farbidentität des Commanders" : "Karten des Decks"})`
    : "Kein Deck gewählt";
  const notes = [];
  if (!d.legality_known) notes.push("Die Legalität der Karten fehlt im Kartenindex: Der Formatfilter ist aus, bis der Index neu gebaut ist (Server mit „--refresh“ starten).");
  if (!d.prices_known) notes.push("Cardmarket-Preise sind gerade nicht verfügbar.");
  ldNote(notes.join(" "), "muted");
  $("#ld-mana").replaceChildren(...ldManaSection());
  $("#ld-deck").replaceChildren(...ldDeckSection());
  $("#ld-gap").replaceChildren(...ldGapPanel());
  $("#ld-catalog").replaceChildren(ldCatalog());
}

// ----- Landanzahl und Manaquellen je Farbe (zentral oben) -----
// Wenige Gruppen statt einer je Landfamilie; `fixing`, `utility` und `fetch` kommen vom Server (Scryfall-Tags) und dürfen sich überschneiden
const LD_GROUPS = { basic: "Basic Lands", fixing: "Mehrfarbig", utility: "Utility", other: "Sonstige Länder" };
const ldGroups = (c) => {
  const g = c.kind === "basic" ? ["basic"] : ["fixing", "utility"].filter((k) => c[k]);
  return g.length ? g : ["other"];
};

function ldManaSection() {
  const d = ld.data.deck;
  if (!d) return [];
  const all = d.lands_all, total = d.lands;
  const count = (rows) => rows.reduce((n, c) => n + c.copies, 0);
  const groups = new Map();  // Schlüssel -> {title, rows}: was beim Anklicken darunter gezeigt wird
  const pick = (key, title, rows, label = `${title} ${count(rows)}`, props = {}) => {
    groups.set(key, { title, rows });
    return h("button", { type: "button", class: "chip", "aria-pressed": String(ld.sel === key), ...props,
      onclick: () => { ld.sel = ld.sel === key ? null : key; renderLands(); } }, label);
  };
  const multi = all.filter((c) => c.fixing);
  const fetches = all.filter((c) => c.fetch);  // Tag „fetchland“ (auch Evolving Wilds, Landscapes)
  const colorFetches = all.filter((c) => c.kind === "fetch");  // nur sie nennen eine Reichweite
  const summary = [
    ["Länder gesamt", all], ["Basic Lands", all.filter((c) => c.kind === "basic")], ["Mehrfarbig", multi],
    ["Utility", all.filter((c) => c.utility)],
    ["Fetchlands", fetches], ["Nur farbloses Mana", all.filter((c) => !c.produced && c.kind !== "fetch")],
  ].map(([title, rows]) => pick(`sum:${title}`, title, rows, `${title}: ${count(rows)}`));
  const colors = [...new Set([...d.colors, ...Object.keys(d.sources).filter((c) => d.sources[c] > 0)])]
    .sort((a, b) => "WUBRG".indexOf(a) - "WUBRG".indexOf(b));
  const rows = colors.map((color) => {
    const lands = all.filter((c) => c.produced.includes(color));
    const byKind = new Map();
    for (const c of lands) for (const g of ldGroups(c)) byKind.set(g, [...(byKind.get(g) || []), c]);
    const kinds = [...byKind].sort((a, b) => count(b[1]) - count(a[1]));
    const n = d.sources[color];
    const reach = colorFetches.filter((c) => c.reach.includes(color));
    return h("div", { class: "ld-color" },
      h("span", { class: "ld-cname" }, LD_NAMES[color]),
      h("div", { class: "track", title: `${n} von ${total} Ländern` }, h("div", { class: "fill", style: `width:${total ? n / total * 100 : 0}%` })),
      h("span", { class: "n" }, n), h("span", { class: "muted" }, total ? `${Math.round(n / total * 100)} %` : ""),
      h("span", { class: "ld-kinds" }, kinds.map(([k, rs]) => pick(`${color}:${k}`, `${LD_GROUPS[k]} · ${LD_NAMES[color]}`, rs)),
        reach.length ? pick(`${color}:reach`, `Fetchlands mit ${LD_NAMES[color]}`, reach, `+${count(reach)} über Fetchlands`,
          { title: "Fetchlands holen ein Land dieser Farbe, zählen aber nicht als direkte Quelle" }) : null));
  });
  const sel = groups.get(ld.sel);
  const detail = sel ? [panel(sel.title, sel.rows.slice().sort((a, b) => a.name.localeCompare(b.name))
    .map((c) => ({ id: c.id, direct: true, badge: ldPrice(c), inDeck: false, mark: "" })), null, true,
    () => { ld.sel = null; renderLands(); })] : [];
  return [h("h3", {}, `Landanzahl und Manaquellen (${total} Länder)`),
    h("div", { class: "chips ld-summary" }, summary),
    rows.length ? h("div", { class: "ld-colors" }, rows) : h("p", { class: "muted" }, "Das Deck hat keine Farben."),
    ...detail,
    h("details", { class: "muted ld-help", open: ld.help, ontoggle: (e) => { ld.help = e.target.open; } },
      h("summary", {}, "Wie wird gezählt? Quellen und Kategorien"),
      h("p", {}, "Quellen: Länder des Decks, die die Farbe erzeugen (ein Dual-Land zählt bei beiden Farben). Fetchlands zählen nicht als direkte Quellen, ihre Reichweite steht extra. Eine Kategorie anklicken zeigt ihre Länder (immer nur eine)."),
      h("p", {}, "Kategorien kommen aus den Scryfall-Tags und dürfen sich überschneiden. Mehrfarbig: Dual-, Rainbow-, Tri-, Filter- und Farbwahl-Länder (Tags dual-land, rainbow-land, triland, color-choose-land, filterland). Utility: Tag utility-land, auch bei Karten einer Dual-Land-Familie (z. B. Gainlands, Surveil-Länder). Fetchlands: Tag fetchland, auch Evolving Wilds und Landscapes. Nur farbloses Mana: das Land erzeugt keine Farbe. Ohne Tags für die Karte entscheiden Familie und Manafarben."))];
}

// ----- Dual-Lands des Decks -----
function ldDeckSection() {
  const d = ld.data.deck;
  if (!d) return [h("p", { class: "muted" }, "Ohne Deck zeigt der Tab nur den Katalog. Wähle oben ein Deck, um seine Manabasis zu sehen.")];
  const have = new Map(), byName = new Map(ld.data.cards.map((c) => [c.name, c]));
  for (const c of d.cards) {
    const k = `${c.family}:${c.colors}`;
    have.set(k, [...(have.get(k) || []), c]);
  }
  const present = new Set(d.cards.map((c) => c.family));
  const shown = ld.data.families.filter((f) => present.has(f.key) || ld.extra.has(f.key));
  const formatLabel = ld.data.formats.find((f) => f.key === ld.format)?.label;

  const cell = (family, slot) => {
    const mine = have.get(`${family.key}:${slot}`) || [];
    if (mine.length) {
      return h("td", { class: "ld-have" }, mine.map((c) => h("button", { type: "button", class: "chip", title: "Karte ansehen",
        onclick: () => showDetail(byName.get(c.name)) }, c.copies > 1 ? `${c.copies}× ${c.name}` : c.name)));
    }
    const options = ld.data.cards.filter((c) => c.family === family.key && c.colors === slot && ldFits(c));
    if (!options.length) {
      return h("td", { class: "ld-none muted", title: `Keine passende Karte dieser Familie${formatLabel && ld.data.legality_known ? ` im Format ${formatLabel}` : ""}${ld.budget ? " im Budget" : ""}` }, "–");
    }
    const on = ld.gap?.family === family.key && ld.gap.colors === slot;
    return h("td", {}, h("button", { type: "button", class: "ld-gap", "aria-pressed": String(on), title: "Passende Karten aus dem Katalog zeigen",
      onclick: () => { ld.gap = on ? null : { family: family.key, colors: slot }; renderLands(); } }, `Lücke · ${options.length}`));
  };

  const tables = [];
  for (const size of [2, 3, 1]) {
    const families = shown.filter((f) => f.size === size);
    const slots = ldCombos(d.colors, size);
    if (!families.length) continue;
    if (!slots.length) {
      tables.push(h("p", { class: "muted" }, `${LD_SIZE_NAMES[size]}: Das Deck hat zu wenige Farben für ${families.map((f) => f.label).join(", ")}.`));
      continue;
    }
    tables.push(h("table", { class: "ld-table ld-slots" },
      h("thead", {}, h("tr", {}, h("th", {}, size === 2 ? "Familie" : `Familie (${size} ${size === 1 ? "Farbe" : "Farben"})`),
        slots.map((s) => h("th", { title: ldColorName(s) }, `${s}`)))),
      h("tbody", {}, families.map((f) => h("tr", {}, h("th", { scope: "row", title: f.condition }, f.label), slots.map((s) => cell(f, s)))))));
  }
  if (!d.cards.length) tables.unshift(h("p", { class: "muted" }, "Im Deck liegt noch kein Land aus einer Landfamilie. Weitere Familien lassen sich unten einblenden."));

  const more = ld.data.families.filter((f) => !shown.includes(f));
  const extra = h("select", { "aria-label": "Weitere Landfamilie einblenden", onchange: (e) => { if (e.target.value) ld.extra.add(e.target.value); renderLands(); } },
    h("option", { value: "" }, "Weitere Familie einblenden …"), more.map((f) => h("option", { value: f.key }, f.label)));
  const hiddenExtra = [...ld.extra].map((k) => ldFamily(k)).filter(Boolean);

  return [...tables, h("div", { class: "row" }, more.length ? extra : null,
    hiddenExtra.length ? h("button", { type: "button", onclick: () => { ld.extra.clear(); renderLands(); },
      title: "Nur Familien zeigen, die im Deck liegen" }, `Eingeblendete Familien zurücksetzen (${hiddenExtra.length})`) : null)];
}

function ldGapPanel() {
  if (!ld.gap) return [];
  const family = ldFamily(ld.gap.family);
  const found = ld.data.cards.filter((c) => c.family === ld.gap.family && c.colors === ld.gap.colors && ldFits(c)).sort(ldByPrice);
  const items = found.map((c) => ({ id: c.id, direct: true, badge: c.price != null ? eur(c.price) : "kein Preis", inDeck: false, mark: "" }));
  return [h("h3", {}, "Vorschläge für die Lücke"),
    panel(`${family.label} · ${ldColorName(ld.gap.colors)}`, items, null, true, () => { ld.gap = null; renderLands(); })];
}

// ----- Katalog nach Landfamilien -----
function ldCatalog() {
  const d = ld.data, inDeck = new Set((d.deck?.cards || []).map((c) => c.name));
  // nach Durchschnittspreis, günstigste Familie zuerst; Familien ohne Preis am Ende
  const rows = d.families.map((f) => {
    const cards = d.cards.filter((c) => c.family === f.key && ldShown(c));
    const prices = cards.map((c) => c.price).filter((p) => p != null);
    return { f, cards, avg: prices.length ? prices.reduce((a, b) => a + b, 0) / prices.length : null };
  }).filter((r) => r.cards.length)
    .sort((a, b) => (a.avg == null) - (b.avg == null) || a.avg - b.avg || a.f.label.localeCompare(b.f.label));
  if (!rows.length) return h("p", { class: "muted" }, "Keine Karten für diese Filter.");
  const body = rows.flatMap(({ f, cards, avg }) => {
    const open = ld.open.has(f.key);
    const toggle = () => { if (open) ld.open.delete(f.key); else ld.open.add(f.key); renderLands(); };
    const row = h("tr", { tabindex: 0, role: "button", "aria-pressed": String(open), "aria-expanded": String(open), onclick: toggle,
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } } },
      h("td", {}, f.label), h("td", { class: "muted" }, f.condition), h("td", { class: "num" }, cards.length),
      h("td", { class: "num" }, avg == null ? "Kein Preis verfügbar" : eur(avg)));
    if (!open) return [row];
    const list = h("table", { class: "ld-cards" },
      h("thead", {}, h("tr", {}, ["Karte", "Farben", "Preis (Trend)", "Links"].map((t, i) => h("th", { class: i === 2 ? "num" : "" }, t)))),
      h("tbody", {}, cards.map((c) => h("tr", {},
        h("td", {}, h("button", { type: "button", class: "linklike", onclick: () => showDetail(c) }, c.name),
          inDeck.has(c.name) && h("span", { class: "stat deck", title: "Liegt im aktuellen Deck" }, "im Deck")),
        h("td", {}, `${ldColorName(c.colors)} (${c.colors})`),
        h("td", { class: "num" }, c.price != null ? eur(c.price) : "kein Preis"),
        h("td", {}, h("a", { href: c.scryfall_uri, target: "_blank", rel: "noopener" }, "Scryfall"), " · ",
          h("a", { href: c.cardmarket_uri, target: "_blank", rel: "noopener" }, "Cardmarket"))))));
    return [row, h("tr", { class: "ld-sub" }, h("td", { colspan: 4 }, list))];
  });
  return h("table", { class: "ld-table ld-families" },
    h("thead", {}, h("tr", {}, ["Familie", "Spielbedingung", "Karten", "Ø Preis (Trend)"].map((t, i) => h("th", { class: i > 1 ? "num" : "" }, t)))),
    h("tbody", {}, body));
}

function landDetail(card) {
  const d = ld.data, family = d && ldFamily(card.family);
  const inDeck = d?.deck?.cards.find((c) => c.name === card.name);
  const formats = card.legal ? d.formats.filter((f) => card.legal.includes(f.key)).map((f) => f.label) : null;
  const lines = [family && `${family.label}: ${family.condition}`,
    card.colors ? `Farben: ${ldColorName(card.colors)} (${card.colors})` : (card.produced === "" ? "Erzeugt nur farbloses Mana." : null),
    card.price === undefined ? null : card.price != null ? `Cardmarket-Trend (günstigster Druck): ${eur(card.price)}` : "Kein Cardmarket-Preis bekannt.",
    formats && (formats.length ? `Spielbar in: ${formats.join(", ")}` : "In keinem der gelisteten Formate spielbar."),
    inDeck && `Im Deck: ${inDeck.copies}×`];
  return [...lines.filter(Boolean).map((l) => h("p", {}, l)),
    card.cardmarket_uri && h("p", {}, h("a", { href: card.cardmarket_uri, target: "_blank", rel: "noopener" }, "Bei Cardmarket"))].filter(Boolean);
}

function initLands() {
  const redraw = () => { if (ld.data) renderLands(); };
  $("#ld-format").onchange = (e) => {
    ld.format = e.target.value;
    try { localStorage.setItem("mtg-utils.ldFormat", ld.format); } catch {}
    redraw();
  };
  $("#ld-budget").oninput = (e) => { ld.budget = e.target.value; redraw(); };
  $("#ld-pair").onchange = (e) => { ld.pair = e.target.value; redraw(); };
  $("#ld-family").onchange = (e) => { ld.family = e.target.value; redraw(); };
  $("#ld-reset").onclick = () => { ld.budget = ld.pair = ld.family = ""; ld.format = "commander"; render(); };
  for (const b of document.querySelectorAll("#ld-view button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
}
