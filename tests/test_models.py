"""Unit tests for mini_todolist.models: pure logic, no files involved."""

import pytest

from mini_todolist.models import Todo, TodoError, find_todo, next_id, sort_todos


def test_todo_defaults_to_open() -> None:
    assert Todo(1, "x", "low").status == "open"


def test_find_todo_returns_match() -> None:
    todos = [Todo(1, "a", "low"), Todo(2, "b", "high")]
    assert find_todo(todos, 2) is todos[1]


def test_find_todo_unknown_id_raises() -> None:
    with pytest.raises(TodoError, match="No todo with id 9"):
        find_todo([Todo(1, "x", "low")], 9)


def test_next_id_empty_list_starts_at_one() -> None:
    assert next_id([]) == 1


def test_next_id_is_max_plus_one_even_with_gaps() -> None:
    todos = [Todo(1, "a", "low"), Todo(7, "b", "low"), Todo(3, "c", "low")]
    assert next_id(todos) == 8


def test_sort_todos_by_priority_then_id() -> None:
    todos = [
        Todo(1, "low one", "low"),
        Todo(2, "high one", "high"),
        Todo(3, "medium one", "medium"),
        Todo(4, "high two", "high"),
    ]
    assert [t.id for t in sort_todos(todos)] == [2, 4, 3, 1]


def test_sort_todos_does_not_mutate_input() -> None:
    todos = [Todo(1, "a", "low"), Todo(2, "b", "high")]
    sort_todos(todos)
    assert [t.id for t in todos] == [1, 2]
