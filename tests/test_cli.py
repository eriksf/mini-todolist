"""CLI tests: commands are driven through main(), output checked with capsys."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import mini_todolist
from mini_todolist.cli import format_table, main
from mini_todolist.models import Todo
from mini_todolist.storage import load_todos

HEADER = "id,description,priority,status\n"


def run(csv_path: Path, *argv: str) -> int:
    return main(["--path", str(csv_path), *argv])


def test_package_reexports_public_api() -> None:
    assert mini_todolist.main is main
    assert mini_todolist.Todo is Todo
    assert mini_todolist.load_todos is load_todos
    for name in mini_todolist.__all__:
        assert hasattr(mini_todolist, name)


# --- format_table ---------------------------------------------------------


def test_format_table_aligns_columns() -> None:
    table = format_table(
        [Todo(1, "short", "high"), Todo(10, "longer one", "low", "done")]
    )
    assert table.splitlines() == [
        "ID  Status  Priority  Description",
        "--  ------  --------  -----------",
        " 1  open    high      short",
        "10  done    low       longer one",
    ]


# --- commands: happy paths ------------------------------------------------


def test_add_defaults_to_low_priority(
    csv_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(csv_path, "add", "Write slides") == 0
    assert capsys.readouterr().out == "Added #1: Write slides (low)\n"
    assert load_todos(csv_path) == [Todo(1, "Write slides", "low", "open")]


def test_add_with_priority_and_incrementing_ids(csv_path: Path) -> None:
    run(csv_path, "add", "first")
    run(csv_path, "add", "second", "--priority", "high")
    todos = load_todos(csv_path)
    assert [(t.id, t.priority) for t in todos] == [(1, "low"), (2, "high")]


def test_list_empty(csv_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(csv_path, "list") == 0
    assert capsys.readouterr().out == "No todos.\n"


def test_list_sorted_by_priority_then_id(
    csv_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(csv_path, "add", "low one", "-p", "low")
    run(csv_path, "add", "high one", "-p", "high")
    run(csv_path, "add", "medium one", "-p", "medium")
    run(csv_path, "add", "high two", "-p", "high")
    capsys.readouterr()

    assert run(csv_path, "list") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["ID", "Status", "Priority", "Description"]
    descriptions = [line.split(maxsplit=3)[3] for line in lines[2:]]
    assert descriptions == ["high one", "high two", "medium one", "low one"]


def test_priority_changes_item(
    csv_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(csv_path, "add", "task")
    capsys.readouterr()
    assert run(csv_path, "priority", "1", "medium") == 0
    assert capsys.readouterr().out == "Set #1 priority to medium\n"
    assert load_todos(csv_path)[0].priority == "medium"


def test_done_and_reopen(csv_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(csv_path, "add", "task")
    capsys.readouterr()

    assert run(csv_path, "done", "1") == 0
    assert capsys.readouterr().out == "Marked #1 as done\n"
    assert load_todos(csv_path)[0].status == "done"

    assert run(csv_path, "reopen", "1") == 0
    assert capsys.readouterr().out == "Reopened #1\n"
    assert load_todos(csv_path)[0].status == "open"


# --- errors ---------------------------------------------------------------


@pytest.mark.parametrize(
    "argv", [("priority", "5", "high"), ("done", "5"), ("reopen", "5")]
)
def test_unknown_id_returns_error(
    csv_path: Path, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...]
) -> None:
    run(csv_path, "add", "task")
    capsys.readouterr()
    assert run(csv_path, *argv) == 1
    captured = capsys.readouterr()
    assert captured.err == "error: No todo with id 5\n"
    assert captured.out == ""


def test_invalid_priority_rejected_by_argparse(csv_path: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        run(csv_path, "add", "task", "-p", "urgent")
    assert exc.value.code == 2


@pytest.mark.parametrize("description", ["", "   ", "\t\n"])
def test_add_rejects_blank_description(
    csv_path: Path, capsys: pytest.CaptureFixture[str], description: str
) -> None:
    assert run(csv_path, "add", description) == 1
    assert capsys.readouterr().err == "error: description must not be empty\n"
    assert not csv_path.exists()


def test_add_strips_description(csv_path: Path) -> None:
    run(csv_path, "add", "  padded  ")
    assert load_todos(csv_path)[0].description == "padded"


# --- CSV does not exist yet -----------------------------------------------


def test_commands_on_missing_csv(
    csv_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(csv_path, "list") == 0
    assert "No todos." in capsys.readouterr().out
    assert not csv_path.exists()  # listing must not create the file

    assert run(csv_path, "done", "1") == 1
    assert "No todo with id 1" in capsys.readouterr().err
    assert not csv_path.exists()

    assert run(csv_path, "add", "first") == 0  # add creates it
    assert csv_path.exists()


# --- storage errors surface cleanly through every command -----------------


@pytest.mark.parametrize("command", [("list",), ("add", "x"), ("done", "1")])
def test_malformed_csv_reported_cleanly_by_every_command(
    csv_path: Path, capsys: pytest.CaptureFixture[str], command: tuple[str, ...]
) -> None:
    original = f"{HEADER}1,task,urgent,open\n"
    csv_path.write_text(original)
    assert run(csv_path, *command) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ")
    assert "invalid priority 'urgent'" in captured.err
    assert captured.out == ""
    assert csv_path.read_text() == original  # file left untouched


def test_non_utf8_file_reported_cleanly(
    csv_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    csv_path.write_bytes(HEADER.encode() + b"1,caf\xe9,low,open\n")
    assert run(csv_path, "list") == 1
    assert "not valid UTF-8" in capsys.readouterr().err


def test_directory_as_path_reported_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "list") == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ")
    assert "Traceback" not in captured.err


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permissions")
def test_unwritable_directory_reported_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    try:
        assert run(locked / "todos.csv", "add", "x") == 1
        assert capsys.readouterr().err.startswith("error: ")
    finally:
        locked.chmod(0o755)


# --- running the module directly ------------------------------------------


def test_module_runs_with_dash_m(csv_path: Path) -> None:
    def cli(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "mini_todolist.cli", "--path", str(csv_path), *args],
            capture_output=True,
            text=True,
        )

    assert cli("add", "via module").returncode == 0
    assert "via module" in cli("list").stdout
    failure = cli("done", "99")
    assert failure.returncode == 1  # main()'s return value becomes the exit code
    assert "No todo with id 99" in failure.stderr


# --- end-to-end through the installed script ------------------------------


def test_cli_script_end_to_end(csv_path: Path) -> None:
    def cli(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["uv", "run", "mini-todolist", "--path", str(csv_path), *args],
            capture_output=True,
            text=True,
        )

    assert cli("add", "ship it", "-p", "high").returncode == 0
    result = cli("list")
    assert result.returncode == 0
    assert "ship it" in result.stdout

    failure = cli("done", "99")
    assert failure.returncode == 1
    assert "No todo with id 99" in failure.stderr
