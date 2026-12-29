"""
Configuration system for Cyrrus.

Manages project and user settings files with proper precedence:
command-line flags > environment variables > project file > user file > defaults.
"""
import copy
import json
import os
import sys
from typing import Dict, Any, Optional, List
from pathlib import Path

from . import plugins as plugin_module


# Default configuration values
DEFAULTS = {
    "schema_version": 1,
    "provider": {
        "service": None,
        "base_url": None,
        "model": None,
        "api_key_env": None,
    },
    "memory": {
        "db_path": None,  # Will use default_db_path() if None
        "retrieval": "keyword",  # "keyword" or "hybrid"
        "max_facts_per_session": 50,
        "embedding_min_score": 0.6,
        # Fact injection floor relative to the best BM25 score. Candidates
        # below min_relative_score * top_score are dropped (top-1 is kept).
        "min_relative_score": 0.5,
        # Ignore query terms present in at least this fraction of a session's
        # facts (unless that would remove every term).
        "max_df_fraction": 0.5,
        # Include fact values in traces. Off by default: traces are prompt-safe.
        "trace_values": False,
        # Number of most-recently-used sessions whose retrieval index the
        # gateway warms in a background thread at startup. 0 disables warm-up.
        "warmup_sessions": 8,
        # Topic expiry (M3.5): facts not injected within this many days stop
        # being injected (they are never deleted). last_accessed refreshes on
        # every injection, so facts that are actually used never expire.
        # Applies to the default indexed keyword retriever only. 0 disables.
        "fact_ttl_days": 30,
        # Optional LLM consolidation (M3.4): OFF by default — heuristics
        # (supersession, spoken-correction retirement, topic expiry) remain
        # the pipeline. true/"llm" lets the configured model propose
        # add/update/delete/noop decisions for newly extracted facts.
        # PRIVACY: fact keys and values are sent to the model endpoint for
        # those decisions — a second, automatic use of your memories.
        "consolidation": False,
        # Profile memory (M3.3): stable fact keys injected every turn within a
        # small budget, so generic questions are not answered blind. null
        # means the built-in default set; an empty list disables the channel.
        "profile_keys": None,
        "profile_max_facts": 10,
        "profile_max_tokens": 100,
    },
    "knowledge": {
        # Local document RAG (M4.1): ingested text/markdown chunks (PDF via
        # optional pypdf) are retrieved with the same BM25 pipeline as facts,
        # under their own per-turn token slice — separate from the fact
        # budget. Document text is untrusted data: excerpts are delimited in
        # the prompt and never fed to the fact extractor. Chunks stay local;
        # they reach the model endpoint only when injected into a prompt.
        "enabled": True,
        "db_path": None,   # defaults to memory.db_path, then default_db_path()
        "max_tokens": 500, # separate budget slice per turn; 0 disables packing
        "max_chunks": 3,   # max document excerpts injected per turn
    },
    "context": {
        "renderer": "default",  # "default" or "compact"
        "max_context_tokens": 4000,
        "slides_path": "slides.json",
    },
    "ui": {
        "animation": "auto",  # "auto" or "off"
        "onboarded": False,
    },
    "gateway": {
        "host": "127.0.0.1",
        "port": 8787,
        "mode": "inject",
        "session": "default",
        "fail_open": True,
        "force_model": None,
        "api_key_env": None,
        "upstream_timeout": 60.0,
    },
    # Plugin slot selection. None means "use the built-in default", so a
    # zero-config install needs no entry points and no extras. Names not in
    # the built-in set are looked up in the "cyrrus.plugins" entry-point group.
    "plugins": {
        "retriever": None,
        "packer": None,
        "backend": None,
    },
}


