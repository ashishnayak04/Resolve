"""Give each test or demo a private schema, with no fallback to application tables."""

from contextlib import contextmanager
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from backend.db import database_url


@contextmanager
def isolated_database(*, demo: bool = False):
    url = database_url()
    name = ("resolve_demo_" if demo else "resolve_test_") + uuid4().hex
    schema = sql.Identifier(name)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            yield make_conninfo(url, options=f"-csearch_path={name}")
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
