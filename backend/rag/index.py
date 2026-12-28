"""Persistent term index. PostgreSQL finds candidates, Python ranks passages."""

from .retrieval import _tokens, sanitize_evidence


def terms(text: str) -> list[str]:
    # Bound index keys even for pathological identifiers. Ranking uses full terms.
    return sorted({term[:128] for term in _tokens(sanitize_evidence(text))})


def index_document(conn, doc_id: str, title: str, content: str) -> None:
    conn.execute(
        """INSERT INTO document_terms(document_id,terms) VALUES (%s,%s)
           ON CONFLICT(document_id) DO UPDATE SET terms=excluded.terms""",
        (doc_id, terms(title + "\n" + content)),
    )


def candidates(conn, org: str, query: str, exclude_ticket: str | None = None) -> list[dict]:
    return conn.execute(
        """SELECT d.id,d.title,d.kind,d.source,d.content,
                  stats.wins,stats.trials FROM documents d
           LEFT JOIN LATERAL (
               SELECT count(*) FILTER (WHERE worked) AS wins,count(*) AS trials
               FROM attempts a WHERE a.document_id=d.id AND a.ticket_id IS DISTINCT FROM %s
           ) stats ON true
           JOIN document_terms i ON i.document_id=d.id
           LEFT JOIN verified_fixes v ON v.document_id=d.id
           WHERE d.organization_id=%s AND i.terms && %s::text[]
             AND (v.ticket_id IS NULL OR v.ticket_id IS DISTINCT FROM %s)
           ORDER BY d.created_at DESC,d.id""",
        (exclude_ticket, org, terms(query[:8000]), exclude_ticket),
    ).fetchall()
