"""Synthetic incidents for a disposable demo workspace. No real customer data."""

from __future__ import annotations

import psycopg
from datetime import datetime, timedelta, timezone

from .db import new_id
from .rag.index import index_document

DOCUMENTS = [
    (
        "Checkout 503 after Redis configuration rollout",
        "incident", "INC-184 Â· Checkout retrospective",
        """Symptoms: Checkout API returned HTTP 503 with REDIS_CONN_TIMEOUT immediately after deploy. Orders failed to open, while home and catalog stayed healthy.
Cause: Checkout's Redis endpoint was changed to an unavailable cache service during the rollout. The application exhausted the checkout connection pool.
Resolution:
1. Confirm the checkout error rate rose after the deployment and that logs show REDIS_CONN_TIMEOUT.
2. Compare the active checkout Redis host configuration with the last known-good config.
3. Ask the service owner to restore the previous cache endpoint using the approved rollback workflow.
Verification: Confirm the synthetic checkout passes and checkout error rate stays below 1% for 10 minutes. Verify no duplicate orders before closing the incident.""",
    ),
    (
        "Redis health checks and cache endpoint rollback",
        "runbook", "RUN-27 Â· Platform runbook",
        """Symptoms: REDIS_CONN_TIMEOUT, cache connection refused, or checkout 503 errors correlated with Redis endpoint changes.
Cause: A bad endpoint, service binding, or route can prevent the application reaching its Redis connection pool.
Resolution:
1. Check the affected application's Redis dependency health and compare recent config changes.
2. Check whether the expected Redis hostname matches the environment inventory.
3. Have an authorized service owner restore the known-good endpoint if the config differs.
Verification: Repeat the application synthetic transaction and check that Redis latency and service error rates return to baseline.""",
    ),
    (
        "Checkout 503 during payment provider timeout",
        "incident", "INC-171 Â· Payments retrospective",
        """Symptoms: Checkout API returned HTTP 503 when requests hit the payments gateway with PAYMENT_UPSTREAM_TIMEOUT. Redis dependency probes remained healthy.
Cause: The external payment provider was timing out. A local checkout deployment was not responsible.
Resolution:
1. Check logs for PAYMENT_UPSTREAM_TIMEOUT and confirm Redis health before blaming the cache.
2. Escalate to the payments on-call and check the provider's status page.
3. Keep order retries under manual policy to avoid duplicate charges.
Verification: Check one authorized test payment and confirm the retry queues are draining without duplicate charges.""",
    ),
    (
        "Download report gives HTTP 403 after role removal",
        "runbook", "RUN-31 Â· Analytics runbook",
        """Symptoms: A reports download returns HTTP 403 after a workspace role change. The export link is visible but access is denied.
Cause: Reports export requires the report_export entitlement. Removing a team role can remove this permission.
Resolution:
1. Confirm the requesting user and workspace and check the audit log for a recent role change.
2. Compare the user's current role to the report_export permission matrix.
3. Ask an authorized administrator to restore an approved role only after verifying access requirements.
Verification: Ask that user to retry the same report download; verify a viewer without report_export still receives HTTP 403.""",
    ),
    (
        "Database pool exhausted in the ingestion workers",
        "incident", "INC-162 Â· Data ingestion retrospective",
        """Symptoms: Job queue depth rose with DB_POOL_EXHAUSTED errors in ingestion workers after a concurrency rollout.
Cause: Worker concurrency exceeded the database pool budget, leaving no connections for the newest ingest jobs.
Resolution:
1. Confirm active database connections and the job queue depth correlate with increased worker concurrency.
2. Compare effective worker concurrency with the approved pool budget.
3. Have the worker owner restore the latest approved concurrency setting and examine the retry backlog.
Verification: Confirm the queue drains at steady throughput without DB_POOL_EXHAUSTED reappearing during the monitoring window.""",
    ),
    (
        "SMTP queue and provider authentication guide",
        "guide", "GUIDE-7 Â· Messaging operations",
        """Symptoms: Status email is queued and email delivery reports SMTP 535 authentication failed. Non-email notifications continue working.
Cause: The email service's provider credential may have expired or been rotated without updating its authorized configuration.
Resolution:
1. Check whether SMTP 535 appears in the mail worker logs and confirm queue depth and provider status.
2. Ask an authorized administrator to validate the mail service credential in the secret manager. Never paste a credential into a ticket.
3. Verify the intended sender domain and rotate or reload configuration under the approved secret rotation workflow.
Verification: Send a test notification to an approved inbox and watch the queue drain without duplicate deliveries.""",
    ),
    (
        "Checkout error sample: REDIS_CONN_TIMEOUT",
        "log", "LOG-184 Â· Redacted synthetic trace",
        """Symptoms: Checkout errors began near the rollout. The catalog was healthy.
Observed evidence: checkout POST /orders http_status=503 event=REDIS_CONN_TIMEOUT stage=connect elapsed_ms=3000 release=checkout-241.
Observed evidence: /health/catalog http_status=200. /health/dependencies redis=unreachable.
Observation: A log indicates timing and dependency state. Use the checkout retrospective and approved runbook for remediation; a single log line is not a verified root cause.""",
    ),
]

