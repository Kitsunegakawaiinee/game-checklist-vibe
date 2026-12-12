from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import ConfigError, config_file_path, ensure_config_file, resolve_db_path
from .context import build_context


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Game Daily Checklist")
    parser.add_argument(
        "--db", type=Path, default=None,
        help="database file (overrides GAMECHECKLIST_DB and the config file)",
    )
    args, qt_args = parser.parse_known_args(argv)

    from PySide6.QtWidgets import QApplication, QMessageBox
    from .ui.main_window import MainWindow

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("Game Daily Checklist")
    config_file = config_file_path()
    ensure_config_file(config_file)
    try:
        db_path = resolve_db_path(args.db, config_file=config_file)
    except ConfigError as exc:
        QMessageBox.critical(None, "Game Daily Checklist: config error", str(exc))
        return 2
    ctx = build_context(db_path)
    window = MainWindow(ctx)
    window.show()
    return app.exec()
