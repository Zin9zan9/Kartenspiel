# Kartenspiel für zwei

Ein kleines Echtzeit-Kartenspiel im Browser (Handy und Laptop). Die Regeln stehen in [REGELN.md](REGELN.md).

## Aufbau

```
server/game.py     Spielregeln und Spielablauf (reines Python, ohne Netzwerk)
server/main.py     Webserver: Räume, WebSocket-Verbindungen
static/            Webseite (HTML, CSS, JavaScript)
tests/             automatische Tests (Regeln + ein komplettes Bot-Spiel)
```

**Prinzip:** Der Server kennt den ganzen Spielstand und prüft alle Regeln.
Der Browser zeigt nur an und schickt Aktionen („ziehe vom Stapel“, „lege diese Karten ab“).
Jeder Spieler bekommt nur seine eigene Hand zu sehen.

## Online spielen (empfohlen)

Das Spiel läuft kostenlos bei Render unter einer festen Adresse. Die Anleitung dazu steht in [HOSTING.md](HOSTING.md).

## Schnellstart auf dem eigenen Laptop: ein Doppelklick

**`Kartenspiel starten.bat`** doppelklicken. Das Skript

1. richtet beim allerersten Mal alles ein (Python-Umgebung, und auf Nachfrage `cloudflared`),
2. startet den Server und einen Internet-Tunnel,
3. legt einen Raum an, kopiert den Einladungslink in die Zwischenablage und öffnet das Spiel im Browser.

Link per WhatsApp schicken, fertig. Zum Beenden im schwarzen Fenster Enter drücken oder es schließen.
Tipp: Rechtsklick auf die Datei → „Verknüpfung erstellen“ → Verknüpfung auf den Desktop ziehen.

Nur im WLAN spielen (ohne Tunnel): `Kartenspiel starten.bat -OhneTunnel`

## Einmalig einrichten (manuell)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Starten

```powershell
.venv\Scripts\python -m uvicorn server.main:app --host 0.0.0.0 --port 8000
```

Dann im Browser: <http://localhost:8000> → Name eingeben → „Neues Spiel erstellen“.

### Mit dem eigenen Handy testen (gleiches WLAN)

1. Die IP-Adresse des Laptops herausfinden: `ipconfig` → „IPv4-Adresse“, z.B. `192.168.178.132`.
2. Auf dem Handy öffnen: `http://192.168.178.132:8000/?room=CODE`
3. Klappt das nicht, blockiert vermutlich die Windows-Firewall. Einmal als Administrator ausführen:
   ```powershell
   New-NetFirewallRule -DisplayName "Kartenspiel" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
   ```

Tipp: Laptop und Handy zählen als zwei verschiedene Spieler. Auf **einem** Gerät geht das mit einem
normalen und einem privaten Fenster (oder `localhost` und `127.0.0.1` in zwei Tabs).

### Mit der Freundin über das Internet spielen (Tunnel)

Ein Cloudflare-Tunnel macht den Laptop für ein paar Stunden über eine https-Adresse erreichbar, ohne Konto:

```powershell
winget install --id Cloudflare.cloudflared
```
```powershell
cloudflared tunnel --url http://localhost:8000
```

Der Befehl zeigt eine Adresse wie `https://irgendwas.trycloudflare.com`. Diese Adresse öffnen,
Spiel erstellen und den Link per „Link teilen“ schicken. Die Adresse ändert sich bei jedem Start.

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

## Bekannte Grenzen (bewusst einfach gehalten)

- Spielstände liegen nur im Arbeitsspeicher: Wird der Server neu gestartet, ist das laufende Spiel weg.
- Wer im Raum ist, wird über eine zufällige ID im Browser erkannt. Neu laden oder das Handy entsperren
  bringt einen also wieder an den eigenen Platz.
