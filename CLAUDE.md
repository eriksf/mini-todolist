# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Project Guidelines

## Tech Stack & Tooling

- **Python:** 3.14+
- **Package & Environment Management:** `uv` only. Never use `pip`, `poetry`, or raw `python` commands.
- **Testing:** `pytest`
- **Project Layout:** `src/` layout with package entry points defined under `[project.scripts]` in `pyproject.toml`.

## Common Commands

- Add runtime dependency: `uv add <package>`
- Add dev dependency: `uv add --dev <package>`
- Run CLI locally: `uv run <cli-command-name>`
- Run test suite: `uv run pytest`
- Run single test: `uv run pytest tests/test_file.py -k "test_name"`
- Lint / format: `uv run ruff check` / `uv run ruff format` (rules: E, F, I, B, UP; E501 ignored)

## Code & CLI Conventions

- **Type Annotations:** Required on all function signatures. Use modern built-in generics (`list[...]`, `dict[...]`, `X | None`) rather than legacy `typing` imports.
- **Standard Library First:** Prefer `pathlib.Path` over `os.path`, and `subprocess.run(..., check=True)` over `os.system`. Use third-party packages only when necessary.
- **Testing:**
  - Place all tests in `tests/`.
  - Write unit tests for core logic and integration tests for CLI flags/outputs (using `subprocess` or framework test runners).
  - Always run `uv run pytest` and verify all tests pass before considering a task complete.

## Architecture

The package `src/mini_todolist/` is split into three modules with one-way dependencies: `cli` -> `storage` -> `models`. The `mini-todolist` script points at `mini_todolist.cli:main`. Todos live in a CSV file (`--path`, default `~/.mini-todolist.csv`). `__init__.py` only re-exports the public API (`Todo`, `TodoError`, `load_todos`, `save_todos`, `main`).

- **`models.py`** (no I/O): `Todo` dataclass, `TodoError`, the constants `PRIORITIES`/`PRIORITY_RANK`/`STATUSES`/`FIELDS`, and pure helpers `find_todo`, `next_id` (`max(existing id) + 1`) and `sort_todos`. Put new business logic here so it can be tested without files or argparse.
- **`storage.py`**: `DEFAULT_PATH`, `load_todos` (with row validation in `_parse_row`) and `save_todos`. Knows nothing about argparse or printing.
- **`cli.py`**: `cmd_*` handlers, `set_status`, `format_table`, `build_parser`, `main`. Owns all printing.
- **Persistence:** every command does a full `load_todos` -> mutate -> `save_todos` cycle; there is no in-memory state or partial update. A missing file means an empty list.
- **Commands:** each subcommand is a `cmd_*(args)` function wired up via `set_defaults(func=...)` in `build_parser()`. `done` and `reopen` share `set_status`.
- **Errors:** raise `TodoError` for user-facing failures; `main()` catches it, prints `error: ...` to stderr, and returns exit code 1. `main(argv)` accepts an argv list and returns an int, so tests can call it directly instead of spawning a subprocess.
- **Priorities:** `PRIORITIES` order (high, medium, low) defines sort rank in `sort_todos` (used by `list`).

## Notes

- Tests mirror the modules: `tests/test_models.py` (pure logic), `tests/test_storage.py` (CSV loading, validation, atomic writes), `tests/test_cli.py` (commands via `main(["--path", <tmp csv>, ...])` checked with `capsys`, plus one end-to-end test that shells out to `uv run mini-todolist`). The shared `csv_path` fixture is in `tests/conftest.py`. Always pass `--path` with a `tmp_path` file so tests never touch the real `~/.mini-todolist.csv`.
- `load_todos` (in `storage.py`) validates the CSV and raises `TodoError` naming the file and line: required columns present and no unexpected ones, no short or surplus fields, integer id, no duplicate ids, priority in `PRIORITIES`, status in `STATUSES`. Files are read as `utf-8-sig` (tolerates Excel's BOM) and written as `utf-8`; non-UTF-8 files are a `TodoError`. `main()` also turns `OSError` (directory as path, permission denied) into `error: ...`. Every command therefore exits 1 with a clean message and leaves a bad file untouched. Keep the malformed-CSV tests in `tests/test_storage.py` (and the clean-reporting tests in `tests/test_cli.py`) in sync when changing validation.
- `save_todos` (in `storage.py`) writes atomically (temp file in the same directory, fsync, then `Path.replace`), resolving symlinks first. It prevents truncated files but does not lock, so two simultaneous runs can still overwrite each other's changes.
- `add` (`cmd_add` in `cli.py`) strips the description and rejects empty or whitespace-only ones.
- A missing CSV is treated as empty; only `add` creates the file (`list`/`done`/etc. do not).
- `pyproject.toml` pytest `addopts` already enables verbose output and coverage (`--cov=mini_todolist`).
- `.claude/settings.json` has a PostToolUse hook that runs `ruff check --fix` and `ruff format` after every Edit/Write, so files may be reformatted under you.
