"""Saved specifications: one library per test, deactivate hides a line."""

from __future__ import annotations

import pytest

from services.test_specifications import (
    add_specification,
    deactivate_specification,
    list_active_specifications,
)


class _Row:
    def __init__(self, row_id: int, test_key: str, text: str, active: bool = True):
        self.id = row_id
        self.test_key = test_key
        self.text = text
        self.active = active


class _Cursor:
    def __init__(self, state: dict):
        self.state = state
        self.sql = ""
        self.params: tuple = ()
        self.rowcount = 0

    @property
    def rows(self) -> list[_Row]:
        return self.state["rows"]

    def execute(self, sql, params=None):
        self.sql = " ".join(sql.split())
        self.params = tuple(params or ())
        self.rowcount = 0
        if self.sql.startswith("INSERT"):
            key, text = self.params
            self.rows.append(_Row(self.state["next_id"], key, text))
            self.state["next_id"] += 1
            self.rowcount = 1
            return
        if self.sql.startswith("UPDATE"):
            key, text = self.params
            needle = text.strip().lower()
            for row in self.rows:
                if (
                    row.active
                    and row.test_key == key
                    and row.text.strip().lower() == needle
                ):
                    row.active = False
                    self.rowcount += 1

    def fetchall(self):
        key = self.params[0]
        matched = [row for row in self.rows if row.active and row.test_key == key]
        matched.sort(key=lambda row: row.id)
        return [(row.text,) for row in matched]

    def fetchone(self):
        key, text = self.params
        needle = text.strip().lower()
        for row in self.rows:
            if (
                row.active
                and row.test_key == key
                and row.text.strip().lower() == needle
            ):
                return (row.id,)
        return None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _Conn:
    def __init__(self, state: dict):
        self._cursor = _Cursor(state)

    def cursor(self):
        return self._cursor

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _install(monkeypatch) -> None:
    state = {"rows": [], "next_id": 1}
    monkeypatch.setattr(
        "services.test_specifications.get_db",
        lambda: _Conn(state),
    )


def test_blank_specification_is_rejected(monkeypatch):
    _install(monkeypatch)
    with pytest.raises(ValueError, match="required"):
        add_specification("moisture", "   ")


def test_specification_is_saved_once_per_test(monkeypatch):
    _install(monkeypatch)
    assert add_specification("moisture", "  Not more than 7 % ") == "Not more than 7 %"
    assert add_specification("moisture", "not more than 7 %") == "not more than 7 %"
    assert list_active_specifications("moisture") == ["Not more than 7 %"]
    add_specification("ash", "Not more than 5 %")
    assert list_active_specifications("ash") == ["Not more than 5 %"]
    assert list_active_specifications("moisture") == ["Not more than 7 %"]


def test_deactivate_hides_the_line_and_keeps_the_test(monkeypatch):
    _install(monkeypatch)
    add_specification("moisture", "Not more than 7 %")
    add_specification("moisture", "Not more than 10 %")
    deactivate_specification("moisture", "  not more than 7 % ")
    assert list_active_specifications("moisture") == ["Not more than 10 %"]
    add_specification("moisture", "Not more than 7 %")
    assert list_active_specifications("moisture") == [
        "Not more than 10 %",
        "Not more than 7 %",
    ]


def test_deactivate_missing_specification_is_rejected(monkeypatch):
    _install(monkeypatch)
    with pytest.raises(ValueError, match="not saved"):
        deactivate_specification("moisture", "Absent")
