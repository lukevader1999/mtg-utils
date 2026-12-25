"use strict";
const $ = (s) => document.querySelector(s);

const state = {
  decks: [],            // [{id, name, updated}]
  deck: null,           // {id, name, text, blacklist, data, error?}
  globalList: [],       // Blacklist für alle Decks (liegt auf dem Server)
  editing: false,       // Ladefeld bearbeitet das aktuelle Deck (sonst: neues)
  kind: "direct", search: "",
  open: [],             // Schlüssel "direct:removal"
  view: "images", sort: "name",
  source: "deck",       // "deck", "collection" (Sammlung ohne Deck), "cards", "overview", "edhrec", "build" (Deckbau), "treatments", "tag"
  scope: "deck",       // zuletzt gewählter Bereich des Tabs „Tags“: "deck", "collection" oder "alltag"
  allData: null, allRes: {}, allLoading: new Set(), allErr: {}, // „Alle Karten des Tags“: je geöffnetem Tag nachgeladen
  browse: "cards",     // zuletzt gewählte Quelle des Tabs „Sammlung durchsuchen“: "cards" oder "tag"
  ovQuery: "", ovTypes: new Set(), ovFound: null, ovBusy: false, ovError: "",  // Suche der Deck-Analyse
  openCats: new Set(),  // aufgeklappte Kategorien der Übersicht
  coll: null,           // Antwort für "collection", wird beim ersten Öffnen geladen
  side: null,           // Antwort für "sideboard" ({count, data}), wird beim ersten Öffnen geladen
  edhrec: null,         // Antwort für "edhrec" (Commander des Decks), wird beim ersten Öffnen geladen
  edSort: "lift", edFilter: "all",
  edGroup: localStorage.getItem("mtg-utils.edGroup") !== "0",  // EDHREC: nach Typ gruppieren
  edHidePrecon: localStorage.getItem("mtg-utils.edHidePrecon") === "1",  // EDHREC: Precon-Karten ausblenden
  trSet: localStorage.getItem("mtg-utils.trSet") || "", trQuery: "", trFranchises: null, trOwned: localStorage.getItem("mtg-utils.trOwned") === "1",
  trSel: [], trData: null, trSets: null, trError: "", trLoading: false,
  trHidden: [], trFinish: "default", trSort: "price", trFilter: "all", trRarity: "all",
  collRestricted: true, // nur Karten in der Farbidentität des Decks
  allRestricted: true,  // „Alle Karten des Tags“: nur Karten in der Farbidentität des Commanders (des Decks)
  tagSlug: "", tagLabel: "", // Tag-Ansicht: alle Karten mit diesem Tag
  sortRev: false, edRev: false, trRev: false, // Sortierrichtung gegenüber dem Standard umgekehrt
};
// Suche in der eigenen Moxfield-Collection (zeigt auch, in welchem Binder die Karte liegt)
const moxfieldUrl = (card) => "https://moxfield.com/collection?q=" + encodeURIComponent(card.name.split(" // ")[0]);
const moxfieldLink = (card, { text = "Moxfield", ...props } = {}) => h("a", { href: moxfieldUrl(card), target: "_blank", rel: "noopener",
  title: "In meiner Moxfield-Collection suchen", onclick: (e) => e.stopPropagation(), ...props }, text);
// Zwei Tabs haben je zwei Ansichten: Tags ("deck"/"collection"/"alltag") und Sammlung durchsuchen ("cards"/"tag")
const tabOf = (source) => (["collection", "alltag"].includes(source) ? "deck" : source === "tag" ? "cards" : source);
function renderTagHint() {
  $("#app").hidden = true; $("#colors-label").hidden = true; hideLoading();
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === tabOf(state.source));
  const tags = [...new Map(state.deck.data.tags.map((t) => [t.slug, t])).values()].sort((a, b) => a.label.localeCompare(b.label));
  $("#tag-hint-list").replaceChildren(...tags.map((t) => h("button", { class: "chip", type: "button",
    onclick: () => openTag(t.slug, t.label) }, t.label)));
  $("#tag-hint").hidden = false;
  if (!$("#status").style.color) status("");
}
const data = () => (state.source === "alltag" ? allData() : state.source === "collection" ? state.coll : state.source === "sideboard" ? state.side?.data : state.source === "edhrec" ? state.edhrec?.data
  : state.source === "treatments" ? state.trData : state.source === "build" ? dbData() : state.source === "lands" ? ld.ds : ["cards", "tag"].includes(state.source) ? mcData() : state.deck?.data);

async function call(method, url, body) {
  const res = await fetch(url, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  const out = await res.json();
  if (!res.ok) throw new Error(out.error || res.statusText);
  return out;
}
function status(text, bad = false) {
  const el = $("#status");
  el.textContent = text; el.style.color = bad ? "#ff6b6b" : "";
}

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
  return el;
}

// ---------- Blacklist: global (alle Decks) und je Deck ----------
function matcher(list) {
  const res = list.map((p) => new RegExp("^" + p.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".") + "$"));
  return (slug) => res.some((r) => r.test(slug));
}
const deckList = () => state.deck?.blacklist ?? [];
function hiddenBy(slug) {
  if (matcher(deckList())(slug)) return "Deck";
  if (matcher(state.globalList)(slug)) return "immer";
  return "";
}
async function saveGlobal(list) {
  state.globalList = list; renderTags();
  try { await call("PUT", "/api/blacklist", { patterns: list }); } catch (e) { status(e.message, true); }
}
async function saveDeckList(list) {
  state.deck.blacklist = list; renderTags();
  try { await call("PUT", `/api/decks/${state.deck.id}`, { blacklist: list }); } catch (e) { status(e.message, true); }
}
function hide(t, scope) {
  if (scope === "global") saveGlobal([...state.globalList, t.slug]);
  else saveDeckList([...deckList(), t.slug]);
}
function unhide(t) {
  const g = state.globalList.filter((p) => p !== t.slug);
  const d = deckList().filter((p) => p !== t.slug);
  if (matcher(g)(t.slug) || matcher(d)(t.slug)) {
    openBlacklist(`„${t.slug}" wird durch ein Muster ausgeblendet. Bitte dort anpassen.`);
    return;
  }
  if (g.length !== state.globalList.length) saveGlobal(g);
  if (d.length !== deckList().length) saveDeckList(d);
}
function openBlacklist(info = "") {
  $("#blacklist-text").value = state.globalList.join("\n");
  $("#blacklist-deck-text").value = deckList().join("\n");
  $("#blacklist-deck-text").disabled = !state.deck;
  $("#blacklist-info").textContent = info;
  $("#blacklist").showModal();
}
const lines = (id) => $(id).value.split("\n").map((l) => l.trim()).filter(Boolean);

// ---------- Decks ----------
const key = (t) => `${t.kind}:${t.slug}`;
const tagByKey = (k) => data()?.tags.find((t) => key(t) === k);
const percent = (x) => `${Math.round(x * 100)} %`;

function fillSelect() {
  const sel = $("#deck-select");
  sel.replaceChildren(...state.decks.map((d) => h("option", { value: d.id }, d.name)));
  if (state.deck) sel.value = state.deck.id;
  sel.hidden = !state.decks.length;
  $("#edit-deck").hidden = $("#delete-deck").hidden = !state.deck;
}

async function loadDeck(id) {
  status("Lädt …");
  try {
    state.deck = await call("GET", `/api/decks/${id}`);
    state.open = []; state.search = ""; $("#tag-search").value = ""; state.coll = null; state.side = null; state.edhrec = null; state.edError = ""; dbReset();
    status("");
    if (state.deck.error) { status(state.deck.error, true); openLoad(true); }
    else $("#load").hidden = true;
  } catch (e) {
    state.deck = null; status(e.message, true);
  }
  fillSelect(); writeHash(); render();
}

// Dasselbe Deck neu auswerten, z. B. nach einer neuen Sammlung oder einem anderen Commander
async function refreshDeck() {
  const id = state.deck.id;
  const deck = await call("GET", `/api/decks/${id}`);
  if (state.deck?.id !== id) return;
  state.deck = deck;
  if (deck.error) status(deck.error, true);
  render();
}

function openLoad(edit) {
  state.editing = edit && !!state.deck;
  $("#deck-name").value = state.editing ? state.deck.name : "";
  $("#deck-text").value = state.editing ? state.deck.text : "";
  $("#deck-commander").value = "";
  $("#deck-commander").hidden = $("#deck-commander-note").hidden = state.editing;
  $("#error").textContent = "";
  $("#load").hidden = false;
  $("#deck-name").focus();
}

async function save() {
  const text = $("#deck-text").value;
  const name = $("#deck-name").value;
  $("#error").textContent = "";
  const commander = state.editing ? "" : $("#deck-commander").value.trim();
  if (!text.trim() && !commander) { $("#error").textContent = state.editing ? "Bitte ein Deck einfügen." : "Bitte einen Commander nennen oder ein Deck einfügen."; return; }
  $("#analyze").disabled = true; $("#analyze").textContent = "Lädt …";
  try {
    if (state.editing) {
      const res = await call("PUT", `/api/decks/${state.deck.id}`, { name, text });
      state.deck = { ...state.deck, ...res, error: undefined };
    } else {
      state.deck = await call("POST", "/api/decks", { name, ...(text.trim() ? { text } : {}), ...(commander ? { commander } : {}) });
      state.open = [];
      if (!text.trim()) state.source = "build";  // nur der Commander: gleich weiterbauen
    }
    state.coll = null; state.side = null; state.edhrec = null; state.edError = ""; dbReset();
    state.decks = (await call("GET", "/api/decks")).decks;
    $("#load").hidden = true; status("");
    fillSelect(); writeHash(); render();
  } catch (e) {
    $("#error").textContent = e.message;
  } finally {
    $("#analyze").disabled = false; $("#analyze").textContent = "Speichern und auswerten";
  }
}

