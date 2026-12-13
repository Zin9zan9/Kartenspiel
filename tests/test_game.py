import random

import pytest

from server.game import Card, GameError, Match, Round, check_play, hand_points, pickable_cards

JOKER = Card(52, 0, None)
JOKER2 = Card(53, 0, None)
_next_id = iter(range(1000, 100000))


def c(rank: int, suit: str = "C") -> Card:
    return Card(next(_next_id), rank, suit)


# --- Ablegen ---------------------------------------------------------------

@pytest.mark.parametrize("cards, kind", [
    ([c(5)], "single"),
    ([JOKER], "single"),
    ([c(7, "C"), c(7, "H"), c(7, "S")], "group"),
    ([c(8), c(8, "H"), JOKER], "group"),
    ([JOKER, JOKER2], "group"),
    ([c(7), c(8), c(9)], "straight"),
    ([c(9), c(8), c(7)], "straight"),
    ([c(2, "H"), c(3, "H"), c(4, "H"), c(5, "H"), c(6, "H")], "straight"),
    ([c(7), JOKER, c(9)], "straight"),
    ([JOKER, c(2), c(3)], "straight"),
    ([c(1), c(2), JOKER], "straight"),
    ([c(7), JOKER, JOKER, c(10)], "straight"),
    ([c(11), c(12), c(13)], "straight"),
])
def test_allowed(cards, kind):
    assert check_play(cards) == kind


@pytest.mark.parametrize("cards", [
    [],
    [c(8), c(8, "H"), c(8, "S"), c(8, "D"), JOKER],  # keine fünfte 8
    [c(7), c(8)],                                     # Straße zu kurz
    [c(7, "C"), c(8, "H"), c(9, "C")],                # gemischte Farben
    [c(7), c(9), c(8)],                               # falsche Reihenfolge
    [JOKER, c(1), c(2)],                              # unter dem Ass gibt es nichts
    [c(12), c(13), c(1)],                             # nach dem König ist Schluss
    [c(12), c(13), JOKER],                            # Joker müsste über dem König liegen
    [c(7), c(8), c(10)],                              # Lücke
])
def test_not_allowed(cards):
    with pytest.raises(GameError):
        check_play(cards)


# --- Ziehen vom Ablagestapel ----------------------------------------------

def test_pickable_outer_cards_only():
    a, b, d = c(7), c(8), c(9)
    assert pickable_cards([a, b, d]) == [a, d]


def test_pickable_no_jokers():
    k8, h8 = c(8, "C"), c(8, "H")
    assert pickable_cards([k8, h8, JOKER]) == [k8]
    assert pickable_cards([JOKER]) == []


def test_points():
    assert hand_points([c(1), c(10), c(11), c(13), JOKER]) == 1 + 10 + 10 + 10 + 30


# --- Rundenablauf ------------------------------------------------------------

def make_round(hand0, hand1, deck=None, starter=0) -> Round:
    rnd = Round(starter=starter, current=starter)
    rnd.hands = [list(hand0), list(hand1)]
    rnd.deck = list(deck) if deck is not None else [c(13, "D") for _ in range(10)]
    return rnd


def test_deal():
    rnd = Round.start(0, random.Random(1))
    assert len(rnd.hands[0]) == len(rnd.hands[1]) == 7
    assert len(rnd.deck) == 54 - 14
    assert rnd.last_play == []


def test_must_draw_before_play():
    rnd = make_round([c(5)], [c(6)])
    with pytest.raises(GameError):
        rnd.play(0, [rnd.hands[0][0].id])


def test_not_your_turn():
    rnd = make_round([c(5)], [c(6)])
    with pytest.raises(GameError):
        rnd.draw_from_deck(1, random.Random())


