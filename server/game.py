"""
Die komplette Spiellogik, ohne Netzwerk.

Aufbau:
  - Card            eine einzelne Karte
  - Funktionen      check_play(), pickable_cards(), hand_points() – die Regeln
  - Round           eine einzelne Runde (Stapel, Hände, wer ist dran)
  - Match           mehrere Runden + Punktestand für zwei Spieler

Der Server ruft nur Methoden von Match auf. Ungültige Aktionen werfen einen
GameError mit einer Meldung, die direkt im Browser angezeigt wird.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

SUITS = ["C", "S", "H", "D"]  # Kreuz, Pik, Herz, Karo
SUIT_NAMES = {"C": "Kreuz", "S": "Pik", "H": "Herz", "D": "Karo"}
RANK_NAMES = {1: "Ass", 11: "Bube", 12: "Dame", 13: "König"}

HAND_SIZE = 7
CLOSE_LIMIT = 5        # Zumachen erlaubt bei höchstens so vielen Punkten
DEFAULT_ROUNDS = 7


class GameError(Exception):
    """Eine ungültige Aktion. Die Meldung wird dem Spieler angezeigt."""


# ---------------------------------------------------------------------------
# Karten
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Card:
    id: int                 # eindeutige Nummer 0..53, damit der Browser Karten benennen kann
    rank: int               # 1 (Ass) .. 13 (König), 0 = Joker
    suit: str | None        # "C", "S", "H", "D" oder None beim Joker

    @property
    def is_joker(self) -> bool:
        return self.rank == 0

    @property
    def value(self) -> int:
        if self.is_joker:
            return 30
        return min(self.rank, 10)

    def name(self) -> str:
        if self.is_joker:
            return "Joker"
        return f"{SUIT_NAMES[self.suit]} {RANK_NAMES.get(self.rank, str(self.rank))}"

    def to_dict(self) -> dict:
        return {"id": self.id, "rank": self.rank, "suit": self.suit}


def new_deck() -> list[Card]:
    cards = []
    for suit in SUITS:
        for rank in range(1, 14):
            cards.append(Card(len(cards), rank, suit))
    cards.append(Card(52, 0, None))
    cards.append(Card(53, 0, None))
    return cards


def hand_points(cards: list[Card]) -> int:
    return sum(c.value for c in cards)


# ---------------------------------------------------------------------------
# Regeln zum Ablegen
# ---------------------------------------------------------------------------

def _is_same_rank_group(cards: list[Card]) -> bool:
    """Gleiche Zahl, Joker füllen auf. Es gibt nur 4 Karten jeder Zahl."""
    real_ranks = {c.rank for c in cards if not c.is_joker}
    return len(real_ranks) <= 1 and len(cards) <= 4


def _is_straight_in_direction(cards: list[Card], step: int) -> bool:
    """Prüft eine Straße in der gegebenen Reihenfolge (step=+1 aufsteigend, -1 absteigend)."""
    # Die erste echte Karte legt fest, welche Zahl an Position 0 stehen muss.
    first_real = next(i for i, c in enumerate(cards) if not c.is_joker)
    start = cards[first_real].rank - first_real * step

    for position, card in enumerate(cards):
        needed = start + position * step
        if needed < 1 or needed > 13:      # auch Joker müssen eine echte Karte ersetzen
            return False
        if not card.is_joker and card.rank != needed:
            return False
    return True


def _is_straight(cards: list[Card]) -> bool:
    if len(cards) < 3:
        return False
    real = [c for c in cards if not c.is_joker]
    if not real:
        return False
    if len({c.suit for c in real}) != 1:
        return False
    return _is_straight_in_direction(cards, +1) or _is_straight_in_direction(cards, -1)


def check_play(cards: list[Card]) -> str:
    """
    Prüft, ob diese Karten (in genau dieser Reihenfolge) abgelegt werden dürfen.
    Gibt die Art zurück ("single", "group", "straight") oder wirft GameError.
    """
    if not cards:
        raise GameError("Du musst mindestens eine Karte ablegen.")
    if len(cards) == 1:
        return "single"
    if _is_same_rank_group(cards):
        return "group"
    if _is_straight(cards):
        return "straight"
    raise GameError(
        "Diese Kombination ist nicht erlaubt. Erlaubt sind: eine Karte, "
        "gleiche Zahlen oder eine Straße (mind. 3, gleiche Farbe, in der richtigen Reihenfolge)."
    )


def pickable_cards(last_play: list[Card]) -> list[Card]:
    """Welche Karten darf man von den zuletzt abgelegten Karten nehmen? Nur die äußeren, keine Joker."""
    if not last_play:
        return []
    outer = [last_play[0], last_play[-1]] if len(last_play) > 1 else [last_play[0]]
    return [c for c in outer if not c.is_joker]


# ---------------------------------------------------------------------------
# Eine Runde
# ---------------------------------------------------------------------------

@dataclass
class Round:
    starter: int
    deck: list[Card] = field(default_factory=list)       # Nachziehstapel, letzte = oberste Karte
    dead: list[Card] = field(default_factory=list)       # Ablagestapel ohne die zuletzt abgelegten
    last_play: list[Card] = field(default_factory=list)  # zuletzt abgelegte Karten (in Reihenfolge)
    hands: list[list[Card]] = field(default_factory=lambda: [[], []])
    current: int = 0
    phase: str = "draw"                                  # "draw", "play" oder "over"
    closed_by: int | None = None
    last_drawn: Card | None = None                       # zum Hervorheben der neuen Karte
    result: dict | None = None

    @classmethod
    def start(cls, starter: int, rng: random.Random) -> "Round":
        deck = new_deck()
        rng.shuffle(deck)
        rnd = cls(starter=starter, current=starter, deck=deck)
        for _ in range(HAND_SIZE):
            for p in (0, 1):
                rnd.hands[p].append(rnd.deck.pop())
        return rnd

    # --- Hilfen -----------------------------------------------------------

    def _check_turn(self, player: int, phase: str) -> None:
        if self.phase == "over":
            raise GameError("Die Runde ist vorbei.")
        if player != self.current:
            raise GameError("Du bist nicht dran.")
        if self.phase != phase:
            if phase == "draw":
                raise GameError("Du hast schon gezogen. Lege jetzt Karten ab.")
            raise GameError("Ziehe zuerst eine Karte.")

    def can_close(self, player: int) -> bool:
        return (
            self.phase == "draw"
            and self.current == player
            and self.closed_by is None
            and hand_points(self.hands[player]) <= CLOSE_LIMIT
        )

    # --- Aktionen ---------------------------------------------------------

    def draw_from_deck(self, player: int, rng: random.Random) -> str:
        self._check_turn(player, "draw")
        if not self.deck:
            # Ablagestapel (ohne die zuletzt gelegten Karten) wird neu gemischt.
            self.deck = self.dead
            self.dead = []
            rng.shuffle(self.deck)
        if not self.deck:
            # Kommt praktisch nie vor: wirklich keine Karte mehr da.
            self._finish("empty")
            return "Keine Karten mehr zum Ziehen – die Runde endet."
        card = self.deck.pop()
        self.hands[player].append(card)
        self.last_drawn = card
        self.phase = "play"
        return "hat vom Nachziehstapel gezogen."

    def draw_from_discard(self, player: int, card_id: int) -> str:
        self._check_turn(player, "draw")
        allowed = pickable_cards(self.last_play)
        card = next((c for c in allowed if c.id == card_id), None)
        if card is None:
            raise GameError("Diese Karte darfst du nicht vom Ablagestapel nehmen.")
        self.last_play.remove(card)
        self.hands[player].append(card)
        self.last_drawn = card
        self.phase = "play"
        return f"hat {card.name()} vom Ablagestapel genommen."

    def play(self, player: int, card_ids: list[int]) -> str:
        self._check_turn(player, "play")
        if len(set(card_ids)) != len(card_ids):
            raise GameError("Jede Karte darf nur einmal gewählt werden.")
        hand = self.hands[player]
        by_id = {c.id: c for c in hand}
        if any(i not in by_id for i in card_ids):
            raise GameError("Diese Karte hast du nicht auf der Hand.")
        cards = [by_id[i] for i in card_ids]
        check_play(cards)

        for c in cards:
            hand.remove(c)
        self.dead.extend(self.last_play)
        self.last_play = cards
        self.last_drawn = None
        text = "hat " + ", ".join(c.name() for c in cards) + " abgelegt."

        if not hand:
            self._finish("out")
        elif self.closed_by is not None:
            self._finish("closed")       # das war der letzte Zug nach dem Zumachen
        else:
            self.current = 1 - player
            self.phase = "draw"
        return text

    def close(self, player: int) -> str:
        self._check_turn(player, "draw")
        if self.closed_by is not None:
            raise GameError("Es wurde schon zugemacht.")
        if hand_points(self.hands[player]) > CLOSE_LIMIT:
            raise GameError(f"Zumachen geht erst ab {CLOSE_LIMIT} oder weniger Punkten.")
        self.closed_by = player
        self.current = 1 - player
        self.phase = "draw"
        self.last_drawn = None
        return "hat zugemacht! Noch ein letzter Zug."

    # --- Wertung ----------------------------------------------------------

    def _finish(self, reason: str) -> None:
        points = [hand_points(h) for h in self.hands]
        minus = list(points)
        doubled = False
        if self.closed_by is not None:
            closer = self.closed_by
            other = 1 - closer
            if points[other] < points[closer]:
                minus[closer] *= 2
                doubled = True
        self.phase = "over"
        self.result = {
            "reason": reason,             # "out", "closed" oder "empty"
            "points": points,
            "minus": minus,
            "closedBy": self.closed_by,
            "doubled": doubled,
            "hands": [[c.to_dict() for c in h] for h in self.hands],
        }


# ---------------------------------------------------------------------------
# Das ganze Spiel (mehrere Runden)
# ---------------------------------------------------------------------------

@dataclass
class Match:
    KEY = "kartenspiel"
    LABEL = "Zumachen"

    names: list[str] = field(default_factory=lambda: ["", ""])
    rounds_planned: int = DEFAULT_ROUNDS
    history: list[list[int]] = field(default_factory=list)  # Minuspunkte je Runde
    round: Round | None = None
    ready: list[bool] = field(default_factory=lambda: [False, False])
    log: list[str] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)
    round_id: int = 0          # zählt jede neue Runde hoch (damit der Browser neue Hände erkennt)

    @property
    def totals(self) -> list[int]:
        return [sum(r[p] for r in self.history) for p in (0, 1)]

    @property
    def started(self) -> bool:
        return self.round is not None

    def start(self) -> None:
        self.start_round()

    def handle(self, seat: int, msg: dict) -> None:
        """Eine Nachricht vom Browser ausführen."""
        kind = msg.get("type")
        if kind == "draw_deck":
            self.draw_deck(seat)
        elif kind == "draw_discard":
            self.draw_discard(seat, int(msg["cardId"]))
        elif kind == "play":
            self.play(seat, [int(i) for i in msg["cardIds"]])
        elif kind == "close":
            self.close(seat)
        elif kind == "ready":
            self.set_ready(seat)
        elif kind == "new_game":
            if not self.game_over:
                raise GameError("Ein neues Spiel geht erst, wenn das aktuelle vorbei ist.")
            self.new_game()
        else:
            raise GameError(f"Unbekannte Aktion: {kind}")

    @property
    def game_over(self) -> bool:
        return (
            self.round is not None
            and self.round.phase == "over"
            and len(self.history) >= self.rounds_planned
        )

    def _say(self, player: int, text: str) -> None:
        self.log.append(f"{self.names[player]} {text}")
        self.log = self.log[-6:]

    def start_round(self) -> None:
        starter = self.rng.randrange(2)
        self.round = Round.start(starter, self.rng)
        self.round_id += 1
        self.ready = [False, False]
        self.log = [f"Runde {len(self.history) + 1}: {self.names[starter]} beginnt."]

    def _round(self) -> Round:
        if self.round is None:
            raise GameError("Das Spiel hat noch nicht begonnen.")
        return self.round

    def _after_action(self) -> None:
        rnd = self._round()
        if rnd.phase == "over" and rnd.result is not None and not rnd.result.get("counted"):
            rnd.result["counted"] = True
            self.history.append(rnd.result["minus"])

    # --- Aktionen, die der Server aufruft --------------------------------

    def draw_deck(self, player: int) -> None:
        self._say(player, self._round().draw_from_deck(player, self.rng))
        self._after_action()

    def draw_discard(self, player: int, card_id: int) -> None:
        self._say(player, self._round().draw_from_discard(player, card_id))

    def play(self, player: int, card_ids: list[int]) -> None:
        self._say(player, self._round().play(player, card_ids))
        self._after_action()

    def close(self, player: int) -> None:
        self._say(player, self._round().close(player))

    def set_ready(self, player: int) -> None:
        """'Nächste Runde' / 'Noch eine Runde!'. Startet, sobald beide bereit sind."""
        rnd = self._round()
        if rnd.phase != "over":
            raise GameError("Die Runde läuft noch.")
        self.ready[player] = True
        if all(self.ready):
            if len(self.history) >= self.rounds_planned:
                self.rounds_planned = len(self.history) + 1   # Just one more round!
            self.start_round()

    def new_game(self) -> None:
        self.history = []
        self.rounds_planned = DEFAULT_ROUNDS
        self.start_round()

    # --- Was ein Spieler sehen darf --------------------------------------

    def view_for(self, player: int) -> dict:
        rnd = self.round
        opponent = 1 - player
        view = {
            "game": self.KEY,
            "you": player,
            "names": self.names,
            "totals": self.totals,
            "history": self.history,
            "roundNo": len(self.history) + (0 if rnd and rnd.phase == "over" else 1),
            "roundsPlanned": self.rounds_planned,
            "ready": self.ready,
            "gameOver": self.game_over,
            "log": self.log,
            "started": rnd is not None,
            "roundId": self.round_id,
        }
        if rnd is None:
            return view
        view.update({
            "phase": rnd.phase,
            "current": rnd.current,
            "closedBy": rnd.closed_by,
            "hand": [c.to_dict() for c in rnd.hands[player]],
            "handPoints": hand_points(rnd.hands[player]),
            "opponentCount": len(rnd.hands[opponent]),
            "lastPlay": [c.to_dict() for c in rnd.last_play],
            "pickable": [c.id for c in pickable_cards(rnd.last_play)],
            "deckCount": len(rnd.deck),
            "deadCount": len(rnd.dead),
            "canClose": rnd.can_close(player),
            "lastDrawn": rnd.last_drawn.id if rnd.last_drawn and rnd.current == player else None,
            "result": rnd.result,  # erst am Rundenende gefüllt (dann sind beide Hände offen)
        })
        return view