async function removeDeck() {
  if (!confirm(`Deck „${state.deck.name}" löschen?`)) return;
  try { await call("DELETE", `/api/decks/${state.deck.id}`); } catch (e) { status(e.message, true); return; }
  state.decks = state.decks.filter((d) => d.id !== state.deck.id);
  state.deck = null;
  if (state.decks.length) await loadDeck(state.decks[0].id);
  else { fillSelect(); writeHash(); render(); openLoad(false); }
}

// ---------- URL-Zustand ----------
function writeHash() {
  const p = new URLSearchParams();
  if (state.deck) p.set("deck", state.deck.id);
  if (state.open.length) p.set("open", state.open.join(","));
  if (state.view !== "images") p.set("view", state.view);
  if (state.source !== "deck") p.set("source", state.source);
  if (state.source === "treatments" && state.trSet) p.set("set", state.trSet);
  if (state.source === "treatments" && state.trSet && state.trQuery) p.set("q", state.trQuery);
  if (state.source === "treatments" && state.trSel.length) p.set("tr", state.trSel.join(","));
  if (state.source === "tag") p.set("tag", state.tagSlug);
  history.replaceState(null, "", "#" + p);
}
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  state.open = (p.get("open") || "").split(",").filter(Boolean);
  state.view = p.get("view") === "names" ? "names" : "images";
  state.source = ["cards", "collection", "alltag", "overview", "edhrec", "build", "treatments", "lands", "tag", "sideboard"].includes(p.get("source")) ? p.get("source") : "deck";
  if (p.get("tag")) state.tagSlug = state.tagLabel = p.get("tag");
  if (state.source === "tag" && !state.tagSlug) state.source = "deck";
  if (p.get("set")) state.trSet = p.get("set").toLowerCase();
  state.trQuery = p.get("q") || "";
  state.trSel = (p.get("tr") || "").split(",").filter(Boolean);
  return p.get("deck");
}

// ---------- Darstellung ----------
let loadingTimer = null;
function showLoading(text, note = "") {
  $("#loading").hidden = false;
  $("#loading-text").textContent = text;
  $("#loading-note").textContent = note;
}
function hideLoading() {
  clearInterval(loadingTimer); loadingTimer = null;
  $("#loading").hidden = true;
}

async function fetchCollection() {
  if (state.collLoading) return;
  state.collLoading = true;
  const id = state.deck.id;
  const started = Date.now();
  const text = () => `Sammlung wird bei Scryfall abgefragt … ${Math.round((Date.now() - started) / 1000)} s`;
  const note = "Beim ersten Mal nach einem Neustart kann das bis zu einer Minute dauern. Danach liegen die Karten im Zwischenspeicher und es geht schnell.";
  showLoading(text(), note);
  loadingTimer = setInterval(() => { if (state.source === "collection") showLoading(text(), note); }, 1000);
  try {
    const res = await call("GET", `/api/decks/${id}/collection${state.collRestricted ? "" : "?all=1"}`);
    if (state.deck?.id === id) state.coll = res;
    status("");
  } catch (e) {
    state.source = "deck"; status(e.message, true); writeHash();
  }
  state.collLoading = false;
  hideLoading();
  render();
}

async function fetchSideboard() {
  if (state.sideLoading) return;
  state.sideLoading = true;
  const id = state.deck.id;
  status("Sideboard wird geladen …");
  try {
    const res = await call("GET", `/api/decks/${id}/sideboard`);
    if (state.deck?.id === id) state.side = res;
    status("");
  } catch (e) {
    state.source = "deck"; status(e.message, true); writeHash();
  }
  state.sideLoading = false;
  render();
}

// Sideboard eines Decks: Binder-CSV aus Moxfield, ersetzt die bisherige Liste dieses Decks
async function importSideboard(file) {
  if (!state.deck) { status("Zuerst ein Deck wählen, dann das Sideboard hinzufügen.", true); return; }
  if (state.deck.sideboard && !confirm(`Das Sideboard von „${state.deck.name}“ (${state.deck.sideboard} Karten) durch die Datei ersetzen?`)) return;
  status("Sideboard wird gespeichert …");
  try {
    const res = await call("PUT", `/api/decks/${state.deck.id}`, { sideboard: await file.text() });
    state.deck.sideboard = res.sideboard; state.side = null; state.open = [];
    state.source = "sideboard"; state.search = ""; $("#tag-search").value = "";
    $("#status").style.color = ""; status(""); writeHash(); render();
  } catch (err) { status(err.message, true); }
}

async function clearSideboard() {
  if (!confirm("Sideboard dieses Decks leeren?")) return;
  try {
    const res = await call("PUT", `/api/decks/${state.deck.id}`, { sideboard: null });
    state.deck.sideboard = res.sideboard; state.side = null; state.open = [];
    $("#status").style.color = ""; status(""); render();
  } catch (err) { status(err.message, true); }
}

function sideTabLabel() {
  document.querySelector('#source-seg [data-source="sideboard"]').textContent = "Sideboard" + (state.deck?.sideboard ? ` (${state.deck.sideboard})` : "");
}

function render() {
  $("#side-bar").hidden = $("#side-empty").hidden = true;
  sideTabLabel();
  $("#deckbuild").hidden = $("#edhrec").hidden = $("#treatments").hidden = $("#mycards").hidden = $("#lands").hidden = true;
  // Der Landkatalog braucht kein Deck
  $("#app").hidden = $("#sourcebar").hidden = !state.deck?.data && state.source !== "lands";
  if (["deck", "collection", "alltag"].includes(state.source)) state.scope = state.source;
  if (["cards", "tag"].includes(state.source)) state.browse = state.source;
  const inTags = ["deck", "collection", "alltag"].includes(state.source), inBrowse = ["cards", "tag"].includes(state.source);
  $("#scope-bar").hidden = !state.deck?.data || !(inTags || inBrowse);
  $("#scope-seg").hidden = !inTags; $("#mcsource-seg").hidden = !inBrowse;
  for (const b of document.querySelectorAll("#scope-bar .seg button")) b.setAttribute("aria-pressed", b.dataset.scope === state.source);
  $("#tag-hint").hidden = true;
  if (state.source === "lands") { hideLoading(); renderLandsTab(); return; }
  if (!state.deck?.data) { hideLoading(); return; }
  if (state.source === "tag" && !state.tagSlug) { renderTagHint(); return; }
  if (state.source === "collection" && !state.coll) {
    $("#app").hidden = true;  // sonst stünde die alte Ansicht neben der Ladeanzeige
    for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === tabOf(state.source));
    $("#colors-label").hidden = false;
    if (!state.collLoading) fetchCollection(); else $("#loading").hidden = false;
    return;
  }
  if (state.source === "sideboard") {
    for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === "sideboard");
    if (!state.side) { $("#app").hidden = true; hideLoading(); fetchSideboard(); return; }
    if (!state.side.data) { $("#app").hidden = true; hideLoading(); $("#side-empty").hidden = false; return; }
    $("#side-bar").hidden = false;
  }
  if (state.source !== "collection" || state.coll) $("#loading").hidden = true;
  if (state.source === "edhrec") { renderEdhrecTab(); return; }
  if (state.source === "build") { renderDeckbuildTab(); return; }
  if (state.source === "cards" || state.source === "tag") { renderMine(); return; }
  if (state.source === "treatments") { renderTreatmentsTab(); return; }
  const d = data();
  state.open = state.open.filter(tagByKey);
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === tabOf(state.source));
  $("#colors-label").hidden = !["collection", "alltag"].includes(state.source);
  $("#colors-only").checked = state.source === "alltag" ? state.allRestricted : state.collRestricted;
  $("#colors-text").textContent = state.source === "alltag"
    ? `nur Farbidentität des ${state.deck.commander ? "Commanders" : "Decks"} (${state.deck.data.colors || "farblos"})`
    : "nur Farbidentität des Decks";
  if (!$("#status").style.color) {
    const unknown = d.unknown.length ? ` · nicht gefunden: ${d.unknown.join(", ")}` : "";
    status(state.source === "alltag"
      ? "Alle Karten der geöffneten Tags (Scryfall-Oracle-Tags); „im Deck“ und „Sammlung“ markieren, was du schon hast."
      : state.source === "sideboard"
      ? (() => {
        const inDeck = d.cards.filter((c) => state.deck.data.cards.some((k) => k.name === c.name)).length;
        $("#side-info").textContent = `${d.total} Karten im Sideboard von „${state.deck.name}“, davon ${inDeck} verschiedene auch im Deck${unknown}`;
        return "";
      })()
      : state.source === "collection"
      ? `${d.total} Karten aus ${state.coll.source}, nicht im Deck${state.collRestricted ? ` (Farbidentität ${d.colors || "farblos"})` : ""}${unknown}`
      : `${d.total} Karten, ${d.tagged} mit Tags${unknown}`);
  }
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", b.dataset.kind === state.kind);
  $("#sort").value = state.sort;
  dirButton("#sort-dir", state.sort !== "price", state.sortRev);
  const overview = state.source === "overview";
  $("#app").classList.toggle("overview", overview);
  $("aside").hidden = $("#cards").hidden = overview;
  $("#overview").hidden = !overview;
  if (overview) { renderOverview(); return; }
  renderTags();
  renderPanels();
}

// Knopf neben einer Sortierung. `ascending`: Standardrichtung; `rev` kehrt sie um.
function dirButton(id, ascending, rev) {
  const up = ascending !== rev, el = $(id), label = up ? "Aufsteigend" : "Absteigend";
  el.textContent = up ? "↑" : "↓";
  el.title = `${label} sortiert, klicken zum Umkehren`;
  el.setAttribute("aria-label", el.title);
}

// ---------- EDHREC: beliebte Karten des Commanders, nach Typ und Lift ----------
const ED_GROUPS = [["creature", "Kreaturen"], ["instant", "Instants"], ["sorcery", "Sorceries"], ["artifact", "Artefakte"],
  ["enchantment", "Verzauberungen"], ["planeswalker", "Planeswalker"], ["battle", "Schlachten"], ["land", "Länder"], ["other", "Sonstige"]];

function edNote(text, kind = "") {
  const note = $("#ed-note");
  if (kind === "busy") note.replaceChildren(h("progress"), h("p", {}, text));
  else note.replaceChildren(h("span", { class: kind }, text));
}

