"""Human-reviewed knowledge capture and cross-ticket citation counts."""

from fastapi import HTTPException

from .db import new_id, now
from .rag.evidence import _DANGEROUS
from .rag.index import index_document
from .rag.retrieval import sanitize_evidence
from .schemas import PublishFix


def publish(conn, user, ticket, payload: PublishFix, limit: int) -> str:
    org = user["organization_id"]
    if ticket["updated_at"] != payload.revision:
        raise HTTPException(409, "This ticket changed. Reload it and review the fix again.")
    if conn.execute("SELECT 1 FROM verified_fixes WHERE ticket_id=%s", (ticket["id"],)).fetchone():
        raise HTTPException(409, "This ticket already has a published fix.")
    if conn.execute("SELECT count(*) FROM documents WHERE organization_id=%s", (org,)).fetchone()["count"] >= limit:
        raise HTTPException(409, "The knowledge base is full. Remove an unused source first.")
    for value in (payload.title, payload.cause, payload.resolution, payload.verification):
        if sanitize_evidence(value) != value or _DANGEROUS.search(value):
            raise HTTPException(422, "Remove sensitive or unsafe text before publishing.")
    content = f"Cause: {payload.cause}\nResolution: {payload.resolution}\nVerification: {payload.verification}"
    doc_id, stamp = new_id(), now()
    conn.execute(
        """INSERT INTO documents(id,organization_id,title,content,source,kind,created_at,updated_at)
           VALUES(%s,%s,%s,%s,%s,'incident',%s,%s)""",
        (doc_id, org, payload.title, content, "Verified fix / " + ticket["id"][:8].upper(), stamp, stamp),
    )
    index_document(conn, doc_id, payload.title, content)
    conn.execute(
        "INSERT INTO verified_fixes(ticket_id,document_id,published_by,published_at) VALUES(%s,%s,%s,%s)",
        (ticket["id"], doc_id, user["id"], stamp),
    )
    conn.execute(
        """UPDATE tickets SET status=CASE WHEN status='closed' THEN status ELSE 'resolved' END,
           resolved_at=COALESCE(resolved_at,%s),updated_at=%s WHERE id=%s AND organization_id=%s""",
        (stamp, stamp, ticket["id"], org),
    )
    return doc_id


def record_citations(conn, org, ticket_id, result):
    if result["abstained"]:
        return
    conn.execute(
        """INSERT INTO fix_citations(ticket_id,document_id,first_cited_at)
           SELECT %s,v.document_id,%s FROM verified_fixes v JOIN documents d ON d.id=v.document_id
           WHERE d.organization_id=%s AND v.ticket_id<>%s AND v.document_id=ANY(%s)
           ON CONFLICT DO NOTHING""",
        (ticket_id, now(), org, ticket_id, [item["id"] for item in result["citations"]]),
    )


def summary(conn, org):
    return conn.execute(
        """SELECT count(DISTINCT v.document_id) AS published, count(DISTINCT c.ticket_id) AS cited_tickets
           FROM verified_fixes v JOIN documents d ON d.id=v.document_id
           LEFT JOIN fix_citations c ON c.document_id=v.document_id
           WHERE d.organization_id=%s""", (org,),
    ).fetchone()
