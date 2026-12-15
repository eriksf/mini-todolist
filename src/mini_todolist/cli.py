"""Command-line interface: argument parsing, commands and output formatting."""

import argparse
import sys
from pathlib import Path

from mini_todolist.models import (
    PRIORITIES,
    Todo,
    TodoError,
    find_todo,
    next_id,
    sort_todos,
)
from mini_todolist.storage import DEFAULT_PATH, load_todos, save_todos


def cmd_add(args: argparse.Namespace) -> None:
    description = args.description.strip()
    if not description:
        raise TodoError("description must not be empty")
    todos = load_todos(args.path)
    todo = Todo(id=next_id(todos), description=description, priority=args.priority)
    todos.append(todo)
    save_todos(args.path, todos)
    print(f"Added #{todo.id}: {todo.description} ({todo.priority})")


def cmd_list(args: argparse.Namespace) -> None:
    todos = load_todos(args.path)
    if not todos:
        print("No todos.")
        return
    print(format_table(sort_todos(todos)))


def format_table(todos: list[Todo]) -> str:
    """Render todos as an aligned text table with a header row."""
    headers = ("ID", "Status", "Priority", "Description")
    rows = [(str(t.id), t.status, t.priority, t.description) for t in todos]
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(len(headers))]

    def line(cells: tuple[str, ...]) -> str:
        # Right-align the ID column; left-align everything else.
        parts = [
            cell.rjust(w) if i == 0 else cell.ljust(w)
            for i, (cell, w) in enumerate(zip(cells, widths, strict=True))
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
    except (TodoError, OSError) as e:  # OSError: unreadable/unwritable path
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover (exercised via subprocess in tests)
    sys.exit(main())
