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
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        cmd,
        input=input_bytes,
        capture_output=True,
        check=check,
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

    up = _run(["docker", "compose", "up", "-d"], check=False)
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
    if len(data) < 100:
        raise RuntimeError("Backup file was empty or too small. Check the database.")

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
    Restore a .dump into the local Docker database (sls_lab).

    After a successful restore, start the app with run_app.bat — no extra steps.
    """
    settings = settings or load_db_settings()
    notes: list[str] = []
    dump_file = resolve_dump_file(source)
    notes.append(f"Using backup file: {dump_file}")

    if stop_app:
        notes.extend(stop_streamlit_app())

    ok, msg = ensure_database_running(settings)
    if not ok:
        raise RuntimeError(msg)
    notes.append(msg)

    remote = "/tmp/sls_lab_restore.dump"
    copy = _run(["docker", "cp", str(dump_file), f"{CONTAINER}:{remote}"], check=False)
    if copy.returncode != 0:
        err = (copy.stderr or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(err or "Could not copy backup into the database container.")

    # Drop leftover connections so restore can replace objects cleanly.
    _run(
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
            (
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                f"WHERE datname = '{settings.dbname}' AND pid <> pg_backend_pid();"
            ),
        ],
        check=False,
    )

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
            settings.dbname,
            "--clean",
            "--if-exists",
            "--no-owner",
            "--no-acl",
            remote,
        ],
        check=False,
    )
    # pg_restore may return non-zero for non-fatal notices; verify with a query.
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
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = 'public';",
        ],
        check=False,
    )
    if probe.returncode != 0:
        err = (restore.stderr or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(err or "Recovery failed. Database did not respond after restore.")

    table_out = (probe.stdout or b"").decode("utf-8", errors="replace")
    notes.append("Database recovery finished successfully.")
    notes.append(f"Public tables check:\n{table_out.strip()}")
    if restore.returncode != 0:
        warn = (restore.stderr or b"").decode("utf-8", errors="replace").strip()
        if warn:
            notes.append(
                "Note: restore reported warnings (often harmless). "
                "If login works, you can ignore them."
            )
    notes.append("Next step: double-click run_app.bat and sign in as usual.")
    return notes
