"""HTTP-Schicht: dünn, ohne Fachlogik. Routen und Daten liegen in `app.py`."""

import json
import mimetypes
import sys
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from . import config
from .app import App

STATIC_DIR = Path(__file__).resolve().parent / "static"


class _Handler(BaseHTTPRequestHandler):
    server: "WebServer"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    _status = 0

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self._status = status
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _static(self, name: str) -> None:
        path = (STATIC_DIR / name).resolve()
        if not path.is_relative_to(STATIC_DIR) or not path.is_file():
            self._error(404, "Nicht gefunden.")
            return
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript", "application/json"):
            kind += "; charset=utf-8"
        self._send(200, path.read_bytes(), kind)

    def _body(self) -> Any:
        """JSON-Inhalt oder `None`; bei Fehlern wird die Antwort schon gesendet (`...`)."""
        if self.command not in ("POST", "PUT"):
            return None
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self._error(411, "Content-Length fehlt.")
            return ...
        limit = config.MAX_UPLOAD_BYTES if unquote(urlsplit(self.path).path) == "/api/collection" else config.MAX_BODY_BYTES
        if length > limit:
            self._error(413, "Anfrage zu groß.")
            return ...
        try:
            return json.loads(self.rfile.read(length))
        except ValueError:
            self._error(400, "Erwartet wird JSON.")
            return ...

    def _dispatch(self) -> None:
        started = time.monotonic()
        route = unquote(urlsplit(self.path).path)
        try:
            self._route(route)
        finally:
            # nur Methode und Pfad, nie Abfrage oder Inhalt
            millis = (time.monotonic() - started) * 1000
            print(
                f"{datetime.now().astimezone():%Y-%m-%dT%H:%M:%S%z} {self.command} {route} "
                f"{self._status} {millis:.0f}ms",
                file=sys.stderr, flush=True,
            )

    def _route(self, route: str) -> None:
        if route == "/healthz" and self.command == "GET":
            self._json(200, {"status": "ok"})
        elif route.startswith("/api/"):
            body = self._body()
            if body is ...:
                return
            try:
                status, data = self.server.app.handle(self.command, self.path, body)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                status, data = 500, {"error": "Interner Fehler."}
            self._json(status, data)
        elif self.command != "GET":
            self._error(405, "Nur GET erlaubt.")
        elif route == "/":
            self._static("index.html")
        elif route.startswith("/static/"):
            self._static(route.removeprefix("/static/"))
        else:
            self._error(404, "Nicht gefunden.")

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _dispatch


class WebServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], app: App) -> None:
        super().__init__(address, _Handler)
        self.app = app
