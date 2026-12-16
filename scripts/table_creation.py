"""
scripts/table_creation.py
-------------------------
Create or update all application tables and columns (idempotent).

Applies the full base schema, then runs SQL migrations for objects not in schema.sql.

Usage
-----
  python scripts/table_creation.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from db.connection import get_connection_params, get_db  # noqa: E402
from db.migrate import _MIGRATION_FILES, ensure_schema, migration_file_path  # noqa: E402

_SKIP_COLUMN_WORDS = frozenset(
    {"constraint", "primary", "unique", "check", "foreign", "exclude"}
)
_CREATE_TABLE = re.compile(
    r"CREATE TABLE IF NOT EXISTS\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(",
    re.IGNORECASE,
)
_ALTER_OR_ADD = re.compile(
    r"ALTER TABLE\s+(?:ONLY\s+)?([a-zA-Z_][a-zA-Z0-9_]*)"
    r"|ADD COLUMN IF NOT EXISTS\s+([a-zA-Z_][a-zA-Z0-9_]*)",
    re.IGNORECASE,
)


def _strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", " ", sql)


def _top_level_parts(body: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in body:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts


def _column_name(part: str) -> str | None:
    tokens = part.strip().split()
    if not tokens:
        return None
    word = tokens[0].strip('"').lower()
    if word in _SKIP_COLUMN_WORDS:
        return None
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", word):
        return None
    return word


def _create_table_columns(sql: str, tables: dict[str, set[str]]) -> None:
    for match in _CREATE_TABLE.finditer(sql):
        name = match.group(1).lower()
        depth = 1
        index = match.end()
        while index < len(sql) and depth:
            if sql[index] == "(":
                depth += 1
            elif sql[index] == ")":
                depth -= 1
            index += 1
        body = sql[match.end() : index - 1]
        columns = tables.setdefault(name, set())
        for part in _top_level_parts(body):
            column = _column_name(part)
            if column:
                columns.add(column)


def _added_columns(sql: str, tables: dict[str, set[str]]) -> None:
    table: str | None = None
    for match in _ALTER_OR_ADD.finditer(sql):
        if match.group(1):
            table = match.group(1).lower()
            tables.setdefault(table, set())
        elif match.group(2) and table:
            tables[table].add(match.group(2).lower())


def expected_tables() -> dict[str, set[str]]:
    """Tables and columns declared by schema.sql and the registered migrations."""
    chunks = [_strip_sql_comments((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))]
    for name in _MIGRATION_FILES:
        path = migration_file_path(name)
        if path.is_file():
            chunks.append(_strip_sql_comments(path.read_text(encoding="utf-8")))
    sql = "\n".join(chunks)
    tables: dict[str, set[str]] = {}
    _create_table_columns(sql, tables)
    _added_columns(sql, tables)
    return tables


def missing_objects(present: dict[str, set[str]]) -> list[str]:
    """Return ``table`` or ``table.column`` names that are still absent."""
    missing: list[str] = []
    expected = expected_tables()
    for table in sorted(expected):
        columns = present.get(table)
        if columns is None:
            missing.append(table)
            continue
        for column in sorted(expected[table]):
            if column not in columns:
                missing.append(f"{table}.{column}")
    return missing


def main() -> None:
    schema_path = ROOT / "db" / "schema.sql"
    if not schema_path.exists():
        raise SystemExit(f"Schema file missing: {schema_path}")

    params = get_connection_params()
    print(
        f"Connecting to {params['host']}:{params['port']} / db={params['dbname']} …"
    )

    sql = schema_path.read_text(encoding="utf-8")
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
    print("Base schema applied (db/schema.sql).")

    applied = ensure_schema(force=True, strict=True)
    if applied:
        for name in applied:
            print(f"Migration applied: {name}")
    else:
        print("Migrations: already up to date.")

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name, column_name
                  FROM information_schema.columns
                 WHERE table_schema = 'public'
                """
            )
            present: dict[str, set[str]] = {}
            for table_name, column_name in cur.fetchall():
                present.setdefault(table_name, set()).add(column_name)

    missing = missing_objects(present)
    if missing:
        print("Missing database objects:")
        for name in missing:
            print(f"  {name}")
        raise SystemExit(1)

    print("Required tables and columns are present.")
    print("Database tables and columns are ready.")
    print("Next (first install only): python scripts/seed_admin.py")


if __name__ == "__main__":
    main()