def get_user_config_dir() -> Path:
    """
    Get the per-user configuration/data directory.

    Windows: %LOCALAPPDATA%\\Cyrrus\\ (or ~\\Cyrrus if LOCALAPPDATA missing)
    macOS:   ~/Library/Application Support/Cyrrus/
    Linux:   $XDG_DATA_HOME/cyrrus/ or ~/.local/share/cyrrus/

    The directory is created if it doesn't exist.
    """
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        folder = Path(base) / "Cyrrus"
    elif sys.platform == "darwin":
        folder = Path(os.path.expanduser("~/Library/Application Support")) / "Cyrrus"
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        folder = Path(base) / "cyrrus"

    folder.mkdir(parents=True, exist_ok=True)
    return folder


def get_logs_dir() -> Path:
    """Get the per-user logs directory, creating it if missing."""
    logs = get_user_config_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    return logs


def get_lock_path() -> Path:
    """Get the per-user single-instance lock file path."""
    return get_user_config_dir() / "cyrrus.lock"


def get_user_dotenv_path() -> Path:
    """Get the per-user .env file path."""
    return get_user_config_dir() / ".env"


def get_user_config_path() -> Path:
    """Get the path to the per-user settings file."""
    return get_user_config_dir() / "cyrrus.config.json"


def get_user_dotenv_path() -> Path:
    """Get the .env that lives beside the per-user settings file."""
    return get_user_config_dir() / ".env"


def get_project_config_path(project_dir: Optional[Path] = None) -> Path:
    """
    Get the path to the project settings file.

    Args:
        project_dir: Project directory. If None, uses current working directory.
    """
    if project_dir is None:
        project_dir = Path.cwd()
    return Path(project_dir) / "cyrrus.config.json"


def load_config_file(path: Path) -> Optional[Dict[str, Any]]:
    """
    Load a JSON config file. Returns None if file doesn't exist.

    Args:
        path: Path to the config file.

    Returns:
        Parsed config as dict, or None if file doesn't exist.
    """
    if not path.exists():
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise ValueError(f"Failed to load config from {path}: {e}")


