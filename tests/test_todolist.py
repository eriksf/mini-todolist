"""Tests for mini_todolist: unit tests for core logic, CLI tests via main()."""

import os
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


# --- extra columns, duplicate ids, encoding -------------------------------


def test_extra_column_rejected_not_dropped(csv_path: Path) -> None:
    csv_path.write_text("id,description,priority,status,notes\n1,a,low,open,hi\n")
    with pytest.raises(TodoError, match=r"unexpected column\(s\): notes"):
        load_todos(csv_path)


def test_extra_field_in_row_rejected(csv_path: Path) -> None:
    csv_path.write_text(f"{HEADER}1,a,low,open,surplus\n")
    with pytest.raises(TodoError, match="line 2: row has too many fields"):
        load_todos(csv_path)


def test_duplicate_id_rejected_with_both_lines(csv_path: Path) -> None:
    csv_path.write_text(f"{HEADER}1,a,low,open\n2,b,low,open\n1,c,low,open\n")
    with pytest.raises(
        TodoError, match=r"line 4: duplicate id 1 \(first used on line 2\)"
    ):
        load_todos(csv_path)


def test_bom_is_tolerated(csv_path: Path) -> None:
    csv_path.write_bytes(b"\xef\xbb\xbf" + f"{HEADER}1,a,low,open\n".encode())
    assert load_todos(csv_path) == [Todo(1, "a", "low", "open")]


def test_non_ascii_roundtrip_is_utf8(csv_path: Path) -> None:
    save_todos(csv_path, [Todo(1, "café 日本語", "low")])
    assert "café 日本語" in csv_path.read_text(encoding="utf-8")
    assert load_todos(csv_path)[0].description == "café 日本語"


def test_non_utf8_file_reported_cleanly(
    csv_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    csv_path.write_bytes(HEADER.encode() + b"1,caf\xe9,low,open\n")
    assert run(csv_path, "list") == 1
    assert "not valid UTF-8" in capsys.readouterr().err


# --- I/O errors -----------------------------------------------------------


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


# --- atomic writes --------------------------------------------------------


def test_failed_save_keeps_original_and_leaves_no_temp_files(
    csv_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    save_todos(csv_path, [Todo(1, "keep me", "high")])
    original = csv_path.read_text()

    def boom(self: Path, target: Path) -> None:
        raise OSError("disk exploded")

    monkeypatch.setattr(Path, "replace", boom)
    with pytest.raises(OSError, match="disk exploded"):
        save_todos(csv_path, [Todo(1, "new", "low")])
    monkeypatch.undo()

    assert csv_path.read_text() == original
    assert list(csv_path.parent.iterdir()) == [csv_path]


def test_error_while_writing_keeps_original(csv_path: Path) -> None:
    save_todos(csv_path, [Todo(1, "keep me", "high")])
    original = csv_path.read_text()

    class Unwritable:
        def __str__(self) -> str:
            raise RuntimeError("boom")

    bad = Todo(2, Unwritable(), "low")  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="boom"):
        save_todos(csv_path, [Todo(1, "ok", "low"), bad])
    assert csv_path.read_text() == original
    assert list(csv_path.parent.iterdir()) == [csv_path]


def test_save_writes_through_symlink(tmp_path: Path) -> None:
    real = tmp_path / "real.csv"
    link = tmp_path / "link.csv"
    link.symlink_to(real)
    save_todos(link, [Todo(1, "x", "low")])
    assert link.is_symlink()
    assert load_todos(real) == [Todo(1, "x", "low")]


# --- empty descriptions ---------------------------------------------------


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
