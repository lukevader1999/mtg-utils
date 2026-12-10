"use strict";
const $ = (s) => document.querySelector(s);

const state = {
  decks: [],            // [{id, name, updated}]
  deck: null,           // {id, name, text, blacklist, data, error?}
  globalList: [],       // Blacklist für alle Decks (liegt auf dem Server)
  editing: false,       // Ladefeld bearbeitet das aktuelle Deck (sonst: neues)
  kind: "direct", search: "",
  open: [],             // Schlüssel "direct:removal"
  view: "images", mode: "separate", sort: "name",
  source: "deck",       // "deck" oder "collection" (Sammlung ohne die Karten des Decks)
  coll: null,           // Antwort für "collection", wird beim ersten Öffnen geladen
  collRestricted: true, // nur Karten in der Farbidentität des Decks
};
// Suche in der eigenen Moxfield-Collection (zeigt auch, in welchem Binder die Karte liegt)
const moxfieldUrl = (card) => "https://moxfield.com/collection?q=" + encodeURIComponent(card.name.split(" // ")[0]);
const moxfieldLink = (card, { text = "Moxfield", ...props } = {}) => h("a", { href: moxfieldUrl(card), target: "_blank", rel: "noopener",
  title: "In meiner Moxfield-Collection suchen", onclick: (e) => e.stopPropagation(), ...props }, text);
const data = () => (state.source === "collection" ? state.coll : state.deck?.data);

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
    state.open = []; state.search = ""; $("#tag-search").value = ""; state.coll = null;
    status("");
    if (state.deck.error) { status(state.deck.error, true); openLoad(true); }
    else $("#load").hidden = true;
  } catch (e) {
    state.deck = null; status(e.message, true);
  }
  fillSelect(); writeHash(); render();
}

function openLoad(edit) {
  state.editing = edit && !!state.deck;
  $("#deck-name").value = state.editing ? state.deck.name : "";
  $("#deck-text").value = state.editing ? state.deck.text : "";
  $("#error").textContent = "";
  $("#load").hidden = false;
  $("#deck-name").focus();
}

async function save() {
  const text = $("#deck-text").value;
  const name = $("#deck-name").value;
  $("#error").textContent = "";
  if (!text.trim()) { $("#error").textContent = "Bitte ein Deck einfügen."; return; }
  $("#analyze").disabled = true; $("#analyze").textContent = "Lädt …";
  try {
    if (state.editing) {
      const res = await call("PUT", `/api/decks/${state.deck.id}`, { name, text });
      state.deck = { ...state.deck, ...res, error: undefined };
      state.coll = null;
    } else {
      state.deck = await call("POST", "/api/decks", { name, text });
      state.open = []; state.coll = null;
    }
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
  if (state.mode !== "separate") p.set("mode", state.mode);
  if (state.source !== "deck") p.set("source", state.source);
  history.replaceState(null, "", "#" + p);
}
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  state.open = (p.get("open") || "").split(",").filter(Boolean);
  state.view = p.get("view") === "names" ? "names" : "images";
  state.mode = ["and", "or"].includes(p.get("mode")) ? p.get("mode") : "separate";
  state.source = p.get("source") === "collection" ? "collection" : "deck";
  return p.get("deck");
}

// ---------- Darstellung ----------
async function fetchCollection() {
  if (state.collLoading) return;
  state.collLoading = true;
  const id = state.deck.id;
  status("Sammlung wird geladen (beim ersten Mal kann das etwas dauern) …");
  try {
    const res = await call("GET", `/api/decks/${id}/collection${state.collRestricted ? "" : "?all=1"}`);
    if (state.deck?.id === id) state.coll = res;
    status("");
  } catch (e) {
    state.source = "deck"; status(e.message, true); writeHash();
  }
  state.collLoading = false;
  render();
}

function render() {
  $("#app").hidden = !state.deck?.data;
  if (!state.deck?.data) return;
  if (state.source === "collection" && !state.coll) { fetchCollection(); return; }
  const d = data();
  state.open = state.open.filter(tagByKey);
  for (const b of document.querySelectorAll("#source-seg button")) b.setAttribute("aria-pressed", b.dataset.source === state.source);
  $("#colors-label").hidden = state.source !== "collection";
  $("#colors-only").checked = state.collRestricted;
  if (!$("#status").style.color) {
    const unknown = d.unknown.length ? ` · nicht gefunden: ${d.unknown.join(", ")}` : "";
    status(state.source === "collection"
      ? `${d.total} Karten aus ${state.coll.source}, nicht im Deck${state.collRestricted ? ` (Farbidentität ${d.colors || "farblos"})` : ""}${unknown}`
      : `${d.total} Karten, ${d.tagged} mit Tags${unknown}`);
  }
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", b.dataset.kind === state.kind);
  for (const b of document.querySelectorAll("#view-seg button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  for (const b of document.querySelectorAll("#mode-seg button")) b.setAttribute("aria-pressed", b.dataset.mode === state.mode);
  $("#sort").value = state.sort;
  renderTags();
  renderPanels();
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
      h("span", { class: "hide" }, by
        ? h("button", { type: "button", title: "Wieder einblenden", onclick: stop(() => unhide(t)) }, "＋ einblenden")
        : [h("button", { type: "button", title: "Nur in diesem Deck ausblenden", onclick: stop(() => hide(t, "deck")) }, "⊘ Deck"),
           h("button", { type: "button", title: "In allen Decks ausblenden", onclick: stop(() => hide(t, "global")) }, "⊘ immer")]),
      h("span", { class: "bar" }, h("i", { style: `width:${Math.min(100, t.share * 100)}%` })));
  }));
  if (!list.length) $("#tag-list").replaceChildren(h("li", { class: "muted" }, "Keine Tags."));
}

