"""Data model and pure todo-list logic (no file or terminal I/O)."""

from dataclasses import dataclass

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


def find_todo(todos: list[Todo], todo_id: int) -> Todo:
    """Return the todo with `todo_id`, or raise TodoError."""
    for todo in todos:
        if todo.id == todo_id:
            return todo
    raise TodoError(f"No todo with id {todo_id}")


def next_id(todos: list[Todo]) -> int:
    """Return the id for a new todo: one more than the highest existing id."""
    return max((t.id for t in todos), default=0) + 1


def sort_todos(todos: list[Todo]) -> list[Todo]:
    """Return todos ordered by priority (high first), then by id."""
    return sorted(todos, key=lambda t: (PRIORITY_RANK[t.priority], t.id))