async function loadEdhrec(refresh = false) {
  if (state.edLoading) return;
  state.edLoading = true; state.edError = "";
  const id = state.deck.id, commander = state.deck.commander;
  $("#ed-groups").replaceChildren();
  edNote("Daten werden von EDHREC geholt und bei Scryfall nachgeschlagen …", "busy");
  try {
    const res = await call("GET", `/api/decks/${id}/edhrec${refresh ? "?refresh=1" : ""}`);
    if (state.deck?.id === id && state.deck.commander === commander) state.edhrec = res;
  } catch (e) {
    state.edError = e.message;
  }
  state.edLoading = false;
  render();
}

function renderEdhrecTab() {
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === "edhrec");
  $("#colors-label").hidden = true;
  $("#app").hidden = false;
  $("#app").classList.add("overview");
  $("aside").hidden = $("#cards").hidden = $("#overview").hidden = true;
  $("#edhrec").hidden = false;
  if (!$("#status").style.color) status("");
  const commander = state.deck.commander;
  if (document.activeElement !== $("#ed-commander")) $("#ed-commander").value = commander || "";
  const cards = [...state.deck.data.cards].sort((a, b) => /Legendary/.test(b.type_line) - /Legendary/.test(a.type_line) || a.name.localeCompare(b.name));
  $("#ed-cmd-list").replaceChildren(...cards.map((c) => h("option", { value: c.name.split(" // ")[0] })));
  $("#ed-sort").value = state.edSort; $("#ed-filter").value = state.edFilter; $("#ed-group").checked = state.edGroup;
  dirButton("#ed-dir", false, state.edRev);
  for (const b of document.querySelectorAll("#ed-view button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  $("#ed-refresh").hidden = !commander;
  $("#ed-info").textContent = "";
  $("#ed-precon-label").hidden = true;
  if (!commander) { edNote("Wähle deinen Commander aus (Namen eintippen oder aus der Liste nehmen) und klicke auf „Laden“.", ""); $("#ed-groups").replaceChildren(); return; }
  if (state.edLoading) return;
  if (!state.edhrec) {
    if (state.edError) { edNote(state.edError, "err"); $("#ed-groups").replaceChildren(); return; }
    loadEdhrec(); return;
  }
  const r = state.edhrec;
  const date = new Date(r.fetched).toLocaleDateString("de-DE");
  $("#ed-info").replaceChildren(`${r.commander} · ${r.decks} Decks bei EDHREC · Stand ${date} · `,
    h("a", { href: `https://edhrec.com/commanders/${encodeURIComponent(r.slug)}`, target: "_blank", rel: "noopener" }, "Bei EDHREC ansehen"));
  const notes = [];
  if (r.stale) notes.push(`EDHREC liefert gerade keine neuen Daten (${r.error}). Es werden die gespeicherten Daten vom ${date} verwendet.`);
  if (!r.owned_known) notes.push("Keine Sammlung gefunden: Besitz ist unbekannt.");
  if (r.precon_error) notes.push(`Precon-Liste nicht verfügbar: ${r.precon_error}`);
  $("#ed-precon-label").hidden = !r.precon;
  $("#ed-precon").checked = state.edHidePrecon;
  $("#ed-precon-label span").textContent = `Precon-Karten ausblenden (${r.precon})`;
  edNote(notes.join(" "), r.stale ? "err" : "muted");
  renderEdhrecGroups();
}

// Kartenmarke: die Kennzahl, nach der sortiert ist, dahinter die Verbreitung
function edBadge(c) {
  const price = c.price != null ? ` · ${cardPrice(c)}` : "";
  if (state.edSort === "price") return `${c.price != null ? cardPrice(c) : "kein Preis"} · ${percent(c.inclusion)}`;
  if (state.edSort === "inclusion") return `Verbreitung ${percent(c.inclusion)}${price}`;
  const value = state.edSort === "synergy"
    ? `Synergie ${c.synergy > 0 ? "+" : ""}${percent(c.synergy)}`
    : `Lift ${c.lift.toFixed(1)}`;
  return `${value} · ${percent(c.inclusion)}${price}`;
}

function renderEdhrecGroups() {
  const r = state.edhrec, cards = r.data.cards;
  const owned = (c) => (c.owned ?? 0) > 0;
  const filters = {
    all: () => true, notdeck: (c) => !c.in_deck, deck: (c) => c.in_deck,
    owned: (c) => !c.in_deck && owned(c), missing: (c) => !c.in_deck && !owned(c),
  };
  const keep = filters[state.edFilter] || filters.all;
  const shown = (c) => keep(c) && !(state.edHidePrecon && c.in_precon);
  const itemsOf = (list) => list.filter(shown)
    .sort((a, b) => {
      const x = a[state.edSort], y = b[state.edSort];
      if (x == null || y == null) return (x == null) - (y == null) || a.name.localeCompare(b.name);  // ohne Wert ans Ende
      return (state.edRev ? -1 : 1) * (y - x) || a.name.localeCompare(b.name);
    })
    .map((c) => ({ id: c.id, direct: true,
      badge: edBadge(c),
      inDeck: c.in_deck,
      mark: c.in_deck ? "Im Deck" : owned(c) ? `Besitz ×${c.owned}` : "" }));
  const groups = (state.edGroup
    ? ED_GROUPS.map(([key, label]) => [label, itemsOf(cards.filter((c) => c.group === key))])
    : [["Alle Karten", itemsOf(cards)]]
  ).filter(([, items]) => items.length).map(([label, items]) => panel(label, items, null, true));
  $("#ed-groups").replaceChildren(...(groups.length ? groups : [h("p", { class: "muted" }, "Keine Karten für diesen Filter.")]));
}

// ---------- Treatments eines Sets: Varianten mit Cardmarket-Preisen, optional mit Besitz ----------
// Preis einer Karte, mit „F“ für Foil
const cardPrice = (c) => eur(c.price) + (c.foil ? " F" : "");
const eur = (v) => (v == null ? "–" : v.toLocaleString("de-DE", { style: "currency", currency: "EUR" }));
const TR_ALL = "all";

function trNote(text, kind = "") {
  const note = $("#tr-note");
  if (kind === "busy") note.replaceChildren(h("progress"), h("p", {}, text));
  else note.replaceChildren(h("span", { class: kind }, text));
}

// Franchises des Secret Lair Drop: Auswahl setzt Set `sld` und den Nummernfilter
async function loadFranchises() {
  if (state.trFranchises) return;
  state.trFranchises = { set: "sld", franchises: [] };
  try {
    state.trFranchises = await call("GET", "/api/franchises");
    $("#tr-franchise").replaceChildren(h("option", { value: "" }, "Franchise …"),
      ...state.trFranchises.franchises.map((f) => h("option", { value: f.key, title: f.note }, `${f.name} (${f.count})`)));
    render();
  } catch (e) { state.trFranchises = null; trNote(e.message, "err"); }
}

async function loadSets() {
  if (state.trSets) return;
  state.trSets = [];  // verhindert doppelte Abfragen, auch bei einem Fehler
  try {
    state.trSets = (await call("GET", "/api/sets")).sets;
    $("#tr-set-list").replaceChildren(...state.trSets.map((s) =>
      h("option", { value: s.code, label: `${s.name} · ${s.released.slice(0, 4)}` })));
  } catch (e) { trNote(e.message, "err"); }
}

// Eingabe wie `blb`, `Bloomburrow` oder `Bloomburrow (blb)` -> Set-Code
function resolveSet(text) {
  const t = text.trim().toLowerCase();
  const inParens = t.match(/\(([a-z0-9]{2,6})\)\s*$/);
  const sets = state.trSets || [];
  return sets.find((s) => s.code === t)?.code || sets.find((s) => s.name.toLowerCase() === t)?.code || inParens?.[1] || t;
}

async function loadTreatments(refresh = false) {
  if (state.trLoading) return;
  state.trLoading = true; state.trError = "";
  const code = state.trSet, owned = state.trOwned, query = state.trQuery;
  $("#tr-summary").replaceChildren(); $("#tr-panels").replaceChildren();
  trNote("Verbindung zu Scryfall …", "busy");
  const poll = setInterval(() => trPollProgress(code, query), 500);
  try {
    const q = [refresh && "refresh=1", owned && "owned=1", state.trQuery && `q=${encodeURIComponent(state.trQuery)}`].filter(Boolean).join("&");
    const res = await call("GET", `/api/sets/${encodeURIComponent(code)}/treatments${q ? "?" + q : ""}`);
    if (state.trSet === code && state.trQuery === query) state.trData = res;
  } catch (e) {
    state.trError = e.message;
  }
  clearInterval(poll);
  state.trLoading = false;
  render();
}

const trDuration = (s) => (s >= 90 ? `${Math.round(s / 60)} min` : `${Math.max(1, Math.round(s))} s`);

// Fortschritt des Abrufs bei Scryfall (Server meldet geladene und erwartete Drucke je Seite)
async function trPollProgress(code, query) {
  if (!state.trLoading || state.trSet !== code || state.trQuery !== query) return;
  try {
    const { progress: p, now } = await call("GET", `/api/sets/${encodeURIComponent(code)}/progress${query ? "?q=" + encodeURIComponent(query) : ""}`);
    if (!state.trLoading || !p || p.done && p.loaded === 0) return;
    const elapsed = Math.max(0, now - p.started);
    const note = $("#tr-note");
    if (p.done || p.total && p.loaded >= p.total) {
      note.replaceChildren(h("progress"), h("p", {}, `${p.total} Drucke geladen (${trDuration(elapsed)}) – Cardmarket-Preise werden verknüpft …`));
    } else if (p.total) {
      const eta = p.loaded ? (elapsed / p.loaded) * (p.total - p.loaded) : 0;
      note.replaceChildren(h("progress", { value: p.loaded, max: p.total }),
        h("p", {}, `Scryfall: ${p.loaded} von ${p.total} Drucken (${Math.round(100 * p.loaded / p.total)} %) · ${trDuration(elapsed)} vergangen`
          + (p.loaded ? `, noch etwa ${trDuration(eta)}` : "")));
    } else {
      note.replaceChildren(h("progress"), h("p", {}, "Scryfall wird abgefragt …"));
    }
  } catch { /* der Abruf selbst meldet Fehler */ }
}

function renderTreatmentsTab() {
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === "treatments");
  $("#colors-label").hidden = true;
  $("#app").hidden = false;
  $("#app").classList.add("overview");
  $("aside").hidden = $("#cards").hidden = $("#overview").hidden = true;
  $("#treatments").hidden = false;
  if (!$("#status").style.color) status("");
  loadSets(); loadFranchises();
  {
    const fr = state.trFranchises;
    $("#tr-franchise").hidden = !fr?.franchises.length;
    $("#tr-franchise").value = fr && state.trSet === fr.set ? fr.franchises.find((f) => f.query === state.trQuery)?.key || "" : "";
  }
  if (document.activeElement !== $("#tr-set")) $("#tr-set").value = state.trSet;
  if (document.activeElement !== $("#tr-query")) $("#tr-query").value = state.trQuery;
  $("#tr-owned").checked = state.trOwned;
  $("#tr-filter").value = state.trFilter; $("#tr-filter").disabled = !state.trOwned;
  $("#tr-finish").value = state.trFinish; $("#tr-rarity").value = state.trRarity; $("#tr-sort").value = state.trSort;
  dirButton("#tr-dir", state.trSort !== "price", state.trRev);
  for (const b of document.querySelectorAll("#tr-view button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  $("#tr-refresh").hidden = !state.trSet;
  $("#tr-info").textContent = "";
  if (state.trLoading) return;
  if (!state.trSet) {
    trNote("Wähle ein Set (Code wie „blb“ oder Name) und klicke auf „Laden“.", "");
    $("#tr-summary").replaceChildren(); $("#tr-panels").replaceChildren(); return;
  }
  const d = state.trData;
  if (!d || d.set.code !== state.trSet || (d.query || "") !== state.trQuery || (state.trOwned && !d.owned_known)) {
    if (state.trError) { trNote(state.trError, "err"); $("#tr-summary").replaceChildren(); $("#tr-panels").replaceChildren(); return; }
    loadTreatments(); return;
  }
  $("#tr-info").textContent = `${d.set.name} (${d.set.code.toUpperCase()})${d.query ? ` · Filter: ${d.query}` : ""} · ${d.cards.length} Drucke · Cardmarket-Preise vom ${new Date(d.price_date).toLocaleDateString("de-DE")}`;
  trNote("Preise: Cardmarket-Trend des Drucks" + (state.trFinish === "default" ? " (Non-Foil, bei Drucken nur als Foil der Foil-Preis, Zusatz „F“)." : state.trFinish === "foil" ? ", Foil (Zusatz „F“)." : state.trFinish === "both" ? ", Non-Foil und Foil („F“) nebeneinander (Sortierung nach Non-Foil)." : ", Non-Foil.") + " Sortierung und Summen beziehen sich auf die gefilterten Karten.", "muted");
  renderTreatments();
}

// Preis nach gewählter Ausführung: "default" = Non-Foil, bei Foil-only-Drucken Foil
// "both" zeigt beide Ausführungen; Sortierung und Standardpreis wie "default"
function trPrice(c, finish = state.trFinish) {
  const plain = c.price && !c.price.foil ? c.price : null;
  const foil = c.price?.foil ? c.price : c.price_foil;
  return finish === "foil" ? foil : finish === "plain" ? plain : c.price;
}
const trFinishes = () => (state.trFinish === "both" ? ["plain", "foil"] : [state.trFinish]);
const trMoney = (p) => `${eur(p.trend)}${p.foil ? " F" : ""}`;
function trBadge(c) {
  if (state.trFinish !== "both") return trPrice(c) ? trMoney(trPrice(c)) : trNoPrice();
  const [plain, foil] = [trPrice(c, "plain"), trPrice(c, "foil")];
  return [plain && trMoney(plain), foil && trMoney(foil)].filter(Boolean).join(" · ") || "kein Preis";
}
const trNoPrice = () => (state.trFinish === "foil" ? "kein Foil" : state.trFinish === "plain" ? "kein Non-Foil" : "kein Preis");

async function saveTrHidden(keys) {
  state.trHidden = keys;
  renderTreatments();
  try { await call("PUT", "/api/treatments/blacklist", { keys }); } catch (e) { status(e.message, true); }
}

const trUseOwned = () => state.trOwned && state.trData?.owned_known;

function trVisible(c) {
  if (state.trRarity !== "all" && c.rarity !== state.trRarity) return false;
  if (trUseOwned()) {
    if (state.trFilter === "missing") return c.owned.print === 0;
    if (state.trFilter === "missing-any") return c.owned.any === 0;
    if (state.trFilter === "owned") return c.owned.print > 0;
  }
  return true;
}

function trItems(cards) {
  const price = (c) => trPrice(c)?.trend ?? null;
  const dir = state.trRev ? -1 : 1;
  const number = (a, b) => a.number.localeCompare(b.number, "de", { numeric: true });
  const by = state.trSort === "number" ? (a, b) => dir * number(a, b)
    : state.trSort === "name" ? (a, b) => dir * (a.name.localeCompare(b.name) || number(a, b))
    // ohne Preis immer ans Ende
    : (a, b) => (price(a) == null) - (price(b) == null) || dir * (price(b) - price(a)) || a.name.localeCompare(b.name);
  return [...cards].sort(by).map((c) => ({
    id: c.id, direct: true,
    badge: trBadge(c),
    inDeck: trUseOwned() && c.owned.print > 0,
    mark: !trUseOwned() ? "" : c.owned.print > 0 ? `Besitz ×${c.owned.print}` : c.owned.any > 0 ? `Andere Version ×${c.owned.any}` : "",
  }));
}

function renderTreatments() {
  const d = state.trData;
  const hiddenRows = d.treatments.filter((t) => state.trHidden.includes(t.key));
  const rows = [{ key: TR_ALL, label: "Alle Drucke", cards: d.cards.filter(trVisible) },
    ...d.treatments.filter((t) => !state.trHidden.includes(t.key)).map((t) => ({ key: t.key, label: t.label, cards: d.cards.filter((c) => trVisible(c) && c.treatments.includes(t.key)) }))]
    .filter((r) => r.cards.length || r.key === TR_ALL);
  state.trSel = state.trSel.filter((k) => rows.some((r) => r.key === k));
  const toggle = (key) => {
    const i = state.trSel.indexOf(key);
    if (i >= 0) state.trSel.splice(i, 1); else state.trSel.push(key);
    writeHash(); renderTreatments();
  };
  const both = state.trFinish === "both";
  const cols = ["Treatment", "Karten", ...trFinishes().flatMap((f) => ["Günstigste", "Teuerste", "Summe (Trend)"].map((c) => (both ? `${c} ${f === "foil" ? "Foil" : "Non-Foil"}` : c))),
    ...(trUseOwned() ? ["Besitz (Druck)"] : [])];
  const body = rows.map((r) => {
    const priceCells = trFinishes().flatMap((f) => {
      const prices = r.cards.map((c) => trPrice(c, f)?.trend).filter((p) => p != null);
      const sum = prices.reduce((a, b) => a + b, 0);
      return [prices.length ? Math.min(...prices) : null, prices.length ? Math.max(...prices) : null, prices.length ? sum : null]
        .map((v) => h("td", { class: "num" }, eur(v)));
    });
    const owned = r.cards.filter((c) => c.owned?.print > 0).length;
    return h("tr", { tabindex: 0, role: "button", "aria-pressed": state.trSel.includes(r.key), onclick: () => toggle(r.key),
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(r.key); } } },
      h("td", {}, r.label), h("td", { class: "num" }, r.cards.length), priceCells,
      trUseOwned() && h("td", { class: "num" }, `${owned} / ${r.cards.length}`),
      h("td", { class: "trhide" }, r.key !== TR_ALL && h("button", { type: "button", title: "Dieses Treatment ausblenden (in allen Sets)",
        onclick: (e) => { e.stopPropagation(); saveTrHidden([...state.trHidden, r.key]); } }, "⊘")));
  });
  $("#tr-summary").replaceChildren(h("table", { class: "tr-table" },
    h("thead", {}, h("tr", {}, cols.map((c, i) => h("th", { class: i ? "num" : "" }, c)), h("th", {}))), h("tbody", {}, body)),
    ...(hiddenRows.length ? [h("details", { class: "tr-hidden" }, h("summary", { class: "muted" }, `Ausgeblendet (${hiddenRows.length})`),
      h("div", { class: "chips" }, hiddenRows.map((t) => h("button", { class: "chip", type: "button", title: "Wieder einblenden",
        onclick: () => saveTrHidden(state.trHidden.filter((k) => k !== t.key)) }, `＋ ${t.label}`))))] : []),
    ...(state.trSel.length ? [] : [h("p", { class: "muted" }, "Treatment anklicken, um seine Karten zu sehen.")]));
  const panels = state.trSel.map((k) => rows.find((r) => r.key === k))
    .map((r) => panel(`${r.label}`, trItems(r.cards), null, true, () => toggle(r.key)));
  $("#tr-panels").replaceChildren(...panels);
}

