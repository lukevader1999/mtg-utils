import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from mtg_utils import cli, env
from mtg_utils.errors import MtgUtilsError


def test_defaults_without_variables(monkeypatch):
    for name in (env.DATA_DIR_VAR, env.CACHE_DIR_VAR, env.HOST_VAR, env.PORT_VAR):
        monkeypatch.delenv(name, raising=False)
    assert env.data_dir() == env.PROJECT_DIR / "data"
    assert env.cache_dir() == env.PROJECT_DIR / ".cache"
    assert env.host("127.0.0.1") == "127.0.0.1" and env.port(8000) == 8000


def test_variables_set(monkeypatch, tmp_path):
    monkeypatch.setenv(env.DATA_DIR_VAR, str(tmp_path / "d"))
    monkeypatch.setenv(env.CACHE_DIR_VAR, str(tmp_path / "c"))
    monkeypatch.setenv(env.HOST_VAR, "0.0.0.0")
    monkeypatch.setenv(env.PORT_VAR, "9000")
    assert env.data_dir() == tmp_path / "d" and env.cache_dir() == tmp_path / "c"
    assert env.host("x") == "0.0.0.0" and env.port(1) == 9000


def test_cli_beats_environment(monkeypatch):
    monkeypatch.setenv(env.PORT_VAR, "9000")
    args = cli._arguments().parse_args(["serve", "--port", "1234"])
    assert args.port == 1234
    assert cli._arguments().parse_args(["serve"]).port == 9000


@pytest.mark.parametrize("value", ["abc", "70000", "-1"])
def test_invalid_port(monkeypatch, value, capsys):
    monkeypatch.setenv(env.PORT_VAR, value)
    with pytest.raises(MtgUtilsError):
        env.port(8000)
    assert cli.main(["serve"]) == 1
    assert env.PORT_VAR in capsys.readouterr().err


def test_invalid_directory(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(MtgUtilsError, match="MTG_UTILS_DATA_DIR"):
        env.ensure_dir(blocker / "sub", env.DATA_DIR_VAR)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


SERVER = """
import sys, threading
from mtg_utils.web.server import WebServer
from mtg_utils.web.app import App
from mtg_utils import cli
server = WebServer(("127.0.0.1", int(sys.argv[1])), App.__new__(App))
cli._stop_on_sigterm(server)
print("ready", flush=True)
try:
    server.serve_forever()
finally:
    server.server_close()
"""


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM-Verhalten nur unter POSIX")
def test_healthz_log_and_sigterm(tmp_path):
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-I", "-c", SERVER, str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env={**os.environ, "PYTHONPATH": str(env.PROJECT_DIR)},
    )
    try:
        assert proc.stdout.readline().strip() == "ready"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz?secret=1", timeout=5) as r:
            assert json.load(r) == {"status": "ok"}
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 0
        log = proc.stderr.read()
        assert " GET /healthz 200 " in log and "secret" not in log
    finally:
        if proc.poll() is None:
            proc.kill()
