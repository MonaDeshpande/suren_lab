"""Prove a custom-format dump restores into a throwaway database.

The live sls_lab database is never a restore target.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import db_backup_common as backup  # noqa: E402

pytestmark = pytest.mark.integration


def _settings_for(base: backup.DbSettings, dbname: str) -> backup.DbSettings:
    return backup.DbSettings(
        host=base.host,
        port=base.port,
        dbname=dbname,
        user=base.user,
        password=base.password,
    )


def _marker(settings: backup.DbSettings, note: str) -> None:
    backup._psql_ok(
        settings,
        settings.dbname,
        "CREATE TABLE backup_roundtrip_marker (id int PRIMARY KEY, note text)",
    )
    backup._psql_ok(
        settings,
        settings.dbname,
        f"INSERT INTO backup_roundtrip_marker (id, note) VALUES (1, '{note}')",
    )


def _note(settings: backup.DbSettings) -> str:
    result = backup._psql(
        settings,
        settings.dbname,
        "SELECT note FROM backup_roundtrip_marker WHERE id = 1",
        tuples_only=True,
    )
    if result.returncode != 0:
        raise RuntimeError(backup._decode(result.stderr) or "Could not read marker row.")
    return backup._decode(result.stdout)


@pytest.fixture
def throwaway_databases():
    base = backup.load_db_settings()
    ok, message = backup.ensure_database_running(base)
    if not ok:
        pytest.skip(message)
    suffix = uuid.uuid4().hex[:8]
    names = [f"sls_bkp_src_{suffix}", f"sls_bkp_dst_{suffix}"]
    for name in names:
        backup._psql_ok(base, backup.MAINTENANCE_DB, f'CREATE DATABASE "{name}"')
    try:
        yield _settings_for(base, names[0]), _settings_for(base, names[1])
    finally:
        for name in names:
            for extra in ("", "_restore_new", "_restore_prev"):
                try:
                    backup._drop_database(base, f"{name}{extra}")
                except Exception:
                    pass


def test_dump_restores_marker_into_throwaway_database(tmp_path: Path, throwaway_databases) -> None:
    source, destination = throwaway_databases
    assert source.dbname != "sls_lab"
    assert destination.dbname != "sls_lab"

    _marker(source, "from-source")
    dump = backup.create_backup(tmp_path, label="roundtrip", settings=source)
    header = dump.read_bytes()[:5]
    assert header == b"PGDMP"

    _marker(destination, "old-dest")
    notes = backup.restore_backup(dump, settings=destination, stop_app=False)

    assert _note(destination) == "from-source"
    assert any("successfully" in note for note in notes)
    assert backup._database_exists(destination, f"{destination.dbname}_restore_prev") is False
    assert backup._database_exists(destination, f"{destination.dbname}_restore_new") is False
