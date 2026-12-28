"""PostgreSQL transactions and schema initialization."""

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

import psycopg
from dotenv import dotenv_values
from psycopg.rows import dict_row

from .rag.index import index_document

SCHEMA_VERSION = 4


def database_url() -> str:
    url = os.getenv("DATABASE_URL") or dotenv_values(Path(__file__).resolve().parents[1] / ".env").get("DATABASE_URL")
    if not url:
        raise RuntimeError("Set DATABASE_URL to the Resolve PostgreSQL database in .env or the environment.")
    return url


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def new_id() -> str:
    return uuid4().hex


class Database:
    def __init__(self, url: str | None = None) -> None:
        self._url = url

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self._url or database_url(), row_factory=dict_row, connect_timeout=5) as conn:
            conn.execute("SET LOCAL lock_timeout = '10s'")
            if write:
                # Serialize multi-statement checks and writes across server processes.
                conn.execute("SELECT pg_advisory_xact_lock(746521, hashtext(current_schema()))")
            else:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            yield conn

    def initialize(self) -> None:
        with self.connect(write=True) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS resolve_schema (id INTEGER PRIMARY KEY CHECK (id=1), version INTEGER NOT NULL)")
            conn.execute("INSERT INTO resolve_schema VALUES (1, %s) ON CONFLICT DO NOTHING", (SCHEMA_VERSION,))
            version = conn.execute("SELECT version FROM resolve_schema WHERE id=1").fetchone()["version"]
            if version not in (1, 2, 3, SCHEMA_VERSION):
                raise RuntimeError("Unsupported Resolve database schema version.")
            conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
            if version < 4:
                # Rebuild derived terms with the same vocabulary used for incoming queries.
                conn.execute("DELETE FROM document_terms")
            # Backfill older installations in the same transaction as the schema change.
            for doc in conn.execute(
                """SELECT id,title,content FROM documents d WHERE NOT EXISTS
                   (SELECT 1 FROM document_terms i WHERE i.document_id=d.id)"""
            ):
                index_document(conn, doc["id"], doc["title"], doc["content"])
            if version != SCHEMA_VERSION:
                conn.execute("UPDATE resolve_schema SET version=%s WHERE id=1", (SCHEMA_VERSION,))