// ---------- Übersicht: Kategorien, Typen, Manakurve ----------
const wordRe = (word) => new RegExp("\\b" + word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "i");
const faces = (card) => card.type_line.split(" // ").map((f) => f.split(" — ")[0]);

function categoryItems(cat) {
  const d = data(), slugs = new Set(cat.tags || []), ids = new Set();
  for (const t of d.tags) if (slugs.has(t.slug)) for (const c of t.cards) ids.add(c.id);
  if (cat.type) {
    const re = wordRe(cat.type);
    for (const c of d.cards) if (faces(c).some((f) => re.test(f))) ids.add(c.id);
  }
  return [...ids].map((id) => ({ id, direct: true }));
}

function categoryRow(cat) {
  const cards = data().cards;
  const items = categoryItems(cat);
  const n = items.reduce((sum, c) => sum + cards[c.id].copies, 0);
  const el = h("details", { class: "cat", open: state.openCats.has(cat.name) },
    h("summary", {}, h("span", {}, cat.name), h("span", { class: "n" }, n)));
  el.addEventListener("toggle", () => {
    if (el.open) { state.openCats.add(cat.name); if (!el.querySelector(".grid,.names")) el.append(state.view === "images" ? grid(items) : names(items)); }
    else state.openCats.delete(cat.name);
  });
  if (el.open) el.append(state.view === "images" ? grid(items) : names(items));
  return el;
}

