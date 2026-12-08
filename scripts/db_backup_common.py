"""
Shared helpers for laboratory database backup and recovery.

Uses Docker Postgres (container sls_lab_db) via pg_dump / pg_restore so
host PostgreSQL client tools are not required.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = "sls_lab_db"
DUMP_SUFFIX = ".dump"
PGDMP_MAGIC = b"PGDMP"
MIN_DUMP_BYTES = 100
MAINTENANCE_DB = "postgres"
_DB_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MAX_DB_NAME = 63


@dataclass(frozen=True)
class DbSettings:
    host: str
    port: int
    dbname: str
    user: str
    password: str


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"{name} is not set. Copy .env.example to .env and set a value."
        )
    return value


def load_db_settings() -> DbSettings:
    load_dotenv(ROOT / ".env")
    return DbSettings(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        dbname=os.getenv("POSTGRES_DB", "sls_lab"),
        user=os.getenv("POSTGRES_USER", "sls_user"),
        password=_require_env("POSTGRES_PASSWORD"),
    )


def _run(
    cmd: list[str],
    *,
    check: bool = True,
    input_bytes: bytes | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        cmd,
        input=input_bytes,
        capture_output=True,
        check=check,
        cwd=str(cwd) if cwd is not None else None,
    )


def docker_available() -> tuple[bool, str]:
    try:
        p = _run(["docker", "version", "--format", "{{.Server.Version}}"], check=False)
    except FileNotFoundError:
        return False, "Docker was not found. Install Docker Desktop and try again."
    if p.returncode != 0:
        err = (p.stderr or b"").decode("utf-8", errors="replace").strip()
        return False, err or "Docker is not running. Start Docker Desktop and try again."
    return True, (p.stdout or b"").decode("utf-8", errors="replace").strip()


def ensure_database_running(settings: DbSettings | None = None) -> tuple[bool, str]:
    settings = settings or load_db_settings()
    ok, msg = docker_available()
    if not ok:
        return False, msg

    probe = _run(
        [
            "docker",
            "exec",
            "-e",
            f"PGPASSWORD={settings.password}",
            CONTAINER,
            "psql",
            "-U",
            settings.user,
            "-d",
            settings.dbname,
            "-c",
            "SELECT 1;",
        ],
        check=False,
    )
    if probe.returncode == 0:
        return True, "Database is ready."

    up = _run(["docker", "compose", "up", "-d"], check=False, cwd=ROOT)
    if up.returncode != 0:
        err = (up.stderr or b"").decode("utf-8", errors="replace").strip()
        return False, err or "Could not start the database container."

    for _ in range(15):
        probe = _run(
            [
                "docker",
                "exec",
                "-e",
                f"PGPASSWORD={settings.password}",
                CONTAINER,
                "psql",
                "-U",
                settings.user,
                "-d",
                settings.dbname,
                "-c",
                "SELECT 1;",
            ],
            check=False,
        )
        if probe.returncode == 0:
            return True, "Database started and is ready."
        import time

        time.sleep(1)
    return False, "Database container did not become ready in time."


def stop_streamlit_app(port: int = 8510) -> list[str]:
    """Stop Streamlit on the lab port so restore is not interrupted."""
    notes: list[str] = []
    try:
        listing = _run(
            ["netstat", "-ano"],
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return [f"Could not check running app: {exc}"]

    text = (listing.stdout or b"").decode("utf-8", errors="replace")
    pids: set[str] = set()
    for line in text.splitlines():
        if f":{port}" not in line or "LISTENING" not in line.upper():
            continue
        parts = line.split()
        if parts:
            pids.add(parts[-1])

    if not pids:
        notes.append("App was not running (nothing to stop).")
        return notes

    for pid in sorted(pids):
        if not pid.isdigit():
            continue
        kill = _run(["taskkill", "/PID", pid, "/F"], check=False)
        if kill.returncode == 0:
            notes.append(f"Stopped app process (PID {pid}).")
        else:
            notes.append(f"Could not stop PID {pid}. Close the app window and retry.")
    return notes


def _decode(data: bytes | None) -> str:
    return (data or b"").decode("utf-8", errors="replace").strip()


def _validated_db_name(name: str) -> str:
    if not name or not _DB_NAME_RE.match(name) or len(name) > _MAX_DB_NAME:
        raise RuntimeError(f"Unsupported database name: {name}")
    return name


def _quote_ident(name: str) -> str:
    return '"' + _validated_db_name(name) + '"'


def _restore_names(live: str) -> tuple[str, str]:
    """Temporary names used while restoring. Both must fit in 63 characters."""
    return (
        _validated_db_name(f"{live}_restore_new"),
        _validated_db_name(f"{live}_restore_prev"),
    )


def validate_custom_dump(path: Path) -> None:
    """Reject a file that is not a PostgreSQL custom-format dump."""
    with Path(path).open("rb") as handle:
        header = handle.read(MIN_DUMP_BYTES)
    if len(header) < MIN_DUMP_BYTES or not header.startswith(PGDMP_MAGIC):
        raise RuntimeError(
            "Backup file is not a valid PostgreSQL custom-format dump (PGDMP)."
        )


def _validate_dump_bytes(data: bytes) -> None:
    if len(data) < MIN_DUMP_BYTES or not data.startswith(PGDMP_MAGIC):
        raise RuntimeError(
            "Backup file is not a valid PostgreSQL custom-format dump (PGDMP)."
        )


def _psql(
    settings: DbSettings,
    database: str,
    sql: str,
    *,
    tuples_only: bool = False,
) -> subprocess.CompletedProcess[bytes]:
    _validated_db_name(database)
    cmd = [
        "docker",
        "exec",
        "-e",
        f"PGPASSWORD={settings.password}",
        CONTAINER,
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        settings.user,
        "-d",
        database,
    ]
    if tuples_only:
        cmd.append("-tA")
    cmd.extend(["-c", sql])
    return _run(cmd, check=False)


def _psql_ok(settings: DbSettings, database: str, sql: str) -> str:
    result = _psql(settings, database, sql)
    if result.returncode != 0:
        err = _decode(result.stderr) or _decode(result.stdout)
        raise RuntimeError(err or "Database command failed.")
    return _decode(result.stdout)


def _database_exists(settings: DbSettings, name: str) -> bool:
    _validated_db_name(name)
    result = _psql(
        settings,
        MAINTENANCE_DB,
        f"SELECT 1 FROM pg_database WHERE datname = '{name}'",
        tuples_only=True,
    )
    if result.returncode != 0:
        err = _decode(result.stderr) or _decode(result.stdout)
        raise RuntimeError(err or f"Could not check whether database {name} exists.")
    return _decode(result.stdout) == "1"


def _terminate_connections(settings: DbSettings, name: str) -> None:
    _validated_db_name(name)
    _psql_ok(
        settings,
        MAINTENANCE_DB,
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE datname = '{name}' AND pid <> pg_backend_pid();",
    )


def _rename_database(settings: DbSettings, source: str, target: str) -> None:
    _psql_ok(
        settings,
        MAINTENANCE_DB,
        f"ALTER DATABASE {_quote_ident(source)} RENAME TO {_quote_ident(target)}",
    )


def _drop_database(settings: DbSettings, name: str) -> None:
    _terminate_connections(settings, name)
    _psql_ok(
        settings,
        MAINTENANCE_DB,
        f"DROP DATABASE IF EXISTS {_quote_ident(name)}",
    )


def _rollback_swap(
    settings: DbSettings,
    live: str,
    new_name: str,
    prev_name: str,
) -> None:
    """Put the previous database back under the live name."""
    _terminate_connections(settings, live)
    _rename_database(settings, live, new_name)
    _rename_database(settings, prev_name, live)


def _swap_restored_database(
    settings: DbSettings,
    live: str,
    new_name: str,
    prev_name: str,
) -> None:
    """Replace the live database only after the new copy already exists."""
    _terminate_connections(settings, live)
    _rename_database(settings, live, prev_name)
    try:
        _rename_database(settings, new_name, live)
    except Exception as exc:
        try:
            _rename_database(settings, prev_name, live)
        except Exception as back_exc:
            raise RuntimeError(
                f"Recovery could not finish renaming databases: {exc}. "
                f"The previous database is still named {prev_name}. "
                f"Putting the previous name back failed: {back_exc}"
            ) from exc
        raise RuntimeError(
            f"Recovery failed while replacing {live}. "
            f"The previous database was kept. {exc}"
        ) from exc

    probe = _psql(
        settings,
        live,
        "SELECT COUNT(*) FROM information_schema.tables "
        "WHERE table_schema = 'public';",
        tuples_only=True,
    )
    if probe.returncode != 0:
        err = _decode(probe.stderr) or "Restored database did not respond."
        try:
            _rollback_swap(settings, live, new_name, prev_name)
        except Exception as back_exc:
            raise RuntimeError(
                f"{err} The previous database is still named {prev_name}. "
                f"Putting the previous name back failed: {back_exc}"
            ) from back_exc
        raise RuntimeError(err)
    _drop_database(settings, prev_name)


def backup_filename(label: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", (label or "backup").strip().lower()) or "backup"
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return f"sls_lab_{safe}_{stamp}{DUMP_SUFFIX}"


def create_backup(
    destination_dir: Path,
    *,
    label: str = "daily",
    settings: DbSettings | None = None,
) -> Path:
    """
    Write a new PostgreSQL custom-format dump into destination_dir.

    Existing files in the folder are left untouched (new dated file each run).
    """
    settings = settings or load_db_settings()
    dest = Path(destination_dir).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)
    out_path = dest / backup_filename(label)

    ok, msg = ensure_database_running(settings)
    if not ok:
        raise RuntimeError(msg)

    dump = _run(
        [
            "docker",
            "exec",
            "-e",
            f"PGPASSWORD={settings.password}",
            CONTAINER,
            "pg_dump",
            "-U",
            settings.user,
            "-d",
            settings.dbname,
            "-Fc",
            "--no-owner",
            "--no-acl",
        ],
        check=False,
    )
    if dump.returncode != 0:
        err = (dump.stderr or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(err or "Backup failed (pg_dump error).")

    data = dump.stdout or b""
    _validate_dump_bytes(data)

    out_path.write_bytes(data)
    return out_path


def resolve_dump_file(source: Path) -> Path:
    path = Path(source).expanduser().resolve()
    if path.is_file():
        if not path.name.lower().endswith(DUMP_SUFFIX):
            raise RuntimeError(
                f"Please select a backup file ending with {DUMP_SUFFIX}."
            )
        return path
    if path.is_dir():
        dumps = sorted(path.glob(f"*{DUMP_SUFFIX}"), key=lambda p: p.stat().st_mtime)
        if not dumps:
            raise RuntimeError(
                f"No {DUMP_SUFFIX} backup files found in:\n{path}"
            )
        return dumps[-1]
    raise RuntimeError(f"Backup path not found:\n{path}")


def restore_backup(
    source: Path,
    *,
    settings: DbSettings | None = None,
    stop_app: bool = True,
) -> list[str]:
    """
    Restore a .dump by building a new database, then swapping it into place.

    The live database is renamed only after pg_restore exits 0. A failed
    restore leaves the live database unchanged. After a successful restore,
    start the app with run_app.bat.
    """
    settings = settings or load_db_settings()
    live = _validated_db_name(settings.dbname)
    if live == MAINTENANCE_DB:
        raise RuntimeError("Refusing to replace the postgres maintenance database.")
    new_name, prev_name = _restore_names(live)

    dump_file = resolve_dump_file(source)
    validate_custom_dump(dump_file)
    notes: list[str] = [f"Using backup file: {dump_file}"]

    if stop_app:
        notes.extend(stop_streamlit_app())

    ok, msg = ensure_database_running(settings)
    if not ok:
        raise RuntimeError(msg)
    notes.append(msg)

    if _database_exists(settings, prev_name):
        raise RuntimeError(
            f"A previous recovery did not finish. Database {prev_name} still exists. "
            "Do not drop it until you confirm which copy is the laboratory data."
        )

    remote = "/tmp/sls_lab_restore.dump"
    copy = _run(["docker", "cp", str(dump_file), f"{CONTAINER}:{remote}"], check=False)
    if copy.returncode != 0:
        err = _decode(copy.stderr)
        raise RuntimeError(err or "Could not copy backup into the database container.")

    created = False
    swapped = False
    try:
        _drop_database(settings, new_name)
        _psql_ok(settings, MAINTENANCE_DB, f"CREATE DATABASE {_quote_ident(new_name)}")
        created = True
        restore = _run(
            [
                "docker",
                "exec",
                "-e",
                f"PGPASSWORD={settings.password}",
                CONTAINER,
                "pg_restore",
                "-U",
                settings.user,
                "-d",
                new_name,
                "--exit-on-error",
                "--single-transaction",
                "--no-owner",
                "--no-acl",
                remote,
            ],
            check=False,
        )
        if restore.returncode != 0:
            err = _decode(restore.stderr) or _decode(restore.stdout)
            raise RuntimeError(err or "Recovery failed (pg_restore error).")
        _swap_restored_database(settings, live, new_name, prev_name)
        swapped = True
    except Exception:
        if created and not swapped:
            try:
                _drop_database(settings, new_name)
            except Exception as cleanup_exc:
                raise RuntimeError(
                    f"Recovery failed, and removing {new_name} also failed: {cleanup_exc}"
                ) from cleanup_exc
        raise

    notes.append("Database recovery finished successfully.")
    notes.append("Next step: double-click run_app.bat and sign in as usual.")
    return notes
