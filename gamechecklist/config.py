"""Where the database lives.

Precedence (first match wins):
  1. --db PATH on the command line
  2. GAMECHECKLIST_DB environment variable
  3. "db_path" in the config file
  4. ~/.gamechecklist/checklist.db

The config file is ~/.gamechecklist/config.json (override with the
GAMECHECKLIST_CONFIG environment variable). It is created on first run.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

APP_DIR = Path.home() / ".gamechecklist"
DEFAULT_CONFIG_FILE = APP_DIR / "config.json"
DEFAULT_DB_FILE = APP_DIR / "checklist.db"


class ConfigError(Exception):
    """Config file is unreadable. Shown to the user; we never silently fall
    back, because that would open an empty database and look like data loss."""


def config_file_path(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    override = env.get("GAMECHECKLIST_CONFIG")
    return Path(override).expanduser() if override else DEFAULT_CONFIG_FILE


def load_config(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Cannot read {path}:\n{exc}\n\n"
            "On Windows write paths with forward slashes (D:/Games/checklist.db) "
            "or doubled backslashes (D:\\\\Games\\\\checklist.db)."
        ) from exc
    except OSError as exc:
        raise ConfigError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f'{path} must contain a JSON object like {{"db_path": "..."}}.')
    return data


def ensure_config_file(path: Path) -> None:
    """Create a starter config so the user can find and edit it. Never overwrites."""
    if path.exists():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"db_path": str(DEFAULT_DB_FILE)}, indent=2) + "\n", encoding="utf-8"
        )
    except OSError:
        pass  # read-only home etc.: the defaults still work


def _expand(value: str, base: Path | None = None) -> Path:
    p = Path(os.path.expandvars(value)).expanduser()
    if not p.is_absolute() and base is not None:
        p = base / p          # relative paths in the config are relative to the config file
    return p


def resolve_db_path(
    cli_db: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    config_file: Path | None = None,
) -> Path:
    env = os.environ if env is None else env
    if cli_db:
        return _expand(str(cli_db))
    if env.get("GAMECHECKLIST_DB"):
        return _expand(env["GAMECHECKLIST_DB"])
    config_file = config_file or config_file_path(env)
    value = load_config(config_file).get("db_path")
    if value is not None:
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f'"db_path" in {config_file} must be a non-empty text path.')
        return _expand(value.strip(), config_file.parent)
    return DEFAULT_DB_FILE
