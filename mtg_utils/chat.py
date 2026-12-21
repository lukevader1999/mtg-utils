"""KI-Chat über die Codex-CLI mit ChatGPT-Abo; kein API-Schlüssel, keine Zugangsdaten im Projekt.

Der Server startet `codex exec` als Unterprozess (Shell-Werkzeug aus, Sandbox nur lesend, leerer Arbeitsordner):
Text rein, Text raus. Die Anmeldung läuft über `codex login --device-auth` (Link und Code im Browser, ohne
Rückruf an den Server); sie funktioniert lokal wie im Container. Die Zugangsdaten verwaltet Codex selbst in
`CODEX_HOME` (Container: Datenordner, damit sie Neustarts überleben; lokal: `~/.codex`).
Der Verlauf liegt im Browser; jede Anfrage bringt Deck-Kontext und Verlauf neu mit.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from .errors import MtgUtilsError

PROGRAM = "codex"
MAX_MESSAGES = 40
MAX_MESSAGE_LENGTH = 8000
CHAT_TIMEOUT_SECONDS = 300
LOGIN_TIMEOUT_SECONDS = 15 * 60  # so lange gilt der Code bei OpenAI
LOGIN_WAIT_SECONDS = 15  # so lange wartet der Start auf Link und Code

SYSTEM_PROMPT = (
    "Du bist ein erfahrener Magic-the-Gathering-Berater und diskutierst mit dem Nutzer inhaltlich über dessen Deck. "
    "Antworte auf Deutsch, knapp und konkret. Du bekommst den Deck-Kontext aus der Web-App des Nutzers "
    "(Karten mit Oracle-Text, Tags, Kategorien, Kurve, Preise). Nutze ihn; erfinde keine Karten und keinen Oracle-Text. "
    "Nenne Karten beim englischen Namen und schreibe jeden Kartennamen in doppelten eckigen Klammern, genau wie im Kontext, "
    "z. B. [[Sol Ring]] oder [[Fire // Ice]] (auch in Listen und Tabellen); die Oberfläche macht daraus anklickbare Karten. "
    "Nutze keine Werkzeuge, lies keine Dateien und führe keine Befehle aus: "
    "Antworte nur mit Text. Sage es, wenn dir für eine Aussage Daten fehlen."
)

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_URL = re.compile(r"https://\S+")
_CODE = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4,6}\b")


def executable() -> str | None:
    return shutil.which(PROGRAM)


def _env() -> dict[str, str]:
    env = dict(os.environ)
    home = env.get("CODEX_HOME")
    if home:  # Container: Ordner muss existieren, sonst startet Codex nicht
        Path(home).mkdir(parents=True, exist_ok=True)
    return env


def _run(args: list[str], timeout: float = 20) -> subprocess.CompletedProcess[str]:
    exe = executable()
    if exe is None:
        raise MtgUtilsError("Codex ist nicht installiert (Programm „codex“ nicht gefunden).")
    try:
        return subprocess.run(
            [exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=_env(), stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MtgUtilsError(f"Codex lässt sich nicht ausführen ({error}).") from None


_models: tuple[float, list[dict[str, Any]]] = (0.0, [])
MODELS_MAX_AGE = 600


def models() -> list[dict[str, Any]]:
    """Wählbare Modelle aus dem Katalog der Codex-CLI (`codex debug models`); leer, wenn sie ihn nicht liefert."""
    global _models
    if time.time() < _models[0]:
        return _models[1]
    found: list[dict[str, Any]] = []
    try:
        raw = json.loads(_run(["debug", "models"]).stdout)["models"]
        for item in sorted(raw, key=lambda m: m.get("priority", 0)):
            if item.get("visibility") == "list" and item.get("slug"):
                found.append({
                    "slug": str(item["slug"]), "label": str(item.get("display_name") or item["slug"]),
                    "context_window": int(item.get("context_window") or 0),
                    "efforts": [str(e["effort"]) for e in item.get("supported_reasoning_levels") or [] if "effort" in e],
                    "default_effort": str(item.get("default_reasoning_level") or ""),
                })
    except (MtgUtilsError, ValueError, KeyError, TypeError, AttributeError):
        found = []
    _models = (time.time() + (MODELS_MAX_AGE if found else 30), found)  # Fehlschlag: in 30 s erneut versuchen
    return found


def check_choice(available: list[dict[str, Any]], model: Any, effort: Any) -> tuple[str, str]:
    """Modell und Denkaufwand gegen den Katalog prüfen (kommt vom Browser); leer = Standard von Codex."""
    model, effort = model if isinstance(model, str) else "", effort if isinstance(effort, str) else ""
    entry = next((m for m in available if m["slug"] == model), None)
    if model and entry is None:
        raise MtgUtilsError("Unbekanntes Modell.")
    if effort and (entry is None or effort not in entry["efforts"]):
        raise MtgUtilsError("Dieser Denkaufwand ist für das Modell nicht verfügbar.")
    return model, effort


def estimate_tokens(text: str) -> int:
    return round(len(text) / 3.6)  # grob für Deutsch und Kartennamen; Codex zählt selbst


def logged_in() -> bool:
    return _run(["login", "status"]).returncode == 0


def logout() -> None:
    _run(["logout"])


class Login:
    """Ein laufender Anmeldevorgang (`codex login --device-auth`): Link und Code, bis der Nutzer bestätigt hat."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self.url = self.code = self.error = ""
        self.state = "idle"  # idle, pending, done, error

    def snapshot(self) -> dict[str, str]:
        with self._lock:
            return {"state": self.state, "url": self.url, "code": self.code, "error": self.error}

    def start(self) -> dict[str, str]:
        with self._lock:
            running = self.state == "pending"
        if not running:
            self._spawn()
        deadline = time.monotonic() + LOGIN_WAIT_SECONDS
        while time.monotonic() < deadline:
            info = self.snapshot()
            if info["state"] != "pending" or (info["url"] and info["code"]):
                return info
            time.sleep(0.1)
        return self.snapshot()

    def cancel(self) -> None:
        with self._lock:
            process, self.state, self.url, self.code = self._process, "idle", "", ""
        if process and process.poll() is None:
            process.kill()

    def _spawn(self) -> None:
        exe = executable()
        if exe is None:
            raise MtgUtilsError("Codex ist nicht installiert (Programm „codex“ nicht gefunden).")
        try:
            process = subprocess.Popen(
                [exe, "login", "--device-auth"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=_env(),
            )
        except OSError as error:
            raise MtgUtilsError(f"Codex lässt sich nicht starten ({error}).") from None
        with self._lock:
            self._process, self.state, self.url, self.code, self.error = process, "pending", "", "", ""
        threading.Thread(target=self._read, args=(process,), daemon=True).start()
        timer = threading.Timer(LOGIN_TIMEOUT_SECONDS, process.kill)
        timer.daemon = True  # sonst hält der Timer den Server beim Beenden bis zu 15 Minuten auf
        timer.start()

    def _read(self, process: subprocess.Popen[str]) -> None:
        lines: list[str] = []
        for raw in process.stdout:  # type: ignore[union-attr]
            line = _ANSI.sub("", raw).strip()
            if not line:
                continue
            lines.append(line)
            with self._lock:
                if self._process is not process:
                    continue
                url, code = _URL.search(line), _CODE.search(line)
                if url and not self.url:
                    self.url = url.group(0)
                if code and not self.code:
                    self.code = code.group(0)
        process.wait()
        with self._lock:
            if self._process is not process or self.state != "pending":
                return  # abgebrochen oder durch neuen Vorgang ersetzt
            if process.returncode == 0:
                self.state = "done"
            else:
                self.state = "error"
                self.error = lines[-1] if lines else "Anmeldung fehlgeschlagen oder abgelaufen."


def check_messages(value: Any) -> list[dict[str, str]]:
    """Verlauf prüfen: Nutzer/KI, zuletzt der Nutzer."""
    if not isinstance(value, list) or not 0 < len(value) <= MAX_MESSAGES:
        raise MtgUtilsError(f"Verlauf: 1 bis {MAX_MESSAGES} Nachrichten erwartet.")
    result: list[dict[str, str]] = []
    for item in value:
        role = item.get("role") if isinstance(item, dict) else None
        text = item.get("text") if isinstance(item, dict) else None
        if role not in ("user", "assistant") or not isinstance(text, str) or not text.strip():
            raise MtgUtilsError("Verlauf: ungültige Nachricht.")
        result.append({"role": role, "text": text.strip()[:MAX_MESSAGE_LENGTH]})
    if result[-1]["role"] != "user":
        raise MtgUtilsError("Die letzte Nachricht muss vom Nutzer sein.")
    return result


def build_prompt(context: str, messages: list[dict[str, str]]) -> str:
    history = "\n\n".join(f"{'Nutzer' if m['role'] == 'user' else 'Du'}: {m['text']}" for m in messages[:-1])
    parts = [SYSTEM_PROMPT, f"<deck_kontext>\n{context}\n</deck_kontext>"]
    if history:
        parts.append(f"<bisheriger_verlauf>\n{history}\n</bisheriger_verlauf>")
    parts.append(f"Aktuelle Nachricht des Nutzers:\n{messages[-1]['text']}")
    return "\n\n".join(parts)


def ask(prompt: str, model: str = "", effort: str = "") -> str:
    """Antwort von Codex (`codex exec`); Fehler als `MtgUtilsError`. Wartet, bis die Antwort fertig ist."""
    exe = executable()
    if exe is None:
        raise MtgUtilsError("Codex ist nicht installiert (Programm „codex“ nicht gefunden).")
    with tempfile.TemporaryDirectory(prefix="mtg-utils-chat-") as cwd:
        command = [
            exe, "exec", "--skip-git-repo-check", "--ephemeral", "--ignore-rules", "--disable", "shell_tool",
            "--sandbox", "read-only", "--color", "never", "-C", cwd,
            *(["-m", model] if model else []), *(["-c", f'model_reasoning_effort="{effort}"'] if effort else []), "-",
        ]
        try:
            done = subprocess.run(
                command, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=CHAT_TIMEOUT_SECONDS, env=_env(), cwd=cwd,
            )
        except subprocess.TimeoutExpired:
            raise MtgUtilsError("Codex hat nicht rechtzeitig geantwortet.") from None
        except OSError as error:
            raise MtgUtilsError(f"Codex lässt sich nicht starten ({error}).") from None
    answer = done.stdout.strip()
    if done.returncode != 0 or not answer:
        detail = _ANSI.sub("", done.stderr).strip().splitlines()
        suffix = f": {detail[-1]}" if detail else "."
        raise MtgUtilsError(
            (f"Codex endete mit Fehler {done.returncode}" if done.returncode else "Codex lieferte keine Antwort") + suffix)
    return answer



class Chat:
    """Zustand und Aufrufe des Chats; Tests setzen eigene `ask`/`installed`/`logged_in`."""

    def __init__(
        self, ask_fn=ask, installed=lambda: executable() is not None, logged_in_fn=logged_in, logout_fn=logout,
        models_fn=models,
    ) -> None:
        self.login = Login()
        self.ask, self._installed, self._logged_in, self._logout = ask_fn, installed, logged_in_fn, logout_fn
        self.models = models_fn

    def status(self) -> dict[str, Any]:
        installed = self._installed()
        logged = installed and self._logged_in()
        return {
            "installed": installed,
            "logged_in": logged,
            "login": self.login.snapshot(),
            "models": self.models() if logged else [],
        }

    def logout(self) -> None:
        self._logout()