def test_going_out_ends_round():
    a = c(5)
    rnd = make_round([a], [c(6), c(7)], deck=[c(2, "H")])
    rnd.draw_from_deck(0, random.Random())
    rnd.play(0, [c.id for c in rnd.hands[0]][::-1][:1])  # irgendeine Karte
    assert rnd.phase == "draw" and rnd.current == 1
    rnd2 = make_round([a], [c(6), c(7)], deck=[c(5, "H")])
    rnd2.draw_from_deck(0, random.Random())
    rnd2.play(0, [h.id for h in rnd2.hands[0]])           # 5 + 5 = Paar, Hand leer
    assert rnd2.phase == "over"
    assert rnd2.result["minus"] == [0, 13]


def test_close_and_other_has_fewer_points_doubles():
    rnd = make_round([c(2), c(3)], [c(1), c(4, "H")], deck=[c(13, "D")])
    rnd.close(0)
    assert rnd.current == 1
    rnd.draw_from_deck(1, random.Random())   # zieht König
    king = rnd.hands[1][-1]
    rnd.play(1, [king.id])                   # legt ihn wieder ab -> 5 Punkte
    assert rnd.phase == "over"
    assert rnd.result["points"] == [5, 5]
    assert rnd.result["minus"] == [5, 5]     # Gleichstand: einfach

    rnd = make_round([c(2), c(3)], [c(1), c(2, "H")], deck=[c(13, "D")])
    rnd.close(0)
    rnd.draw_from_deck(1, random.Random())
    rnd.play(1, [rnd.hands[1][-1].id])
    assert rnd.result["minus"] == [10, 3]    # doppelt


def test_close_needs_low_hand():
    rnd = make_round([c(3), c(4)], [c(1)])
    with pytest.raises(GameError):
        rnd.close(0)


def test_last_turn_can_take_own_last_play():
    rnd = make_round([c(1), c(2)], [c(9, "H"), c(10)], deck=[c(13, "D"), c(12, "D")])
    # Spieler 0 zieht und legt ab, Spieler 1 zieht und legt seine 9 ab
    rnd.draw_from_deck(0, random.Random())
    rnd.play(0, [rnd.hands[0][-1].id])
    rnd.draw_from_deck(1, random.Random())
    nine = rnd.hands[1][0]
    rnd.play(1, [nine.id])
    rnd.close(0)
    rnd.draw_from_discard(1, nine.id)       # eigene Karte zurücknehmen ist erlaubt
    assert nine in rnd.hands[1]


def test_reshuffle_keeps_last_play():
    rnd = make_round([c(1), c(2)], [c(3), c(4)], deck=[])
    old = c(9, "S")
    top = c(6, "S")
    rnd.dead = [old]
    rnd.last_play = [top]
    rnd.draw_from_deck(0, random.Random())
    assert old in rnd.hands[0]
    assert rnd.last_play == [top]


def test_match_flow():
    m = Match(names=["A", "B"], rng=random.Random(3))
    m.start_round()
    rnd = m.round
    rnd.hands = [[c(5)], [c(9)]]
    rnd.current = 0
    rnd.deck = [c(5, "H")]
    m.draw_deck(0)
    m.play(0, [h.id for h in rnd.hands[0]])
    assert m.history == [[0, 9]]
    assert m.view_for(1)["result"]["hands"][0] == []
    m.set_ready(0)
    assert m.round is rnd
    m.set_ready(1)
    assert m.round is not rnd


def test_one_more_round():
    m = Match(names=["A", "B"], rounds_planned=1, rng=random.Random(3))
    m.start_round()
    m.round.hands = [[c(5)], [c(9)]]
    m.round.current = 0
    m.round.deck = [c(5, "H")]
    m.draw_deck(0)
    m.play(0, [h.id for h in m.round.hands[0]])
    assert m.game_over
    m.set_ready(0)
    m.set_ready(1)
    assert m.rounds_planned == 2 and not m.game_over


def test_view_hides_opponent_hand():
    m = Match(names=["A", "B"])
    m.start_round()
    v = m.view_for(0)
    assert len(v["hand"]) == 7 and v["opponentCount"] == 7
    assert v["result"] is None
