// Spiel "Zwölf": Anzeige und Bedienung im Browser.
// Nutzt Hilfsfunktionen aus core.js ($, send, toast, twoStep, renderScores …).

let zFlipMode = false;   // gezogene Karte abgeworfen -> jetzt eine verdeckte Karte zum Aufdecken wählen

// Eine Karte zeichnen. cell = null (Spalte entfernt), {up:false} (verdeckt) oder {v, up:true}
function zCardEl(cell) {
  const el = document.createElement("div");
  if (cell === null) {
    el.className = "zcard gone";
  } else if (!cell.up) {
    el.className = "zcard back";
  } else {
    el.className = "zcard face" + (cell.v >= 6 ? " dark" : "") + (cell.v === 6 || cell.v === 9 ? " u" : "");
    el.style.setProperty("--t", ((cell.v + 2) / 14).toFixed(3));   // 0 (−2) … 1 (12)
    el.innerHTML = `<span class="zc">${cell.v}</span><span class="zv">${cell.v}</span>`;
  }
  return el;
}

function zGrid(container, cells, onTap) {
  container.replaceChildren(...cells.map((cell, pos) => {
    const el = zCardEl(cell);
    const action = onTap && onTap(pos, cell);
    if (action) {
      el.classList.add("clickable");
      el.onclick = action;
    }
    return el;
  }));
}

function zRender(s) {
  const me = s.you;
  const opp = 1 - me;
  const playing = s.phase === "draw" || s.phase === "place";
  const myTurn = playing && s.current === me;
  if (!(myTurn && s.phase === "place" && s.source === "deck")) zFlipMode = false;

  $("round-info").textContent = `Runde ${s.roundNo} · Ende bei ${s.endScore}`;
  renderScores(s, (v) => v, playing ? s.current : null);

  // Gegner
  $("z-opp-name").textContent = `${s.names[opp]} · offen: ${s.visibleSums[opp]}`;
  zGrid($("z-opp-grid"), s.grids[opp], null);

  // Stapel
  $("z-deck-count").textContent = s.deckCount;
  const canDraw = myTurn && s.phase === "draw";
  $("z-deck").classList.toggle("clickable", canDraw);
  $("z-deck").onclick = canDraw ? () => send("draw_deck") : null;

  // Ablage: im Zug nehmen – oder (nach Ziehen vom Stapel) die gezogene Karte abwerfen
  const canThrow = myTurn && s.phase === "place" && s.source === "deck";
  const top = s.discardTop === null ? null : { v: s.discardTop, up: true };
  const discard = top ? zCardEl(top) : zCardEl(null);
  if (canDraw && top) {
    discard.classList.add("clickable");
    discard.onclick = () => send("take_discard");
  } else if (canThrow) {
    discard.classList.add("clickable");
    if (zFlipMode) discard.classList.add("active");
    discard.onclick = () => { zFlipMode = !zFlipMode; zRender(state); };
  }
  $("z-discard").replaceChildren(discard);
  $("z-discard-label").textContent = canThrow ? (zFlipMode ? "Zurück" : "Hier abwerfen") : "Ablage";

  // Gezogene Karte (sehen beide)
  const holding = s.holding === null ? null : { v: s.holding, up: true };
  $("z-holding").replaceChildren(holding ? zCardEl(holding) : document.createElement("div"));
  $("z-holding").classList.toggle("empty", !holding);
  $("z-holding").classList.toggle("thrown", zFlipMode);
  $("z-hold-label").textContent = holding ? (s.current === me ? "Deine Karte" : `${s.names[opp]} hat gezogen`) : "";

  // Eigenes Raster: was passiert beim Antippen?
  zGrid($("z-my-grid"), s.grids[me], (pos, cell) => {
    if (cell === null) return null;
    if (s.phase === "reveal") {
      return !cell.up && s.revealed[me] < 2 ? () => send("reveal", { pos }) : null;
    }
    if (!(myTurn && s.phase === "place")) return null;
    if (zFlipMode) return cell.up ? null : () => send("flip", { pos });
    return () => send("swap", { pos });
  });
  $("z-my-name").textContent = `Du · offen: ${s.visibleSums[me]}`;

  // Statuszeile
  let status;
  if (s.phase === "reveal") {
    const left = 2 - s.revealed[me];
    status = left > 0 ? `Decke ${left === 2 ? "2 deiner Karten" : "noch 1 Karte"} auf.` : `Warte auf ${s.names[opp]} …`;
  } else if (myTurn && s.phase === "draw") {
    status = (s.ender === opp ? "Letzter Zug! " : "") + "Nimm eine Karte vom Stapel oder die offene Karte von der Ablage.";
  } else if (myTurn && s.source === "discard") {
    status = `Tausche die ${s.holding} gegen eine deiner Karten.`;
  } else if (myTurn) {
    status = zFlipMode
      ? "Tippe eine verdeckte Karte an, um sie aufzudecken."
      : `Tausche die ${s.holding} gegen eine deiner Karten – oder wirf sie auf die Ablage.`;
  } else if (playing) {
    status = `${s.names[opp]} ist dran …` + (s.ender === me ? " (letzter Zug)" : "");
  } else {
    status = "Runde vorbei.";
  }
  $("z-status").textContent = status;
  $("z-status").className = myTurn || (s.phase === "reveal" && s.revealed[me] < 2) ? "mine" : "";
  $("z-log").innerHTML = s.log.slice(-2).map((l) => `<li>${escapeHtml(l)}</li>`).join("");

  zRenderResult(s);
}

function zRenderResult(s) {
  if (s.phase !== "over" || !s.result) { $("overlay").hidden = true; return; }
  $("overlay").hidden = false;
  const r = s.result;
  const me = s.you;
  const opp = 1 - me;

  let title;
  if (s.gameOver) {
    const [a, b] = [s.totals[me], s.totals[opp]];
    title = a < b ? "Spiel vorbei – du gewinnst! 🏆" : a > b ? `Spiel vorbei – ${s.names[opp]} gewinnt!` : "Spiel vorbei – Unentschieden!";
  } else if (r.ender === null) {
    title = "Runde vorbei.";
  } else {
    title = r.ender === me ? "Du hast die Runde beendet." : `${s.names[r.ender]} hat die Runde beendet.`;
  }
  $("result-title").textContent = title;

  $("result-hands").replaceChildren(...[me, opp].map((p) => {
    const div = document.createElement("div");
    div.className = "result-player";
    const double = r.doubled && r.ender === p ? ' <span class="double">×2</span>' : "";
    div.innerHTML = `<div class="head"><span>${escapeHtml(s.names[p])}: ${r.points[p]} Punkte</span><b>+${r.scores[p]}${double}</b></div>`;
    const g = document.createElement("div");
    g.className = "z-grid tiny";
    zGrid(g, s.grids[p], null);
    div.append(g);
    return div;
  }));

  renderHistory(s);

  const buttons = $("result-buttons");
  buttons.innerHTML = "";
  if (s.ready[me]) {
    buttons.innerHTML = `<p>Warte auf ${escapeHtml(s.names[opp])} …</p>`;
  } else {
    const next = document.createElement("button");
    next.className = "primary";
    next.textContent = s.gameOver ? "Neues Spiel 🔁" : `Weiter zu Runde ${s.roundNo + 1}`;
    next.onclick = () => send("ready");
    buttons.append(next);
    if (s.ready[opp]) buttons.insertAdjacentHTML("beforeend", `<p>${escapeHtml(s.names[opp])} ist bereit.</p>`);
  }
}

GAMES.zwoelf = {
  render: zRender,
  reset() { zFlipMode = false; },
};
