"""Shared ticket creation and audit trail for HTTP intake and scheduled imports."""

from fastapi import HTTPException

from . import reports
from .db import new_id, now

MAX_TICKETS = 1000


def _audit(conn, user, action, entity_type, entity_id, detail="") -> None:
    conn.execute(
        """INSERT INTO audit_events (id,organization_id,actor_user_id,action,entity_type,entity_id,detail,created_at)
           VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
        (new_id(), user["organization_id"], user["id"], action, entity_type, entity_id, detail, now()),
    )


def ingest(conn, payload, integration):
    org, timestamp = integration["organization_id"], now()
    if payload.external_id:
        replay = conn.execute(
            "SELECT ticket_id FROM intake_events WHERE organization_id=%s AND external_id=%s",
            (org, payload.external_id),
        ).fetchone()
        if replay is not None:
            return {"id": replay["ticket_id"], "duplicate": True}
    if conn.execute("SELECT count(*) FROM tickets WHERE organization_id=%s", (org,)).fetchone()["count"] >= MAX_TICKETS:
        raise HTTPException(409, "This workspace has reached its 1000-ticket limit.")
    ticket_id = new_id()
    conn.execute(
        """INSERT INTO tickets (id,organization_id,title,description,severity,status,assignee,created_at,updated_at)
           VALUES(%s,%s,%s,%s,%s,'open',NULL,%s,%s)""",
        (ticket_id, org, payload.title, payload.description, payload.severity, timestamp, timestamp),
    )
    if payload.external_id:
        conn.execute(
            "INSERT INTO intake_events(organization_id,external_id,source,ticket_id) VALUES(%s,%s,%s,%s)",
            (org, payload.external_id, payload.source, ticket_id),
        )
    _audit(conn, integration, "ticket.intake_received", "ticket", ticket_id, payload.source)
    if reports.route(conn, org, ticket_id, payload.title, payload.description):
        _audit(conn, integration, "ticket.rule_applied", "ticket", ticket_id, "Automatic routing")
    return {"id": ticket_id, "duplicate": False}
