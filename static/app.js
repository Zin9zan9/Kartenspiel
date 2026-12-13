// Browser-Teil des Spiels: zeigt den Zustand an, den der Server schickt,
// und schickt Klicks als kleine Nachrichten zurück. Die Regeln prüft der Server.

const $ = (id) => document.getElementById(id);

const SUIT_SYMBOL = { C: "♣", S: "♠", H: "♥", D: "♦" };
const RANK_LABEL = { 1: "A", 11: "B", 12: "D", 13: "K" };

// --- Spieler-Identität (bleibt im Browser gespeichert) --------------------

function randomId() {
  // crypto.randomUUID gibt es nur bei https/localhost, daher selbst gebaut
  return Array.from({ length: 16 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
}
const playerId = localStorage.getItem("playerId") || randomId();
localStorage.setItem("playerId", playerId);

const params = new URLSearchParams(location.search);
const room = (params.get("room") || "").toUpperCase();

let socket = null;
let state = null;
let selected = [];          // ausgewählte Karten-IDs, in Klick-Reihenfolge
let sortMode = localStorage.getItem("sortMode") || "farbe";
let reconnectDelay = 500;
let drag = null;            // läuft gerade ein Ziehen einer Handkarte?

// Eigene Reihenfolge der Handkarten (nur im Browser, der Server kennt sie nicht).
// Gespeichert pro Raum und Runde, damit sie ein Neuladen übersteht.
const ORDER_KEY = "handOrder:" + room;
let handOrder = JSON.parse(localStorage.getItem(ORDER_KEY) || '{"roundId":0,"ids":[]}');

// --- Start ----------------------------------------------------------------

$("name").value = localStorage.getItem("name") || "";

// wird ganz unten in dieser Datei aufgerufen, wenn alles geladen ist
function init() {
  if (room && localStorage.getItem("name")) {
    startGame();
  } else {
    $("lobby").hidden = false;
    $("lobby-new").hidden = !!room;
    $("lobby-join").hidden = !room;
  }
}

function saveName() {
  const name = $("name").value.trim();
  if (!name) { toast("Bitte gib deinen Namen ein."); return false; }
  localStorage.setItem("name", name);
  return true;
}

$("btn-create").onclick = () => {
  if (!saveName()) return;
  const letters = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const code = Array.from({ length: 4 }, () => letters[Math.floor(Math.random() * letters.length)]).join("");
  location.search = "?room=" + code;
};
$("btn-join").onclick = () => {
  const code = $("join-code").value.trim().toUpperCase();
  if (!saveName() || !code) return;
  location.search = "?room=" + code;
};
$("btn-enter").onclick = () => { if (saveName()) startGame(); };

function startGame() {
  $("lobby").hidden = true;
  $("game").hidden = false;
  $("room-code").textContent = room;
  connect();
}

// --- Verbindung -------------------------------------------------------------

// Herzschlag: alle 10 s ein "ping". Kommt 25 s lang gar nichts zurück, gilt die
// Verbindung als tot (passiert bei mobilen Daten, ohne dass der Browser es merkt).
const PING_EVERY = 10000;
const DEAD_AFTER = 25000;
let lastMessage = Date.now();
let reconnectTimer = null;
let gaveUp = false;           // z.B. Raum voll – dann nicht endlos neu versuchen

function connect() {
  clearTimeout(reconnectTimer);
  if (socket) { socket.onclose = null; try { socket.close(); } catch { /* egal */ } }

  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/${room}`);
  socket = ws;
  lastMessage = Date.now();

  ws.onopen = () => {
    reconnectDelay = 500;
    ws.send(JSON.stringify({ type: "join", playerId, name: localStorage.getItem("name") }));
  };
  ws.onmessage = (event) => {
    lastMessage = Date.now();
    showConnection(true);
    const msg = JSON.parse(event.data);
    if (msg.type === "state") {
      state = msg.state;
      render();
    } else if (msg.type === "error") {
      toast(msg.message);
      if (msg.fatal) { gaveUp = true; ws.onclose = null; }
    }
  };
  ws.onclose = () => {
    showConnection(false);
    reconnectTimer = setTimeout(connect, reconnectDelay);
    reconnectDelay = Math.min(reconnectDelay * 2, 5000);
  };
}

function reconnectNow() {
  if (gaveUp) return;
  reconnectDelay = 500;
  showConnection(false);
  connect();
}

function connectionLooksDead() {
  return !socket || socket.readyState > 1 || Date.now() - lastMessage > DEAD_AFTER;
}

setInterval(() => {
  if (!socket || gaveUp) return;
  if (socket.readyState === 1) {
    if (Date.now() - lastMessage > DEAD_AFTER) reconnectNow();
    else socket.send(JSON.stringify({ type: "ping" }));
  }
}, PING_EVERY);

// Handy entsperrt / App wieder im Vordergrund / Netz wieder da -> sofort prüfen
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible" || !socket) return;
  if (connectionLooksDead()) reconnectNow();
  else if (socket.readyState === 1) socket.send(JSON.stringify({ type: "ping" }));
});
window.addEventListener("online", () => { if (socket) reconnectNow(); });

// Gelbe Leiste oben, solange die Verbindung weg ist (kurz verzögert, damit sie nicht flackert)
let connTimer = null;
function showConnection(ok) {
  clearTimeout(connTimer);
  if (ok) { $("conn").hidden = true; return; }
  connTimer = setTimeout(() => { $("conn").hidden = false; }, 1500);
}

function send(type, data = {}) {
  if (!socket || socket.readyState !== 1) { toast("Keine Verbindung."); return; }
  socket.send(JSON.stringify({ type, ...data }));
}

// --- Karten zeichnen -------------------------------------------------------------

function cardEl(card) {
  const el = document.createElement("div");
  el.className = "card";
  el.dataset.id = card.id;
  if (card.rank === 0) {
    el.classList.add("joker");
    el.innerHTML = `<span class="corner">JOKER</span><span class="pip">🃏</span>`;
  } else {
    const symbol = SUIT_SYMBOL[card.suit];
    const label = RANK_LABEL[card.rank] || card.rank;
    if (card.suit === "H" || card.suit === "D") el.classList.add("red");
    el.innerHTML = `<span class="corner">${label}<br>${symbol}</span><span class="pip">${symbol}</span>`;
  }
  return el;
}

function backEl() {
  const el = document.createElement("div");
  el.className = "card back";
  return el;
}

function sortHand(cards, mode) {
  const suitOrder = { C: 0, S: 1, H: 2, D: 3 };
  return [...cards].sort((a, b) => {
    if (a.rank === 0 || b.rank === 0) return (a.rank === 0) - (b.rank === 0);
    if (mode === "farbe") return suitOrder[a.suit] - suitOrder[b.suit] || a.rank - b.rank;
    return a.rank - b.rank || suitOrder[a.suit] - suitOrder[b.suit];
  });
}

function saveOrder(ids) {
  handOrder = { roundId: state.roundId, ids };
  localStorage.setItem(ORDER_KEY, JSON.stringify(handOrder));
}

// Hand in der eigenen Reihenfolge. Neue Runde: einmal sortiert. Neu gezogene Karten: ganz rechts.
function orderedHand() {
  const hand = state.hand;
  if (handOrder.roundId !== state.roundId) {
    saveOrder(sortHand(hand, sortMode).map((c) => c.id));
  }
  const byId = new Map(hand.map((c) => [c.id, c]));
  const ids = handOrder.ids.filter((id) => byId.has(id));
  for (const c of hand) if (!ids.includes(c.id)) ids.push(c.id);
  if (ids.join() !== handOrder.ids.join()) saveOrder(ids);
  return ids.map((id) => byId.get(id));
}

// --- Gleiche Regelprüfung wie auf dem Server (nur für die Anzeige) -----------

function playKind(cards) {
  if (cards.length === 0) return null;
  if (cards.length === 1) return "Einzelkarte";
  const real = cards.filter((c) => c.rank !== 0);
  if (new Set(real.map((c) => c.rank)).size <= 1 && cards.length <= 4) return "gleiche Zahl";
  if (cards.length >= 3 && real.length && new Set(real.map((c) => c.suit)).size === 1) {
    for (const step of [1, -1]) {
      const first = cards.findIndex((c) => c.rank !== 0);
      const start = cards[first].rank - first * step;
      const ok = cards.every((c, i) => {
        const need = start + i * step;
        return need >= 1 && need <= 13 && (c.rank === 0 || c.rank === need);
      });
      if (ok) return "Straße";
    }
  }
  return null;
}

// --- Anzeige -----------------------------------------------------------------

function render() {
  const s = state;
  const me = s.you;
  const opp = 1 - me;
  const myTurn = s.started && s.phase !== "over" && s.current === me;

  // Kopfzeile + Punktestand
  $("round-info").textContent = s.started ? `Runde ${s.roundNo} / ${s.roundsPlanned}` : "";
  $("scores").innerHTML = "";
  for (const p of [me, opp]) {
    const div = document.createElement("div");
    div.className = "score" + (s.started && s.phase !== "over" && s.current === p ? " turn" : "");
    const name = s.names[p] || "…";
    const offline = p === opp && s.players === 2 && !s.connected[p] ? ' <span class="offline">(offline)</span>' : "";
    div.innerHTML = `<span>${escapeHtml(name)}${p === me ? " (du)" : ""}${offline}</span><b>−${s.totals[p]}</b>`;
    $("scores").append(div);
  }

  if (!s.started) {
    $("status").textContent = "Warte auf Mitspieler … Schick den Link!";
    $("status").className = "";
    for (const id of ["opponent", "table", "me", "log"]) $(id).hidden = true;
    $("overlay").hidden = true;
    return;
  }
  for (const id of ["opponent", "table", "me", "log"]) $(id).hidden = false;

  // Gegner
  $("opp-name").textContent = `${s.names[opp]}: ${s.opponentCount} Karten`;
  $("opp-cards").replaceChildren(...Array.from({ length: s.opponentCount }, backEl));

  // Nachziehstapel
  const canDraw = myTurn && s.phase === "draw";
  $("deck-count").textContent = s.deckCount;
  $("deck").classList.toggle("clickable", canDraw);
  $("deck").onclick = canDraw ? () => send("draw_deck") : null;

  // Ablagestapel: nur die zuletzt gelegten Karten, die äußeren sind ziehbar
  $("last-play").replaceChildren(...s.lastPlay.map((card) => {
    const el = cardEl(card);
    if (canDraw && s.pickable.includes(card.id)) {
      el.classList.add("clickable");
      el.onclick = () => send("draw_discard", { cardId: card.id });
    }
    return el;
  }));
  $("discard-label").textContent = s.deadCount ? `Ablage (+${s.deadCount} tot)` : "Ablage";

  // Statuszeile
  let status;
  if (myTurn && s.phase === "draw") {
    status = s.closedBy === opp
      ? `Letzter Zug! ${s.names[opp]} hat zugemacht. Ziehe eine Karte.`
      : "Du bist dran: Ziehe eine Karte.";
  } else if (myTurn && s.phase === "play") {
    status = "Tippe Karten an, um sie abzulegen (in dieser Reihenfolge).";
  } else if (s.phase !== "over") {
    status = s.closedBy === me ? `Du hast zugemacht – ${s.names[opp]} hat den letzten Zug.` : `${s.names[opp]} ist dran …`;
  } else {
    status = "Runde vorbei.";
  }
  $("status").textContent = status;
  $("status").className = myTurn ? "mine" : "";
  $("log").innerHTML = s.log.slice(-3).map((l) => `<li>${escapeHtml(l)}</li>`).join("");

  // Eigene Hand
  const handIds = new Set(s.hand.map((c) => c.id));
  selected = selected.filter((id) => handIds.has(id));
  if (!(myTurn && s.phase === "play")) selected = [];
  renderHand();

  $("hand-points").textContent = `${s.handPoints} Punkte auf der Hand`;
  $("btn-sort").textContent = sortMode === "farbe" ? "Nach Zahl sortieren" : "Nach Farbe sortieren";
  $("btn-close").hidden = !s.canClose;
  if (!s.canClose) disarm($("btn-close"));
  if (!$("btn-close").classList.contains("armed")) $("btn-close").textContent = `Zumachen (${s.handPoints})`;

  renderResult();
}

function renderHand() {
  const s = state;
  const canPlay = s.current === s.you && s.phase === "play";
  if (!(drag && drag.moving)) {   // nicht neu zeichnen, während eine Karte gezogen wird
    $("hand").replaceChildren(...orderedHand().map((card) => {
      const el = cardEl(card);
      const pos = selected.indexOf(card.id);
      if (pos >= 0) {
        el.classList.add("selected");
        el.insertAdjacentHTML("beforeend", `<span class="order">${pos + 1}</span>`);
      }
      if (card.id === s.lastDrawn) el.classList.add("new");
      el.onpointerdown = (e) => startDrag(e, el, card.id);
      return el;
    }));
  }

  // Vorschau der Ablage-Reihenfolge
  const chosen = selected.map((id) => s.hand.find((c) => c.id === id));
  const kind = playKind(chosen);
  $("selection").style.visibility = canPlay ? "visible" : "hidden";
  $("selection-cards").replaceChildren(...chosen.map(cardEl));
  $("btn-play").disabled = !kind;
  $("btn-play").textContent = kind ? `Ablegen (${kind})` : chosen.length ? "Nicht erlaubt" : "Ablegen";
}

$("btn-play").onclick = () => {
  send("play", { cardIds: selected });
  selected = [];
};
// --- Handkarten antippen (auswählen) oder ziehen (umsortieren) ----------------

function tapCard(id) {
  const s = state;
  if (!(s.current === s.you && s.phase === "play")) {
    toast(s.current === s.you ? "Ziehe zuerst eine Karte." : "Du bist nicht dran.");
    return;
  }
  selected = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id];
  renderHand();
}

function startDrag(e, el, id) {
  if (e.button !== 0) return;
  e.preventDefault();
  const rect = el.getBoundingClientRect();
  drag = { el, id, startX: e.clientX, startY: e.clientY,
           offX: e.clientX - rect.left, offY: e.clientY - rect.top, moving: false };
  window.addEventListener("pointermove", onDragMove);
  window.addEventListener("pointerup", endDrag);
  window.addEventListener("pointercancel", endDrag);
}

function onDragMove(e) {
  if (!drag) return;
  if (!drag.moving) {
    // Erst ab ein paar Pixeln Bewegung ist es ein Ziehen, sonst ein Antippen
    if (Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) < 8) return;
    drag.moving = true;
    drag.el.classList.add("dragging");
  }

  // Die nächstgelegene andere Karte bestimmen und die gezogene Karte davor/dahinter einfügen
  const hand = $("hand");
  let nearest = null, best = Infinity;
  for (const other of hand.children) {
    if (other === drag.el) continue;
    const r = other.getBoundingClientRect();
    const d = Math.hypot(e.clientX - (r.left + r.width / 2), e.clientY - (r.top + r.height / 2));
    if (d < best) { best = d; nearest = other; }
  }
  if (nearest) {
    const r = nearest.getBoundingClientRect();
    if (e.clientX < r.left + r.width / 2) {
      if (nearest.previousElementSibling !== drag.el) hand.insertBefore(drag.el, nearest);
    } else if (nearest.nextElementSibling !== drag.el) {
      hand.insertBefore(drag.el, nearest.nextElementSibling);
    }
  }

  // Karte folgt dem Finger / der Maus
  drag.el.style.transform = "none";
  const home = drag.el.getBoundingClientRect();
  drag.el.style.transform =
    `translate(${e.clientX - drag.offX - home.left}px, ${e.clientY - drag.offY - home.top}px)`;
}

function endDrag() {
  window.removeEventListener("pointermove", onDragMove);
  window.removeEventListener("pointerup", endDrag);
  window.removeEventListener("pointercancel", endDrag);
  const d = drag;
  drag = null;
  if (!d) return;
  if (!d.moving) { tapCard(d.id); return; }
  saveOrder([...$("hand").children].map((el) => Number(el.dataset.id)));
  renderHand();
}

// --- Buttons mit Bestätigung durch zweiten Klick ----------------------------

function twoStep(btn, armedText, action) {
  btn.onclick = () => {
    if (btn.classList.contains("armed")) { disarm(btn); action(); return; }
    btn.dataset.normal = btn.textContent;
    btn.classList.add("armed");
    btn.textContent = armedText;
    btn.disarmTimer = setTimeout(() => disarm(btn), 4000);  // nach 4 s wieder normal
  };
}

function disarm(btn) {
  if (!btn.classList.contains("armed")) return;
  clearTimeout(btn.disarmTimer);
  btn.classList.remove("armed");
  btn.textContent = btn.dataset.normal;
}

twoStep($("btn-close"), "Wirklich zumachen?", () => send("close"));

// sortMode = zuletzt benutzte Sortierung; der Knopf bietet immer die andere an
$("btn-sort").onclick = () => {
  sortMode = sortMode === "farbe" ? "zahl" : "farbe";
  localStorage.setItem("sortMode", sortMode);
  saveOrder(sortHand(state.hand, sortMode).map((c) => c.id));
  render();
};
$("btn-share").onclick = async () => {
  const url = `${location.origin}/?room=${room}`;
  try {
    if (navigator.share) await navigator.share({ title: "Kartenspiel", text: "Spielst du mit?", url });
    else if (navigator.clipboard) { await navigator.clipboard.writeText(url); toast("Link kopiert!"); }
    else prompt("Diesen Link schicken:", url);
  } catch { /* Teilen abgebrochen */ }
};

// --- Rundenende ----------------------------------------------------------

function renderResult() {
  const s = state;
  if (s.phase !== "over" || !s.result) { $("overlay").hidden = true; return; }
  $("overlay").hidden = false;
  const r = s.result;
  const me = s.you;
  const opp = 1 - me;

  let title;
  if (r.reason === "out") {
    const winner = r.hands[me].length === 0 ? me : opp;
    title = winner === me ? "Du hast alle Karten abgelegt! 🎉" : `${s.names[winner]} hat alle Karten abgelegt.`;
  } else if (r.reason === "closed") {
    title = r.closedBy === me ? "Du hast zugemacht." : `${s.names[r.closedBy]} hat zugemacht.`;
  } else {
    title = "Keine Karten mehr.";
  }
  if (s.gameOver) {
    const [a, b] = [s.totals[me], s.totals[opp]];
    title = a < b ? "Spiel vorbei – du gewinnst! 🏆" : a > b ? `Spiel vorbei – ${s.names[opp]} gewinnt!` : "Spiel vorbei – Unentschieden!";
  }
  $("result-title").textContent = title;

  $("result-hands").replaceChildren(...[me, opp].map((p) => {
    const div = document.createElement("div");
    div.className = "result-player";
    const double = r.doubled && r.closedBy === p ? ' <span class="double">×2</span>' : "";
    div.innerHTML = `<div class="head"><span>${escapeHtml(s.names[p])}: ${r.points[p]} Punkte</span><b>−${r.minus[p]}${double}</b></div>`;
    const cards = document.createElement("div");
    cards.className = "cards small";
    cards.append(...r.hands[p].map(cardEl));
    div.append(cards);
    return div;
  }));

  const rows = s.history.map((h, i) => `<tr><td>${i + 1}</td><td>${h[me]}</td><td>${h[opp]}</td></tr>`).join("");
  $("history").innerHTML =
    `<tr><th>Runde</th><th>${escapeHtml(s.names[me])}</th><th>${escapeHtml(s.names[opp])}</th></tr>` + rows +
    `<tr class="total"><td>Gesamt</td><td>${s.totals[me]}</td><td>${s.totals[opp]}</td></tr>`;

  const buttons = $("result-buttons");
  buttons.innerHTML = "";
  if (s.ready[me]) {
    buttons.innerHTML = `<p>Warte auf ${escapeHtml(s.names[opp])} …</p>`;
  } else {
    const next = document.createElement("button");
    next.className = "primary";
    next.textContent = s.gameOver ? "Just one more round! 🔁" : `Weiter zu Runde ${s.roundNo + 1}`;
    next.onclick = () => send("ready");
    buttons.append(next);
    if (s.ready[opp]) buttons.insertAdjacentHTML("beforeend", `<p>${escapeHtml(s.names[opp])} ist bereit.</p>`);
  }
  if (s.gameOver) {
    const fresh = document.createElement("button");
    fresh.textContent = "Neues Spiel (Punkte auf 0)";
    twoStep(fresh, "Wirklich? Punkte werden gelöscht", () => send("new_game"));
    buttons.append(fresh);
  }
}

// --- Kleinkram -------------------------------------------------------------

let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 3000);
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
}

// --- Los geht's --------------------------------------------------------------
init();
