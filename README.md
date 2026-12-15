# mini-todolist

A minimal todo list CLI that stores items in a CSV file (`~/.mini-todolist.csv` by default).

## Usage

```sh
uv run mini-todolist add "Write slides" --priority high   # priority: high|medium|low (default low)
uv run mini-todolist list                                 # sorted high -> medium -> low
uv run mini-todolist priority 2 medium                    # change priority of item #2
uv run mini-todolist done 1                               # mark item #1 done
uv run mini-todolist reopen 1                             # mark item #1 open again
uv run mini-todolist --path ./todos.csv list              # use a different CSV file
```

## Development

### Prerequisites

- [uv](https://docs.astral.sh/uv/) for managing Python, dependencies, and the virtual environment (use it instead of `pip` or `python` directly)
- Python 3.14+, which uv can install for you: `uv python install 3.14`

If you use Claude Code, the project's `dev-env-preflight` skill checks git, the GitHub CLI, uv, and Python 3.14 for you. Ask it "is my setup OK?".

### Setup

```sh
git clone git@github.com:eriksf/mini-todolist.git
cd mini-todolist
uv sync    # creates .venv and installs the package plus dev tools (pytest, ruff)
```

### Project layout

```
src/mini_todolist/
  models.py    # Todo dataclass, TodoError, constants, pure helpers (find_todo, next_id, sort_todos)
  storage.py   # CSV load (with validation) and atomic save
  cli.py       # argparse commands, table formatting, main() entry point
tests/
  conftest.py       # shared fixtures
  test_models.py    # unit tests for models
  test_storage.py   # CSV loading/validation/atomic-write tests
  test_cli.py       # command tests via main(), plus an end-to-end test
```

Dependencies point one way: `cli` -> `storage` -> `models`.

### Testing

Tests live in `tests/` (one file per module) and run with pytest:

```sh
uv run pytest                                      # run the whole suite
uv run pytest tests/test_cli.py -k "test_name"     # run a single test
```

Use the `--path` flag in tests so they write to a temporary CSV rather than `~/.mini-todolist.csv`.

### Linting and formatting

```sh
uv run ruff check     # lint
uv run ruff format    # auto-format
```
