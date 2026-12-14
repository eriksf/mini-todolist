"""A minimal todo list command-line tool backed by a CSV file."""

import argparse
import csv
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_PATH = Path.home() / ".mini-todolist.csv"
PRIORITIES = ("high", "medium", "low")
PRIORITY_RANK = {name: rank for rank, name in enumerate(PRIORITIES)}
STATUSES = ("open", "done")
FIELDS = ("id", "description", "priority", "status")


class TodoError(Exception):
    """Raised for user-facing errors such as an unknown todo id."""


@dataclass
class Todo:
    id: int
    description: str
    priority: str
    status: str = "open"


def load_todos(path: Path) -> list[Todo]:
    """Read all todos from the CSV at `path`; a missing file means no todos."""
    if not path.exists():
        return []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:  # completely empty file
            return []
        missing = [name for name in FIELDS if name not in reader.fieldnames]
        if missing:
            raise TodoError(f"{path}: missing column(s): {', '.join(missing)}")
        return [_parse_row(path, reader.line_num, row) for row in reader]


def _parse_row(path: Path, line: int, row: dict[str, str | None]) -> Todo:
    """Validate one CSV row and convert it to a Todo, or raise TodoError."""

    def fail(problem: str) -> TodoError:
        return TodoError(f"{path}: line {line}: {problem}")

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
    """Write all todos to the CSV at `path`, replacing its contents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for todo in todos:
            writer.writerow(asdict(todo))


def find_todo(todos: list[Todo], todo_id: int) -> Todo:
    """Return the todo with `todo_id`, or raise TodoError."""
    for todo in todos:
        if todo.id == todo_id:
            return todo
    raise TodoError(f"No todo with id {todo_id}")


def cmd_add(args: argparse.Namespace) -> None:
    todos = load_todos(args.path)
    next_id = max((t.id for t in todos), default=0) + 1
    todo = Todo(id=next_id, description=args.description, priority=args.priority)
    todos.append(todo)
    save_todos(args.path, todos)
    print(f"Added #{todo.id}: {todo.description} ({todo.priority})")


def cmd_list(args: argparse.Namespace) -> None:
    todos = load_todos(args.path)
    if not todos:
        print("No todos.")
        return
    ordered = sorted(todos, key=lambda t: (PRIORITY_RANK[t.priority], t.id))
    print(format_table(ordered))


def format_table(todos: list[Todo]) -> str:
    """Render todos as an aligned text table with a header row."""
    headers = ("ID", "Status", "Priority", "Description")
    rows = [(str(t.id), t.status, t.priority, t.description) for t in todos]
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(len(headers))]

    def line(cells: tuple[str, ...]) -> str:
        # Right-align the ID column; left-align everything else.
        parts = [
            cell.rjust(w) if i == 0 else cell.ljust(w)
            for i, (cell, w) in enumerate(zip(cells, widths))
        ]
        return "  ".join(parts).rstrip()

    separator = "  ".join("-" * w for w in widths)
    return "\n".join([line(headers), separator, *(line(r) for r in rows)])


def cmd_priority(args: argparse.Namespace) -> None:
    todos = load_todos(args.path)
    todo = find_todo(todos, args.id)
    todo.priority = args.priority
    save_todos(args.path, todos)
    print(f"Set #{todo.id} priority to {todo.priority}")


def set_status(args: argparse.Namespace, status: str) -> Todo:
    todos = load_todos(args.path)
    todo = find_todo(todos, args.id)
    todo.status = status
    save_todos(args.path, todos)
    return todo


def cmd_done(args: argparse.Namespace) -> None:
    todo = set_status(args, "done")
    print(f"Marked #{todo.id} as done")


def cmd_reopen(args: argparse.Namespace) -> None:
    todo = set_status(args, "open")
    print(f"Reopened #{todo.id}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mini-todolist", description="A minimal todo list."
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=DEFAULT_PATH,
        help=f"CSV file to store todos (default: {DEFAULT_PATH})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="add a new todo")
    p_add.add_argument("description", help="what needs doing")
    p_add.add_argument(
        "-p", "--priority", choices=PRIORITIES, default="low", help="default: low"
    )
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="list todos by descending priority")
    p_list.set_defaults(func=cmd_list)

    p_prio = sub.add_parser("priority", help="change a todo's priority")
    p_prio.add_argument("id", type=int, help="todo id")
    p_prio.add_argument("priority", choices=PRIORITIES)
    p_prio.set_defaults(func=cmd_priority)

    p_done = sub.add_parser("done", help="mark a todo as done")
    p_done.add_argument("id", type=int, help="todo id")
    p_done.set_defaults(func=cmd_done)

    p_reopen = sub.add_parser("reopen", help="mark a todo as open again")
    p_reopen.add_argument("id", type=int, help="todo id")
    p_reopen.set_defaults(func=cmd_reopen)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except TodoError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0
