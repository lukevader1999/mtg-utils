"use strict";
// KI-Chat (Codex): rechts angedockt, in jedem Reiter. Verlauf je Deck im Browser, Kontext holt der Server.
const chat = { model: localStorage.getItem("mtg-utils.chatModel") || "", effort: localStorage.getItem("mtg-utils.chatEffort") || "", open: localStorage.getItem("mtg-utils.chat") === "1", info: null, busy: false, poll: null, collection: localStorage.getItem("mtg-utils.chatCollection") === "1", sideboard: localStorage.getItem("mtg-utils.chatSideboard") !== "0" };
const chatSide = () => chat.sideboard && (state.deck?.sideboard ?? 0) > 0;  // Sideboard nur mit, wenn das Deck eins hat
const chatKey = () => "mtg-utils.chat." + state.deck.id;
const chatHistory = () => { try { return JSON.parse(localStorage.getItem(chatKey())) || []; } catch { return []; } };
const chatSave = (list) => localStorage.setItem(chatKey(), JSON.stringify(list.slice(-40)));

function chatView() {
  return { tab: state.source, open: state.open, tag: state.source === "tag" ? state.tagSlug : "", query: state.source === "overview" ? state.ovQuery : "" };
}

// Kartennamen der KI ([[Name]]): anklickbar, mit Vorschau; öffnen die Karte dort, wo sie liegt (Deck, Sideboard, Sammlung), sonst bei Scryfall
const foldName = (s) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
function chatFind(name) {
  const n = foldName(name);
  for (const [ds, where, label] of [[state.deck?.data, "deck", "Deck"], [state.side?.data, "sideboard", "Sideboard"], [state.coll, "collection", "Sammlung"]])
    for (const card of ds?.cards ?? []) if ([card.name, ...card.name.split(" // ")].some((f) => foldName(f) === n)) return { card, ds, where, label };
  return null;
}
async function chatOpenCard(name) {
  $("#preview").hidden = true;
  if (!chatFind(name) && state.deck?.sideboard > 0 && !state.side) await chatLoadSide();
  const found = chatFind(name);
  if (found) { showDetail(found.card, { ds: found.ds, where: found.where }); return; }
  try {
    const res = await call("GET", `/api/card?name=${encodeURIComponent(name)}`);
    showDetail(res, { external: res });
  } catch (e) { status(e.message, true); }
}
function chatCardChip(name) {
  const found = chatFind(name);
  const chip = h("button", { type: "button", class: "cardref" + (found ? " " + found.where : ""),
    title: found ? `${found.label}: Karte öffnen` : "Bei Scryfall nachschlagen", onclick: () => chatOpenCard(name) }, name);
  if (found?.card.images) hoverPreview(chip, found.card);
  return chip;
}
async function chatLoadSide() {  // Sideboard still nachladen, damit seine Karten erkannt werden
  const id = state.deck?.id;
  if (!id || state.side || !(state.deck.sideboard > 0)) return;
  try { const res = await call("GET", `/api/decks/${id}/sideboard`); if (state.deck?.id === id && !state.side) state.side = res; } catch { /* optional */ }
}

// Markdown der KI als DOM (nie innerHTML): Überschriften, Listen, Tabellen, Code, **fett**, *kursiv*, `code`, Links
function mdInline(text) {
  const out = [], re = /(\[\[[^\]\n]+\]\]|`[^`]+`|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("[[")) out.push(chatCardChip(t.slice(2, -2).trim()));
    else if (t[0] === "`") out.push(h("code", {}, t.slice(1, -1)));
    else if (t.startsWith("**")) out.push(h("strong", {}, mdInline(t.slice(2, -2))));
    else if (t[0] === "*") out.push(h("em", {}, mdInline(t.slice(1, -1))));
    else { const [, label, url] = /^\[([^\]]+)\]\((.+)\)$/.exec(t); out.push(h("a", { href: url, target: "_blank", rel: "noopener" }, label)); }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
