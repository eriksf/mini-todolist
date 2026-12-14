"""Tests for mini_todolist: unit tests for core logic, CLI tests via main()."""

import subprocess
from pathlib import Path

import pytest

from mini_todolist import Todo, TodoError, find_todo, load_todos, main, save_todos


@pytest.fixture
def csv_path(tmp_path: Path) -> Path:
    """A CSV location inside tmp_path; the file does not exist yet."""
    return tmp_path / "todos.csv"


def run(csv_path: Path, *argv: str) -> int:
    return main(["--path", str(csv_path), *argv])


# --- core logic -----------------------------------------------------------


def test_load_missing_file_returns_empty(csv_path: Path) -> None:
    assert load_todos(csv_path) == []


def test_save_then_load_roundtrip(csv_path: Path) -> None:
    todos = [Todo(1, "a, with comma", "high"), Todo(2, 'say "hi"', "low", "done")]
    save_todos(csv_path, todos)
    assert load_todos(csv_path) == todos


def test_save_creates_parent_directories(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "dir" / "todos.csv"
    save_todos(path, [Todo(1, "x", "low")])
    assert path.exists()


def test_find_todo_unknown_id_raises() -> None:
    with pytest.raises(TodoError, match="No todo with id 9"):
        find_todo([Todo(1, "x", "low")], 9)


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


# --- malformed CSV --------------------------------------------------------
# load_todos validates the file and raises TodoError (reported by main() as
# "error: ...", exit code 1) with the path and, for rows, the line number.

HEADER = "id,description,priority,status\n"


def test_empty_file_means_no_todos(csv_path: Path) -> None:
    csv_path.write_text("")
    assert load_todos(csv_path) == []


def test_header_only_means_no_todos(csv_path: Path) -> None:
    csv_path.write_text(HEADER)
    assert load_todos(csv_path) == []


def test_missing_column_raises(csv_path: Path) -> None:
    csv_path.write_text("id,description,priority\n1,task,high\n")
    with pytest.raises(TodoError, match=r"missing column\(s\): status"):
        load_todos(csv_path)


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("abc,task,high,open", "invalid id 'abc'"),
        ("1,task,urgent,open", "invalid priority 'urgent'"),
        ("1,task,high,pending", "invalid status 'pending'"),
        ("1,task", "too few fields"),
    ],
)
def test_bad_row_raises_with_line_number(
    csv_path: Path, row: str, problem: str
) -> None:
    csv_path.write_text(f"{HEADER}2,ok,low,open\n{row}\n")
    with pytest.raises(TodoError, match=rf"line 3: .*{problem}"):
        load_todos(csv_path)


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