// Suche im Deck: Scryfall-Syntax (läuft bei Scryfall, eingeschränkt auf die Karten des Decks) und Kartentypen als sofortige UND-Filter
const SEARCH_TYPES = [["Artifact", "Artefakt"], ["Creature", "Kreatur"], ["Enchantment", "Verzauberung"], ["Instant", "Instant"],
  ["Sorcery", "Sorcery"], ["Planeswalker", "Planeswalker"], ["Land", "Land"]];

function searchMatches() {
  const types = [...state.ovTypes].map(wordRe);
  if (!state.ovFound && !types.length) return null;
  const names = state.ovFound?.names;
  return data().cards.map((c, id) => ({ c, id })).filter(({ c }) =>
    (!names || c.name.split(" // ").concat(c.name).some((n) => names.has(n.toLowerCase()))) && types.every((re) => re.test(c.type_line)))
    .map(({ id }) => ({ id, direct: true }));
}

async function runSearch() {
  const q = $("#ov-query").value.trim();
  state.ovQuery = q; state.ovError = "";
  if (!q) { state.ovFound = null; renderSearchResults(); return; }
  state.ovBusy = true; renderSearchResults();
  try {
    const res = await call("GET", `/api/decks/${state.deck.id}/search?q=${encodeURIComponent(q)}`);
    state.ovFound = { q, deck: state.deck.id, names: new Set(res.names.flatMap((n) => [n.toLowerCase(), ...n.split(" // ").map((f) => f.toLowerCase())])) };
  } catch (e) { state.ovError = e.message; state.ovFound = null; }
  state.ovBusy = false; renderSearchResults();
}

function renderSearchResults() {
  const items = searchMatches();
  const pending = $("#ov-query").value.trim() !== (state.ovFound?.q ?? "");
  $("#ov-search").disabled = state.ovBusy;
  $("#ov-note").textContent = state.ovBusy ? "Suche bei Scryfall …" : state.ovError ? "" : pending && $("#ov-query").value.trim() ? "Enter drücken oder „Suchen“ klicken." : "";
  $("#ov-error").textContent = state.ovError;
  $("#ov-results").replaceChildren(items === null
    ? h("p", { class: "muted" }, state.ovBusy || state.ovError ? "" : "Scryfall-Suche im Deck, z. B. t:legendary t:artifact, o:\"draw a card\", otag:ramp, c:g mv<=2, is:commander. Dazu Kartentypen anklicken (t:legendary gehört in die Suche).")
    : items.length ? panel("Treffer", items, null, false, null) : h("p", { class: "muted" }, "Keine Karte im Deck passt."));
}

function renderSearch() {
  const cards = data().cards;
  $("#ov-chips").replaceChildren(...SEARCH_TYPES.map(([type, label]) => {
    const re = wordRe(type), n = cards.filter((c) => re.test(c.type_line)).reduce((sum, c) => sum + c.copies, 0);
    return h("button", { type: "button", class: "chip", "aria-pressed": state.ovTypes.has(type),
      onclick: () => { state.ovTypes.has(type) ? state.ovTypes.delete(type) : state.ovTypes.add(type); renderSearch(); } },
      `${label} `, h("span", { class: "muted" }, n));
  }));
  renderSearchResults();
}

function primaryType(card) {
  const front = faces(card)[0];
  for (const t of ["Land", "Creature", "Planeswalker", "Battle", "Instant", "Sorcery", "Artifact", "Enchantment"])
    if (wordRe(t).test(front)) return t;
  return "Sonstige";
}
const TYPE_NAMES = { Land: "Länder", Creature: "Kreaturen", Planeswalker: "Planeswalker", Battle: "Schlachten", Instant: "Instants", Sorcery: "Sorceries", Artifact: "Artefakte", Enchantment: "Verzauberungen", Sonstige: "Sonstige" };

function renderOverview() {
  const d = data();
  $("#ov-total").textContent = `${d.total} Karten` + (d.total !== 100 ? " (Commander: 100)" : "");
  if (state.ovFound && state.ovFound.deck !== state.deck.id) { state.ovFound = null; state.ovQuery = ""; state.ovError = ""; }
  $("#ov-query").value = state.ovQuery;
  renderSearch();
  $("#ov-cats").replaceChildren(...state.deck.categories.map(categoryRow));
  const byType = {};
  const curve = Array(8).fill(0);
  let spells = 0, cmcSum = 0;
  for (const c of d.cards) {
    const t = primaryType(c);
    byType[t] = (byType[t] || 0) + c.copies;
    if (t !== "Land") { curve[Math.min(7, Math.floor(c.cmc))] += c.copies; spells += c.copies; cmcSum += c.cmc * c.copies; }
  }
  const types = Object.entries(byType).sort((a, b) => b[1] - a[1]);
  const top = types[0]?.[1] || 1;
  const pick = (kind, key) => () => {
    state.ovStat = state.ovStat && state.ovStat.kind === kind && state.ovStat.key === key ? null : { kind, key };
    renderOverview();
  };
  const isSel = (kind, key) => state.ovStat?.kind === kind && state.ovStat.key === key;
  $("#ov-types").replaceChildren(...types.map(([t, n]) => h("div", { class: "hbar clickable" + (isSel("type", t) ? " sel" : ""), role: "button", tabindex: 0,
    "aria-pressed": isSel("type", t), onclick: pick("type", t), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick("type", t)(); } } },
    h("span", {}, TYPE_NAMES[t]), h("div", { class: "track" }, h("div", { class: "fill", style: `width:${n / top * 100}%` })),
    h("span", { class: "n" }, `${n} · ${percent(n / d.total)}`))));
  const most = Math.max(...curve, 1);
  $("#ov-avg").textContent = spells ? `· Ø ${(cmcSum / spells).toFixed(2)} (ohne Länder)` : "";
  $("#ov-curve").replaceChildren(h("div", { class: "curve" }, curve.map((n, i) =>
    h("div", { title: `${n} Karten`, class: "clickable" + (isSel("cmc", i) ? " sel" : ""), role: "button", tabindex: 0, "aria-pressed": isSel("cmc", i), onclick: pick("cmc", i),
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick("cmc", i)(); } } },
    n, h("i", { style: `height:${n / most * 140}px` }), h("span", {}, i === 7 ? "7+" : i)))));
  const st = state.ovStat;
  let items = [], title = "";
  if (st) {
    if (st.kind === "type") { title = TYPE_NAMES[st.key]; items = d.cards.map((c, id) => ({ c, id })).filter(({ c }) => primaryType(c) === st.key); }
    else {
      title = `Manawert ${st.key === 7 ? "7+" : st.key}`;
      items = d.cards.map((c, id) => ({ c, id })).filter(({ c }) => primaryType(c) !== "Land" && Math.min(7, Math.floor(c.cmc)) === st.key);
    }
    items = items.map(({ id }) => ({ id, direct: true }));
  }
  $("#ov-stat").replaceChildren(...(st ? [items.length ? panel(title, items, null, false, null) : h("p", { class: "muted" }, "Keine Karten.")] : []));
}

// ---------- Kategorien anpassen (je Deck, auf dem Server gespeichert) ----------
function catEditRow(c = { name: "", tags: [], type: "" }) {
  const input = (v, props = {}) => h("input", { value: v ?? "", ...props });
  return h("tr", {},
    h("td", {}, input(c.name, { "aria-label": "Name" })), h("td", {}, input((c.tags || []).join(", "), { "aria-label": "Tags" })),
    h("td", {}, input(c.type, { "aria-label": "Typ" })),
    h("td", {}, h("button", { type: "button", "aria-label": "Zeile löschen", onclick: (e) => e.target.closest("tr").remove() }, "×")));
}
function openCategories() {
  $("#cat-table tbody").replaceChildren(...state.deck.categories.map(catEditRow));
  $("#cat-info").textContent = state.deck.customized ? "Angepasst für dieses Deck." : "Standard.";
  $("#categories").showModal();
}
async function putCategories(value) {
  try {
    const res = await call("PUT", `/api/decks/${state.deck.id}`, { categories: value });
    state.deck.categories = res.categories; state.deck.customized = res.customized;
    $("#categories").close(); render();
  } catch (e) { $("#cat-info").textContent = e.message; }
}
function saveCategories() {
  putCategories([...document.querySelectorAll("#cat-table tbody tr")].map((tr) => {
    const [name, tags, type] = [...tr.querySelectorAll("input")].map((i) => i.value);
    return { name, tags: tags.split(",").map((t) => t.trim()).filter(Boolean), type };
  }));
}

