"""Tests for mini_todolist.storage: CSV loading, validation and atomic saving."""

from pathlib import Path

import pytest

from mini_todolist.models import Todo, TodoError
from mini_todolist.storage import load_todos, save_todos

HEADER = "id,description,priority,status\n"


# --- roundtrip ------------------------------------------------------------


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


# --- malformed CSV --------------------------------------------------------
# load_todos validates the file and raises TodoError with the path and, for
# rows, the line number.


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


# --- encoding -------------------------------------------------------------


def test_bom_is_tolerated(csv_path: Path) -> None:
    csv_path.write_bytes(b"\xef\xbb\xbf" + f"{HEADER}1,a,low,open\n".encode())
    assert load_todos(csv_path) == [Todo(1, "a", "low", "open")]


def test_non_ascii_roundtrip_is_utf8(csv_path: Path) -> None:
    save_todos(csv_path, [Todo(1, "café 日本語", "low")])
    assert "café 日本語" in csv_path.read_text(encoding="utf-8")
    assert load_todos(csv_path)[0].description == "café 日本語"


def test_non_utf8_file_raises_todo_error(csv_path: Path) -> None:
    csv_path.write_bytes(HEADER.encode() + b"1,caf\xe9,low,open\n")
    with pytest.raises(TodoError, match="not valid UTF-8"):
        load_todos(csv_path)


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
