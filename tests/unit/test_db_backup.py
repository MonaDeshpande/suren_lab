"""Backup and recovery decisions that must not depend on a live database."""

from __future__ import annotations

import sys
from pathlib import Path
from subprocess import CompletedProcess

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import db_backup_common as backup  # noqa: E402


SETTINGS = backup.DbSettings(
    host="127.0.0.1",
    port=5433,
    dbname="sls_lab",
    user="sls_user",
    password="secret",
)


def _completed(cmd: list[str], code: int = 0, stdout: bytes = b"", stderr: bytes = b""):
    return CompletedProcess(cmd, code, stdout=stdout, stderr=stderr)


def _sql_commands(calls: list[list[str]]) -> list[str]:
    found: list[str] = []
    for cmd in calls:
        if "pg_restore" in cmd:
            found.append("PG_RESTORE")
        if "psql" in cmd and "-c" in cmd:
            found.append(cmd[cmd.index("-c") + 1])
    return found


def test_restore_rejects_a_bad_header_before_docker(tmp_path: Path, monkeypatch) -> None:
    bad = tmp_path / "bad.dump"
    bad.write_bytes(b"not-a-dump")

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("docker must not run for an invalid dump")

    monkeypatch.setattr(backup, "_run", fail_if_called)
    with pytest.raises(RuntimeError, match="PGDMP"):
        backup.restore_backup(bad, settings=SETTINGS, stop_app=False)


def test_create_backup_does_not_save_a_non_pgdump(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(backup, "ensure_database_running", lambda _settings: (True, "ready"))

    def fake_run(cmd, **_kwargs):
        return _completed(cmd, stdout=b"this is not a dump file" + b"x" * 100)

    monkeypatch.setattr(backup, "_run", fake_run)
    with pytest.raises(RuntimeError, match="PGDMP"):
        backup.create_backup(tmp_path, settings=SETTINGS)
    assert list(tmp_path.glob("*.dump")) == []


def test_restore_failure_reports_stderr_and_does_not_rename(tmp_path: Path, monkeypatch) -> None:
    dump = tmp_path / "ok.dump"
    dump.write_bytes(b"PGDMP" + b"\x00" * 120)
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(list(cmd))
        if "pg_restore" in cmd:
            return _completed(cmd, code=1, stderr=b"restore exploded: missing table")
        if "pg_database" in cmd:
            return _completed(cmd, stdout=b"\n")
        return _completed(cmd, stdout=b"\n")

    monkeypatch.setattr(backup, "_run", fake_run)
    monkeypatch.setattr(backup, "ensure_database_running", lambda _settings: (True, "ready"))

    with pytest.raises(RuntimeError, match="restore exploded: missing table"):
        backup.restore_backup(dump, settings=SETTINGS, stop_app=False)

    sql = _sql_commands(calls)
    assert "PG_RESTORE" in sql
    assert any("DROP DATABASE IF EXISTS" in item and "sls_lab_restore_new" in item for item in sql)
    assert not any("RENAME TO" in item for item in sql)


def test_restore_renames_only_after_pg_restore_exits_zero(tmp_path: Path, monkeypatch) -> None:
    dump = tmp_path / "ok.dump"
    dump.write_bytes(b"PGDMP" + b"\x00" * 120)
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(list(cmd))
        if "pg_database" in cmd:
            return _completed(cmd, stdout=b"\n")
        if "COUNT(*)" in " ".join(cmd):
            return _completed(cmd, stdout=b"4\n")
        return _completed(cmd, stdout=b"\n")

    monkeypatch.setattr(backup, "_run", fake_run)
    monkeypatch.setattr(backup, "ensure_database_running", lambda _settings: (True, "ready"))

    notes = backup.restore_backup(dump, settings=SETTINGS, stop_app=False)
    sql = _sql_commands(calls)
    restore_at = sql.index("PG_RESTORE")
    renames = [item for item in sql if "RENAME TO" in item]
    assert renames[0].endswith('"sls_lab_restore_prev"')
    assert '"sls_lab_restore_new"' in renames[0] or "sls_lab" in renames[0]
    assert renames[1].endswith('"sls_lab"')
    assert sql.index(renames[0]) > restore_at
    assert any("DROP DATABASE IF EXISTS" in item and "sls_lab_restore_prev" in item for item in sql)
    assert "often harmless" not in "\n".join(notes)
    assert any("run_app.bat" in note for note in notes)


def test_compose_starts_from_the_project_root(monkeypatch) -> None:
    import time

    monkeypatch.setattr(backup, "docker_available", lambda: (True, "27"))
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    seen: dict[str, Path | None] = {}
    probes = {"n": 0}

    def fake_run(cmd, **kwargs):
        if cmd[:2] == ["docker", "compose"]:
            seen["cwd"] = kwargs.get("cwd")
            return _completed(cmd)
        if "psql" in cmd:
            probes["n"] += 1
            code = 0 if probes["n"] > 1 else 1
            return _completed(cmd, code=code)
        return _completed(cmd)

    monkeypatch.setattr(backup, "_run", fake_run)
    ok, _msg = backup.ensure_database_running(SETTINGS)
    assert ok
    assert seen["cwd"] == backup.ROOT
