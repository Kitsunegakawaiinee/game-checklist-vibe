import json

import pytest

from gamechecklist import config
from gamechecklist.config import ConfigError, resolve_db_path


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_default_when_nothing_set(tmp_path):
    assert resolve_db_path(env={}, config_file=tmp_path / "none.json") == config.DEFAULT_DB_FILE


def test_config_file_used(tmp_path):
    cfg = write(tmp_path / "c.json", json.dumps({"db_path": str(tmp_path / "x" / "my.db")}))
    assert resolve_db_path(env={}, config_file=cfg) == tmp_path / "x" / "my.db"


def test_relative_path_is_relative_to_config_file(tmp_path):
    cfg = write(tmp_path / "c.json", '{"db_path": "data/my.db"}')
    assert resolve_db_path(env={}, config_file=cfg) == tmp_path / "data" / "my.db"


def test_tilde_and_env_vars_expand(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("MYDIR", str(tmp_path / "games"))
    cfg = write(tmp_path / "c.json", '{"db_path": "$MYDIR/a.db"}')
    assert resolve_db_path(env={}, config_file=cfg) == tmp_path / "games" / "a.db"
    cfg = write(tmp_path / "c.json", '{"db_path": "~/b.db"}')
    assert resolve_db_path(env={}, config_file=cfg) == tmp_path / "b.db"


def test_precedence_cli_then_env_then_config(tmp_path):
    cfg = write(tmp_path / "c.json", '{"db_path": "/from/config.db"}')
    env = {"GAMECHECKLIST_DB": "/from/env.db"}
    assert str(resolve_db_path("/from/cli.db", env, cfg)).endswith("cli.db")
    assert str(resolve_db_path(None, env, cfg)).endswith("env.db")
    assert str(resolve_db_path(None, {}, cfg)).endswith("config.db")


def test_config_file_location_override(tmp_path):
    assert config.config_file_path({"GAMECHECKLIST_CONFIG": str(tmp_path / "z.json")}) == tmp_path / "z.json"
    assert config.config_file_path({}) == config.DEFAULT_CONFIG_FILE


@pytest.mark.parametrize("text", ['{"db_path": "D:\\Games\\x.db"}', "not json", "[1, 2]", '{"db_path": ""}', '{"db_path": 5}'])
def test_bad_config_raises_instead_of_falling_back(tmp_path, text):
    cfg = write(tmp_path / "c.json", text)
    with pytest.raises(ConfigError):
        resolve_db_path(env={}, config_file=cfg)


def test_windows_backslash_error_has_hint(tmp_path):
    cfg = write(tmp_path / "c.json", '{"db_path": "D:\\Games\\x.db"}')
    with pytest.raises(ConfigError, match="forward slashes"):
        resolve_db_path(env={}, config_file=cfg)


def test_ensure_config_file_creates_once_and_never_overwrites(tmp_path):
    cfg = tmp_path / "sub" / "config.json"
    config.ensure_config_file(cfg)
    assert json.loads(cfg.read_text())["db_path"] == str(config.DEFAULT_DB_FILE)
    cfg.write_text('{"db_path": "/mine.db"}')
    config.ensure_config_file(cfg)
    assert json.loads(cfg.read_text())["db_path"] == "/mine.db"