const mdCells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
function markdown(text) {
  const root = h("div", { class: "md" }), lines = text.replace(/\r/g, "").split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^```/.test(line)) {
      const code = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]);
      i++; root.append(h("pre", {}, h("code", {}, code.join("\n")))); continue;
    }
    const head = /^(#{1,4})\s+(.*)$/.exec(line);
    if (head) { root.append(h("h" + Math.min(6, head[1].length + 2), {}, mdInline(head[2]))); i++; continue; }
    if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] || "")) {
      const header = mdCells(line); i += 2; const rows = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(mdCells(lines[i++]));
      root.append(h("div", { class: "md-table" }, h("table", {}, h("thead", {}, h("tr", {}, header.map((c) => h("th", {}, mdInline(c))))),
        h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => h("td", {}, mdInline(c)))))))));
      continue;
    }
    const item = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(line);
    if (item) {
      const ordered = /\d/.test(item[2]), list = h(ordered ? "ol" : "ul");
      while (i < lines.length) {
        const it = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(lines[i]);
        if (!it) break;
        list.append(h("li", { style: it[1].length >= 2 ? "margin-left:1rem" : false }, mdInline(it[3]))); i++;
      }
      root.append(list); continue;
    }
    if (!line.trim()) { i++; continue; }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,4}\s|\s*([-*+]|\d+[.)])\s)/.test(lines[i])) para.push(lines[i++]);
    root.append(h("p", {}, para.flatMap((l, k) => (k ? [h("br"), ...mdInline(l)] : mdInline(l)))));
  }
  return root;
}

function chatMessages() {
  if (state.deck?.sideboard > 0 && !state.side) chatLoadSide().then(() => { if (state.side) chatMessages(); });
  const box = $("#chat-log");
  if (!state.deck) { box.replaceChildren(h("p", { class: "muted" }, "Wähle ein Deck, dann kann die KI es mit dir besprechen.")); return; }
  const list = chatHistory();
  box.replaceChildren(...(list.length ? list.map((m) => h("div", { class: "msg " + m.role }, m.role === "assistant" ? markdown(m.text) : m.text))
    : [h("p", { class: "muted" }, "Frag zum Deck, z. B. „Wo ist die Manabasis zu schwach?“ oder „Was würdest du für Removal streichen?“. Die KI bekommt Decklist, Regeltexte, Tags, Kategorien, Kurve, Preise und deinen aktuellen Reiter automatisch.")]),
    ...(chat.busy ? [h("div", { class: "msg assistant muted" }, "Codex denkt nach …")] : []));
  box.scrollTop = box.scrollHeight;
}

// Modell, Denkaufwand und Füllstand des Kontextfensters
const chatModels = () => chat.info?.models ?? [];
const chatEntry = () => chatModels().find((m) => m.slug === chat.model);
function chatSideBox() {
  $("#chat-sideboard-label").hidden = !(state.deck?.sideboard > 0);
  $("#chat-sideboard").checked = chat.sideboard;
}
function chatBar() {
  chatSideBox();
  const models = chatModels();
  if (chat.model && !chatEntry()) chat.model = "";  // gespeichertes Modell gibt es nicht mehr
  const entry = chatEntry();
  if (chat.effort && !(entry?.efforts ?? []).includes(chat.effort)) chat.effort = "";
  $("#chat-model").replaceChildren(h("option", { value: "" }, "Standard"), ...models.map((m) => h("option", { value: m.slug }, m.label)));
  $("#chat-model").value = chat.model; $("#chat-model").hidden = !models.length;
  $("#chat-effort").replaceChildren(h("option", { value: "" }, "Aufwand: Standard"), ...(entry?.efforts ?? []).map((e) => h("option", { value: e }, "Aufwand: " + e)));
  $("#chat-effort").value = chat.effort; $("#chat-effort").hidden = !entry;
}
const tokens = (n) => (n >= 10000 ? Math.round(n / 1000) + "k" : n >= 1000 ? (n / 1000).toFixed(1).replace(".", ",") + "k" : String(n));
let meterKey = "", meterTimer = null, meterSeq = 0;
function chatMeter() {
  clearTimeout(meterTimer);
  meterTimer = setTimeout(async () => {
    if (!chat.open || !chat.info?.logged_in || !state.deck) return;
    const seq = ++meterSeq, draft = $("#chat-input").value.trim();
    try {
      const size = await call("POST", "/api/chat/context", { deck: state.deck.id, messages: [...chatHistory(), { role: "user", text: draft || "…" }],
        view: chatView(), collection: chat.collection, sideboard: chatSide(), model: chat.model, effort: chat.effort });
      if (seq !== meterSeq) return;
      const share = size.window ? size.tokens / size.window : 0, el = $("#chat-meter");
      el.querySelector("i").style.width = Math.min(100, share * 100) + "%";
      el.classList.toggle("warn", share > 0.6); el.classList.toggle("full", share > 0.85);
      el.querySelector("span").textContent = size.window ? `≈ ${tokens(size.tokens)} / ${tokens(size.window)} · ${Math.round(share * 100)} %` : `≈ ${tokens(size.tokens)} Tokens`;
    } catch (e) { $("#chat-meter span").textContent = ""; }
  }, 300);
}
function chatMeterWatch() {
  if (!state.deck || !chat.open) return;
  chatSideBox();
  const key = [state.deck.id, state.source, state.open.join(), state.tagSlug, state.ovQuery, chat.collection, chatSide(), chat.model, chat.effort, chat.info?.logged_in, chatHistory().length].join("|");
  if (key !== meterKey) { meterKey = key; chatMeter(); }
}

function chatRender() {
  document.body.classList.toggle("chat-open", chat.open);
  $("#chat").hidden = !chat.open;
  $("#chat-toggle").setAttribute("aria-pressed", chat.open);
  if (!chat.open) return;
  const info = chat.info, login = info?.login;
  const ready = info?.installed && info.logged_in;
  $("#chat-main").hidden = !ready;
  $("#chat-auth").hidden = !!ready;
  $("#chat-logout").hidden = !ready;
  $("#chat-collection-label").hidden = !ready;
  if (!info) { $("#chat-auth").replaceChildren(h("p", { class: "muted" }, "Prüfe Codex …")); return; }
  if (!info.installed) {
    $("#chat-auth").replaceChildren(h("p", {}, "Die Codex-CLI ist auf dem Server nicht installiert."),
      h("p", { class: "muted" }, "Lokal: ", h("code", {}, "npm install -g @openai/codex"), ". Im Docker-Image ist sie enthalten."));
  } else if (!ready) {
    const pending = login.state === "pending" && login.url;
    $("#chat-auth").replaceChildren(h("p", {}, "Für den Chat musst du dich mit deinem ChatGPT-Konto bei Codex anmelden."),
      pending ? h("div", {}, h("p", {}, "1. Öffne ", h("a", { href: login.url, target: "_blank", rel: "noopener" }, login.url)),
        h("p", {}, "2. Gib diesen Code ein:"), h("p", { class: "code" }, login.code || "…"),
        h("p", { class: "muted" }, "Warte auf die Bestätigung … (Code gilt 15 Minuten)"),
        h("button", { type: "button", onclick: chatCancel }, "Abbrechen"))
        : h("button", { type: "button", class: "primary", onclick: chatLogin }, "Mit ChatGPT anmelden"),
      login.error && h("p", { id: "chat-error", role: "alert" }, login.error));
  } else { chatBar(); chatMessages(); chatMeter(); }
}

async function chatStatus() {
  try { chat.info = await call("GET", "/api/chat"); } catch (e) { chat.info = { installed: false, logged_in: false, login: { state: "idle" } }; }
  chatRender();
  return chat.info;
}

function chatPolling(on) {
  clearInterval(chat.poll); chat.poll = null;
  if (on) chat.poll = setInterval(async () => {
    const info = await chatStatus();
    if (info.login.state !== "pending") chatPolling(false);
  }, 2500);
}

async function chatLogin() {
  try { chat.info.login = await call("POST", "/api/chat/login", {}); chatRender(); chatPolling(true); }
  catch (e) { chat.info.login = { state: "error", error: e.message }; chatRender(); }
}
async function chatCancel() {
  chatPolling(false);
  try { await call("DELETE", "/api/chat/login"); } catch { /* egal */ }
  chatStatus();
}

async function chatSend() {
  const input = $("#chat-input"), text = input.value.trim();
  if (!text || chat.busy || !state.deck) return;
  const list = chatHistory();
  list.push({ role: "user", text }); chatSave(list);
  input.value = ""; chat.busy = true; $("#chat-send").disabled = true; chatMessages();
  try {
    const res = await call("POST", "/api/chat", { deck: state.deck.id, messages: list, view: chatView(), collection: chat.collection, sideboard: chatSide(), model: chat.model, effort: chat.effort });
    list.push({ role: "assistant", text: res.answer });
  } catch (e) {
    list.push({ role: "assistant", text: "Fehler: " + e.message });
    chatStatus();  // evtl. Anmeldung abgelaufen
  }
  chatSave(list); chat.busy = false; $("#chat-send").disabled = false; chatMessages();
}

// Breite des Panels: am linken Rand ziehen (gemerkt im Browser)
function chatResize() {
  const root = document.documentElement, max = () => Math.max(320, Math.min(900, innerWidth * 0.7));
  const set = (w) => root.style.setProperty("--chat-w", Math.round(Math.min(max(), Math.max(300, w))) + "px");
  const saved = Number(localStorage.getItem("mtg-utils.chatWidth")); if (saved) set(saved);
  const grip = $("#chat-grip");
  grip.addEventListener("pointerdown", (e) => {
    e.preventDefault(); grip.setPointerCapture(e.pointerId); document.body.classList.add("chat-dragging");
    const move = (ev) => set(innerWidth - ev.clientX);
    const up = () => {
      grip.removeEventListener("pointermove", move); grip.removeEventListener("pointerup", up);
      document.body.classList.remove("chat-dragging");
      localStorage.setItem("mtg-utils.chatWidth", parseInt(getComputedStyle(root).getPropertyValue("--chat-w")) || 400);
    };
    grip.addEventListener("pointermove", move); grip.addEventListener("pointerup", up);
  });
  grip.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    set(($("#chat").offsetWidth) + (e.key === "ArrowLeft" ? 40 : -40));
    localStorage.setItem("mtg-utils.chatWidth", $("#chat").offsetWidth);
  });
}

function chatInit() {
  chatResize();
  $("#chat-toggle").onclick = () => {
    chat.open = !chat.open; localStorage.setItem("mtg-utils.chat", chat.open ? "1" : "0");
    chatRender(); if (chat.open) chatStatus();
  };
  $("#chat-close").onclick = () => $("#chat-toggle").click();
  $("#chat-send").onclick = chatSend;
  $("#chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); chatSend(); } });
  $("#chat-clear").onclick = () => { if (state.deck && confirm("Verlauf dieses Decks löschen?")) { localStorage.removeItem(chatKey()); chatMessages(); } };
  $("#chat-logout").onclick = async () => {
    if (!confirm("Bei Codex abmelden? Danach ist eine neue Anmeldung nötig.")) return;
    try { chat.info = await call("POST", "/api/chat/logout", {}); } catch (e) { status(e.message, true); }
    chatRender();
  };
  $("#chat-sideboard").onchange = (e) => { chat.sideboard = e.target.checked; localStorage.setItem("mtg-utils.chatSideboard", chat.sideboard ? "1" : "0"); };
  $("#chat-collection").checked = chat.collection;
  $("#chat-collection").onchange = (e) => { chat.collection = e.target.checked; localStorage.setItem("mtg-utils.chatCollection", chat.collection ? "1" : "0"); };
  $("#chat-model").onchange = (e) => { chat.model = e.target.value; chat.effort = ""; localStorage.setItem("mtg-utils.chatModel", chat.model); localStorage.setItem("mtg-utils.chatEffort", ""); chatBar(); };
  $("#chat-effort").onchange = (e) => { chat.effort = e.target.value; localStorage.setItem("mtg-utils.chatEffort", chat.effort); };
  $("#chat-input").addEventListener("input", chatMeter);
  setInterval(chatMeterWatch, 700);
  // Deckwechsel: anderer Verlauf
  let last = null;
  setInterval(() => { const id = state.deck?.id ?? null; if (id !== last) { last = id; if (chat.open && chat.info?.logged_in) chatMessages(); } }, 500);
  chatRender();
  if (chat.open) chatStatus();
}
chatInit();