function renderTags() {
  if (!data()) return;
  const q = state.search.trim().toLowerCase();
  const isHidden = (t) => hiddenBy(t.slug);
  const list = data().tags.filter((t) => {
    if (q) return t.slug.includes(q) || t.label.toLowerCase().includes(q);
    return t.kind === state.kind && !isHidden(t);
  });
  $("#tag-list").replaceChildren(...list.map((t) => {
    const k = key(t);
    const by = isHidden(t);
    const sub = q ? [t.kind === "direct" ? "direkt" : "Oberkategorie", by && `ausgeblendet (${by})`].filter(Boolean).join(" · ") : "";
    const stop = (fn) => (e) => { e.stopPropagation(); fn(); };
    return h("li", {
      tabindex: 0, role: "button", "aria-pressed": state.open.includes(k),
      onclick: () => toggleTag(k),
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleTag(k); } },
    },
      h("span", {}, t.label, sub && h("span", { class: "hid" }, " " + sub)),
      h("span", { class: "n" }, `${t.count} · ${percent(t.share)}`),
      h("span", { class: "hide" },
        h("button", { type: "button", title: "Alle Karten mit diesem Tag, auch außerhalb des Decks", onclick: stop(() => openTag(t.slug, t.label)) }, "↗ alle"),
        by
        ? h("button", { type: "button", title: "Wieder einblenden", onclick: stop(() => unhide(t)) }, "＋ einblenden")
        : [h("button", { type: "button", title: "Nur in diesem Deck ausblenden", onclick: stop(() => hide(t, "deck")) }, "⊘ Deck"),
           h("button", { type: "button", title: "In allen Decks ausblenden", onclick: stop(() => hide(t, "global")) }, "⊘ immer")]),
      h("span", { class: "bar" }, h("i", { style: `width:${Math.min(100, t.share * 100)}%` })));
  }));
  if (!list.length) $("#tag-list").replaceChildren(h("li", { class: "muted" }, "Keine Tags."));
}

// ---------- „Alle Karten des Tags“: dieselbe Ansicht, aber jeder geöffnete Tag zeigt alle seine Karten ----------
function allData() {
  const deck = state.deck?.data;
  if (!deck) return null;
  if (state.allData?.deck !== deck) {  // anderes Deck oder neu ausgewertet: nichts Altes zeigen
    state.allData = { ...deck, deck, cards: [], tags: deck.tags.map((t) => ({ ...t, cards: [] })), unknown: [] };
    state.allRes = {}; state.allErr = {};
  }
  return state.allData;
}

async function loadAllTag(slug) {
  const all = allData();
  if (!all || state.allRes[slug] || state.allLoading.has(slug) || state.allErr[slug]) return;  // nach einem Fehler erst beim erneuten Öffnen
  state.allLoading.add(slug);
  try {
    const res = await call("GET", `/api/tags/${encodeURIComponent(slug)}/cards`);
    if (state.allData !== all) return;  // Deck inzwischen gewechselt
    const inDeck = new Set(all.deck.cards.map((c) => c.name));
    const items = res.cards.map((c) => {
      const id = all.cards.length, mine = inDeck.has(c.name);
      all.cards.push({ ...c, id, origId: c.id, src: slug });
      return { id, direct: c.direct, inDeck: mine, mark: mine ? "im Deck" : c.owned ? `Sammlung ×${c.owned}` : "" };
    });
    for (const t of all.tags) if (t.slug === slug) t.cards = items;
    state.allRes[slug] = res;
  } catch (e) {
    state.allErr[slug] = e.message;
  }
  state.allLoading.delete(slug);
  if (state.source === "alltag" && state.allData === all) { renderTags(); renderPanels(); }
}

function toggleTag(k) {
  const i = state.open.indexOf(k);
  if (i >= 0) state.open.splice(i, 1);
  else { state.open.push(k); delete state.allErr[k.slice(k.indexOf(":") + 1)]; }
  writeHash(); renderTags(); renderPanels();
}

function sorted(items) {
  const cards = data().cards;
  const rank = (c) => cards[c.id].edhrec_rank;
  const dir = state.sortRev ? -1 : 1;
  const name = (a, b) => cards[a.id].name.localeCompare(cards[b.id].name);
  const price = (c) => cards[c.id].price;
  const by = state.sort === "price"  // teuerste zuerst, ohne Preis immer ans Ende
    ? (a, b) => (price(a) == null) - (price(b) == null) || -dir * (price(a) - price(b)) || name(a, b)
    : state.sort === "edhrec"  // ohne Rang immer ans Ende
    ? (a, b) => (rank(a) == null) - (rank(b) == null) || dir * (rank(a) - rank(b)) || name(a, b)
    : state.sort === "cmc"
    ? (a, b) => dir * (cards[a.id].cmc - cards[b.id].cmc) || name(a, b)
    : (a, b) => dir * name(a, b);
  return [...items].sort(by);
}

function renderPanels() {
  const panels = $("#panels");
  $("#empty").hidden = state.open.length > 0;
  const tags = state.open.map(tagByKey);
  if (state.source === "alltag") for (const t of tags) loadAllTag(t.slug);
  const fits = (c) => state.source !== "alltag" || !state.allRestricted
    || [...(state.allData.cards[c.id].color_identity || "")].every((ch) => state.deck.data.colors.includes(ch));
  panels.replaceChildren(...tags.map((t) => {
    const el = panel(t.label, t.cards.filter(fits), t, false, null, "images");
    if (state.source === "alltag" && !state.allRes[t.slug]) {
      el.append(h("p", { class: state.allErr[t.slug] ? "err" : "muted" },
        state.allErr[t.slug] || "Alle Karten dieses Tags werden geladen … (beim ersten Mal kann das bei großen Tags dauern)"));
    }
    return el;
  }));
}

function panel(title, items, tag, keepOrder = false, onClose = null, view = state.view) {
  const copies = items.reduce((n, c) => n + data().cards[c.id].copies, 0);
  const inDeck = tag && state.source === "collection" ? state.deck.data.tags.find((t) => key(t) === key(tag)) : null;
  const el = h("details", { class: "panel", open: true },
    h("summary", {},
      tag ? h("a", { href: tag.search_uri, target: "_blank", rel: "noopener", onclick: (e) => e.stopPropagation(), title: "Bei Scryfall suchen" }, title) : title,
      h("span", { class: "sub" }, `${copies} Karten` + (inDeck !== null ? ` · im Deck: ${inDeck ? inDeck.count : 0}` : "")),
      tag && h("button", { class: "all", type: "button", title: "Alle Karten mit diesem Tag, auch außerhalb des Decks: filtern, sortieren, auswerten",
        onclick: (e) => { e.preventDefault(); e.stopPropagation(); openTag(tag.slug, tag.label); } }, "Alle Karten"),
      h("button", { class: "exp", type: "button", title: "Karten als Textliste für den Moxfield-Import",
        onclick: (e) => { e.preventDefault(); e.stopPropagation(); exportCards(title, items); } }, "Exportieren"),
      (tag || onClose) && h("button", { class: "x", type: "button", "aria-label": "Schließen", title: "Schließen",
        onclick: (e) => { e.preventDefault(); onClose ? onClose() : toggleTag(key(tag)); } }, "×")),
    view === "images" ? grid(items, keepOrder) : names(items, keepOrder));
  return el;
}

// ---------- Export als Textliste (Moxfield: Import / Bulk Edit) ----------
function exportCards(title, items) {
  const cards = data().cards;
  // Deck: echte Anzahl. Sammlung: je 1, denn du wählst Kandidaten zum Hinzufügen.
  // Treatments: derselbe Name kann in mehreren Drucken vorkommen, er steht nur einmal in der Liste.
  // Meine Sammlung: mehrere Drucke einer Karte stehen als eine Zeile mit der Summe
  const merged = state.source === "cards"
    ? [...items.reduce((m, c) => m.set(cards[c.id].name, { name: cards[c.id].name, copies: (m.get(cards[c.id].name)?.copies ?? 0) + cards[c.id].copies }), new Map()).values()]
    : null;
  const unique = merged ?? (state.source === "treatments" ? [...new Map(items.map((c) => [cards[c.id].name, cards[c.id]])).values()] : items.map((c) => cards[c.id]));
  const lines = unique.sort((a, b) => a.name.localeCompare(b.name))
    .map((c) => `${state.source === "collection" || state.source === "treatments" ? 1 : c.copies} ${c.name}`);
  showExport(title, lines);
}

function showExport(title, lines, note = "") {
  $("#export-title").textContent = `Export: ${title}`;
  $("#export-info").textContent = `${lines.length} Karten. In Moxfield beim Deck „Import“ bzw. „Bulk Edit“ wählen und einfügen.${note}`;
  $("#export-text").value = lines.join("\n") + "\n";
  $("#export-msg").textContent = "";
  $("#export").showModal();
  $("#export-text").select();
}

function indicator(c) { return c.direct ? null : "über Kind-Tag"; }
// Preis (günstigster Cardmarket-Trend) in den Ansichten, deren Karten aus dem Deck kommen; sonst setzt die Ansicht ihre eigene Plakette
const priceOf = (card) => (["deck", "collection", "alltag", "overview", "sideboard"].includes(state.source)
  ? (card.price != null ? eur(card.price) + (card.foil ? " F" : "") : state.sort === "price" ? "kein Preis" : null) : null);
// Plakette auf der Karte: Kennzeichnung der Ansicht, dahinter der Preis
const badge = (c, card) => [c.badge || indicator(c), priceOf(card)].filter(Boolean).join(" · ") || null;

function grid(items, keepOrder = false) {
  const cards = data().cards;
  return h("div", { class: "grid" }, (keepOrder ? items : sorted(items)).map((c) => {
    const card = cards[c.id];
    const el = h("div", { class: "card" + (card.images ? "" : " noimg") + (card.foil ? " foil" : ""), tabindex: 0, role: "button", "aria-label": card.name,
      onclick: () => showDetail(card), onkeydown: (e) => { if (e.key === "Enter") showDetail(card); } },
      card.images ? h("img", { src: card.images.normal, alt: card.name, loading: "lazy" }) : card.name,
      card.copies > 1 && h("span", { class: "copies" }, `×${card.copies}`),
      (badge(c, card)) && h("span", { class: "ind" }, badge(c, card)),
      c.mark && h("span", { class: "stat" + (c.inDeck ? " deck" : "") }, c.mark),
      moxfieldLink(card, { class: "mox", text: "M" }));
    if (card.images) hoverPreview(el, card);
    return el;
  }));
}

