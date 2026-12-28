"""Workspace reports. Estimates use explicit assumptions, measured data stays separate."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
import re

from .intelligence import fingerprint, recurrence, ticket_rows
from .schemas import Rules
from .rag.retrieval import _tokens


def rules(conn, org):
    row = conn.execute("SELECT settings FROM workspace_rules WHERE organization_id=%s", (org,)).fetchone()
    return Rules(**row["settings"]) if row else Rules()


def route(conn, org, ticket_id, title, description):
    policy = rules(conn, org)
    text = (title + "\n" + description).casefold()
    severity = conn.execute("SELECT severity FROM tickets WHERE id=%s AND organization_id=%s",
                            (ticket_id, org)).fetchone()["severity"]
    for rule in policy.workflows:
        if (rule.phrase.casefold() in text and rule.also.casefold() in text
                and rule.severity in ("", severity)):
            break
    else:
        if policy.workflows or not policy.match or policy.match.casefold() not in text:
            return False
        rule = policy
    changed = conn.execute(
        """UPDATE tickets SET assignee=coalesce(assignee, nullif(%s,'')),
           severity=CASE WHEN %s THEN 'critical' ELSE severity END, rule_alert=%s
           WHERE id=%s AND organization_id=%s AND status IN ('open','in_progress')
           AND ((assignee IS NULL AND %s <> '') OR (%s AND severity <> 'critical') OR %s)""",
        (rule.assign_to, rule.escalate, getattr(rule, "notify", False), ticket_id, org,
         rule.assign_to, rule.escalate, getattr(rule, "notify", False)),
    )
    return bool(changed.rowcount)


def alerts(conn, org):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=rules(conn, org).sla_hours)
    return conn.execute(
        """SELECT id,title,rule_alert,severity='critical' AS critical,created_at::timestamptz < %s AS overdue
           FROM tickets WHERE organization_id=%s AND status IN ('open','in_progress')
           AND (rule_alert OR severity='critical' OR created_at::timestamptz < %s)
           ORDER BY critical DESC,created_at LIMIT 100""", (cutoff, org, cutoff)
    ).fetchall()


def trends(tickets, attempts, now):
    days = {(now.date() - timedelta(days=i)).isoformat(): dict(opened=0, resolved=0, attempts=0, worked=0)
            for i in reversed(range(84))}
    for ticket in tickets:
        for field, metric in (("created_at", "opened"), ("resolved_at", "resolved")):
            day = (ticket[field] or "")[:10]
            if day in days:
                days[day][metric] += 1
    for attempt in attempts:
        day = attempt["recorded_at"][:10]
        if day in days:
            days[day]["attempts"] += 1
            days[day]["worked"] += int(attempt["worked"])
    return [{"date": day, **counts} for day, counts in days.items()]


def health(rows, now):
    bodies, titles = {}, defaultdict(list)
    directives = defaultdict(dict)
    opposite = {"enable": "disable", "increase": "decrease", "start": "stop"}
    opposite.update({v: k for k, v in opposite.items()})
    results = []
    for d in rows:
        reasons = []
        body = " ".join(d["content"].casefold().split())
        title = " ".join(sorted(set(_tokens(d["title"]))))
        if (now - datetime.fromisoformat(d["updated_at"])).days >= 180:
            reasons.append("Over 180 days old")
        if not d["verified"] and d["kind"] != "log":
            reasons.append("No verified ticket")
        if d["losses"] >= 2 and d["losses"] > d["wins"]:
            reasons.append("More failures than successes")
        for verb, subject in re.findall(r"\b(enable|disable|increase|decrease|start|stop)\s+([^.;\n]{3,90})", d["content"].casefold()):
            target = " ".join(_tokens(subject))
            if target and opposite[verb] in directives[target]:
                reasons.append("Opposing instruction in " + directives[target][opposite[verb]])
            if target:
                directives[target][verb] = d["title"]
        if body in bodies:
            reasons.append("Duplicate of " + bodies[body])
        bodies.setdefault(body, d["title"])
        if title and any(body != prior for prior in titles[title]):
            reasons.append("Same title, different guidance")
        if title:
            titles[title].append(body)
        results.append({"id": d["id"], "title": d["title"], "reasons": reasons,
                        "wins": d["wins"], "losses": d["losses"]})
    return results


def report(conn, org):
    now = datetime.now(timezone.utc)
    policy = rules(conn, org)
    tickets = ticket_rows(conn, org)
    groups = recurrence(tickets, now)
    docs = conn.execute(
        """SELECT d.id,d.title,d.content,d.kind,d.updated_at,v.ticket_id IS NOT NULL AS verified,
                  count(a.ticket_id) FILTER (WHERE a.worked) AS wins,
                  count(a.ticket_id) FILTER (WHERE NOT a.worked) AS losses
           FROM documents d LEFT JOIN verified_fixes v ON v.document_id=d.id
           LEFT JOIN attempts a ON a.document_id=d.id WHERE d.organization_id=%s
           GROUP BY d.id,v.ticket_id ORDER BY d.created_at,d.id""", (org,),
    ).fetchall()
    attempts = conn.execute(
        """SELECT a.* FROM attempts a JOIN tickets t ON t.id=a.ticket_id
           WHERE t.organization_id=%s ORDER BY a.recorded_at""", (org,),
    ).fetchall()
    outcomes = defaultdict(list)
    environments = defaultdict(lambda: {"wins": 0, "attempts": 0})
    for attempt in attempts:
        environments[attempt["environment"]]["wins"] += int(attempt["worked"])
        environments[attempt["environment"]]["attempts"] += 1
        outcomes[attempt["ticket_id"]].append(attempt)
    times, overdue, gaps, services = [], [], [], defaultdict(list)
    teams = defaultdict(lambda: {"tickets": 0, "resolved": 0, "minutes": 0})
    for t in tickets:
        team = teams[t["assignee"] or "Unassigned"]
        team["tickets"] += 1
        team["minutes"] += sum(a["minutes"] for a in outcomes.get(t["id"], []))
        summary = {key: t[key] for key in ("id", "title", "status")}
        if t["abstained"] == "true" and not t["published"]:
            gaps.append(summary)
        created = datetime.fromisoformat(t["created_at"])
        if t["resolved_at"]:
            times.append((datetime.fromisoformat(t["resolved_at"]) - created).total_seconds() / 60)
        if t["status"] in ("resolved", "closed"):
            team["resolved"] += 1
        elif (now - created).total_seconds() > policy.sla_hours * 3600:
            overdue.append(summary)
        features = fingerprint(t)
        for key in set(features["components"] + features["services"]):
            services[key].append({**summary, "codes": features["codes"]})
    links = conn.execute(
        """SELECT t.id, d.id AS source_id, d.title FROM tickets t
           CROSS JOIN LATERAL jsonb_array_elements(t.diagnosis::jsonb->'citations') c
           JOIN documents d ON d.id=c->>'id' AND d.organization_id=t.organization_id
           WHERE t.organization_id=%s AND t.diagnosis::jsonb->>'abstained'='false'""", (org,),
    ).fetchall()
    minutes = sum(a["minutes"] for a in attempts)
    successes = sum(a["worked"] for a in attempts)
    saved = sum(policy.baseline_minutes - sum(a["minutes"] for a in items)
                for items in outcomes.values() if any(a["worked"] for a in items))
    return {
        "trends": trends(tickets, attempts, now), "policy": policy.model_dump(), "groups": groups, "sources": health(docs, now),
        "components": [{"name": k, "tickets": services[k]} for k in sorted(services, key=lambda k: (-len(services[k]), k))],
        "links": links, "gaps": gaps, "overdue": overdue, "teams": teams, "environments": environments,
        "metrics": {
            "total": len(tickets), "resolved": len(times), "mttr": round(mean(times), 1) if times else None,
            "within_sla": sum(v <= policy.sla_hours * 60 for v in times),
            "repeats": sum(len(group["tickets"]) - 1 for group in groups),
            "attempts": len(attempts), "worked": successes, "minutes": minutes,
            "cost": round(minutes / 60 * policy.hourly_cost, 2) if policy.hourly_cost else None,
            "saved": saved if policy.baseline_minutes and successes else None,
            "first_contact": sum(len(items) == 1 and items[0]["first_contact"] for items in outcomes.values()),
            "attempted_tickets": len(outcomes),
            "cited": len({row["id"] for row in links}),
        },
    }
