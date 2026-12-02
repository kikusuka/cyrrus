"""Tests for `cyrrus app` subcommand, single-instance lock, port fallback, and --smoke."""
import json
import logging
import os
import socket
from pathlib import Path

import pytest

from cyrrus import cli
from cyrrus import config as config_mod
from cyrrus.gateway import create_server


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_cli_app_smoke_exits_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    monkeypatch.setenv("CYRRUS_DB_PATH", str(tmp_path / "mem.db"))
    port = _free_port()
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)

    # Should start gateway, verify /health and GET / return 200, and return cleanly
    cli.main(["app", "--smoke", "--port", str(port)])
    assert opened == []


def test_app_port_conflict_picks_next_free_port(tmp_path, monkeypatch):
    from cyrrus import app as app_mod

    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    monkeypatch.setenv("CYRRUS_DB_PATH", str(tmp_path / "mem.db"))

    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    occupied_port = blocker.getsockname()[1]

    seen_urls = []
    try:
        rc = app_mod.run_app(
            port=occupied_port,
            no_browser=False,
            smoke=True,
            open_browser=lambda u: seen_urls.append(u) or True,
            on_ready=lambda u: seen_urls.append(u),
        )
        assert rc == 0
        assert len(seen_urls) >= 1
        real_url = seen_urls[0]
        assert real_url.startswith("http://127.0.0.1:")
        real_port = int(real_url.rstrip("/").split(":")[-1])
        assert real_port != occupied_port
        assert real_port > occupied_port
    finally:
        blocker.close()


def test_single_instance_live_lock_opens_browser_without_starting_gateway(tmp_path, monkeypatch):
    from cyrrus import app as app_mod

    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    cfg = config_mod.validate_config({
        "memory": {"db_path": str(tmp_path / "mem.db")},
        "gateway": {"host": "127.0.0.1", "port": 18787},
    })
    server = create_server(cfg, host="127.0.0.1", port=_free_port(), config_dir=tmp_path)
    import threading
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    live_port = server.server_address[1]
    live_url = f"http://127.0.0.1:{live_port}/"
    lock_path = tmp_path / "cyrrus.lock"
    lock_path.write_text(
        json.dumps({"pid": os.getpid(), "port": live_port, "host": "127.0.0.1", "url": live_url}),
        encoding="utf-8",
    )

    opened = []
    create_calls = []
    monkeypatch.setattr(app_mod, "create_server", lambda *a, **kw: create_calls.append(1))
    try:
        rc = app_mod.run_app(
            no_browser=False,
            open_browser=lambda u: opened.append(u) or True,
            lock_path=lock_path,
        )
        assert rc == 0
        assert opened == [live_url]
        assert create_calls == []
    finally:
        server.shutdown()
        server.server_close()
        server.gateway.close()


def test_single_instance_stale_lock_is_replaced(tmp_path, monkeypatch):
    from cyrrus import app as app_mod

    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    monkeypatch.setenv("CYRRUS_DB_PATH", str(tmp_path / "mem.db"))

    dead_port = _free_port()
    lock_path = tmp_path / "cyrrus.lock"
    lock_path.write_text(
        json.dumps({"pid": 999999, "port": dead_port, "host": "127.0.0.1", "url": f"http://127.0.0.1:{dead_port}/"}),
        encoding="utf-8",
    )

    rc = app_mod.run_app(
        port=_free_port(),
        no_browser=True,
        smoke=True,
        lock_path=lock_path,
    )
    assert rc == 0


def test_no_browser_flag_skips_opening_browser(tmp_path, monkeypatch):
    from cyrrus import app as app_mod

    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    monkeypatch.setenv("CYRRUS_DB_PATH", str(tmp_path / "mem.db"))
    opened = []

    rc = app_mod.run_app(
        port=_free_port(),
        no_browser=True,
        smoke=True,
        open_browser=lambda u: opened.append(u) or True,
    )
    assert rc == 0
    assert opened == []


def test_rotating_log_file_created(tmp_path):
    from cyrrus import app as app_mod

    log_dir = tmp_path / "logs"
    handler = app_mod.configure_app_logging(log_dir)
    try:
        assert isinstance(handler, logging.handlers.RotatingFileHandler)
        logging.getLogger("cyrrus.app.test").info("hello log")
        handler.flush()
        assert (log_dir / "cyrrus.log").exists()
        assert "hello log" in (log_dir / "cyrrus.log").read_text(encoding="utf-8")
    finally:
        logging.getLogger().removeHandler(handler)
        handler.close()
