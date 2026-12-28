"""Poll one configured provider feed into a workspace using operator database access."""

import argparse
from collections import Counter
from hashlib import sha256
import os
import time

from fastapi import HTTPException
import psycopg

from .bridge import records, request
from .connectors import PROVIDERS, convert
from .db import Database, now
from .intake import _audit, ingest


def digest(title, description):
    return sha256((title + "\0" + description).encode()).hexdigest()


def apply(conn, actor, item):
    org = actor["organization_id"]
    key = (org, item.external_id)
    old = conn.execute(
        """SELECT e.sync_digest,t.id,t.title,t.description,t.status FROM intake_events e
           JOIN tickets t ON t.id=e.ticket_id AND t.organization_id=e.organization_id
           WHERE e.organization_id=%s AND e.external_id=%s FOR UPDATE""", key
    ).fetchone()
    incoming = digest(item.title, item.description)
    if old:
        if old["sync_digest"] != digest(old["title"], old["description"]):
            return "conflict"
        if old["sync_digest"] == incoming:
            return "unchanged"
        if old["status"] != "open":
            return "protected"
        conn.execute("""UPDATE tickets SET title=%s,description=%s,diagnosis=NULL,updated_at=%s
                        WHERE id=%s AND organization_id=%s""",
                     (item.title, item.description, now(), old["id"], org))
        _audit(conn, actor, "ticket.sync_updated", "ticket", old["id"], item.source)
    else:
        ingest(conn, item, actor)
    conn.execute("UPDATE intake_events SET sync_digest=%s WHERE organization_id=%s AND external_id=%s",
                 (incoming, *key))
    return "updated" if old else "created"


def poll(db, org, provider, url, auth):
    rows = records(provider, request(url, auth))
    if len(rows) > 50:
        raise ValueError
    items = [item for row in rows for item in convert(provider, row)]
    if len(items) > 50 or len({i.external_id for i in items}) != len(items):
        raise ValueError
    with db.connect(write=True) as conn:
        actor = conn.execute("""SELECT u.id,u.organization_id FROM users u JOIN organizations o
            ON o.id=u.organization_id WHERE o.id=%s AND o.is_demo=0 AND u.role='owner'""",
                             (org,)).fetchone()
        if not actor:
            raise ValueError
        return Counter(apply(conn, actor, item) for item in items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=[p for p in PROVIDERS if p not in ("notion", "confluence")])
    parser.add_argument("--interval", type=int, default=0, help="Seconds between polls, omit to run once")
    args = parser.parse_args()
    if args.interval and args.interval < 30:
        parser.error("Use at least 30 seconds between polls.")
    org, url, auth = [os.getenv(k) for k in ("RESOLVE_SYNC_ORG", "RESOLVE_PROVIDER_URL", "RESOLVE_PROVIDER_AUTH")]
    if not all((org, url, auth)):
        parser.error("Set RESOLVE_SYNC_ORG, RESOLVE_PROVIDER_URL and RESOLVE_PROVIDER_AUTH.")
    db = Database()
    db.initialize()
    delay = args.interval
    while True:
        try:
            print(now(), args.provider, dict(poll(db, org, args.provider, url, auth)), flush=True)
            delay = args.interval
        except (OSError, ValueError, KeyError, AttributeError, IndexError, TypeError,
                RecursionError, HTTPException, psycopg.Error) as exc:
            print(now(), "Sync failed", type(exc).__name__, flush=True)
            if not args.interval:
                raise SystemExit(1) from None
            delay = max(args.interval, min(900, delay * 2))
        if not args.interval:
            return
        time.sleep(delay)


if __name__ == "__main__":
    main()
