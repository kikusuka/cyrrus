"""Desktop app shell entry point (`cyrrus app`).

Starts the Cyrrus gateway in-process, serves the dashboard, enforces single
instance via a lock file + health probe, writes rotating logs, and opens the
default browser on first launch.
"""
from __future__ import annotations

import ctypes
import json
import logging
import logging.handlers
import os
import signal
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from . import config as config_mod
from .gateway import create_server

log = logging.getLogger(__name__)


def configure_app_logging(log_dir: Path) -> logging.handlers.RotatingFileHandler:
    """Configure rotating file logging in ``log_dir`` and return the handler."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "cyrrus.log"
    handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    if root.level == logging.NOTSET or root.level > logging.INFO:
        root.setLevel(logging.INFO)
    root.addHandler(handler)
    return handler


def _is_pid_alive(pid: int) -> bool:
    """Return True if ``pid`` refers to a running process."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _probe_http_200(url: str, timeout: float = 1.5) -> bool:
    """Return True if GET ``url`` responds with HTTP 200."""
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _check_live_instance(lock_path: Path) -> Optional[str]:
    """Return the URL of a live instance if ``lock_path`` is valid and healthy.

    Removes stale lock files and returns None when the process is dead or
    unresponsive.
    """
    if not lock_path.exists():
        return None
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        pid = int(data["pid"])
        port = int(data["port"])
        host = str(data.get("host") or "127.0.0.1")
        url = str(data.get("url") or f"http://{host}:{port}/")
    except (OSError, ValueError, KeyError, TypeError):
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass
        return None

    if _is_pid_alive(pid) and _probe_http_200(f"http://{host}:{port}/health"):
        return url

    try:
        lock_path.unlink(missing_ok=True)
    except OSError:
        pass
    return None


def _run_foreground_wait(url: str, stop_event: threading.Event) -> None:
    """Print dashboard URL and wait until stop_event or Ctrl+C/SIGTERM."""
    print(f"Cyrrus dashboard: {url}", flush=True)
    prev_sigterm = None
    if threading.current_thread() is threading.main_thread():
        try:
            prev_sigterm = signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
        except (ValueError, OSError):
            prev_sigterm = None
    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        if prev_sigterm is not None:
            try:
                signal.signal(signal.SIGTERM, prev_sigterm)
            except (ValueError, OSError):
                pass


def run_app(
    config: Optional[Dict[str, Any]] = None,
    host: Optional[str] = None,
    port: Optional[int] = None,
    no_browser: bool = False,
    smoke: bool = False,
    config_dir: Optional[Path] = None,
    lock_path: Optional[Path] = None,
    log_dir: Optional[Path] = None,
    open_browser: Optional[Callable[[str], Any]] = None,
    on_ready: Optional[Callable[[str], Any]] = None,
    run_ui: Optional[Callable[[str, Any], Any]] = None,
) -> int:
    """Run the Cyrrus desktop app shell. Returns process exit code."""
    cfg_dir = Path(config_dir) if config_dir is not None else config_mod.get_user_config_dir()
    cfg_dir.mkdir(parents=True, exist_ok=True)
    lck_path = Path(lock_path) if lock_path is not None else (cfg_dir / "cyrrus.lock")
    lg_dir = Path(log_dir) if log_dir is not None else (cfg_dir / "logs")

    log_handler = configure_app_logging(lg_dir)
    browser_fn = open_browser or webbrowser.open

    if not smoke:
        live_url = _check_live_instance(lck_path)
        if live_url:
            log.info("Existing Cyrrus instance detected at %s", live_url)
            if not no_browser:
                browser_fn(live_url)
            return 0

    if config is None:
        config = config_mod.load_config(project_dir=cfg_dir)

    server = create_server(config, host=host, port=port, config_dir=cfg_dir)
    bind_host, actual_port = server.server_address[0], server.server_address[1]
    public_host = "127.0.0.1" if bind_host in ("0.0.0.0", "::", "") else bind_host
    url = f"http://{public_host}:{actual_port}/"

    wrote_lock = False
    if not smoke:
        lck_path.write_text(
            json.dumps({
                "pid": os.getpid(),
                "port": actual_port,
                "host": public_host,
                "url": url,
            }),
            encoding="utf-8",
        )
        wrote_lock = True

    server_thread = threading.Thread(
        target=server.serve_forever,
        name="cyrrus-app-http",
        daemon=True,
    )
    server_thread.start()
    log.info("Cyrrus app gateway listening at %s", url)

    try:
        if on_ready is not None:
            on_ready(url)

        if smoke:
            health_ok = _probe_http_200(f"http://{public_host}:{actual_port}/health", timeout=3.0)
            root_ok = _probe_http_200(url, timeout=3.0)
            if not (health_ok and root_ok):
                log.error("Smoke check failed: health=%s root=%s", health_ok, root_ok)
                return 1
            return 0

        if not no_browser:
            browser_fn(url)

        if run_ui is not None:
            run_ui(url, server)
        elif sys.platform == "win32" and os.environ.get("CYRRUS_NO_TRAY") != "1":
            from . import win_tray

            stop_event = threading.Event()
            win_tray.run_tray(
                url=url,
                on_quit=stop_event.set,
                open_browser=browser_fn,
            )
        else:
            stop_event = threading.Event()
            _run_foreground_wait(url, stop_event)
        return 0
    finally:
        try:
            server.shutdown()
            server.server_close()
        except Exception:  # noqa: BLE001
            pass
        try:
            server.gateway.close()
        except Exception:  # noqa: BLE001
            pass
        if wrote_lock:
            try:
                lck_path.unlink(missing_ok=True)
            except OSError:
                pass
        logging.getLogger().removeHandler(log_handler)
        log_handler.close()