def save_config_file(config: Dict[str, Any], path: Path) -> None:
    """
    Save a config dict to a JSON file.

    Args:
        config: Configuration dictionary.
        path: Path to save the file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        f.write("\n")


def validate_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate and normalize a config dict.

    Ensures all required top-level keys exist and have correct types.
    Fills in missing values from DEFAULTS.

    Args:
        config: Configuration dictionary to validate.

    Returns:
        Normalized configuration dictionary.

    Raises:
        ValueError: If config has invalid structure or values.
    """
    if not isinstance(config, dict):
        raise ValueError(f"Config must be a dict, got {type(config).__name__}")

    # Start with defaults and overlay the provided config.  Deep-copy DEFAULTS:
    # _deep_merge() only copies the levels it visits, so a shallow copy would
    # leave e.g. DEFAULTS["gateway"] shared and a caller mutating its config
    # would silently change every config created later in the process.
    normalized = _deep_merge(copy.deepcopy(DEFAULTS), config)

    # Validate schema_version
    if "schema_version" not in normalized:
        normalized["schema_version"] = 1
    elif not isinstance(normalized["schema_version"], int):
        raise ValueError("schema_version must be an integer")

    # Validate provider section
    if "provider" in normalized:
        provider = normalized["provider"]
        if not isinstance(provider, dict):
            raise ValueError("provider must be a dict")
        if "service" in provider and provider["service"] is not None:
            if not isinstance(provider["service"], str):
                raise ValueError("provider.service must be a string or null")
        if "base_url" in provider and provider["base_url"] is not None:
            if not isinstance(provider["base_url"], str):
                raise ValueError("provider.base_url must be a string or null")
        if "model" in provider and provider["model"] is not None:
            if not isinstance(provider["model"], str):
                raise ValueError("provider.model must be a string or null")
        if "api_key_env" in provider and provider["api_key_env"] is not None:
            if not isinstance(provider["api_key_env"], str):
                raise ValueError("provider.api_key_env must be a string or null")

    # Validate memory section
    if "memory" in normalized:
        memory = normalized["memory"]
        if not isinstance(memory, dict):
            raise ValueError("memory must be a dict")
        if memory.get("retrieval") not in (None, "keyword", "hybrid"):
            raise ValueError("memory.retrieval must be 'keyword' or 'hybrid'")
        if "max_facts_per_session" in memory and memory["max_facts_per_session"] is not None:
            if not isinstance(memory["max_facts_per_session"], int) or memory["max_facts_per_session"] < 0:
                raise ValueError("memory.max_facts_per_session must be a non-negative integer")
        if "embedding_min_score" in memory and memory["embedding_min_score"] is not None:
            if not isinstance(memory["embedding_min_score"], (int, float)) or not (0 <= memory["embedding_min_score"] <= 1):
                raise ValueError("memory.embedding_min_score must be a number between 0 and 1")
        if "trace_values" in memory and not isinstance(memory["trace_values"], bool):
            raise ValueError("memory.trace_values must be a boolean")
        if "min_relative_score" in memory and memory["min_relative_score"] is not None:
            value = memory["min_relative_score"]
            if not isinstance(value, (int, float)) or not (0 <= value <= 1):
                raise ValueError("memory.min_relative_score must be a number between 0 and 1")
        if "max_df_fraction" in memory and memory["max_df_fraction"] is not None:
            value = memory["max_df_fraction"]
            if not isinstance(value, (int, float)) or not (0 <= value <= 1):
                raise ValueError("memory.max_df_fraction must be a number between 0 and 1")
        if "warmup_sessions" in memory and memory["warmup_sessions"] is not None:
            if not isinstance(memory["warmup_sessions"], int) or memory["warmup_sessions"] < 0:
                raise ValueError("memory.warmup_sessions must be a non-negative integer")
        if "fact_ttl_days" in memory and memory["fact_ttl_days"] is not None:
            value = memory["fact_ttl_days"]
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or value < 0
            ):
                raise ValueError("memory.fact_ttl_days must be a non-negative number")
        if "consolidation" in memory and memory["consolidation"] is not None:
            value = memory["consolidation"]
            if not isinstance(value, (bool, str)):
                raise ValueError(
                    "memory.consolidation must be a boolean or 'llm'/'off'"
                )
        if "profile_keys" in memory and memory["profile_keys"] is not None:
            keys = memory["profile_keys"]
            if not isinstance(keys, list) or not all(
                isinstance(key, str) and key.strip() for key in keys
            ):
                raise ValueError(
                    "memory.profile_keys must be a list of non-empty strings"
                )
        for name in ("profile_max_facts", "profile_max_tokens"):
            if name in memory and memory[name] is not None:
                value = memory[name]
                if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                    raise ValueError("memory.%s must be a non-negative integer" % name)

    # Validate knowledge section (M4.1 local RAG)
    if "knowledge" in normalized:
        knowledge = normalized["knowledge"]
        if not isinstance(knowledge, dict):
            raise ValueError("knowledge must be a dict")
        if "enabled" in knowledge and knowledge["enabled"] is not None:
            if not isinstance(knowledge["enabled"], bool):
                raise ValueError("knowledge.enabled must be a boolean")
        if "db_path" in knowledge and knowledge["db_path"] is not None:
            if not isinstance(knowledge["db_path"], str) or not knowledge["db_path"]:
                raise ValueError("knowledge.db_path must be a non-empty string")
        for name in ("max_tokens", "max_chunks"):
            if name in knowledge and knowledge[name] is not None:
                value = knowledge[name]
                if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                    raise ValueError("knowledge.%s must be a non-negative integer" % name)

    # Validate context section
    if "context" in normalized:
        context = normalized["context"]
        if not isinstance(context, dict):
            raise ValueError("context must be a dict")
        if context.get("renderer") not in (None, "default", "compact"):
            raise ValueError("context.renderer must be 'default' or 'compact'")
        if "max_context_tokens" in context and context["max_context_tokens"] is not None:
            if not isinstance(context["max_context_tokens"], int) or context["max_context_tokens"] < 0:
                raise ValueError("context.max_context_tokens must be a non-negative integer")

    # Validate ui section
    if "ui" in normalized:
        ui = normalized["ui"]
        if not isinstance(ui, dict):
            raise ValueError("ui must be a dict")
        if ui.get("animation") not in (None, "auto", "off"):
            raise ValueError("ui.animation must be 'auto' or 'off'")
        if "onboarded" in ui and ui["onboarded"] is not None:
            if not isinstance(ui["onboarded"], bool):
                raise ValueError("ui.onboarded must be a boolean")

    gateway = normalized.get("gateway")
    if not isinstance(gateway, dict):
        raise ValueError("gateway must be a dict")
    if not isinstance(gateway.get("host"), str) or not gateway["host"]:
        raise ValueError("gateway.host must be a non-empty string")
    if not isinstance(gateway.get("port"), int) or not 0 < gateway["port"] < 65536:
        raise ValueError("gateway.port must be an integer between 1 and 65535")
    if gateway.get("mode") not in ("inject", "manage"):
        raise ValueError("gateway.mode must be 'inject' or 'manage'")
    if not isinstance(gateway.get("session"), str) or not gateway["session"]:
        raise ValueError("gateway.session must be a non-empty string")
    if not isinstance(gateway.get("fail_open"), bool):
        raise ValueError("gateway.fail_open must be a boolean")
    if gateway.get("force_model") is not None and not isinstance(gateway["force_model"], str):
        raise ValueError("gateway.force_model must be a string or null")
    if gateway.get("api_key_env") is not None and not isinstance(gateway["api_key_env"], str):
        raise ValueError("gateway.api_key_env must be a string or null")
    if not isinstance(gateway.get("upstream_timeout"), (int, float)) or gateway["upstream_timeout"] <= 0:
        raise ValueError("gateway.upstream_timeout must be positive")

    # Validate plugins section
    if "plugins" in normalized:
        plugins = normalized["plugins"]
        if not isinstance(plugins, dict):
            raise ValueError("plugins must be a dict")
        for slot in ("retriever", "packer", "backend"):
            value = plugins.get(slot)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(
                    "plugins.%s must be a non-empty string or null" % slot
                )
        # Validate known plugin names for each slot
            available = plugin_module.list_plugins()
            for slot in ("retriever", "packer", "backend"):
                value = plugins.get(slot)
                if value is not None and value not in available:
                    raise ValueError(
                        "plugins.%s=%r is not a known plugin. Available: %s"
                        % (slot, value, ", ".join(available))
                    )

    return normalized


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """
    Deep merge two dictionaries. Values from override take precedence.

    Args:
        base: Base dictionary.
        override: Dictionary with override values.

    Returns:
        Merged dictionary.
    """
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(
    project_dir: Optional[Path] = None,
    env_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Load configuration with proper precedence.

    Precedence: env_overrides > project file > user file > defaults.

    Args:
        project_dir: Project directory. If None, uses current working directory.
        env_overrides: Dictionary of environment variable overrides.
                       Keys are dotted paths like "provider.service".

    Returns:
        Normalized configuration dictionary.
    """
    # Start with defaults
    config = DEFAULTS.copy()

    # Apply user file
    user_config = load_config_file(get_user_config_path())
    if user_config:
        config = _deep_merge(config, user_config)

    # Apply project file
    project_config = load_config_file(get_project_config_path(project_dir))
    if project_config:
        config = _deep_merge(config, project_config)

    # Apply environment overrides
    if env_overrides:
        for key_path, value in env_overrides.items():
            _set_dotted_key(config, key_path, value)

    # Validate and normalize
    return validate_config(config)


def _set_dotted_key(config: Dict[str, Any], key_path: str, value: str) -> None:
    """
    Set a value in a nested dict using a dotted key path.

    Args:
        config: Configuration dictionary to modify.
        key_path: Dotted path like "provider.service".
        value: Value to set (as string, will be converted if needed).
    """
    keys = key_path.split(".")
    current = config

    for key in keys[:-1]:
        if key not in current:
            current[key] = {}
        current = current[key]

    # Convert value to appropriate type (only for boolean-like values)
    final_key = keys[-1]
    if value.lower() == "true":
        current[final_key] = True
    elif value.lower() == "false":
        current[final_key] = False
    else:
        current[final_key] = value


def save_project_config(config: Dict[str, Any], project_dir: Optional[Path] = None) -> None:
    """
    Save configuration to the project settings file.

    Args:
        config: Configuration dictionary to save.
        project_dir: Project directory. If None, uses current working directory.
    """
    validated = validate_config(config)
    save_config_file(validated, get_project_config_path(project_dir))


def save_user_config(config: Dict[str, Any]) -> None:
    """
    Save configuration to the user settings file.

    Args:
        config: Configuration dictionary to save.
    """
    validated = validate_config(config)
    save_config_file(validated, get_user_config_path())


def load_dotenv(path: Optional[Path] = None) -> Dict[str, str]:
    """
    Load a .env file without overriding existing environment variables.

    Args:
        path: Path to .env file. If None, looks for .env in current directory.

    Returns:
        Dictionary of loaded environment variables.
    """
    if path is None:
        path = Path.cwd() / ".env"

    if not path.exists():
        return {}

    result = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                # Skip comments and empty lines
                if not line or line.startswith("#"):
                    continue
                # Parse KEY=VALUE
                if "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip()
                    # Remove quotes if present
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]
                    # Only add if not already in environment
                    if key not in os.environ:
                        result[key] = value
    except OSError:
        pass

    return result


def _find_git_root(start: Path) -> Optional[Path]:
    """Return the nearest ancestor containing .git, or None outside a repo."""
    current = Path(start).resolve()
    while True:
        if (current / ".git").exists():
            return current
        if current.parent == current:
            return None
        current = current.parent


def update_dotenv(key: str, value: str, path: Optional[Path] = None) -> None:
    """
    Update or add a key in a .env file.

    Inside a git repository, ensures .env is listed in that repository's
    .gitignore.  Outside a repository no .gitignore is created or modified:
    a per-user config directory is not a project.

    Args:
        key: Environment variable name.
        value: Value to set.
        path: Path to .env file. If None, uses .env in current directory.
    """
    if path is None:
        path = Path.cwd() / ".env"

    path.parent.mkdir(parents=True, exist_ok=True)

    # Only a real git repository has a .gitignore we own.  In particular the
    # per-user config directory must not sprout one.
    git_root = _find_git_root(Path(path).parent)
    if git_root is not None:
        gitignore_path = git_root / ".gitignore"
        gitignore_lines = []
        if gitignore_path.exists():
            with open(gitignore_path, "r", encoding="utf-8") as f:
                gitignore_lines = f.read().splitlines()

        if ".env" not in gitignore_lines:
            with open(gitignore_path, "a", encoding="utf-8") as f:
                if gitignore_lines and not gitignore_lines[-1]:
                    f.write("\n")
                f.write(".env\n")

    # Read existing .env content
    existing_lines = []
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            existing_lines = f.read().splitlines()

    # Update or add the key
    updated_lines = []
    key_found = False
    for line in existing_lines:
        if line.strip().startswith(f"{key}="):
            updated_lines.append(f"{key}={value}")
            key_found = True
        else:
            updated_lines.append(line)

    if not key_found:
        updated_lines.append(f"{key}={value}")

    # Write back
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(updated_lines))
        if updated_lines and not updated_lines[-1].endswith("\n"):
            f.write("\n")


def redact_secrets(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return a copy of config with secrets redacted.

    Redacts API keys and other sensitive values.

    Args:
        config: Configuration dictionary.

    Returns:
        Configuration dictionary with secrets replaced by "*****".
    """
    result = json.loads(json.dumps(config))  # Deep copy

    # Redact api_key_env values (they point to env vars, not the keys themselves)
    if "provider" in result and isinstance(result["provider"], dict):
        if "api_key_env" in result["provider"] and result["provider"]["api_key_env"]:
            result["provider"]["api_key_env"] = "*****"

    return result
