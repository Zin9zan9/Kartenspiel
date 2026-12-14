"""Zwei einfache Bots spielen über den echten Server (WebSocket) ein ganzes Spiel."""

from fastapi.testclient import TestClient

from server.main import app


def latest_state(ws):
    msg = ws.receive_json()
    assert msg["type"] == "state", msg
    return msg["state"]


def test_full_game_via_websocket():
    client = TestClient(app)
    with client.websocket_connect("/ws/BOTS") as a, client.websocket_connect("/ws/BOTS") as b:
        a.send_json({"type": "join", "playerId": "bot-a", "name": "A"})
        latest_state(a)
        b.send_json({"type": "join", "playerId": "bot-b", "name": "B"})
        socks = [a, b]
        states = [latest_state(a), latest_state(b)]   # Broadcast nach Beitritt von B
        assert states[1]["started"]

        for _ in range(5000):
            s = states[0]
            if s["gameOver"]:
                break
            if s["phase"] == "over":
                for ws in socks:
                    ws.send_json({"type": "ready"})
                    states = [latest_state(a), latest_state(b)]
                continue
            p = s["current"]
            me = states[p]
            if me["phase"] == "draw":
                ranks = {c["rank"] for c in me["hand"]}
                match = [c for c in me["lastPlay"] if c["id"] in me["pickable"] and c["rank"] in ranks]
                if me["canClose"]:
                    msg = {"type": "close"}
                elif match:
                    msg = {"type": "draw_discard", "cardId": match[0]["id"]}
                else:
                    msg = {"type": "draw_deck"}
            else:
                # größte Gruppe gleicher Zahl ablegen, bei Gleichstand die wertvollste
                groups = {}
                for c in me["hand"]:
                    groups.setdefault(c["rank"], []).append(c)
                best = max(groups.items(), key=lambda kv: (len(kv[1]) if kv[0] else 1,
                                                            30 if kv[0] == 0 else min(kv[0], 10)))
                cards = best[1] if best[0] != 0 else best[1][:1]
                msg = {"type": "play", "cardIds": [c["id"] for c in cards]}
            socks[p].send_json(msg)
            states = [latest_state(a), latest_state(b)]

        assert states[0]["gameOver"]
        assert len(states[0]["history"]) == 7
        assert states[0]["totals"] == states[1]["totals"]


def test_health_and_heartbeat():
    client = TestClient(app)
    assert client.get("/health").json()["ok"] is True
    with client.websocket_connect("/ws/PING") as a:
        a.send_json({"type": "join", "playerId": "p", "name": "A"})
        latest_state(a)
        a.send_json({"type": "ping"})
        assert a.receive_json() == {"type": "pong"}


def test_reconnect_keeps_seat_and_hand():
    client = TestClient(app)
    with client.websocket_connect("/ws/BACK") as a, client.websocket_connect("/ws/BACK") as b:
        a.send_json({"type": "join", "playerId": "a", "name": "A"})
        latest_state(a)
        b.send_json({"type": "join", "playerId": "b", "name": "B"})
        latest_state(a)
        hand_before = latest_state(b)["hand"]
    # Verbindung von B war weg – B kommt mit derselben ID zurück
    with client.websocket_connect("/ws/BACK") as b2:
        b2.send_json({"type": "join", "playerId": "b", "name": "B"})
        s = latest_state(b2)
        assert s["you"] == 1 and s["hand"] == hand_before


def test_third_player_rejected():
    client = TestClient(app)
    with client.websocket_connect("/ws/FULL") as a, client.websocket_connect("/ws/FULL") as b:
        a.send_json({"type": "join", "playerId": "1", "name": "A"})
        latest_state(a)
        b.send_json({"type": "join", "playerId": "2", "name": "B"})
        with client.websocket_connect("/ws/FULL") as c:
            c.send_json({"type": "join", "playerId": "3", "name": "C"})
            assert c.receive_json()["type"] == "error"


def _two_players(client, code):
    a = client.websocket_connect(f"/ws/{code}").__enter__()
    b = client.websocket_connect(f"/ws/{code}").__enter__()
    a.send_json({"type": "join", "playerId": code + "a", "name": "A"})
    latest_state(a)
    b.send_json({"type": "join", "playerId": code + "b", "name": "B"})
    latest_state(a)
    latest_state(b)
    return a, b


def test_only_owner_can_switch_game():
    client = TestClient(app)
    a, b = _two_players(client, "SWITCH")
    b.send_json({"type": "switch_game", "game": "zwoelf"})
    assert b.receive_json()["type"] == "error"
    a.send_json({"type": "switch_game", "game": "zwoelf"})
    sa, sb = latest_state(a), latest_state(b)
    assert sa["game"] == sb["game"] == "zwoelf"
    assert sa["phase"] == "reveal" and sa["names"] == ["A", "B"]
    assert {g["key"] for g in sa["games"]} == {"kartenspiel", "zwoelf"}
    a.close()
    b.close()


def test_full_zwoelf_game_via_websocket():
    client = TestClient(app)
    a, b = _two_players(client, "ZBOTS")
    socks = [a, b]
    a.send_json({"type": "switch_game", "game": "zwoelf"})
    states = [latest_state(a), latest_state(b)]

    def act(p, msg):
        nonlocal states
        socks[p].send_json(msg)
        states = [latest_state(a), latest_state(b)]

    for _ in range(20000):
        s = states[0]
        if s["gameOver"]:
            break
        if s["phase"] == "over":
            act(0, {"type": "ready"})
            act(1, {"type": "ready"})
            continue
        if s["phase"] == "reveal":
            for p in (0, 1):
                down = [i for i, c in enumerate(states[p]["grids"][p]) if c and not c["up"]]
                if states[p]["revealed"][p] < 2:
                    act(p, {"type": "reveal", "pos": down[0]})
                    break
            continue
        p = s["current"]
        me = states[p]
        mine = me["grids"][p]
        cells = [(i, c) for i, c in enumerate(mine) if c]
        if me["phase"] == "draw":
            act(p, {"type": "take_discard"} if me["discardTop"] <= 3 else {"type": "draw_deck"})
            continue
        # Platzieren: gegen die höchste offene Karte tauschen, wenn es sich lohnt
        up = [(c["v"], i) for i, c in cells if c["up"]]
        down = [i for i, c in cells if not c["up"]]
        worst = max(up) if up else (None, None)
        if up and worst[0] > me["holding"]:
            act(p, {"type": "swap", "pos": worst[1]})
        elif down and me["source"] == "deck":
            act(p, {"type": "flip", "pos": down[0]})
        else:
            act(p, {"type": "swap", "pos": (down or [i for i, _ in cells])[0]})

    assert states[0]["gameOver"]
    assert max(states[0]["totals"]) >= 100
    a.close()
    b.close()
