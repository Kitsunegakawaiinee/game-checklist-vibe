# Game Daily Checklist

Desktop to-do list for daily games: what to clear today, what is about to reset,
and which games you keep missing. Python + SQLite + PySide6.

## Run

```bash
pip install -r requirements.txt
python -m gamechecklist
```

### Database location

On first run the app creates `~/.gamechecklist/config.json` (Windows:
`C:\Users\<you>\.gamechecklist\config.json`):

```json
{
  "db_path": "D:/Games/checklist.db"
}
```

Edit `db_path` and restart. Use forward slashes on Windows (or `\\\\`). `~` and `$ENV_VARS` are expanded,
and a relative path is relative to the config file. Backups go to a `backups/` folder beside the database.
The app does **not** move an existing database: close it and copy `checklist.db` to the new place first,
otherwise you start with an empty list. If the config file is invalid the app shows an error and
stops, rather than quietly creating a new empty database.

Order of precedence: `--db PATH` > `GAMECHECKLIST_DB` env var > `config.json` > `~/.gamechecklist/checklist.db`.
`GAMECHECKLIST_CONFIG` moves the config file itself.

Tests: `pip install -r requirements-dev.txt && pytest`
(UI smoke tests run headless; they are skipped if PySide6 is missing.)

## Using it

* **Manage tab / + buttons**: add categories, vendors and games (name, reset time in Thai time, notes).
  Archive hides a game but keeps its history; Delete removes history too.
* **Checklist**: the box cycles not checked → checked (cleared) → partial (half box) → not checked. The status button still sets Missed.
* **Focus**: only pending games (partial counts as done for now), nearest deadline first, with a countdown.
  Each row has a check block at the front: ☐ not checked / ◐ partial / ☑ checked. No vendor column.
* **Dashboard**: progress, resets in the next 3 hours, games on a missed streak,
  per-vendor rates, and a clickable heatmap (click a cell to correct any past day).
* **Reset today**: sets every game to pending for the current sheet day.
* **Next day**: moves the sheet to the next day (only after the cutoff, 07:00 Thai by default).
* Everything saves immediately; a dated backup is kept in `backups/` next to the database (last 7).

## How the day works

* The **sheet day** is a 07:00 -> 07:00 Thai-time window. At 03:00 on Apr 2 it is still Apr 1.
  It changes only when you press Reset today / Next day, never by itself.
* A game's **deadline** is its reset time inside that window (03:00 and 04:00 resets belong to the
  previous sheet day; a 07:00 reset is the end of the window).
* **Auto-missed**: a check at startup and every 30 s marks *pending* games past their deadline as
  *missed* (`source=auto`). Partial is never auto-missed and counts as "not missed".
  A status you set by hand is never overridden by the check.
* **Next day** closes the old day (still-pending games become missed), fills any whole skipped days
  as missed (setting), and opens the new day.
* **Reset today** puts everything back to pending. Games already past their reset time are marked
  missed again by the next check (the confirmation dialog tells you how many).
* A game added after its deadline has passed starts counting on the next sheet day,
  so it is not instantly marked missed.
* Reset times are plain **Thai times** you edit yourself. For US/EU-server games a reminder banner
  appears around the DST change dates; put a note on those games to remember them.

## Layout

```
gamechecklist/
  domain/       models, day_rules (sheet_day, deadline), streaks, dst   (pure, no I/O)
  repository/   interfaces (base.py) + SQLite implementation
  services/     ChecklistService, DayService, StatsService, SettingsService
  infra/        Clock (System/Fake), backups, QTimer scheduler
  ui/           PySide6 views and dialogs (call services only)
  context.py    composition root;  app.py / __main__.py  entry point
  tests/        domain, repository, service and headless UI tests
```

Swapping storage means implementing `repository/base.py`; the UI and services do not change.
The clock is injected everywhere, so day rollover is tested with `FakeClock`.