function names(items, keepOrder = false) {
  const cards = data().cards;
  return h("ul", { class: "names" }, (keepOrder ? items : sorted(items)).map((c) => {
    const card = cards[c.id];
    const li = h("li", { tabindex: 0, onclick: () => showDetail(card), onkeydown: (e) => { if (e.key === "Enter") showDetail(card); } },
      card.copies > 1 ? h("span", { class: "c" }, `${card.copies}× `) : null, card.name,
      indicator(c) && h("span", { class: "c" }, ` (${indicator(c)})`), c.badge && h("span", { class: "c" }, ` · ${c.badge}`), priceOf(card) && h("span", { class: "c" }, ` · ${priceOf(card)}`), c.mark && h("span", { class: "stat" }, c.mark), " ", moxfieldLink(card, { class: "mox-name", text: "↗ Moxfield" }));
    if (card.images) hoverPreview(li, card);
    return li;
  }));
}

// ---------- Vorschau und Detail ----------
function hoverPreview(el, card) {
  const box = $("#preview");
  el.addEventListener("mouseenter", () => { box.firstElementChild.src = card.images.normal; box.classList.toggle("foil", !!card.foil); box.hidden = false; });
  el.addEventListener("mousemove", (e) => {
    const w = 300, hgt = 420;
    let x = e.clientX + 20, y = e.clientY - hgt / 3;
    if (x + w > innerWidth) x = e.clientX - w - 20;
    y = Math.max(8, Math.min(y, innerHeight - hgt - 8));
    box.style.left = x + "px"; box.style.top = y + "px";
  });
  el.addEventListener("mouseleave", () => { box.hidden = true; });
}

// Karte im Dialog. `ctx`: {ds, where} für Karten aus dem Deck / der Sammlung (Tags anklickbar),
// {external: {direct, inherited}} für beliebige Karten von Scryfall (Tags verlinken dorthin).
// „Alle Karten des Tags“: Tags der Karte stammen aus der Antwort ihres Tags (Karten dort mit eigener Nummerierung)
const detailContext = (card) => (state.source === "alltag" && card.src
  ? { ds: state.allRes[card.src], where: "edhrec" }
  : { ds: data(), where: ["cards", "tag", "collection", "edhrec", "build", "treatments", "lands", "sideboard"].includes(state.source) ? state.source : "deck" });

function showDetail(card, ctx = detailContext(card)) {
  if (card.src) card = { ...card, id: card.origId };
  $("#preview").hidden = true;
  const dlg = $("#detail");
  let back = false;
  const img = dlg.querySelector(".detail-image img");
  const flip = $("#flip");
  dlg.querySelector(".detail-image").classList.toggle("foil", !!card.foil);
  const setImage = () => {
    const src = back ? card.images_back : card.images;
    img.src = src ? src.normal : ""; img.alt = card.name; img.hidden = !src;
  };
  setImage();
  // Preis wie auf der Karte unten links (nur Karten mit einer Zahl; Treatments zeigen ihre Preise im Text)
  const price = $("#detail-price");
  price.hidden = typeof card.price !== "number";
  if (!price.hidden) price.textContent = eur(card.price) + (card.foil ? " F" : "");
  flip.hidden = !card.images_back;
  flip.textContent = "Rückseite";
  flip.onclick = () => { back = !back; flip.textContent = back ? "Vorderseite" : "Rückseite"; setImage(); };
  dlg.querySelector("h2").textContent = `${card.name} ${card.mana_cost}`.trim();
  dlg.querySelector(".type").textContent = card.type_line;
  dlg.querySelector("a").href = card.scryfall_uri;
  $("#detail-mox").href = moxfieldUrl(card);

  const extra = $("#detail-extra");
  extra.replaceChildren(...(ctx.where === "treatments" ? treatmentDetail(card) : ctx.where === "lands" ? [...landDetail(card), ...ownPrintsDetail(card)] : ["cards", "tag"].includes(ctx.where) ? mcDetail(card) : ownershipDetail(card)));
  const groups = ctx.external
    ? { direct: ctx.external.direct, inherited: ctx.external.inherited }
    : ["treatments", "lands"].includes(ctx.where) ? { direct: [], inherited: [] }
    : Object.fromEntries(["direct", "inherited"].map((kind) => [kind,
        ctx.ds.tags.filter((t) => t.kind === kind && t.cards.some((c) => c.id === card.id)).map((t) => ({ slug: t.slug, label: t.label }))]));
  const chip = (kind, t) => (ctx.external || ["edhrec", "build", "cards", "tag"].includes(ctx.where)) && state.deck?.data
    ? h("button", { class: "chip", type: "button", title: "Alle Karten mit diesem Tag", "aria-pressed": state.source === "tag" && state.tagSlug === t.slug,
        onclick: () => openTag(t.slug, t.label) }, t.label)
    : ctx.external || ["edhrec", "build", "cards", "tag"].includes(ctx.where)
    ? h("a", { class: "chip", href: `https://scryfall.com/search?order=edhrec&q=otag%3A${encodeURIComponent(t.slug)}`, target: "_blank", rel: "noopener", title: "Bei Scryfall suchen" }, t.label)
    : h("button", { class: "chip", type: "button", "aria-pressed": state.open.includes(`${kind}:${t.slug}`),
        onclick: () => {
          state.source = ctx.where; state.kind = kind; state.search = ""; $("#tag-search").value = "";
          const k = `${kind}:${t.slug}`;
          if (!state.open.includes(k)) state.open.push(k);
          $("#status").style.color = ""; status(""); dlg.close(); writeHash(); render();
        } }, t.label);
  const box = $("#detail-tags");
  box.replaceChildren();
  if (["treatments", "lands"].includes(ctx.where)) { dlg.showModal(); return; }
  for (const [kind, title] of [["direct", "Tags"], ["inherited", "Oberkategorien"]]) {
    const list = groups[kind];
    const shown = list.filter((t) => !hiddenBy(t.slug)), hidden = list.filter((t) => hiddenBy(t.slug));
    box.append(h("h3", {}, title),
      shown.length ? h("div", { class: "chips" }, shown.map((t) => chip(kind, t))) : h("span", { class: "muted" }, "Keine."),
      hidden.length ? h("details", {}, h("summary", {}, `Ausgeblendet (${hidden.length})`), h("div", { class: "chips" }, hidden.map((t) => chip(kind, t)))) : null);
  }
  dlg.showModal();
}

function treatmentDetail(card) {
  const labels = new Map(state.trData.treatments.map((t) => [t.key, t.label]));
  const money = (p) => (p ? `Trend ${eur(p.trend)} · ab ${eur(p.low)}` : null);
  const lines = [`Nr. ${card.number} · ${card.rarity} · ${card.treatments.map((k) => labels.get(k) || k).join(", ")}`,
    card.price ? `Cardmarket${card.price.foil ? " (Foil)" : ""}: ${money(card.price)}` : "Kein Cardmarket-Preis bekannt.",
    card.price_foil && `Cardmarket (Foil): ${money(card.price_foil)}`,
    card.owned && (card.owned.print ? `Besitz: ${card.owned.print}× dieser Druck` : card.owned.any ? `Besitz: ${card.owned.any}× in einem anderen Druck` : "Besitz: nicht in der Sammlung")];
  return [...lines.filter(Boolean).map((l) => h("p", {}, l)),
    card.cardmarket_uri && h("p", {}, h("a", { href: card.cardmarket_uri, target: "_blank", rel: "noopener" }, "Bei Cardmarket"))];
}

// ---------- Kartensuche: erst Deck und Sammlung, sonst bei Scryfall ----------
const fold = (s) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function localMatches(q) {
  const n = fold(q), out = [];
  for (const [ds, where, label] of [[state.deck?.data, "deck", "Deck"], [state.coll, "collection", "Sammlung"]])
    for (const card of ds?.cards ?? []) if (fold(card.name).includes(n)) out.push({ card, ds, where, label });
  const rank = (m) => (fold(m.card.name).startsWith(n) ? 0 : 1);
  return out.sort((a, b) => rank(a) - rank(b) || a.card.name.localeCompare(b.card.name)).slice(0, 8);
}

function closeResults() { $("#card-results").hidden = true; }

function renderResults() {
  const q = $("#card-search").value.trim();
  const list = $("#card-results");
  if (!q) { closeResults(); return; }
  const item = (label, hint, onclick) => h("li", {}, h("button", { type: "button", onclick: () => { closeResults(); onclick(); } },
    h("span", {}, label), h("span", { class: "muted" }, hint)));
  list.replaceChildren(
    ...localMatches(q).map((m) => item(m.card.name, m.label, () => showDetail(m.card, { ds: m.ds, where: m.where }))),
    item(`Bei Scryfall suchen: „${q}“`, "beliebige Karte", () => scryfallCard(q)));
  list.hidden = false;
}

async function scryfallCard(q) {
  try {
    const res = await call("GET", `/api/card?name=${encodeURIComponent(q)}`);
    showDetail(res, { external: res });
  } catch (e) {
    const list = $("#card-results");
    list.replaceChildren(h("li", { class: "err" }, e.message)); list.hidden = false;
  }
}

// ---------- Dateien hochladen und hineinziehen ----------
async function uploadCollection(file) {
  status("Sammlung wird hochgeladen …");
  try {
    const res = await call("PUT", "/api/collection", { text: await file.text() });
    state.coll = null; state.side = null; state.edhrec = null; mc.data = null; mc.tagData = null; ld.data = null; state.allData = null; dbReset();
    status(`Sammlung aktualisiert: ${res.cards} Karten aus ${res.source}`);
    if (state.deck?.data) await refreshDeck();  // der Besitz steht an den Karten des Decks
  } catch (err) { status(err.message, true); }
}

// Beim Ziehen einer Datei erscheinen zwei Ablageflächen (`data-drop`), je eine pro Ziel.
function initDrop(targets) {
  const zone = $("#drop");
  const isFile = (e) => e.dataTransfer.types.includes("Files");
  const over = (e) => e.target.closest?.("[data-drop]");
  const mark = (el) => { for (const z of zone.children) z.classList.toggle("over", z === el); };
  const hide = () => { zone.hidden = true; mark(null); };
  window.addEventListener("dragover", (e) => {
    if (!isFile(e)) return;
    e.preventDefault(); // sonst öffnet der Browser die Datei
    if (document.querySelector("dialog[open]")) { e.dataTransfer.dropEffect = "none"; return; }
    zone.hidden = false;
    zone.querySelector('[data-drop="sideboard"]').hidden = !state.deck;  // Sideboard braucht ein aktives Deck
    mark(over(e));
    e.dataTransfer.dropEffect = over(e) ? "copy" : "none";
  });
  window.addEventListener("dragleave", (e) => { if (!e.relatedTarget) hide(); });
  window.addEventListener("drop", async (e) => {
    if (!isFile(e)) return;
    e.preventDefault();
    const target = over(e)?.dataset.drop, file = e.dataTransfer.files[0];
    hide();
    if (target && file) await targets[target](file);
  });
}

