"""Explainable technical fingerprints. Similarity is evidence overlap, not probability."""

import math
import re
from datetime import datetime

from .rag.retrieval import _codes, _tokens, sanitize_evidence

COMPONENTS = re.compile(r"\b(redis|postgres(?:ql)?|mysql|kafka|nginx|smtp|worker|gateway|scanner|checkout|kubernetes|api|s3|elasticsearch|rabbitmq|mongodb|dns|usb)\b", re.I)
FEATURES = {
    "services": r"\b(?:service|component|app)[=: ]+([\w.-]{2,60})",
    "versions": r"\b(?:v\d+\.\d+(?:\.\d+)?|[a-z][\w]+-\d{2,}|\d+\.\d+\.\d+)\b",
    "frames": r"\b(?:at\s+([\w.]+)\(|([\w.]+(?:exception|error))\b|in\s+([\w.]+)\s*\()",
    "changes": r"\b(?:deploy(?:ed|ment)?|rollout|rotation|upgrade|migration|restart|rollback)\b",
    "patterns": r"\b(?:timeout|exhaustion|unreachable|failed|disconnects?|refused|denied|blocked|crash|unavailable)\b",
}


def fingerprint(row):
    text = sanitize_evidence(row["title"] + "\n" + row["description"])
    result = {"codes": sorted(_codes(text))[:12],
              "components": sorted(set(COMPONENTS.findall(text.lower())))}
    for category, pattern in FEATURES.items():
        result[category] = sorted({(m.lastindex and m[m.lastindex] or m[0])[:80].lower()
                                   for m in re.finditer(pattern, text, re.I)})[:10]
    return result


def signature(row, features):
    specific = [c for c in features["codes"] if not c.isdecimal()]
    if specific:
        return " + ".join(specific)
    return " ".join(sorted(set(_tokens(row["title"]))))[:180] or row["id"]


def related(target, rows):
    profile = fingerprint(target)
    words = set(_tokens(sanitize_evidence(target["title"] + " " + target["description"])))
    matches = []
    for row in rows:
        if row["id"] == target["id"]:
            continue
        features = fingerprint(row)
        left, right = [{c for c in f["codes"] if not c.isdecimal()} for f in (profile, features)]
        if left and right and left.isdisjoint(right):
            continue
        other = set(_tokens(sanitize_evidence(row["title"] + " " + row["description"])))
        shared = sorted({term for k in profile for term in set(profile[k]) & set(features[k])})
        similarity = len(words & other) / max(1, len(words | other))
        if left & right:
            similarity = .65 + .35 * similarity
        elif len(shared) >= 2 and len(words & other) >= 2:
            similarity = .25 + .75 * similarity
        if similarity >= .35:
            matches.append({"id": row["id"], "title": row["title"], "status": row["status"],
                            "score": round(100 * similarity), "shared": shared or sorted(words & other)[:5]})
    return {"features": profile, "similar": sorted(matches, key=lambda x: -x["score"])[:5]}


def recurrence(rows, now):
    groups = {}
    changes = {}
    for t in rows:
        features = fingerprint(t)
        changes[t["id"]] = bool(features["changes"])
        key = signature(t, features)
        groups.setdefault(key, []).append(t)
    result = []
    for key, tickets in groups.items():
        if len(tickets) < 2:
            continue
        ages = [(now - datetime.fromisoformat(t["created_at"])).total_seconds() / 86400 for t in tickets]
        week = sum(0 <= age < 7 for age in ages)
        prior = sum(7 <= age < 35 for age in ages)
        # Smoothed weekly Poisson rate with one prior event over one week.
        rate = (week + prior + 1) / 6
        deployments = sum(changes[t["id"]] for t in tickets)
        result.append({"change_mentions": deployments, "key": key, "week": week, "previous": prior / 4,
                       "surge": week >= 3 and week > 2 * prior / 4,
                       "forecast": round(rate, 2), "repeat_chance": round(100 * (1 - math.exp(-rate))),
                       "tickets": [{k: t[k] for k in ("id","title","status","created_at")} for t in tickets]})
    return sorted(result, key=lambda g: (g["surge"], len(g["tickets"])), reverse=True)


def ticket_rows(conn, org):
    return conn.execute(
        """SELECT id,title,description,created_at,status,severity,assignee,resolved_at,
                  EXISTS(SELECT 1 FROM verified_fixes WHERE ticket_id=tickets.id) AS published,
                  diagnosis::jsonb->>'abstained' AS abstained
           FROM tickets WHERE organization_id=%s ORDER BY created_at DESC,id""", (org,),
    ).fetchall()


def history(conn, ticket):
    timeline = conn.execute(
        """SELECT a.created_at AS occurred_at,a.action AS category,a.detail,u.name AS actor
           FROM audit_events a JOIN users u ON u.id=a.actor_user_id
           WHERE a.organization_id=%s AND a.entity_type='ticket' AND a.entity_id=%s
           UNION ALL SELECT occurred_at,category,detail,actor FROM incident_events WHERE ticket_id=%s
           ORDER BY occurred_at""", (ticket["organization_id"], ticket["id"], ticket["id"]),
    ).fetchall()
    attempts = conn.execute(
        """SELECT a.*,d.title FROM attempts a JOIN documents d ON d.id=a.document_id
           WHERE a.ticket_id=%s AND d.organization_id=%s ORDER BY recorded_at""",
        (ticket["id"], ticket["organization_id"]),
    ).fetchall()
    # Compare only recorded changes preceding the first alert (or ticket opening).
    anchor = next((e["occurred_at"] for e in timeline if e["category"] == "alert"), ticket["created_at"])
    changes = []
    for e in timeline:
        if e["category"] in ("deployment", "change"):
            delta = (datetime.fromisoformat(anchor) - datetime.fromisoformat(e["occurred_at"])).total_seconds()
            if 0 <= delta <= 86400:
                changes.append({"minutes_before": round(delta / 60), "detail": e["detail"]})
    cause = next((e["detail"] for e in reversed(timeline) if e["category"] == "cause"), None)
    verified = conn.execute(
        """SELECT d.content FROM verified_fixes v JOIN documents d ON d.id=v.document_id
           WHERE v.ticket_id=%s AND d.organization_id=%s""", (ticket["id"], ticket["organization_id"]),
    ).fetchone()
    if verified and not cause:
        cause = verified["content"].splitlines()[0].removeprefix("Cause: ")
    return {**related(ticket, ticket_rows(conn, ticket["organization_id"])), "events": timeline,
            "attempts": attempts, "cause": cause, "changes": changes, "anchor": anchor}
