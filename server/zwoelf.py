"""
"Zwölf" – Spiellogik, ohne Netzwerk.

Jeder Spieler hat 12 Karten in einem Raster aus 3 Reihen und 4 Spalten, anfangs verdeckt.
Ziel: möglichst wenige Punkte. Regeln im Detail: REGELN-ZWOELF.md

Aufbau wie beim anderen Spiel:
  - ZRound     eine Runde
  - ZMatch     mehrere Runden + Punktestand; der Server ruft nur handle() und view_for() auf
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .game import GameError

ROWS, COLS = 3, 4
GAME_END_SCORE = 100           # das Spiel endet, sobald jemand so viele Punkte hat


def new_deck() -> list[int]:
    """150 Karten: 5× −2, 10× −1, 15× 0, je 10× 1 bis 12."""
    deck = [-2] * 5 + [-1] * 10 + [0] * 15
    for value in range(1, 13):
        deck += [value] * 10
    return deck


def column_positions(col: int) -> list[int]:
    """Positionen sind 0..11, zeilenweise: Reihe * 4 + Spalte."""
    return [row * COLS + col for row in range(ROWS)]


@dataclass
class Slot:
    value: int
    up: bool = False            # aufgedeckt?


# ---------------------------------------------------------------------------
# Eine Runde
# ---------------------------------------------------------------------------

@dataclass
class ZRound:
    deck: list[int] = field(default_factory=list)
    discard: list[int] = field(default_factory=list)          # letzte = oben, offen
    grids: list[list[Slot | None]] = field(default_factory=lambda: [[], []])  # None = Spalte entfernt
    phase: str = "reveal"       # "reveal" (2 Karten aufdecken), "draw", "place", "over"
    current: int = 0
    holding: int | None = None  # gezogene Karte, die gerade platziert werden muss
    source: str | None = None   # "deck" oder "discard"
    ender: int | None = None    # wer als Erster alles aufgedeckt hat
    result: dict | None = None

    @classmethod
    def start(cls, rng: random.Random) -> "ZRound":
        deck = new_deck()
        rng.shuffle(deck)
        rnd = cls(deck=deck)
        for p in (0, 1):
            rnd.grids[p] = [Slot(rnd.deck.pop()) for _ in range(ROWS * COLS)]
        rnd.discard.append(rnd.deck.pop())
        return rnd

    # --- Hilfen -----------------------------------------------------------

    def _slot(self, player: int, pos: int) -> Slot:
        if not 0 <= pos < ROWS * COLS or self.grids[player][pos] is None:
            raise GameError("An dieser Stelle liegt keine Karte.")
        return self.grids[player][pos]

    def _check_turn(self, player: int, phase: str) -> None:
        if self.phase == "over":
            raise GameError("Die Runde ist vorbei.")
        if self.phase == "reveal":
            raise GameError("Zuerst decken alle 2 Karten auf.")
        if player != self.current:
            raise GameError("Du bist nicht dran.")
        if self.phase != phase:
            if phase == "draw":
                raise GameError("Du hast schon eine Karte. Lege sie jetzt in dein Raster.")
            raise GameError("Nimm zuerst eine Karte.")

    def revealed_count(self, player: int) -> int:
        return sum(1 for s in self.grids[player] if s is not None and s.up)

    def visible_sum(self, player: int) -> int:
        return sum(s.value for s in self.grids[player] if s is not None and s.up)

    def all_up(self, player: int) -> bool:
        return all(s.up for s in self.grids[player] if s is not None)

    def _remove_full_columns(self, player: int) -> list[int]:
        """Drei gleiche, aufgedeckte Karten in einer Spalte kommen weg (auf die Ablage)."""
        removed = []
        grid = self.grids[player]
        for col in range(COLS):
            slots = [grid[p] for p in column_positions(col)]
            if all(s is not None and s.up for s in slots) and len({s.value for s in slots}) == 1:
                for p in column_positions(col):
                    grid[p] = None
                self.discard.extend(s.value for s in slots)
                removed.append(slots[0].value)
        return removed

    # --- Aktionen ---------------------------------------------------------

    def reveal(self, player: int, pos: int, rng: random.Random) -> str:
        if self.phase != "reveal":
            raise GameError("Die Startphase ist schon vorbei.")
        if self.revealed_count(player) >= 2:
            raise GameError("Du hast schon 2 Karten aufgedeckt.")
        slot = self._slot(player, pos)
        if slot.up:
            raise GameError("Diese Karte ist schon offen.")
        slot.up = True
        if all(self.revealed_count(p) >= 2 for p in (0, 1)):
            sums = [self.visible_sum(p) for p in (0, 1)]
            # Wer die höhere Summe aufgedeckt hat, beginnt
            self.current = 0 if sums[0] > sums[1] else 1 if sums[1] > sums[0] else rng.randrange(2)
            self.phase = "draw"
        return f"hat eine {slot.value} aufgedeckt."

    def draw_deck(self, player: int, rng: random.Random) -> str:
        self._check_turn(player, "draw")
        if not self.deck:
            # Ablage (bis auf die oberste Karte) wird gemischt und neuer Stapel
            top = self.discard.pop()
            self.deck = self.discard
            rng.shuffle(self.deck)
            self.discard = [top]
        if not self.deck:
            raise GameError("Der Stapel ist leer – nimm die Karte von der Ablage.")
        self.holding = self.deck.pop()
        self.source = "deck"
        self.phase = "place"
        return f"hat eine {self.holding} vom Stapel gezogen."

    def take_discard(self, player: int) -> str:
        self._check_turn(player, "draw")
        if not self.discard:
            raise GameError("Die Ablage ist leer.")
        self.holding = self.discard.pop()
        self.source = "discard"
        self.phase = "place"
        return f"hat die {self.holding} von der Ablage genommen."

    def swap(self, player: int, pos: int) -> str:
        """Gezogene Karte gegen eine Karte im Raster tauschen (offen oder verdeckt)."""
        self._check_turn(player, "place")
        slot = self._slot(player, pos)
        old = slot.value
        self.grids[player][pos] = Slot(self.holding, up=True)
        self.discard.append(old)
        text = f"hat die {self.holding} gegen eine {old} getauscht."
        return text + self._end_turn(player)

    def flip(self, player: int, pos: int) -> str:
        """Gezogene Karte (nur vom Stapel) abwerfen und eine verdeckte Karte aufdecken."""
        self._check_turn(player, "place")
        if self.source != "deck":
            raise GameError("Eine Karte von der Ablage musst du in dein Raster tauschen.")
        slot = self._slot(player, pos)
        if slot.up:
            raise GameError("Wähle eine verdeckte Karte zum Aufdecken.")
        self.discard.append(self.holding)
        slot.up = True
        text = f"hat die {self.holding} abgeworfen und eine {slot.value} aufgedeckt."
        return text + self._end_turn(player)

    def _end_turn(self, player: int) -> str:
        self.holding = None
        self.source = None
        extra = ""
        for value in self._remove_full_columns(player):
            extra += f" Drei {value}er – Spalte weg!"

        if self.ender is not None and player != self.ender:
            self._finish()                       # das war der letzte Zug
            return extra
        if self.ender is None and self.all_up(player):
            self.ender = player
            extra += " Alle Karten offen – noch ein letzter Zug!"
        self.current = 1 - player
        self.phase = "draw"
        return extra

    # --- Wertung ----------------------------------------------------------

    def _finish(self) -> None:
        for p in (0, 1):
            for slot in self.grids[p]:
                if slot is not None:
                    slot.up = True
            self._remove_full_columns(p)
        points = [self.visible_sum(p) for p in (0, 1)]
        scores = list(points)
        doubled = False
        if self.ender is not None:
            e, o = self.ender, 1 - self.ender
            # Wer beendet hat, muss echt weniger Punkte haben – sonst doppelt (nur bei positiven Punkten)
            if points[e] > 0 and points[o] <= points[e]:
                scores[e] *= 2
                doubled = True
        self.phase = "over"
        self.result = {"points": points, "scores": scores, "ender": self.ender, "doubled": doubled}


# ---------------------------------------------------------------------------
# Das ganze Spiel
# ---------------------------------------------------------------------------

@dataclass
class ZMatch:
    KEY = "zwoelf"
    LABEL = "Zwölf"

    names: list[str] = field(default_factory=lambda: ["", ""])
    history: list[list[int]] = field(default_factory=list)
    round: ZRound | None = None
    ready: list[bool] = field(default_factory=lambda: [False, False])
    log: list[str] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)
    round_id: int = 0

    @property
    def started(self) -> bool:
        return self.round is not None

    @property
    def totals(self) -> list[int]:
        return [sum(r[p] for r in self.history) for p in (0, 1)]

    @property
    def game_over(self) -> bool:
        return (self.round is not None and self.round.phase == "over"
                and max(self.totals) >= GAME_END_SCORE)

    def start(self) -> None:
        self.round = ZRound.start(self.rng)
        self.round_id += 1
        self.ready = [False, False]
        self.log = [f"Runde {len(self.history) + 1}: Deckt jeweils 2 Karten auf."]

    def _say(self, player: int, text: str) -> None:
        self.log.append(f"{self.names[player]} {text}")
        self.log = self.log[-6:]

    def _round(self) -> ZRound:
        if self.round is None:
            raise GameError("Das Spiel hat noch nicht begonnen.")
        return self.round

    def handle(self, seat: int, msg: dict) -> None:
        rnd = self._round()
        kind = msg.get("type")
        if kind == "reveal":
            self._say(seat, rnd.reveal(seat, int(msg["pos"]), self.rng))
            if rnd.phase == "draw":
                self.log.append(f"{self.names[rnd.current]} beginnt.")
        elif kind == "draw_deck":
            self._say(seat, rnd.draw_deck(seat, self.rng))
        elif kind == "take_discard":
            self._say(seat, rnd.take_discard(seat))
        elif kind == "swap":
            self._say(seat, rnd.swap(seat, int(msg["pos"])))
        elif kind == "flip":
            self._say(seat, rnd.flip(seat, int(msg["pos"])))
        elif kind == "ready":
            self._set_ready(seat)
            return
        else:
            raise GameError(f"Unbekannte Aktion: {kind}")
        if rnd.phase == "over" and not rnd.result.get("counted"):
            rnd.result["counted"] = True
            self.history.append(rnd.result["scores"])

    def _set_ready(self, seat: int) -> None:
        if self._round().phase != "over":
            raise GameError("Die Runde läuft noch.")
        self.ready[seat] = True
        if all(self.ready):
            if self.game_over:
                self.history = []          # neues Spiel
            self.start()

    def view_for(self, player: int) -> dict:
        rnd = self.round
        view = {
            "game": self.KEY,
            "you": player,
            "names": self.names,
            "totals": self.totals,
            "history": self.history,
            "roundNo": len(self.history) + (0 if rnd and rnd.phase == "over" else 1),
            "ready": self.ready,
            "gameOver": self.game_over,
            "endScore": GAME_END_SCORE,
            "log": self.log,
            "started": rnd is not None,
            "roundId": self.round_id,
        }
        if rnd is None:
            return view
        view.update({
            "phase": rnd.phase,
            "current": rnd.current,
            "ender": rnd.ender,
            # Verdeckte Karten ohne Wert – den kennt niemand
            "grids": [[None if s is None else {"v": s.value if s.up else None, "up": s.up}
                       for s in rnd.grids[p]] for p in (0, 1)],
            "visibleSums": [rnd.visible_sum(p) for p in (0, 1)],
            "revealed": [rnd.revealed_count(p) for p in (0, 1)],
            "deckCount": len(rnd.deck),
            "discardTop": rnd.discard[-1] if rnd.discard else None,
            "holding": rnd.holding,
            "source": rnd.source,
            "result": rnd.result,
        })
        return view
