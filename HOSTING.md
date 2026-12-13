# Online stellen mit Render (kostenlos)

Danach hat das Spiel eine feste Internet-Adresse. Dein Laptop muss zum Spielen nicht mehr laufen.
Einmaliger Aufwand: etwa 15–20 Minuten.

---

## Teil A: Code zu GitHub hochladen

### A1. Leeres Repository anlegen (falls noch nicht geschehen)
1. Auf <https://github.com/new> gehen.
2. **Repository name:** `Kartenspiel`
3. **Private** auswählen.
4. **Nichts** ankreuzen (keine README, keine .gitignore, keine Lizenz), es muss leer sein.
5. **Create repository** klicken.

Gibt es das Repo schon und ist es leer, kannst du A1 überspringen.

### A2. Hochladen
Im Projektordner eine PowerShell öffnen (im Explorer in die Adresszeile `powershell` tippen und Enter drücken):

```powershell
git push -u origin main
```

- Beim ersten Mal öffnet sich ein Fenster **„Connect to GitHub“** → **Sign in with your browser** → im Browser bestätigen.
- Danach merkt sich Windows die Anmeldung.

**Fehlermeldung „Invalid username or token“?** Dann ist eine alte Anmeldung gespeichert. Diese löschen und den Push wiederholen:
```powershell
cmdkey /delete:git:https://github.com
```

**Fehlermeldung „rejected … fetch first“?** Dann ist das Repo auf GitHub nicht leer. Am einfachsten auf GitHub
löschen (Settings → ganz unten „Delete this repository“), nach A1 neu anlegen und den Push wiederholen.

Kontrolle: Auf <https://github.com/Zin9zan9/Kartenspiel> sind jetzt die Ordner `server`, `static` usw. zu sehen.

---

## Teil B: Bei Render einrichten

1. Auf <https://render.com> → **Get Started** → **GitHub** wählen und mit deinem GitHub-Konto anmelden.
2. Im Dashboard oben rechts **New +** → **Blueprint**.
3. **Connect GitHub** bzw. **Configure account**: Render um Zugriff bitten lassen.
   Am besten **Only select repositories** → `Kartenspiel` auswählen → **Install**.
4. Das Repo `Kartenspiel` auswählen → **Connect**.
5. Render liest die Datei `render.yaml` und zeigt einen Dienst **kartenspiel** (Plan: *Free*).
   Einen beliebigen *Blueprint Name* eingeben (z.B. `kartenspiel`) → **Deploy Blueprint** / **Apply**.
6. Ein paar Minuten warten. Unter dem Dienst → **Logs** erscheint am Ende `Uvicorn running on …`.
7. Oben auf der Seite des Dienstes steht deine Adresse, z.B. `https://kartenspiel-abcd.onrender.com`.

Kontrolle: `https://<deine-adresse>/health` im Browser öffnen. Dort sollte `{"ok":true,...}` stehen.

Falls Render nach einer Kreditkarte fragt: Beim *Free*-Plan sollte das nicht nötig sein. Prüfe, ob wirklich
„Free“ ausgewählt ist. Wenn es trotzdem verlangt wird, nichts eintragen, sondern abbrechen und mir Bescheid sagen.

---

## Teil C: Aufs Handy legen (sieht dann aus wie eine App)

- **Android (Chrome):** Adresse öffnen → Menü ⋮ → **Zum Startbildschirm hinzufügen**
- **iPhone (Safari):** Adresse öffnen → Teilen-Symbol □↑ → **Zum Home-Bildschirm**

Das kann deine Freundin genauso machen.

---

## So spielt ihr

1. Icon antippen → **Neues Spiel erstellen** → **Link teilen** → per WhatsApp schicken.
2. Sie tippt auf den Link, gibt beim ersten Mal ihren Namen ein, und es geht los.

**Gut zu wissen:**
- **Aufwachzeit:** Nach 15 Minuten ohne Besucher schläft der Gratis-Server ein. Der erste Aufruf dauert dann
  bis zu einer Minute. Also erst selbst die Seite öffnen und danach den Link schicken.
- **Verbindungsabbruch** (Funkloch, Handy gesperrt): Oben erscheint eine gelbe Leiste. Das Spiel verbindet sich
  von selbst neu, und man sitzt wieder am eigenen Platz mit der eigenen Hand. Notfalls einfach die Seite neu laden.
- **Spielstände** liegen nur im Arbeitsspeicher. Schläft der Server ein oder wird neu gestartet, ist ein
  laufendes Spiel weg.

---

## Änderungen am Spiel online stellen

Nach jeder Änderung im Projektordner:

```powershell
git add -A
git commit -m "Kurze Beschreibung der Änderung"
git push
```

Render baut die neue Version automatisch, nach etwa 2–3 Minuten ist sie online.
**Achtung:** Dabei startet der Server neu, laufende Spiele gehen verloren. Also nicht mitten im Spiel pushen.
