"""Tests for Windows tray menu logic, fake registry autostart, and platform UI dispatch."""
import socket
import sys
import threading

import pytest

from cyrrus import app as app_mod
from cyrrus import config as config_mod


class FakeRegistry:
    def __init__(self):
        self.values = {}

    def get_value(self, subkey: str, name: str):
        return self.values.get((subkey, name))

    def set_value(self, subkey: str, name: str, value: str) -> None:
        self.values[(subkey, name)] = value

    def delete_value(self, subkey: str, name: str) -> None:
        self.values.pop((subkey, name), None)


class FakeWin32:
    def __init__(self):
        self.copied = []
        self.stopped = False
        self.started = False

    def copy_to_clipboard(self, text: str) -> bool:
        self.copied.append(text)
        return True

    def stop(self) -> None:
        self.stopped = True


def test_tray_autostart_toggle_with_fake_registry():
    from cyrrus.win_tray import RUN_SUBKEY, RUN_VALUE_NAME, TrayController

    reg = FakeRegistry()
    win32 = FakeWin32()
    ctrl = TrayController(
        url="http://127.0.0.1:8787/",
        on_quit=lambda: None,
        open_browser=lambda u: True,
        registry=reg,
        win32=win32,
        launch_command='"C:\\Programs\\Cyrrus\\Cyrrus.exe"',
    )

    assert ctrl.is_autostart_enabled() is False
    items = ctrl.menu_items()
    autostart_item = [i for i in items if i.label == "Start with Windows"][0]
    assert autostart_item.checked is False

    # Toggle ON
    ctrl.handle_command(ctrl.CMD_AUTOSTART)
    assert ctrl.is_autostart_enabled() is True
    assert reg.get_value(RUN_SUBKEY, RUN_VALUE_NAME) == '"C:\\Programs\\Cyrrus\\Cyrrus.exe"'
    items = ctrl.menu_items()
    assert [i for i in items if i.label == "Start with Windows"][0].checked is True

    # Toggle OFF
    ctrl.handle_command(ctrl.CMD_AUTOSTART)
    assert ctrl.is_autostart_enabled() is False
    assert reg.get_value(RUN_SUBKEY, RUN_VALUE_NAME) is None


def test_tray_menu_commands():
    from cyrrus.win_tray import TrayController

    reg = FakeRegistry()
    win32 = FakeWin32()
    opened = []
    quit_called = []
    ctrl = TrayController(
        url="http://127.0.0.1:9123/",
        on_quit=lambda: quit_called.append(True),
        open_browser=lambda u: opened.append(u) or True,
        registry=reg,
        win32=win32,
    )

    labels = [item.label for item in ctrl.menu_items()]
    assert labels == ["Open Cyrrus", "Copy address", "Start with Windows", "Quit"]

    ctrl.handle_command(ctrl.CMD_OPEN)
    assert opened == ["http://127.0.0.1:9123/"]

    ctrl.handle_command(ctrl.CMD_COPY)
    assert win32.copied == ["http://127.0.0.1:9123/"]

    ctrl.handle_command(ctrl.CMD_QUIT)
    assert quit_called == [True]
    assert win32.stopped is True


def test_run_app_foreground_on_non_windows(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    monkeypatch.setenv("CYRRUS_DB_PATH", str(tmp_path / "mem.db"))

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    # Trigger immediate KeyboardInterrupt during wait so run_app exits cleanly
    def fake_wait(url, stop_event):
        print(f"Cyrrus dashboard: {url}", flush=True)
        stop_event.set()

    monkeypatch.setattr(app_mod, "_run_foreground_wait", fake_wait)
    rc = app_mod.run_app(port=port, no_browser=True)
    assert rc == 0
    out = capsys.readouterr().out
    assert f"Cyrrus dashboard: http://127.0.0.1:{port}/" in out


def test_run_app_uses_tray_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("CYRRUS_NO_TRAY", raising=False)
    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path)
    monkeypatch.setenv("CYRRUS_DB_PATH", str(tmp_path / "mem.db"))

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    tray_urls = []

    def fake_run_tray(url, on_quit=None, **kwargs):
        tray_urls.append(url)
        if on_quit:
            on_quit()

    from cyrrus import win_tray
    monkeypatch.setattr(win_tray, "run_tray", fake_run_tray)

    rc = app_mod.run_app(port=port, no_browser=True)
    assert rc == 0
    assert tray_urls == [f"http://127.0.0.1:{port}/"]
