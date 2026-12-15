"""CSV persistence: validated loading and atomic saving of todos."""

import csv
import os
import tempfile
from dataclasses import asdict
from pathlib import Path

from mini_todolist.models import FIELDS, PRIORITIES, STATUSES, Todo, TodoError

DEFAULT_PATH = Path.home() / ".mini-todolist.csv"


def load_todos(path: Path) -> list[Todo]:
    """Read all todos from the CSV at `path`; a missing file means no todos."""
    if not path.exists():
        return []
    try:
        # utf-8-sig tolerates the BOM that Excel adds.
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None:  # completely empty file
                return []
            missing = [name for name in FIELDS if name not in reader.fieldnames]
            if missing:
                raise TodoError(f"{path}: missing column(s): {', '.join(missing)}")
            extra = [name for name in reader.fieldnames if name not in FIELDS]
            if extra:
                raise TodoError(f"{path}: unexpected column(s): {', '.join(extra)}")
            todos: list[Todo] = []
            seen: dict[int, int] = {}  # id -> line it first appeared on
            for row in reader:
                todo = _parse_row(path, reader.line_num, row)
                if todo.id in seen:
                    raise TodoError(
                        f"{path}: line {reader.line_num}: duplicate id {todo.id} "
                        f"(first used on line {seen[todo.id]})"
                    )
                seen[todo.id] = reader.line_num
                todos.append(todo)
            return todos
    except UnicodeDecodeError:
        raise TodoError(f"{path}: file is not valid UTF-8 text") from None


def _parse_row(path: Path, line: int, row: dict[str, str | None]) -> Todo:
    """Validate one CSV row and convert it to a Todo, or raise TodoError."""

    def fail(problem: str) -> TodoError:
        return TodoError(f"{path}: line {line}: {problem}")

    if None in row:  # DictReader collects surplus fields under the None key
        raise fail("row has too many fields")
    if any(row[name] is None for name in FIELDS):
        raise fail("row has too few fields")
    try:
        todo_id = int(row["id"])  # type: ignore[arg-type]
    except ValueError:
        raise fail(f"invalid id {row['id']!r}") from None
    if row["priority"] not in PRIORITIES:
        raise fail(f"invalid priority {row['priority']!r}")
    if row["status"] not in STATUSES:
        raise fail(f"invalid status {row['status']!r}")
    return Todo(
        id=todo_id,
        description=row["description"],  # type: ignore[arg-type]
        priority=row["priority"],  # type: ignore[arg-type]
        status=row["status"],  # type: ignore[arg-type]
    )


def save_todos(path: Path, todos: list[Todo]) -> None:
    """Write all todos to the CSV at `path`, replacing its contents.

    The data goes to a temporary file in the same directory which is then
    renamed over `path`, so a crash mid-write never leaves a truncated CSV.
    """
    target = path.resolve()  # write through a symlink instead of replacing it
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        newline="",
        encoding="utf-8",
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
        delete=False,
    ) as f:
        tmp = Path(f.name)
        try:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            for todo in todos:
                writer.writerow(asdict(todo))
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