// ---------- Start ----------
async function init() {
  $("#new-deck").onclick = () => openLoad(false);
  $("#edit-deck").onclick = () => openLoad(true);
  $("#delete-deck").onclick = removeDeck;
  $("#deck-select").onchange = (e) => loadDeck(e.target.value);
  $("#analyze").onclick = save;
  const takeFile = async (f) => { if (f) { $("#deck-text").value = await f.text(); if (!$("#deck-name").value) $("#deck-name").value = f.name.replace(/\.[^.]+$/, ""); } };
  $("#deck-file").onchange = async (e) => { await takeFile(e.target.files[0]); e.target.value = ""; };
  initDrop({
    deck: async (f) => { if ($("#load").hidden) openLoad(false); await takeFile(f); $("#load").scrollIntoView(); },
    collection: uploadCollection,
    sideboard: importSideboard,
  });
  for (const id of ["#side-file", "#side-file-empty"]) $(id).onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (file) await importSideboard(file);
  };
  $("#side-clear").onclick = clearSideboard;
  for (const b of document.querySelectorAll(".tabs button")) b.onclick = () => { state.kind = b.dataset.kind; render(); };
  const size = $("#size");
  size.value = localStorage.getItem("mtg-utils.size") || size.value;
  const applySize = () => document.documentElement.style.setProperty("--card-w", size.value + "px");
  size.oninput = () => { applySize(); try { localStorage.setItem("mtg-utils.size", size.value); } catch {} };
  applySize();
  const search = $("#card-search");
  search.oninput = renderResults;
  search.onfocus = renderResults;
  search.onkeydown = (e) => {
    if (e.key === "Escape") closeResults();
    if (e.key === "ArrowDown") { e.preventDefault(); $("#card-results button")?.focus(); }
    if (e.key === "Enter") { const first = $("#card-results button"); if (first) first.click(); }
  };
  $("#card-results").onkeydown = (e) => {
    const buttons = [...document.querySelectorAll("#card-results button")], i = buttons.indexOf(document.activeElement);
    if (e.key === "ArrowDown" && buttons[i + 1]) { e.preventDefault(); buttons[i + 1].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); (buttons[i - 1] || search).focus(); }
    if (e.key === "Escape") { closeResults(); search.focus(); }
  };
  document.addEventListener("click", (e) => { if (!e.target.closest("#card-search-box")) closeResults(); });
  $("#ed-load").onclick = async () => {
    const name = $("#ed-commander").value.trim();
    try { await setCommander(name); } catch (e) { edNote(e.message, "err"); }
  };
  $("#ed-commander").onkeydown = (e) => { if (e.key === "Enter") $("#ed-load").click(); };
  $("#ed-refresh").onclick = () => { state.edhrec = null; loadEdhrec(true); };
  $("#ed-sort").onchange = (e) => { state.edSort = e.target.value; state.edRev = false; render(); };
  $("#ed-dir").onclick = () => { state.edRev = !state.edRev; render(); };
  $("#ed-group").onchange = (e) => {
    state.edGroup = e.target.checked;
    try { localStorage.setItem("mtg-utils.edGroup", state.edGroup ? "1" : "0"); } catch {}
    render();
  };
  $("#ed-precon").onchange = (e) => {
    state.edHidePrecon = e.target.checked;
    try { localStorage.setItem("mtg-utils.edHidePrecon", state.edHidePrecon ? "1" : "0"); } catch {}
    render();
  };
  $("#ed-filter").onchange = (e) => { state.edFilter = e.target.value; render(); };
  for (const b of document.querySelectorAll("#ed-view button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
  const trGo = () => {
    state.trSet = resolveSet($("#tr-set").value); state.trQuery = $("#tr-query").value.trim(); state.trSel = []; state.trData = null; state.trError = "";
    try { localStorage.setItem("mtg-utils.trSet", state.trSet); } catch {}
    writeHash(); render();
  };
  $("#tr-load").onclick = trGo;
  $("#tr-franchise").onchange = (e) => {
    const f = state.trFranchises.franchises.find((x) => x.key === e.target.value);
    $("#tr-set").value = f ? state.trFranchises.set : $("#tr-set").value;
    $("#tr-query").value = f ? f.query : "";
    trGo();
  };
  $("#tr-set").onkeydown = $("#tr-query").onkeydown = (e) => { if (e.key === "Enter") trGo(); };
  $("#tr-refresh").onclick = () => { state.trData = null; loadTreatments(true); };
  $("#tr-owned").onchange = (e) => {
    state.trOwned = e.target.checked;
    try { localStorage.setItem("mtg-utils.trOwned", state.trOwned ? "1" : "0"); } catch {}
    if (!state.trOwned) state.trFilter = "all";
    state.trError = ""; render();
  };
  $("#tr-filter").onchange = (e) => { state.trFilter = e.target.value; render(); };
  $("#tr-rarity").onchange = (e) => { state.trRarity = e.target.value; render(); };
  $("#tr-finish").onchange = (e) => { state.trFinish = e.target.value; render(); };
  $("#tr-sort").onchange = (e) => { state.trSort = e.target.value; state.trRev = false; render(); };
  $("#tr-dir").onclick = () => { state.trRev = !state.trRev; render(); };
  for (const b of document.querySelectorAll("#tr-view button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
  initMine();
  initLands();
  initDeckbuild();
  $("#ov-query").oninput = () => { if (!$("#ov-query").value.trim()) { state.ovFound = null; state.ovError = ""; } renderSearchResults(); };
  $("#ov-query").onkeydown = (e) => { if (e.key === "Enter") runSearch(); };
  $("#ov-search").onclick = runSearch;
  $("#edit-categories").onclick = openCategories;
  $("#categories-close").onclick = () => $("#categories").close();
  $("#cat-add").onclick = () => $("#cat-table tbody").append(catEditRow());
  $("#cat-save").onclick = saveCategories;
  $("#cat-reset").onclick = () => putCategories(null);
  for (const b of document.querySelectorAll("#source-seg button")) b.onclick = () => {
    state.source = b.dataset.source === "deck" ? state.scope : b.dataset.source === "cards" ? state.browse : b.dataset.source; state.search = ""; $("#tag-search").value = "";
    $("#status").style.color = ""; status(""); writeHash(); render();
  };
  $("#collection-file").onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (file) await uploadCollection(file);
  };
  for (const b of document.querySelectorAll("#scope-bar .seg button")) b.onclick = () => {
    state.source = b.dataset.scope; state.search = ""; $("#tag-search").value = "";
    $("#status").style.color = ""; status(""); writeHash(); render();
  };
  $("#colors-only").onchange = (e) => {
    if (state.source === "alltag") { state.allRestricted = e.target.checked; renderPanels(); return; }
    state.collRestricted = e.target.checked; state.coll = null; render();
  };
  $("#export-close").onclick = () => $("#export").close();
  $("#export-copy").onclick = async () => {
    const box = $("#export-text");
    box.select();
    try { await navigator.clipboard.writeText(box.value); $("#export-msg").textContent = "Kopiert."; }
    catch { $("#export-msg").textContent = document.execCommand("copy") ? "Kopiert." : "Bitte mit Strg+C kopieren."; }
  };
  $("#export-download").onclick = () => {
    const name = ($("#export-title").textContent.replace(/^Export: /, "") || "export").replace(/[^\w\-]+/g, "_");
    const a = h("a", { href: URL.createObjectURL(new Blob([$("#export-text").value], { type: "text/plain" })), download: name + ".txt" });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  $("#sort").onchange = (e) => { state.sort = e.target.value; state.sortRev = false; render(); };
  $("#sort-dir").onclick = () => { state.sortRev = !state.sortRev; render(); };
  $("#close-all").onclick = () => { state.open = []; writeHash(); render(); };
  $("#tag-search").oninput = (e) => { state.search = e.target.value; renderTags(); };
  $("#detail-close").onclick = () => $("#detail").close();
  $("#detail").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });
  $("#edit-blacklist").onclick = () => openBlacklist();
  $("#blacklist-close").onclick = () => $("#blacklist").close();
  $("#blacklist-save").onclick = async () => {
    const g = lines("#blacklist-text"), d = lines("#blacklist-deck-text");
    $("#blacklist").close();
    await saveGlobal(g);
    if (state.deck) await saveDeckList(d);
  };
  $("#blacklist-reset").onclick = async () => {
    try {
      const res = await call("PUT", "/api/blacklist", { patterns: null });
      state.globalList = res.patterns;
      $("#blacklist-text").value = res.patterns.join("\n");
      $("#blacklist-info").textContent = "Standard wiederhergestellt.";
      renderTags();
    } catch (e) { $("#blacklist-info").textContent = e.message; }
  };

  const wanted = readHash();
  try { state.trHidden = (await call("GET", "/api/treatments/blacklist")).keys; } catch { /* optional */ }
  try {
    const [bl, list] = await Promise.all([call("GET", "/api/blacklist"), call("GET", "/api/decks")]);
    state.globalList = bl.patterns; state.decks = list.decks;
  } catch (e) { status(e.message, true); }
  const id = state.decks.some((d) => d.id === wanted) ? wanted : state.decks[0]?.id;
  if (id) { const open = state.open; await loadDeck(id); state.open = open; render(); writeHash(); }
  else { fillSelect(); openLoad(false); }
  window.addEventListener("hashchange", () => {
    const next = readHash();
    if (next && state.deck && next !== state.deck.id && state.decks.some((d) => d.id === next)) loadDeck(next);
    else render();
  });
}
init();
