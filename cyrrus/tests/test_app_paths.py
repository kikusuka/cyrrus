"""Tests for platform user directories and config-dir .env persistence."""
import json
import sys
from pathlib import Path

import pytest

from cyrrus import config as config_mod
from cyrrus import dashboard_api
from cyrrus.gateway import Gateway
from cyrrus.projector import Projector
from cyrrus.sqlite_backend import default_db_path
from dashboard_helpers import DashboardHarness


async def _noop_llm(messages):
    return "unused"


def test_platform_user_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    win_dir = config_mod.get_user_config_dir()
    assert win_dir == tmp_path / "LocalAppData" / "Cyrrus"
    assert win_dir.is_dir()

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path / "MacHome"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "MacHome"))
    mac_dir = config_mod.get_user_config_dir()
    assert mac_dir == Path(str(tmp_path / "MacHome")) / "Library" / "Application Support" / "Cyrrus"
    assert mac_dir.is_dir()

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "LinuxHome"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "LinuxHome"))
    linux_dir = config_mod.get_user_config_dir()
    assert linux_dir == Path(str(tmp_path / "LinuxHome")) / ".local" / "share" / "cyrrus"
    assert linux_dir.is_dir()


def test_app_subpaths(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "get_user_config_dir", lambda: tmp_path / "CyrrusUser")
    (tmp_path / "CyrrusUser").mkdir(parents=True, exist_ok=True)
    assert config_mod.get_logs_dir() == tmp_path / "CyrrusUser" / "logs"
    assert config_mod.get_logs_dir().is_dir()
    assert config_mod.get_lock_path() == tmp_path / "CyrrusUser" / "cyrrus.lock"
    assert config_mod.get_user_dotenv_path() == tmp_path / "CyrrusUser" / ".env"


def test_default_db_path_macos(tmp_path, monkeypatch):
    monkeypatch.delenv("CYRRUS_DB_PATH", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    path = default_db_path()
    assert Path(path) == tmp_path / "Library" / "Application Support" / "Cyrrus" / "memory.db"


def test_update_dotenv_outside_cwd_skips_gitignore(tmp_path, monkeypatch):
    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    monkeypatch.chdir(cwd_dir)

    cfg_dir = tmp_path / "user_cfg"
    env_file = cfg_dir / ".env"
    config_mod.update_dotenv("OPENAI_API_KEY", "sk-test-123", path=env_file)

    assert env_file.exists()
    assert "OPENAI_API_KEY=sk-test-123" in env_file.read_text(encoding="utf-8")
    assert not (cwd_dir / ".gitignore").exists()


def test_dashboard_setup_writes_env_to_config_dir(tmp_path, monkeypatch):
    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    monkeypatch.chdir(cwd_dir)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    cfg_dir = tmp_path / "user_cfg"
    cfg_dir.mkdir()

    cfg = config_mod.validate_config({
        "provider": {"service": None},
        "memory": {"db_path": str(tmp_path / "mem.db")},
        "gateway": {"host": "127.0.0.1", "port": 18787},
    })
    projector = Projector({"core_lamp": {"content": "Hi"}}, _noop_llm, memory_db_path=str(tmp_path / "mem.db"))
    monkeypatch.setattr(dashboard_api, "_setup_probe", lambda: [])

    harness = DashboardHarness(cfg, projector)
    harness.gateway.config_dir = cfg_dir
    try:
        resp = harness.call(
            "POST",
            "/cyrrus/api/v1/setup",
            body={
                "service": "openai",
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o-mini",
                "api_key": "sk-user-dir-secret",
            },
            headers={"X-Cyrrus-UI": harness.gateway.ui_token},
        )
        assert resp.status == 200, (resp.status, resp.body)
        assert (cfg_dir / ".env").exists()
        assert "OPENAI_API_KEY=sk-user-dir-secret" in (cfg_dir / ".env").read_text(encoding="utf-8")
        assert (cfg_dir / "cyrrus.config.json").exists()
        saved = json.loads((cfg_dir / "cyrrus.config.json").read_text(encoding="utf-8"))
        assert saved["ui"]["onboarded"] is True
        assert not (cwd_dir / ".env").exists()
        assert not (cwd_dir / "cyrrus.config.json").exists()
    finally:
        harness.close()


def test_gateway_loads_dotenv_from_config_dir(tmp_path, monkeypatch):
    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    monkeypatch.chdir(cwd_dir)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    cfg_dir = tmp_path / "user_cfg"
    cfg_dir.mkdir()
    (cfg_dir / ".env").write_text("OPENAI_API_KEY=sk-from-cfg-dir\n", encoding="utf-8")

    cfg = config_mod.validate_config({
        "memory": {"db_path": str(tmp_path / "mem.db")},
        "gateway": {"host": "127.0.0.1", "port": 18787},
    })
    projector = Projector({"core_lamp": {"content": "Hi"}}, _noop_llm, memory_db_path=str(tmp_path / "mem.db"))
    gw = Gateway(cfg, projector=projector, config_dir=cfg_dir)
    try:
        assert gw.dotenv.get("OPENAI_API_KEY") == "sk-from-cfg-dir"
    finally:
        gw.close()
