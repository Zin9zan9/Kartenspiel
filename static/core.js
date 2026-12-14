// Gemeinsamer Rahmen für alle Spiele: Lobby, Verbindung, Kopfzeile, Spielmenü, Kleinkram.
// Die Spiele selbst stehen in eigenen Dateien (kartenspiel.js, zwoelf.js) und melden sich
// in GAMES an. Die Regeln prüft immer der Server.

const $ = (id) => document.getElementById(id);

// Jedes Spiel trägt sich hier ein: GAMES.<key> = { render(state), reset() }
const GAMES = {};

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
let reconnectDelay = 500;
let shownGame = null;       // welches Spiel gerade angezeigt wird

// --- Lobby ------------------------------------------------------------------

function init() {
  $("name").value = localStorage.getItem("name") || "";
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

// --- Anzeige: Rahmen, dann das jeweilige Spiel ---------------------------------

function isOwner() {
  return state && state.you === state.owner;
}

function render() {
  const s = state;
  const game = s.games.find((g) => g.key === s.game);
  $("btn-game").textContent = `🎲 ${game ? game.label : s.game}${isOwner() ? " ▾" : ""}`;
  $("btn-game").classList.toggle("owner", isOwner());

  // Spiel gewechselt? Alte Auswahl usw. vergessen
  if (shownGame !== s.game) {
    for (const g of Object.values(GAMES)) if (g.reset) g.reset();
    $("overlay").hidden = true;
    shownGame = s.game;
  }

  for (const key of Object.keys(GAMES)) $("g-" + key).hidden = !(s.started && key === s.game);
  $("wait").hidden = s.started;
  if (!s.started) {
    $("round-info").textContent = "";
    renderScores(s, (v) => v, null);
    $("overlay").hidden = true;
    return;
  }
  GAMES[s.game].render(s);
}

// Punktestand oben: eigener Name links, Gegner rechts; wer dran ist, ist umrandet.
function renderScores(s, format, turn) {
  const me = s.you;
  const opp = 1 - me;
  $("scores").replaceChildren(...[me, opp].map((p) => {
    const div = document.createElement("div");
    div.className = "score" + (turn === p ? " turn" : "");
    const name = s.names[p] || "…";
    const offline = p === opp && s.players === 2 && !s.connected[p] ? ' <span class="offline">(offline)</span>' : "";
    div.innerHTML = `<span>${escapeHtml(name)}${p === me ? " (du)" : ""}${offline}</span><b>${format(s.totals[p])}</b>`;
    return div;
  }));
}

// Punktetabelle für das Rundenende-Fenster
function renderHistory(s) {
  const me = s.you;
  const opp = 1 - me;
  const rows = s.history.map((h, i) => `<tr><td>${i + 1}</td><td>${h[me]}</td><td>${h[opp]}</td></tr>`).join("");
  $("history").innerHTML =
    `<tr><th>Runde</th><th>${escapeHtml(s.names[me])}</th><th>${escapeHtml(s.names[opp])}</th></tr>` + rows +
    `<tr class="total"><td>Gesamt</td><td>${s.totals[me]}</td><td>${s.totals[opp]}</td></tr>`;
}

// --- Spielmenü (nur für den Raum-Ersteller) ------------------------------------------

$("btn-game").onclick = () => {
  if (!isOwner()) { toast("Nur wer den Raum erstellt hat, kann das Spiel wechseln."); return; }
  const list = $("menu-list");
  list.replaceChildren(...state.games.map((g) => {
    const btn = document.createElement("button");
    if (g.key === state.game) {
      btn.textContent = `${g.label} (läuft gerade)`;
      btn.disabled = true;
    } else {
      btn.textContent = g.label;
      btn.className = "primary";
      twoStep(btn, `${g.label} starten? Laufendes Spiel endet`, () => {
        send("switch_game", { game: g.key });
        $("menu").hidden = true;
      });
    }
    return btn;
  }));
  $("menu").hidden = false;
};
$("menu-close").onclick = () => { $("menu").hidden = true; };
$("menu").onclick = (e) => { if (e.target === $("menu")) $("menu").hidden = true; };

$("btn-share").onclick = async () => {
  const url = `${location.origin}/?room=${room}`;
  try {
    if (navigator.share) await navigator.share({ title: "Kartenspiel", text: "Spielst du mit?", url });
    else if (navigator.clipboard) { await navigator.clipboard.writeText(url); toast("Link kopiert!"); }
    else prompt("Diesen Link schicken:", url);
  } catch { /* Teilen abgebrochen */ }
};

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

// Erst starten, wenn auch die Spiel-Dateien geladen sind
document.addEventListener("DOMContentLoaded", init);
