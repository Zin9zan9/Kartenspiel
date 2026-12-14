import random
from collections import Counter

import pytest

from server.game import GameError
from server.zwoelf import Slot, ZMatch, ZRound, new_deck


def grid(values, up=True):
    return [Slot(v, up) for v in values]


def play_round(g0, g1, deck=None, discard=None, current=0) -> ZRound:
    """Runde direkt in der Ziehphase mit vorgegebenen Rastern."""
    rnd = ZRound(phase="draw", current=current)
    rnd.grids = [g0, g1]
    rnd.deck = list(deck if deck is not None else [5] * 20)
    rnd.discard = list(discard if discard is not None else [7])
    return rnd


R = random.Random(1)


def test_deck():
    deck = new_deck()
    assert len(deck) == 150
    c = Counter(deck)
    assert c[-2] == 5 and c[-1] == 10 and c[0] == 15 and c[12] == 10


def test_start_and_reveal_phase():
    rnd = ZRound.start(random.Random(2))
    assert len(rnd.grids[0]) == 12 and len(rnd.discard) == 1
    assert len(rnd.deck) == 150 - 24 - 1
    rnd.grids[0][0].value, rnd.grids[0][1].value = 10, 10
    rnd.grids[1][0].value, rnd.grids[1][1].value = 1, 1
    rnd.reveal(0, 0, R)
    rnd.reveal(0, 1, R)
    with pytest.raises(GameError):
        rnd.reveal(0, 2, R)            # nur 2 Karten
    with pytest.raises(GameError):
        rnd.draw_deck(0, R)            # Startphase noch nicht vorbei
    rnd.reveal(1, 0, R)
    rnd.reveal(1, 1, R)
    assert rnd.phase == "draw" and rnd.current == 0   # höhere Summe beginnt


def test_swap_with_discard():
    rnd = play_round(grid([1] * 12, up=False), grid([1] * 12, up=False), discard=[3])
    rnd.take_discard(0)
    rnd.swap(0, 5)
    assert rnd.grids[0][5].value == 3 and rnd.grids[0][5].up
    assert rnd.discard == [1]
    assert rnd.current == 1


def test_discard_card_must_be_swapped():
    rnd = play_round(grid([1] * 12, up=False), grid([1] * 12, up=False))
    rnd.take_discard(0)
    with pytest.raises(GameError):
        rnd.flip(0, 0)


def test_draw_then_flip():
    rnd = play_round(grid([4] * 12, up=False), grid([1] * 12, up=False), deck=[9])
    rnd.draw_deck(0, R)
    assert rnd.holding == 9
    rnd.flip(0, 2)
    assert rnd.grids[0][2].up and rnd.discard[-1] == 9
    with pytest.raises(GameError):
        rnd.draw_deck(0, R)            # jetzt ist der andere dran


def test_flip_needs_face_down_card():
    g = grid([4] * 12, up=False)
    g[0].up = True
    rnd = play_round(g, grid([1] * 12, up=False))
    rnd.draw_deck(0, R)
    with pytest.raises(GameError):
        rnd.flip(0, 0)


def test_three_equal_in_column_are_removed():
    g = grid([5, 1, 2, 3, 5, 2, 3, 4, 0, 3, 4, 6], up=True)
    g[8].up = False                     # Position 8 = Spalte 0, unten
    rnd = play_round(g, grid([1] * 12, up=False), deck=[5])
    rnd.draw_deck(0, R)
    rnd.swap(0, 8)                      # dritte 5 in Spalte 0
    assert [rnd.grids[0][p] for p in (0, 4, 8)] == [None, None, None]
    assert rnd.discard[-3:] == [5, 5, 5]


def test_round_end_last_turn_and_doubling():
    # Spieler 0 deckt seine letzte Karte auf -> Spieler 1 hat noch einen Zug
    g0 = grid([2, 3, 4, 1, 3, 4, 1, 2, 4, 1, 2, 3])   # 30 Punkte, keine gleichen Spalten
    g0[11].up = False
    g1 = grid([0] * 12, up=False)
    rnd = play_round(g0, g1, deck=[0, 1])
    rnd.draw_deck(0, R)                 # zieht 1
    rnd.flip(0, 11)
    assert rnd.ender == 0 and rnd.phase == "draw" and rnd.current == 1
    rnd.draw_deck(1, R)                 # zieht 0
    rnd.swap(1, 0)
    assert rnd.phase == "over"
    r = rnd.result
    assert r["points"] == [30, 0]
    assert r["scores"] == [60, 0] and r["doubled"]      # 0 Punkte beim anderen -> doppelt


def test_no_doubling_when_ender_strictly_lowest():
    g0 = grid([0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0])   # 3 Punkte
    g0[10].up = True
    g0[11].up = False
    g1 = grid([5, 6, 7, 8, 6, 7, 8, 9, 7, 8, 9, 10], up=False)
    rnd = play_round(g0, g1, deck=[9, 1])
    rnd.draw_deck(0, R)
    rnd.flip(0, 11)
    rnd.draw_deck(1, R)
    rnd.flip(1, 0)
    assert rnd.result["scores"][0] == 3 and not rnd.result["doubled"]


def test_reshuffle_keeps_top_discard():
    rnd = play_round(grid([1] * 12, up=False), grid([1] * 12, up=False), deck=[], discard=[4, 6, 8])
    rnd.draw_deck(0, R)
    assert rnd.discard == [8]
    assert sorted(rnd.deck + [rnd.holding]) == [4, 6]


def test_match_game_over_and_view_hides_values():
    m = ZMatch(names=["A", "B"], rng=random.Random(5))
    m.start()
    v = m.view_for(0)
    assert v["phase"] == "reveal"
    assert all(c["v"] is None for c in v["grids"][1])
    m.history = [[95, 10]]
    rnd = m.round
    rnd.phase = "draw"
    rnd.current = 0
    rnd.grids = [grid([3, 4, 5, 6, 4, 5, 6, 7, 5, 6, 7, 8]), grid([1, 2, 3, 4, 2, 3, 4, 5, 3, 4, 5, 6], up=False)]
    rnd.grids[0][0].up = False
    rnd.deck = [1, 1]
    m.handle(0, {"type": "draw_deck"})
    m.handle(0, {"type": "flip", "pos": 0})
    m.handle(1, {"type": "draw_deck"})
    m.handle(1, {"type": "flip", "pos": 0})
    assert m.game_over
    m.handle(0, {"type": "ready"})
    m.handle(1, {"type": "ready"})
    assert m.history == [] and m.round.phase == "reveal"