TICKETS = [
    (
        "Checkout returning 503 after deploy",
        "New checkouts fail HTTP 503 shortly after checkout-241. Logs report REDIS_CONN_TIMEOUT and the Redis dependency probe is unreachable. Catalog remains healthy.",
        "critical", "open", "Iris Patel",
    ),
    (
        "Report export blocked for workspace analyst",
        "The Reports download now returns HTTP 403 after a workspace role changed. The user used to have report_export access and can still view the dashboard.",
        "medium", "in_progress", "Maya Singh",
    ),
    (
        "Ingestion job queue rising after worker rollout",
        "New ingestion jobs are stuck with DB_POOL_EXHAUSTED. Worker concurrency was increased recently. Compare the current pool budget and observe retry backlog.",
        "high", "in_progress", "Theo Martin",
    ),
    (
        "Status emails queued after rotation",
        "Application events still reach the activity feed, but status email deliveries are queued and the mail worker reports SMTP 535 authentication failed.",
        "high", "open", "Maya Singh",
    ),
    (
        "Intermittent checkout payment gateway timeout",
        "A checkout request returned HTTP 503 with PAYMENT_UPSTREAM_TIMEOUT. Redis remains healthy. Need to check gateway status before retrying customer payments.",
        "medium", "resolved", "Iris Patel",
    ),
    (
        "Checkout Redis unavailable after deployment",
        "Checkout failed with REDIS_CONN_TIMEOUT on checkout-239. Redis was unreachable.",
        "high", "resolved", "Iris Patel",
    ),
    (
        "Barcode scanner disconnects only on tablet",
        "On a warehouse tablet, a USB barcode scanner disconnects every 17 minutes with SCAN_PWR_07. This issue does not have a known matching source.",
        "low", "open", None,
    ),
]


def seed_demo(conn: psycopg.Connection, organization_id: str, user_id: str) -> None:
    base = datetime.now(timezone.utc)
    conn.execute("""INSERT INTO workspace_rules VALUES
        (%s,'{"dependencies":[["checkout","payments"],["payments","redis"],["redis","network"]]}')
        ON CONFLICT DO NOTHING""", (organization_id,))
    for i, (title, kind, source, content) in enumerate(DOCUMENTS):
        doc_id = new_id()
        time = (base - timedelta(days=i + 1)).isoformat(timespec="microseconds")
        conn.execute(
            """INSERT INTO documents (id,organization_id,title,content,source,kind,created_at,updated_at)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (doc_id, organization_id, title, content, source, kind, time, time),
        )
        index_document(conn, doc_id, title, content)
    for i, (title, description, severity, status, assignee) in enumerate(TICKETS):
        time = (base - timedelta(days=i, minutes=5 + i * 31)).isoformat(timespec="microseconds")
        ticket_id = new_id()
        conn.execute(
            """INSERT INTO tickets (id,organization_id,title,description,severity,status,assignee,created_at,updated_at)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (ticket_id, organization_id, title, description, severity, status, assignee, time, time),
        )
        conn.execute(
            """INSERT INTO audit_events (id,organization_id,actor_user_id,action,entity_type,entity_id,detail,created_at)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (new_id(), organization_id, user_id, "ticket.created", "ticket", ticket_id, "Synthetic demo ticket.", time),
        )
        if status == "resolved":
            end = (base - timedelta(days=i, minutes=5 + i * 31 - 23)).isoformat(timespec="microseconds")
            conn.execute("UPDATE tickets SET resolved_at=%s WHERE id=%s", (end, ticket_id))
        if i == 0:
            conn.execute(
                "INSERT INTO notes (id,ticket_id,author_user_id,text,created_at) VALUES(%s,%s,%s,%s,%s)",
                (new_id(), ticket_id, user_id, "Confirmed REDIS_CONN_TIMEOUT in the deployment window. The catalog synthetic check still passes.", time),
            )