function toggleTag(k) {
  const i = state.open.indexOf(k);
  if (i >= 0) state.open.splice(i, 1); else state.open.push(k);
  writeHash(); renderTags(); renderPanels();
}

function sorted(items) {
  const cards = data().cards;
  const rank = (c) => cards[c.id].edhrec_rank ?? Infinity;  // ohne Rang ans Ende
  const by = state.sort === "edhrec"
    ? (a, b) => (rank(a) === rank(b) ? 0 : rank(a) < rank(b) ? -1 : 1) || cards[a.id].name.localeCompare(cards[b.id].name)
    : state.sort === "cmc"
    ? (a, b) => cards[a.id].cmc - cards[b.id].cmc || cards[a.id].name.localeCompare(cards[b.id].name)
    : (a, b) => cards[a.id].name.localeCompare(cards[b.id].name);
  return [...items].sort(by);
}

function renderPanels() {
  const panels = $("#panels");
  $("#empty").hidden = state.open.length > 0;
  const tags = state.open.map(tagByKey);
  if (state.mode !== "separate" && tags.length > 1) {
    const sets = tags.map((t) => new Map(t.cards.map((c) => [c.id, c])));
    const ids = state.mode === "and"
      ? [...sets[0].keys()].filter((id) => sets.every((s) => s.has(id)))
      : [...new Set(sets.flatMap((s) => [...s.keys()]))];
    const items = ids.map((id) => ({ id, direct: sets.some((s) => s.get(id)?.direct) }));
    const label = tags.map((t) => t.label).join(state.mode === "and" ? " ∩ " : " ∪ ");
    panels.replaceChildren(panel(label, items, null));
  } else {
    panels.replaceChildren(...tags.map((t) => panel(t.label, t.cards, t)));
  }
}

function panel(title, items, tag) {
  const copies = items.reduce((n, c) => n + data().cards[c.id].copies, 0);
  const inDeck = tag && state.source === "collection" ? state.deck.data.tags.find((t) => key(t) === key(tag)) : null;
  const el = h("details", { class: "panel", open: true },
    h("summary", {},
      tag ? h("a", { href: tag.search_uri, target: "_blank", rel: "noopener", onclick: (e) => e.stopPropagation(), title: "Bei Scryfall suchen" }, title) : title,
      h("span", { class: "sub" }, `${copies} Karten` + (inDeck !== null ? ` · im Deck: ${inDeck ? inDeck.count : 0}` : "")),
      h("button", { class: "exp", type: "button", title: "Karten als Textliste für den Moxfield-Import",
        onclick: (e) => { e.preventDefault(); e.stopPropagation(); exportCards(title, items); } }, "Exportieren"),
      tag && h("button", { class: "x", type: "button", "aria-label": "Schließen", onclick: (e) => { e.preventDefault(); toggleTag(key(tag)); } }, "×")),
    state.view === "images" ? grid(items) : names(items));
  return el;
}

// ---------- Export als Textliste (Moxfield: Import / Bulk Edit) ----------
function exportCards(title, items) {
  const cards = data().cards;
  // Deck: echte Anzahl. Sammlung: je 1, denn du wählst Kandidaten zum Hinzufügen.
  const lines = items.map((c) => cards[c.id]).sort((a, b) => a.name.localeCompare(b.name))
    .map((c) => `${state.source === "collection" ? 1 : c.copies} ${c.name}`);
  $("#export-title").textContent = `Export: ${title}`;
  $("#export-info").textContent = `${lines.length} Karten. In Moxfield beim Deck „Import“ bzw. „Bulk Edit“ wählen und einfügen.`;
  $("#export-text").value = lines.join("\n") + "\n";
  $("#export-msg").textContent = "";
  $("#export").showModal();
  $("#export-text").select();
}

const allItems = () => data().cards.map((c) => ({ id: c.id, direct: true }));

function indicator(c) { return c.direct ? null : "über Kind-Tag"; }

