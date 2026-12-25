# Spezifikation: Betrieb im Container (Homelab)

Stand: umgesetzt (Abgleich mit dem Code am 25.12.2026). Offen: Image-Digest im `Dockerfile` (Abschnitt 8).

## 1. Ziel
`serve` läuft als Docker-Image dauerhaft auf einem Server. Der Server kümmert sich Routing, Authentifizierung, Backup und so weiter. Der lokale Testbetrieb (Windows/macOS, `python -m mtg_utils serve`) ist weiterhin möglich.

## 2. Konfiguration
Umgebungsvariablen als Standardwerte; CLI-Optionen haben Vorrang. Ohne Variablen werden Ordner relativ zum Projekt gesetzt.

| Variable | Standard | Wirkung |
| --- | --- | --- |
| `MTG_UTILS_DATA_DIR` | `<Projekt>/data` | Sammlungen; Web-Daten in `<…>/web` (`--data-dir` überschreibt nur diesen) |
| `MTG_UTILS_CACHE_DIR` | `<Projekt>/.cache` | Alle Caches (Preise, Tags, Karten, Sets) |
| `MTG_UTILS_HOST` / `_PORT` | `127.0.0.1` / `8000` | wie `--host` / `--port` |

- `data` = Eingaben, wird gesichert. `cache` = jederzeit neu ladbar, wird nicht gesichert.
- Ungültiger Pfad oder Port: Abbruch beim Start mit klarer Meldung.

## 3. Betrieb
- `GET /healthz` → `200 {"status": "ok"}`, ohne Netzwerkzugriff.
- Log: eine Zeile je Anfrage auf stderr (Zeit, Methode, Pfad, Status, Dauer in ms),
  keine Inhalte. Fehler `500` zusätzlich mit Traceback.
- `SIGTERM` beendet den Server geordnet (`shutdown()`), Exit-Code 0.
- Weiterhin **ein Prozess** (Caches im Speicher), keine Anmeldung (Zugriff nur über LAN/Tailscale).

## 4. Image
- `Dockerfile`: `python:3.12-slim` (bisher nur Tag, Digest offen), `pip install .`, Nutzer UID/GID 1000,
  `ENV MTG_UTILS_DATA_DIR=/data MTG_UTILS_CACHE_DIR=/cache MTG_UTILS_HOST=0.0.0.0`,
  `EXPOSE 8000`, `HEALTHCHECK` per `python -c` (kein curl im Image), `start-period` 120 s
  (Tag-Daten laden), `CMD ["mtg-utils", "serve"]` in Exec-Form.
- `.dockerignore`: `data/`, `.cache/`, `.venv/`, `tests/`, `.git/`. Persönliche Daten nie im Image.

- **KI-Chat:** Das Image enthält Node und die Codex-CLI (Version fest, aus `node:22-slim`), `CODEX_HOME=/data/codex`,
  `HOME=/home/app`. Die Anmeldung erfolgt einmal in der Oberfläche (Device-Code) und bleibt im Volume `/data`; `/data` enthält
  damit Zugangsdaten (Backup entsprechend schützen). Ohne Anmeldung läuft alles andere unverändert.

## 5. CI (GitHub Actions)
- Push/PR: `pytest`.
- Git-Tag `vX.Y.Z`: Tests, dann Build `linux/amd64` und Push nach
  `ghcr.io/lukevader1999/mtg-utils:X.Y.Z`; Digest steht im Job-Log.
- Version in `pyproject.toml` = Git-Tag (Abweichung bricht den Build ab).
- Push auf `main`: Tests, Build nach `ghcr.io/lukevader1999/mtg-utils:sha-<Commit>`, Smoke-Test ohne Netz
  (Healthcheck), danach Tag `:prod`, sofern der Commit noch die Spitze von `main` ist.

## 6. Tests
Offline: Variablen gesetzt/nicht gesetzt/CLI hat Vorrang/ungültig; `/healthz`;
Log-Zeile ohne Inhalt; `SIGTERM` beendet einen echten Server auf freiem Port.
Manuell: `docker run` lokal, Deck anlegen, Neustart, Deck ist noch da.

## 7. Nicht im Umfang
Compose/Traefik/Backup (liegen im Homelab-Repo), Anmeldung, HTTPS im Programm,
mehrere Prozesse, FastAPI/SQLite/neue Oberfläche.

## 8. Offene Punkte
- Basis-Image im `Dockerfile` um den Digest ergänzen.
- RAM-Bedarf messen (`docker stats`) → Limit im Compose.
- Daten-Downloads im Hintergrund statt beim ersten Bedarf (eigene Spec).
