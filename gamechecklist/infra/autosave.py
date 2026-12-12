"""Rolling daily backups. (Autosave itself is every write committing at once.)"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path


class BackupManager:
    def __init__(self, db_path: Path, backup_dir: Path | None = None, keep: int = 7):
        self.db_path = Path(db_path)
        self.backup_dir = Path(backup_dir) if backup_dir else self.db_path.parent / "backups"
        self.keep = keep

    def _target(self, day: date) -> Path:
        return self.backup_dir / f"{self.db_path.stem}-{day.isoformat()}.db"

    def backup_if_needed(self, today: date) -> Path | None:
        """Copy the database once per calendar day. Returns the new file or None."""
        target = self._target(today)
        if target.exists() or not self.db_path.exists():
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        src = sqlite3.connect(self.db_path)
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        tmp.replace(target)
        self._rotate()
        return target

    def _rotate(self) -> None:
        files = sorted(self.backup_dir.glob(f"{self.db_path.stem}-*.db"))
        for old in files[: max(0, len(files) - self.keep)]:
            old.unlink(missing_ok=True)