function grid(items) {
  const cards = data().cards;
  return h("div", { class: "grid" }, sorted(items).map((c) => {
    const card = cards[c.id];
    const el = h("div", { class: "card" + (card.images ? "" : " noimg"), tabindex: 0, role: "button", "aria-label": card.name,
      onclick: () => showDetail(card), onkeydown: (e) => { if (e.key === "Enter") showDetail(card); } },
      card.images ? h("img", { src: card.images.normal, alt: card.name, loading: "lazy" }) : card.name,
      card.copies > 1 && h("span", { class: "copies" }, `×${card.copies}`),
      indicator(c) && h("span", { class: "ind" }, indicator(c)),
      moxfieldLink(card, { class: "mox", text: "M" }));
    if (card.images) hoverPreview(el, card);
    return el;
  }));
}

function names(items) {
  const cards = data().cards;
  return h("ul", { class: "names" }, sorted(items).map((c) => {
    const card = cards[c.id];
    const li = h("li", { tabindex: 0, onclick: () => showDetail(card), onkeydown: (e) => { if (e.key === "Enter") showDetail(card); } },
      card.copies > 1 ? h("span", { class: "c" }, `${card.copies}× `) : null, card.name,
      indicator(c) && h("span", { class: "c" }, ` (${indicator(c)})`), " ", moxfieldLink(card, { class: "mox-name", text: "↗ Moxfield" }));
    if (card.images) hoverPreview(li, card);
    return li;
  }));
}

// ---------- Vorschau und Detail ----------
function hoverPreview(el, card) {
  const box = $("#preview");
  el.addEventListener("mouseenter", () => { box.firstElementChild.src = card.images.normal; box.hidden = false; });
  el.addEventListener("mousemove", (e) => {
    const w = 300, hgt = 420;
    let x = e.clientX + 20, y = e.clientY - hgt / 3;
    if (x + w > innerWidth) x = e.clientX - w - 20;
    y = Math.max(8, Math.min(y, innerHeight - hgt - 8));
    box.style.left = x + "px"; box.style.top = y + "px";
  });
  el.addEventListener("mouseleave", () => { box.hidden = true; });
}

function showDetail(card) {
  $("#preview").hidden = true;
  const dlg = $("#detail");
  let back = false;
  const img = dlg.querySelector(".detail-image img");
  const flip = $("#flip");
  const setImage = () => {
    const src = back ? card.images_back : card.images;
    img.src = src ? src.normal : ""; img.alt = card.name; img.hidden = !src;
  };
  setImage();
  flip.hidden = !card.images_back;
  flip.textContent = "Rückseite";
  flip.onclick = () => { back = !back; flip.textContent = back ? "Vorderseite" : "Rückseite"; setImage(); };
  dlg.querySelector("h2").textContent = `${card.name} ${card.mana_cost}`.trim();
  dlg.querySelector(".type").textContent = card.type_line;
  dlg.querySelector("a").href = card.scryfall_uri;
  const mox = dlg.querySelector("#detail-mox");
  mox.href = moxfieldUrl(card);
  const mine = data().tags.filter((t) => t.cards.some((c) => c.id === card.id) && t.kind === "direct");
  const chips = dlg.querySelector(".chips");
  chips.replaceChildren(...(mine.length ? mine : []).map((t) => {
    const k = key(t);
    return h("button", { class: "chip", type: "button", "aria-pressed": state.open.includes(k),
      onclick: () => { if (!state.open.includes(k)) toggleTag(k); state.kind = t.kind; dlg.close(); render(); } }, t.label);
  }));
  if (!mine.length) chips.textContent = "Keine Tags.";
  dlg.showModal();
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
  document.body.addEventListener("dragover", (e) => e.preventDefault());
  document.body.addEventListener("drop", async (e) => {
    e.preventDefault();
    if (e.dataTransfer.files[0]) { if ($("#load").hidden) openLoad(false); await takeFile(e.dataTransfer.files[0]); }
  });
  for (const b of document.querySelectorAll(".tabs button")) b.onclick = () => { state.kind = b.dataset.kind; render(); };
  for (const b of document.querySelectorAll("#view-seg button")) b.onclick = () => { state.view = b.dataset.view; writeHash(); render(); };
  for (const b of document.querySelectorAll("#mode-seg button")) b.onclick = () => { state.mode = b.dataset.mode; writeHash(); render(); };
  const size = $("#size");
  size.value = localStorage.getItem("mtg-utils.size") || size.value;
  const applySize = () => document.documentElement.style.setProperty("--card-w", size.value + "px");
  size.oninput = () => { applySize(); try { localStorage.setItem("mtg-utils.size", size.value); } catch {} };
  applySize();
  for (const b of document.querySelectorAll("#source-seg button")) b.onclick = () => {
    state.source = b.dataset.source; state.search = ""; $("#tag-search").value = "";
    $("#status").style.color = ""; status(""); writeHash(); render();
  };
  $("#colors-only").onchange = (e) => { state.collRestricted = e.target.checked; state.coll = null; render(); };
  $("#export-all").onclick = () => exportCards(state.source === "collection" ? "Sammlung ohne Deck" : state.deck.name, allItems());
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
  $("#sort").onchange = (e) => { state.sort = e.target.value; render(); };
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
