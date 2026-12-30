"""M5.5: upgrade paths — old database schemas and old config files must
keep working when cyrrus moves forward."""
import asyncio
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cyrrus.config import validate_config  # noqa: E402
from cyrrus.memory import MemoryVault  # noqa: E402


def _old_schema_db(path):
    """Create a facts table as cyrrus <=0.2 wrote it: temporal columns and
    last_accessed absent is NOT the case — the pre-temporal schema still
    had last_accessed; it lacked valid_at/invalid_at."""
    conn = sqlite3.connect(path)
    conn.execute("""
        CREATE TABLE facts (
            rowid         INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id    TEXT NOT NULL,
            keyword       TEXT NOT NULL,
            value         TEXT,
            tokens        INTEGER,
            last_accessed REAL
        )
    """)
    conn.execute(
        "INSERT INTO facts (session_id, keyword, value, tokens, last_accessed)"
        " VALUES ('legacy', 'user_name', 'Old Timer', 2, 1700000000.0)"
    )
    conn.commit()
    conn.close()


@pytest.mark.asyncio
async def test_pre_temporal_db_migrates_and_reads(tmp_path):
    db = str(tmp_path / "legacy.db")
    _old_schema_db(db)

    vault = MemoryVault(db_path=db)
    # Old row survives migration and is retrievable.
    slides = await vault.retrieve("legacy", "what is my name", limit=5)
    assert any("Old Timer" in s.content for s in slides)

    # New writes work on the migrated schema.
    await vault.upsert("legacy", "user_city", "Porto", 2)
    slides = await vault.retrieve("legacy", "city", limit=5)
    assert any("Porto" in s.content for s in slides)

    # Supersession still functions post-migration.
    await vault.upsert("legacy", "user_name", "New Timer", 2)
    hist = await vault.get_fact_history("legacy", "user_name")
    assert len(hist) >= 2


def test_0_3_0_config_still_validates(tmp_path):
    """A config file written by the 0.3.0 release (no knowledge section,
    no fact_ttl_days, no consolidation) must load with sane defaults."""
    legacy = {
        "schema_version": 1,
        "provider": {"service": "ollama",
                     "base_url": "http://127.0.0.1:11434/v1",
                     "model": "llama3.2"},
        "memory": {"db_path": None, "retrieval": "keyword",
                   "max_facts_per_session": 50},
        "context": {"max_context_tokens": 4000},
        "gateway": {"host": "127.0.0.1", "port": 8787},
        "ui": {"onboarded": True},
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(legacy), encoding="utf-8")
    validated = validate_config(json.loads(path.read_text()))

    assert validated["schema_version"] == 1
    # New sections filled from defaults, old values preserved.
    assert validated["knowledge"]["enabled"] is True
    assert validated["memory"]["fact_ttl_days"] == 30
    assert validated["memory"]["profile_keys"] is None
    assert validated["provider"]["model"] == "llama3.2"
    assert validated["gateway"]["port"] == 8787


def test_minimal_config_validates():
    validated = validate_config({})
    assert validated["schema_version"] == 1
    assert validated["knowledge"]["max_tokens"] == 500


def test_unknown_config_keys_preserved():
    """Forward-compat: keys this version doesn't know must survive
    validation so a downgrade doesn't lose user settings."""
    validated = validate_config({"future_section": {"x": 1}})
    assert validated["future_section"] == {"x": 1}


@pytest.mark.asyncio
async def test_db_created_by_current_version_roundtrips(tmp_path):
    """Sanity: a DB written today reads back after close/reopen — the
    property every upgrade test implicitly relies on."""
    db = str(tmp_path / "current.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "k", "v", 1)
    vault2 = MemoryVault(db_path=db)
    slides = await vault2.retrieve("s", "k", limit=3)
    assert any("v" in s.content for s in slides)
