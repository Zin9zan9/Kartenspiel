"""
Der Webserver: liefert die Webseite aus und verbindet die Spieler per WebSocket.

Ablauf:
  1. Browser öffnet  http://<server>/?room=ABCD
  2. Browser verbindet sich mit  ws://<server>/ws/ABCD  und sendet {"type": "join", ...}
  3. Jede Aktion (ziehen, ablegen, zumachen …) kommt als kleine JSON-Nachricht.
  4. Nach jeder Aktion bekommt jeder Spieler seine eigene Sicht auf das Spiel.

Starten:  python -m uvicorn server.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .game import GameError, Match

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI()
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/health")
def health() -> dict:
    """Render fragt das regelmäßig ab, um zu sehen, ob der Server lebt."""
    return {"ok": True, "rooms": len(rooms)}


# ---------------------------------------------------------------------------
# Räume
# ---------------------------------------------------------------------------

@dataclass
class Room:
    code: str
    player_ids: list[str] = field(default_factory=list)       # Platz 0 und 1
    match: Match = field(default_factory=Match)
    sockets: dict[WebSocket, int] = field(default_factory=dict)  # Verbindung -> Platz
    last_active: float = field(default_factory=time.time)

    def touch(self) -> None:
        self.last_active = time.time()

    def connected(self) -> list[bool]:
        seats = set(self.sockets.values())
        return [i in seats for i in range(2)]

    async def broadcast(self) -> None:
        connected = self.connected()
        for ws, seat in list(self.sockets.items()):
            view = self.match.view_for(seat)
            view["room"] = self.code
            view["connected"] = connected
            view["players"] = len(self.player_ids)
            try:
                await ws.send_json({"type": "state", "state": view})
            except Exception:
                self.sockets.pop(ws, None)


rooms: dict[str, Room] = {}
ROOM_MAX_IDLE = 12 * 60 * 60   # leere Räume nach 12 Stunden ohne Aktivität aufräumen


def cleanup_rooms() -> None:
    now = time.time()
    for code, room in list(rooms.items()):
        if not room.sockets and now - room.last_active > ROOM_MAX_IDLE:
            del rooms[code]


def join(room: Room, player_id: str, name: str) -> int:
    """Gibt den Platz (0 oder 1) zurück. Wer schon mal drin war, bekommt seinen alten Platz."""
    if player_id in room.player_ids:
        seat = room.player_ids.index(player_id)
    elif len(room.player_ids) < 2:
        room.player_ids.append(player_id)
        seat = len(room.player_ids) - 1
    else:
        raise GameError("Dieser Raum ist schon voll (2 Spieler).")
    room.match.names[seat] = name or f"Spieler {seat + 1}"
    if len(room.player_ids) == 2 and room.match.round is None:
        room.match.start_round()
    return seat


def handle(room: Room, seat: int, msg: dict) -> None:
    m = room.match
    kind = msg.get("type")
    if kind == "draw_deck":
        m.draw_deck(seat)
    elif kind == "draw_discard":
        m.draw_discard(seat, int(msg["cardId"]))
    elif kind == "play":
        m.play(seat, [int(i) for i in msg["cardIds"]])
    elif kind == "close":
        m.close(seat)
    elif kind == "ready":
        m.set_ready(seat)
    elif kind == "new_game":
        if not m.game_over:
            raise GameError("Ein neues Spiel geht erst, wenn das aktuelle vorbei ist.")
        m.new_game()
    else:
        raise GameError(f"Unbekannte Aktion: {kind}")


@app.websocket("/ws/{code}")
async def websocket(ws: WebSocket, code: str) -> None:
    await ws.accept()
    code = code.upper()[:12]
    cleanup_rooms()
    room = rooms.setdefault(code, Room(code))
    room.touch()

    try:
        hello = await ws.receive_json()
        seat = join(room, str(hello.get("playerId", "")), str(hello.get("name", ""))[:20])
    except GameError as e:
        await ws.send_json({"type": "error", "message": str(e), "fatal": True})
        await ws.close()
        return
    except WebSocketDisconnect:
        return

    room.sockets[ws] = seat
    await room.broadcast()

    try:
        while True:
            msg = await ws.receive_json()
            room.touch()
            if msg.get("type") == "ping":
                # Herzschlag: der Browser merkt so, dass die Verbindung noch lebt
                await ws.send_json({"type": "pong"})
                continue
            try:
                handle(room, seat, msg)
            except (GameError, KeyError, ValueError, TypeError) as e:
                await ws.send_json({"type": "error", "message": str(e)})
                continue
            await room.broadcast()
    except WebSocketDisconnect:
        pass
    finally:
        room.sockets.pop(ws, None)
        await room.broadcast()
